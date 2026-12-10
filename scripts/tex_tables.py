"""Liczby, tabele i dane wykresów do sprawozdania, wprost z Solr i tego samego Apriori co w aplikacji.

Uruchomienie (Solr musi działać):  .venv/bin/python scripts/tex_tables.py
Wynik: docs/generated/*.tex (makra i wiersze tabel) oraz docs/data/*.csv (wykresy pgfplots).
Każda liczba w sprawozdaniu pochodzi stąd, więc po dojściu nowych newsów wystarczy uruchomić skrypt ponownie.
"""

import csv
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import SOLR, AprioriRequest, run_apriori  # noqa: E402

OUT = ROOT / "docs" / "generated"
DATA = ROOT / "docs" / "data"
# shortcut: te same progi co DEFAULTS w static/js/main.js, przepisane ręcznie; zmieniać w obu miejscach
DEFAULTS = {"lead": dict(min_support=0.01, min_confidence=0.5, max_length=3),
            "tresc": dict(min_support=0.15, min_confidence=0.7, max_length=3)}
TOP = {"lead": 15, "tresc": 10}
MIN_CATEGORY = 50  # kategorie z mniejszą liczbą newsów dają za mało reguł do porównania
GRID_SUPPORT = [0.005, 0.01, 0.02, 0.03, 0.05, 0.1]
GRID_CONFIDENCE = [0.3, 0.5, 0.7]
TEX_SPECIAL = {"&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
               "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "\\": r"\textbackslash{}"}


def tex(s):
    return "".join(TEX_SPECIAL.get(c, c) for c in str(s))


def num(x, d=0):
    """Liczba po polsku: przecinek dziesiętny, cienka spacja co trzy cyfry od 10 000."""
    s = f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
    if len(s.split(",")[0].replace(" ", "")) <= 4:
        s = s.replace(" ", "")
    return s.replace(" ", r"\,")


def pct(x, d=1):
    return num(100 * x, d) + r"\,\%"


def conv(x):
    return r"$\infty$" if x is None else num(x, 2)


def items(xs):
    return r", ".join(rf"\elem{{{tex(x)}}}" for x in xs)


def rule_row(r):
    return (rf"{items(r['lhs'])} $\rightarrow$ {items(r['rhs'])} & {pct(r['wsparcie'])} & {pct(r['ufnosc'], 0)}"
            rf" & {num(r['lift'], 2)} & {conv(r['conviction'])} & {r['liczba']} \\")


def level_row(lv):
    return (rf"{lv['k']} & {num(lv['kandydaci'])} & {num(lv['odrzucone_przycinanie'])} & "
            rf"{num(lv['odrzucone_wsparcie'])} & {num(lv['czeste'])} & {num(lv['czas_ms'], 1)} \\")


def months(docs):
    """[(miesiąc, liczba z RSS, liczba z Wayback)] po miesiącu publikacji, bez dziur w osi czasu."""
    c = Counter((d["data"][:7], d.get("zrodlo", "rss")) for d in docs if d.get("data"))
    keys = sorted({m for m, _ in c})
    if not keys:
        return []
    y, m = map(int, keys[0].split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= keys[-1]:
        k = f"{y:04d}-{m:02d}"
        out.append((k, c[(k, "rss")], c[(k, "wayback")]))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def run(pole, **kw):
    return run_apriori(AprioriRequest(pole=pole, **{**DEFAULTS[pole], **kw}))


def write(name, lines):
    (OUT / name).write_text("% wygenerowane przez scripts/tex_tables.py, nie edytować ręcznie\n"
                            + "\n".join(lines) + "\n", encoding="utf-8")


def write_csv(name, header, rows):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    docs = SOLR.all_docs("data,kategoria,zrodlo,elementy_lead,elementy_tresc")
    no_text = SOLR.select({"q": "-tresc:*", "rows": 0})["response"]["numFound"]
    src = Counter(d.get("zrodlo") for d in docs)
    cats = Counter(d.get("kategoria") for d in docs if d.get("kategoria"))
    res = {p: run(p) for p in ("lead", "tresc")}

    m = {"NumNews": num(len(docs)), "NumRss": num(src["rss"]), "NumWayback": num(src["wayback"]),
         "NumNoText": num(no_text), "NumCategories": num(len(cats)),
         "DateFrom": date.fromisoformat(docs[0]["data"][:10]).strftime("%d.%m.%Y"),
         "DateTo": date.fromisoformat(docs[-1]["data"][:10]).strftime("%d.%m.%Y"),
         "GenDate": date.today().strftime("%d.%m.%Y")}
    for p, P in (("lead", "Lead"), ("tresc", "Tresc")):
        tx = [d.get(f"elementy_{p}", []) for d in docs]
        r = res[p]
        m |= {f"AvgItems{P}": num(sum(map(len, tx)) / len(tx), 1), f"NumItems{P}": num(len({i for t in tx for i in t})),
              f"Sup{P}": pct(DEFAULTS[p]["min_support"]), f"Conf{P}": pct(DEFAULTS[p]["min_confidence"], 0),
              f"Len{P}": str(DEFAULTS[p]["max_length"]), f"Rules{P}": num(r["reguly_razem"]),
              f"RulesAll{P}": num(r["reguly_bez_filtra"]), f"Frequent{P}": num(sum(r["zbiory"].values())),
              f"Time{P}": num(r["czas_ms"])}
        write(f"reguly_{p}.tex", [rule_row(x) for x in r["reguly"][:TOP[p]]])
        write(f"poziomy_{p}.tex", [level_row(lv) for lv in r["poziomy"]])
    write("wyniki.tex", [rf"\newcommand{{\{k}}}{{{v}}}" for k, v in sorted(m.items())])

    rows = []
    for cat, n in cats.most_common():
        if n < MIN_CATEGORY:
            break
        r = run("lead", kategorie=[cat])
        top = "; ".join(f"{items(x['lhs'])} $\\rightarrow$ {items(x['rhs'])}" for x in r["reguly"][:3]) or "---"
        rows.append(rf"{tex(cat)} & {num(n)} & {num(r['reguly_razem'])} & {top} \\")
    write("kategorie.tex", rows)

    # podpis osi co kwartał (puste pole = miesiąc bez podpisu)
    write_csv("przyrost.csv", ["miesiac", "rss", "wayback", "podpis"],
              [(k, r, w, f"{k[5:]}.{k[:4]}" if int(k[5:]) % 3 == 1 else "") for k, r, w in months(docs)])
    # jeden wiersz na próg wsparcia, kolumna na próg ufności: liczba reguł z liftem > 1
    grid = [[s] + [run("lead", min_support=s, min_confidence=c)["reguly_razem"] for c in GRID_CONFIDENCE]
            for s in GRID_SUPPORT]
    write_csv("progi.csv", ["wsparcie"] + [f"ufnosc_{round(c * 100)}" for c in GRID_CONFIDENCE], grid)
    print(f"{m['NumNews']} newsów, reguł: lead {m['RulesLead']}, pełny tekst {m['RulesTresc']} → {OUT}, {DATA}")


if __name__ == "__main__":
    main()
