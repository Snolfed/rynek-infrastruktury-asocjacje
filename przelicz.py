"""Przelicza transakcje (pola elementy_lead i elementy_tresc) w Solr i eksportuje plik dla oceny 3.0.

    .venv/bin/python przelicz.py               # wszystkie newsy, np. po zmianie data/frazy.json
    .venv/bin/python przelicz.py --brakujace   # tylko newsy bez transakcji (robi to automat)
"""

import json
import sys
from pathlib import Path

from ingest.solr import Solr
from nlp.items import transactions

EXPORT = Path(__file__).resolve().parent / "data" / "artykuly.json"
EXPORT_FIELDS = ("id", "tytul", "link", "data", "kategoria", "tagi", "zrodlo", "elementy_lead", "elementy_tresc")


def recompute(solr, only_missing=False, batch=500):
    docs = solr.all_docs("id,tytul,lead,tresc", q="-elementy_lead:*" if only_missing else "*:*")
    lead, full = transactions(docs)
    updates = [{"id": d["id"], "elementy_lead": {"set": a}, "elementy_tresc": {"set": b}}
               for d, a, b in zip(docs, lead, full)]
    for i in range(0, len(updates), batch):
        solr.add(updates[i:i + batch])
    return len(updates)


def export(solr, path=EXPORT):
    """Bez leadów i treści (prawa autorskie): tytuł, metadane i gotowe zbiory słów."""
    docs = solr.all_docs(",".join(EXPORT_FIELDS))
    path.write_text(json.dumps(docs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(docs)


def main(argv):
    solr = Solr()
    solr.wait_until_up()
    only_missing = "--brakujace" in argv
    print("przeliczone:", recompute(solr, only_missing))
    if not only_missing:
        print("w pliku:", export(solr), EXPORT.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
