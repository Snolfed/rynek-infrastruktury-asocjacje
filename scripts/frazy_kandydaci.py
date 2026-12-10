"""Kandydaci do data/frazy.json: najczęstsze nazwy, pary rzeczownik + przymiotnik i podejrzane lematy.

    .venv/bin/python scripts/frazy_kandydaci.py [ile=40]
Liczy, w ilu newsach (tytuł + lead) coś występuje. Nic nie zapisuje: listę zatwierdza autor.
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import spacy  # noqa: E402

from ingest.solr import Solr  # noqa: E402
from nlp.items import extract, load_phrases  # noqa: E402

top = int(sys.argv[1]) if len(sys.argv) > 1 else 40
docs = Solr().all_docs("tytul,lead")
texts = [". ".join(filter(None, (d.get("tytul"), d.get("lead")))) for d in docs]
nlp = spacy.load("pl_core_news_sm")

ents, pairs = Counter(), Counter()
for doc in nlp.pipe(texts, batch_size=32):
    ents.update({(e.text, e.label_) for e in doc.ents if len(e) > 1 or e.text.isupper()})
    pairs.update({f"{t.head.lemma_.lower()} {t.lemma_.lower()}" for t in doc
                  if t.pos_ == "ADJ" and t.head.pos_ == "NOUN"})
items = Counter(i for tx in extract(texts, load_phrases()) for i in tx)
odd = Counter({i: c for i, c in items.items() if i[:1].isupper() and i[-1:] in "aąuyiej" and i.lower() != i})

print(f"{len(docs)} newsów\n")
for title, cnt in (("NAZWY (wieloczłonowe i skróty)", {f"{t} [{l}]": c for (t, l), c in ents.items()}),
                   ("PARY rzeczownik + przymiotnik", pairs),
                   ("ELEMENTY po obecnym słowniku", items),
                   ("NAZWY WŁASNE z możliwą złą odmianą", odd)):
    print(f"== {title}")
    print("\n".join(f"{c:4}  {k}" for k, c in Counter(cnt).most_common(top)), end="\n\n")
