"""Automat pobierania: nowe newsy z RSS Rynku Infrastruktury (z pełną treścią) do Solr.

    .venv/bin/python harvest.py           # jeden przebieg (uruchamia go też timer co godzinę)
    .venv/bin/python harvest.py --setup   # wgranie schematu i założenie kolekcji
"""

import json
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ingest.parse import parse_article, parse_feed
from ingest.solr import Solr, SolrError

RSS_URL = "https://www.rynekinfrastruktury.pl/rss/rss.xml"
USER_AGENT = "rynek-infrastruktury-asocjacje/1.0 (projekt studencki)"
LOGS = Path(__file__).resolve().parent / "logs"
DELAY = 1.0  # s między stronami artykułów


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_client():
    return httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def fetch_article(client, item):
    """Dokłada do newsa treść i tagi ze strony. Zwraca (opis błędu albo None, czy ponowić)."""
    try:
        r = client.get(item["link"])
    except httpx.HTTPError as e:
        return f"{item['id']}: {type(e).__name__}", True
    if r.status_code in (404, 410):
        return None, False  # artykułu już nie ma: zostaje sam lead
    if r.status_code != 200:
        return f"{item['id']}: HTTP {r.status_code}", r.status_code >= 500 or r.status_code == 429
    art = parse_article(r.text)
    if art is None:
        return f"{item['id']}: nie znaleziono treści na stronie", False
    item.setdefault("lead", art["lead"])
    item.update({k: v for k, v in art.items() if v and k != "lead"})
    return None, False


def store_new(solr, client, items, zrodlo, sleep=time.sleep):
    """Zapisuje do Solr newsy, których jeszcze nie ma. Zwraca podsumowanie przebiegu."""
    items = list({it["id"]: it for it in items}.values())
    existing = solr.existing_ids(it["id"] for it in items)
    new = [it for it in items if it["id"] not in existing]
    stored, errors, retry = [], [], 0
    for i, it in enumerate(new):
        if i:
            sleep(DELAY)
        err, again = fetch_article(client, it)
        if err:
            errors.append(err)
        if again:
            retry += 1  # chwilowy błąd: news zostaje w RSS, następny przebieg spróbuje znowu
            continue
        stored.append({**it, "zrodlo": zrodlo, "pobrano": now_iso()})
    solr.add(stored)
    return {"nowe": len(stored), "duplikaty": len(existing), "do_ponowienia": retry,
            "bez_tresci": sum("tresc" not in it for it in stored), "bledy": errors}


def harvest_rss(solr, client, logs=LOGS, sleep=time.sleep):
    """Jeden przebieg: RSS (warunkowo, przez ETag/Last-Modified) → nowe artykuły → Solr → log."""
    logs.mkdir(exist_ok=True)
    state_path = logs / "rss_stan.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    entry = {"czas": now_iso(), "zrodlo": "rss"}
    try:
        headers = {k: v for k, v in (("If-None-Match", state.get("etag")),
                                     ("If-Modified-Since", state.get("last_modified"))) if v}
        r = client.get(RSS_URL, headers=headers)
        if r.status_code == 304:
            entry.update(w_kanale=None, nowe=0, duplikaty=0, do_ponowienia=0, bez_tresci=0, bledy=[], bez_zmian=True)
        else:
            r.raise_for_status()
            items = parse_feed(r.content)
            entry.update(w_kanale=len(items), **store_new(solr, client, items, "rss", sleep))
            state = {"etag": r.headers.get("ETag"), "last_modified": r.headers.get("Last-Modified")}
            state_path.write_text(json.dumps(state))
        entry["w_solr"] = solr.count()
    except (httpx.HTTPError, SolrError, ValueError, ET.ParseError) as e:
        entry["blad"] = f"{type(e).__name__}: {e}"
    append_log(logs, entry)
    return entry


def append_log(logs, entry):
    with open(logs / "pobrania.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main(argv):
    solr = Solr()
    solr.wait_until_up()
    if "--setup" in argv:
        print("Kolekcja", solr.collection, solr.setup())
        return 0
    if not solr.collection_exists():
        print(f"Brak kolekcji {solr.collection}: uruchom najpierw harvest.py --setup", file=sys.stderr)
        return 1
    with http_client() as client:
        entry = harvest_rss(solr, client)
    if entry.get("nowe"):
        from przelicz import recompute  # spaCy ładowany tylko, gdy przybyły newsy
        entry["przeliczone"] = recompute(solr, only_missing=True)
    print(json.dumps(entry, ensure_ascii=False))
    return 1 if "blad" in entry else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
