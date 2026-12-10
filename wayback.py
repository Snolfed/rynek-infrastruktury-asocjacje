"""Jednorazowy import starszych newsów z archiwalnych kopii kanału RSS w Wayback Machine.

    .venv/bin/python wayback.py                 # kopie od 2024-01-01; można przerwać i wznowić
    .venv/bin/python wayback.py --od 2019-01-01
"""

import json
import sys
import time
import xml.etree.ElementTree as ET

import httpx

from harvest import DELAY, LOGS, append_log, http_client, now_iso, store_new
from ingest.parse import parse_feed
from ingest.solr import Solr, SolrError

CDX = "https://web.archive.org/cdx/search/cdx"
FEED = "rynekinfrastruktury.pl/rss/rss.xml"


def snapshots(client, since):
    """(znacznik czasu, oryginalny adres) kopii RSS od daty `since`, bez kopii o identycznej treści."""
    r = client.get(CDX, params={"url": FEED, "output": "json", "filter": "statuscode:200",
                                "collapse": "digest", "from": since.replace("-", "")})
    r.raise_for_status()
    return [(row[1], row[2]) for row in r.json()[1:]]


def import_wayback(solr, client, since, logs=LOGS, sleep=time.sleep):
    """Każda kopia jak jeden przebieg automatu (zrodlo=wayback). Zrobione kopie zapisuje w stanie."""
    logs.mkdir(exist_ok=True)
    state_path = logs / "wayback_stan.json"
    done = set(json.loads(state_path.read_text())) if state_path.exists() else set()
    todo = [s for s in snapshots(client, since) if s[0] not in done]
    for n, (ts, original) in enumerate(todo, 1):
        sleep(DELAY)
        entry = {"czas": now_iso(), "zrodlo": "wayback", "kopia": ts}
        try:
            r = client.get(f"https://web.archive.org/web/{ts}id_/{original}")
            r.raise_for_status()
            items = parse_feed(r.content)
            entry.update(w_kanale=len(items), **store_new(solr, client, items, "wayback", sleep))
            entry["w_solr"] = solr.count()
            if not entry["do_ponowienia"]:  # inaczej kopia wróci przy następnym uruchomieniu
                done.add(ts)
                state_path.write_text(json.dumps(sorted(done)))
        except (httpx.HTTPError, SolrError, ValueError, ET.ParseError) as e:
            entry["blad"] = f"{type(e).__name__}: {e}"
        append_log(logs, entry)
        print(f"[{n}/{len(todo)}]", json.dumps(entry, ensure_ascii=False), flush=True)
    return len(todo)


def main(argv):
    since = argv[argv.index("--od") + 1] if "--od" in argv else "2024-01-01"
    solr = Solr()
    solr.wait_until_up()
    with http_client() as client:
        import_wayback(solr, client, since)
    from przelicz import recompute
    print("przeliczone:", recompute(solr, only_missing=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
