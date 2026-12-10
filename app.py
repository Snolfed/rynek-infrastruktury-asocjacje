"""Asocjacje słów w newsach Rynku Infrastruktury: serwer aplikacji.

    .venv/bin/python app.py   →   http://127.0.0.1:8000 (albo następny wolny port)

Dane z Solr; gdy Solr nie działa, z pliku data/artykuly.json (i aplikacja mówi o tym wprost).
"""

import json
import math
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Literal

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from assoc.apriori import apriori
from ingest.solr import Solr, SolrError

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "data" / "artykuly.json"
LOGS = ROOT / "logs"
MAX_RULES = 5000  # więcej reguł nie da się sensownie przejrzeć, a odpowiedź rośnie do megabajtów
MIN_SUPPORT = {"lead": 0.005, "tresc": 0.05}  # niżej Apriori na pełnych tekstach liczy minutami

SOLR = Solr(client=httpx.Client(timeout=20))
app = FastAPI(title="Asocjacje słów")
harvest_lock = threading.Lock()


class Filters(BaseModel):
    zrodlo: Literal["solr", "plik"] = "solr"
    pole: Literal["lead", "tresc"] = "lead"
    kategorie: list[str] = []
    od: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    do: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    kanal: Literal["", "rss", "wayback"] = ""
    q: str = Field("", max_length=200)


class AprioriRequest(Filters):
    min_support: float = Field(0.02, gt=0, le=1)
    min_confidence: float = Field(0.5, ge=0, le=1)
    max_length: int = Field(3, ge=2, le=6)


class NewsRequest(Filters):
    elementy: list[str] = Field([], max_length=8)
    limit: int = Field(30, ge=1, le=200)


# --- źródła danych ------------------------------------------------------------------------

def solr_up():
    try:
        SOLR.count()
        return True
    except (httpx.HTTPError, SolrError):
        return False


def field(f):
    return f"elementy_{f.pole}"


