"""Transakcje: z tekstu newsa zbiór słów (elementów) do Apriori."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

PHRASES = Path(__file__).resolve().parent.parent / "data" / "frazy.json"
ROAD = re.compile(r"\b(?:A|S|DK|DW)\d{1,3}\b")  # „S12/S17” daje dwa numery
POS = {"NOUN", "PROPN", "ADJ"}
_nlp = None


def clean_items(items):
    """Elementy bez spacji na brzegach, pustych i powtórzeń (przypadek ' złoto' z notebooka)."""
    return sorted({re.sub(r"\s+", " ", i).strip() for i in items} - {""})


def load_phrases(path=PHRASES):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"nazwy": [(re.compile(rx, re.I), name) for rx, name in d["nazwy"].items()],
            "pary": {tuple(k.split(" ", 1)): v for k, v in d["pary"].items()},
            "lematy": d["lematy"], "pomijane": set(d["pomijane"])}


def nlp():
    global _nlp
    if _nlp is None:
        import spacy  # ok. 230 MB, ładowany dopiero, gdy potrzebny
        _nlp = spacy.load("pl_core_news_sm", exclude=["ner"])
    return _nlp


def extract(texts, phrases=None):
    """Lista zbiorów elementów, po jednym na tekst."""
    ph = phrases or load_phrases()
    names, cleaned = [], []
    for text in texts:
        found = set(ROAD.findall(text))
        for rx, name in ph["nazwy"]:
            if rx.search(text):
                found.add(name)
                text = rx.sub(" ", text)
        names.append(found)
        cleaned.append(text)
    # EditTree w spaCy myli się sporadycznie („obwodnicy” → „obwodnika”) i nie lematyzuje słów z wielkiej
    # litery na początku zdania („Wykonawcy”): każda forma bierze lemat najczęstszy w tym samym korpusie.
    # Dwa przebiegi spaCy zamiast trzymania wszystkich Doc w pamięci: przy pełnych tekstach to setki MB.
    votes = defaultdict(Counter)
    for doc in nlp().pipe(cleaned, batch_size=8):
        for t in doc:
            if t.pos_ in ("NOUN", "ADJ") and t.lemma_ != t.text:
                votes[t.text.lower()][t.lemma_.lower()] += 1

    def lemma(t):
        if t.pos_ == "PROPN":
            lem = t.lemma_
        else:
            v = votes.get(t.text.lower())
            lem = v.most_common(1)[0][0] if v else t.lemma_.lower()
        return ph["lematy"].get(lem, lem)

    out = []
    for doc, found in zip(nlp().pipe(cleaned, batch_size=8), names):
        items, used = set(found), set()
        for t in doc:  # najpierw frazy rzeczownik + przymiotnik, żeby nie liczyć ich słów osobno
            if t.pos_ != "ADJ":
                continue
            # rzeczownik nadrzędny według parsera albo sąsiedni (parser myli się przy numerach dróg)
            for n in (t.head, *(doc[j] for j in (t.i - 1, t.i + 1) if 0 <= j < len(doc))):
                phrase = n.pos_ == "NOUN" and ph["pary"].get((lemma(n), lemma(t)))
                if phrase:
                    items.add(phrase)
                    used.update((t.i, n.i))
                    break
        for t in doc:
            if t.i in used or t.is_stop or t.pos_ not in POS or ROAD.fullmatch(t.text):
                continue
            lem = lemma(t)
            if t.pos_ == "ADJ" and lem.endswith("ć"):
                continue  # imiesłów („związany”, „planowany”): spaCy daje bezokolicznik, a czasowników nie bierzemy
            if len(lem) >= 3 and lem.lower() not in ph["pomijane"] and not re.search(r"[\d/]", lem):
                items.add(lem)
        out.append(clean_items(items))

    # to samo słowo jako nazwa własna i pospolita („Mirbud”/„mirbud”, „Warszawa”/„warszawa”): zapis najczęstszy.
    # shortcut: automat przelicza tylko nowe newsy, więc ujednolica w ich obrębie; pełne przelicz.py — w całym korpusie
    best = {}
    for i, _ in Counter(i for items in out for i in items).most_common():
        best.setdefault(i.lower(), i)
    return [clean_items(best[i.lower()] for i in items) for items in out]


def transactions(docs, phrases=None):
    """Dla newsów z Solr: (elementy z tytułu i leadu, elementy z tytułu, leadu i treści)."""
    leads = [". ".join(filter(None, (d.get("tytul"), d.get("lead")))) for d in docs]
    full = [". ".join(filter(None, (lead, d.get("tresc")))) for lead, d in zip(leads, docs)]
    ph = phrases or load_phrases()
    return extract(leads, ph), extract(full, ph)
