# Rynek Infrastruktury: asocjacje słów

Reguły asocjacyjne (algorytm Apriori) między słowami w newsach z kanału RSS portalu [Rynek Infrastruktury](https://www.rynekinfrastruktury.pl/). Newsy trafiają automatycznie, co godzinę, do bazy dokumentów Apache Solr.

Projekt 2 z Laboratorium zastosowań SI. Ustalenia projektowe: [docs/decyzje.md](docs/decyzje.md).

**Stan:** etap 5 z 6 (aplikacja z grafem asocjacji gotowa; zostały dokumentacja i sprawozdanie). Plan i postęp: [kamienie milowe](https://github.com/Snolfed/rynek-infrastruktury-asocjacje/milestones).

## Uruchomienie (Linux)

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
sudo scripts/install_system.sh      # jednorazowo: Solr, kolekcja „rynek”, timer co godzinę
.venv/bin/python harvest.py         # ręczne pobranie
.venv/bin/python wayback.py         # jednorazowo: starsze newsy z kopii RSS w Wayback Machine (od 2024, wznawialny)
.venv/bin/python przelicz.py        # zbiory słów od nowa (po zmianie data/frazy.json) i plik data/artykuly.json
.venv/bin/python app.py             # aplikacja: http://127.0.0.1:8000 (albo następny wolny port)
.venv/bin/python -m unittest        # testy
.venv/bin/python scripts/tex_tables.py  # liczby, tabele i wykresy do sprawozdania (docs/generated, docs/data)
```

Aplikacja ma widoki Graf, Wykres, Reguły, Apriori krok po kroku i Dane. Liczy reguły na newsach wybranych w Solr (kategorie, daty, kanał, wyszukiwanie pełnotekstowe); gdy Solr nie działa, korzysta z pliku `data/artykuly.json`.

Historia przebiegów: `logs/pobrania.jsonl`. Solr: <http://localhost:8983/solr/#/rynek>.

Teksty artykułów są chronione prawem autorskim, więc nie ma ich w repozytorium; są tylko w lokalnym Solr.