def quoted(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def solr_params(f):
    fq = []
    if f.kategorie:
        fq.append("{!terms f=kategoria separator='|'}" + "|".join(f.kategorie))
    if f.od or f.do:
        fq.append(f"data:[{f.od + 'T00:00:00Z' if f.od else '*'} TO {f.do + 'T23:59:59Z' if f.do else '*'}]")
    if f.kanal:
        fq.append(f"zrodlo:{f.kanal}")
    q = {"q": f.q, "defType": "edismax", "qf": "tekst_pl", "q.op": "AND"} if f.q.strip() else {"q": "*:*"}
    return {**q, "fq": fq}


def file_docs():
    if not FILE.exists():
        raise HTTPException(503, "Solr nie działa, a pliku data/artykuly.json jeszcze nie ma (tworzy go przelicz.py).")
    return json.loads(FILE.read_text(encoding="utf-8"))


def file_filter(docs, f):
    """Te same filtry co w Solr; wyszukiwanie tylko w tytułach, bo plik nie ma leadów ani treści."""
    words = f.q.lower().split()
    return [d for d in docs
            if (not f.kategorie or d.get("kategoria") in f.kategorie)
            and (not f.od or d["data"][:10] >= f.od) and (not f.do or d["data"][:10] <= f.do)
            and (not f.kanal or d.get("zrodlo") == f.kanal)
            and all(w in d["tytul"].lower() for w in words)]


def source(f):
    """Wybrane źródło albo plik z uwagą, gdy Solr nie odpowiada."""
    if f.zrodlo == "solr":
        if solr_up():
            return "solr", None
        return "plik", "Solr nie odpowiada, więc dane są z pliku data/artykuly.json (stan z ostatniego przeliczenia)."
    return "plik", None


def transactions(f):
    used, note = source(f)
    if used == "solr":
        docs = SOLR.all_docs(field(f), **solr_params(f))
    else:
        docs = file_filter(file_docs(), f)
    return [d.get(field(f), []) for d in docs], used, note


# --- API -----------------------------------------------------------------------------------

@app.post("/api/apriori")
def run_apriori(req: AprioriRequest):
    if req.min_support < MIN_SUPPORT[req.pole]:
        raise HTTPException(422, f"Dla tego wariantu wsparcie musi być co najmniej {MIN_SUPPORT[req.pole]:.1%}"
                                 " (niżej obliczenia trwają za długo).".replace(".", ",", 1))
    started = time.perf_counter()
    tx, used, note = transactions(req)
    # zbiór częsty musi wystąpić w co najmniej 2 newsach, inaczej mały podzbiór daje tysiące reguł z jednego newsa
    support = max(req.min_support, 2 / len(tx)) if tx else req.min_support
    r = apriori(tx, support, req.min_confidence, req.max_length)
    rules = sorted((x for x in r["reguly"] if x["lift"] > 1), key=lambda x: (-x["lift"], -x["ufnosc"]))
    for x in rules:
        if math.isinf(x["conviction"]):
            x["conviction"] = None  # JSON nie ma nieskończoności; interfejs pokazuje „∞”
    return {"n": r["n"], "zrodlo": used, "uwaga": note, "pole": req.pole, "wsparcie_uzyte": support,
            "reguly": rules[:MAX_RULES], "reguly_razem": len(rules),
            "reguly_bez_filtra": len(r["reguly"]),
            "elementy": {c[0]: cnt for c, cnt in r["zbiory"].get(1, {}).items()},
            "zbiory": {k: len(v) for k, v in r["zbiory"].items()},
            "poziomy": r["poziomy"], "czas_regul_ms": r["czas_regul_ms"],
            "czas_ms": round((time.perf_counter() - started) * 1000)}


@app.post("/api/newsy")
def news(req: NewsRequest):
    """Newsy z wybranego podzbioru, które zawierają wszystkie podane elementy, z podświetleniem słów."""
    used, note = source(req)
    if used == "plik":
        docs = [d for d in file_filter(file_docs(), req) if set(req.elementy) <= set(d.get(field(req), []))]
        docs.sort(key=lambda d: d["data"], reverse=True)
        return {"razem": len(docs), "zrodlo": used, "uwaga": note,
                "newsy": [{k: d.get(k) for k in ("id", "tytul", "link", "data", "kategoria")} for d in docs[:req.limit]]}
    p = solr_params(req)
    p["fq"] += [f"{field(req)}:{quoted(e)}" for e in req.elementy]
    words = " OR ".join(quoted(w) for e in req.elementy for w in e.split())
    hl_fields = "tytul,lead" + (",tresc" if req.pole == "tresc" else "")
    r = SOLR.select({**p, "fl": "id,tytul,lead,link,data,kategoria", "rows": req.limit, "sort": "data desc",
                     "hl": "true", "hl.method": "unified", "hl.fl": hl_fields, "hl.q": words or "*:*", "hl.qparser": "lucene",
                     "df": "tekst_pl", "hl.encoder": "html", "hl.tag.pre": "<mark>", "hl.tag.post": "</mark>",
                     "f.tytul.hl.fragsize": "0", "f.lead.hl.fragsize": "0", "f.tresc.hl.snippets": "2",
                     "f.tresc.hl.fragsize": "220", "hl.defaultSummary": "true"})
    hl = r.get("highlighting", {})
    out = []
    for d in r["response"]["docs"]:
        h = hl.get(d["id"], {})
        out.append({**{k: d.get(k) for k in ("id", "tytul", "lead", "link", "data", "kategoria")},
                    "tytul_hl": (h.get("tytul") or [None])[0], "lead_hl": (h.get("lead") or [None])[0],
                    "tresc_hl": h.get("tresc", [])})
    return {"razem": r["response"]["numFound"], "zrodlo": used, "uwaga": note, "newsy": out}


@app.get("/api/fasety")
def facets(zrodlo: Literal["solr", "plik"] = "solr"):
    """Kategorie z liczbą newsów, zakres dat i kanały: do filtrów w lewym panelu."""
    used, note = source(Filters(zrodlo=zrodlo))
    if used == "solr":
        r = SOLR.select({"q": "*:*", "rows": 0, "facet": "true", "facet.field": ["kategoria", "zrodlo"],
                         "facet.mincount": 1, "stats": "true", "stats.field": "data"})
        ff, st = r["facet_counts"]["facet_fields"], r["stats"]["stats_fields"]["data"]
        pairs = lambda a: dict(zip(a[::2], a[1::2]))
        kat, kan = pairs(ff["kategoria"]), pairs(ff["zrodlo"])
        od, do, n = st.get("min"), st.get("max"), r["response"]["numFound"]
    else:
        docs = file_docs()
        kat, kan = {}, {}
        for d in docs:
            kat[d.get("kategoria")] = kat.get(d.get("kategoria"), 0) + 1
            kan[d.get("zrodlo")] = kan.get(d.get("zrodlo"), 0) + 1
        dates = sorted(d["data"] for d in docs)
        od, do, n = (dates[0], dates[-1], len(docs)) if dates else (None, None, 0)
    kat = dict(sorted(kat.items(), key=lambda x: -x[1]))
    return {"zrodlo": used, "uwaga": note, "n": n, "kategorie": kat, "kanaly": kan,
            "od": od and od[:10], "do": do and do[:10]}


def read_jsonl(path, last):
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-last:]
    return [json.loads(x) for x in reversed(lines) if x.strip()]


def wayback_state():
    done = LOGS / "wayback_stan.json"
    try:
        active = subprocess.run(["systemctl", "--user", "is-active", "rynek-wayback"],
                                capture_output=True, text=True, timeout=5).stdout.strip() == "active"
    except (OSError, subprocess.TimeoutExpired):
        active = False
    return {"kopie_gotowe": len(json.loads(done.read_text())) if done.exists() else 0, "trwa": active}


@app.get("/api/stan")
def status():
    up = solr_up()
    plik = None
    if FILE.exists():
        plik = {"liczba": len(file_docs()), "zmieniony": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(FILE.stat().st_mtime))}
    last_rss = next((e for e in read_jsonl(LOGS / "pobrania.jsonl", 500) if e.get("zrodlo") == "rss"), None)
    return {"solr": {"dziala": up, "adres": SOLR.url, "kolekcja": SOLR.collection, "liczba": SOLR.count() if up else None},
            "plik": plik, "ostatnie_pobranie": last_rss, "wayback": wayback_state()}


@app.get("/api/historia")
def history(ile: int = 200):
    return read_jsonl(LOGS / "pobrania.jsonl", min(max(ile, 1), 2000))


@app.post("/api/pobierz")
def harvest_now():
    """Jeden przebieg automatu (to samo, co uruchamia timer co godzinę)."""
    if not harvest_lock.acquire(blocking=False):
        raise HTTPException(409, "Pobieranie już trwa.")
    try:
        p = subprocess.run([sys.executable, str(ROOT / "harvest.py")], cwd=ROOT,
                           capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Pobieranie trwa ponad 10 minut; przerwane.") from None
    finally:
        harvest_lock.release()
    lines = p.stdout.strip().splitlines()
    try:
        entry = json.loads(lines[-1])
    except (IndexError, json.JSONDecodeError):
        raise HTTPException(500, (p.stderr or p.stdout).strip()[-400:] or "Pobieranie nie zwróciło wyniku.") from None
    if p.returncode:
        raise HTTPException(502, entry.get("blad", "Pobieranie się nie udało."))
    return entry


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


def free_port(host, preferred, attempts=20):
    """Pierwszy wolny port od `preferred` w górę."""
    for port in range(preferred, preferred + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex((host, port)) != 0:
                return port
    raise SystemExit(f"Porty {preferred}–{preferred + attempts - 1} są zajęte. Ustaw inny w zmiennej PORT.")


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    preferred = int(os.environ.get("PORT", "8000"))
    port = free_port(host, preferred)
    if port != preferred:
        print(f"Port {preferred} jest zajęty, używam {port}.")
    print(f"Asocjacje słów: http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)
