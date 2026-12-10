# Rynek Infrastruktury: asocjacje słów

Reguły asocjacyjne (algorytm Apriori) między słowami w newsach z kanału RSS portalu [Rynek Infrastruktury](https://www.rynekinfrastruktury.pl/). Newsy trafiają automatycznie, co godzinę, do bazy dokumentów Apache Solr.

Projekt 2 z Laboratorium zastosowań SI. Ustalenia projektowe: [docs/decyzje.md](docs/decyzje.md).

![Graf asocjacji: 30 reguł o najwyższym lifcie ze słów w tytułach i leadach](docs/zrzuty/graf.png)

**Stan:** etap 6 z 6 (aplikacja i dane gotowe: 1738 newsów od stycznia 2024; w toku sprawozdanie). Plan i postęp: [kamienie milowe](https://github.com/Snolfed/rynek-infrastruktury-asocjacje/milestones).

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
.venv/bin/python scripts/zrzuty.py     # zrzuty ekranu do docs/zrzuty (aplikacja musi działać; wymaga requirements-dev.txt)
```

Aplikacja ma widoki Graf, Wykres, Reguły, Apriori krok po kroku i Dane. Liczy reguły na newsach wybranych w Solr (kategorie, daty, kanał, wyszukiwanie pełnotekstowe); gdy Solr nie działa, korzysta z pliku `data/artykuly.json`.

## Uruchomienie (Windows)

Bez Solr: aplikacja liczy reguły z pliku `data/artykuly.json`, który jest w repozytorium (tytuły i gotowe zbiory słów, bez wyszukiwania w treści).

```bat
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app.py
```

Z Solr (bez automatu: pobieranie uruchamia się ręcznie). Potrzebna Java 21 i [Solr 10](https://solr.apache.org/downloads.html) rozpakowany np. do `C:\solr`:

```bat
set SOLR_MODULES=analysis-extras
set SOLR_HEAP=256m
C:\solr\bin\solr.cmd start
.venv\Scripts\python harvest.py --setup
.venv\Scripts\python harvest.py
.venv\Scripts\python wayback.py
.venv\Scripts\python app.py
```

`analysis-extras` to moduł z Morfologikiem (polskie formy podstawowe w wyszukiwaniu); bez niego kolekcja się nie utworzy. `harvest.py --setup` wgrywa schemat z `solr/conf` i zakłada kolekcję `rynek`.

## Widoki

| Reguły | Apriori krok po kroku |
|---|---|
| ![Tabela reguł z wsparciem, ufnością, liftem i conviction](docs/zrzuty/reguly.png) | ![Poziomy Apriori: kandydaci, przycięte, za małe wsparcie, częste](docs/zrzuty/kroki.png) |
| **Wykres** | **Dane** |
| ![Reguły na wykresie wsparcia i ufności](docs/zrzuty/wykres.png) | ![Stan Solr, automatu, pliku i historia pobrań](docs/zrzuty/dane.png) |

Historia przebiegów: `logs/pobrania.jsonl`. Solr: <http://localhost:8983/solr/#/rynek>.

Teksty artykułów są chronione prawem autorskim, więc nie ma ich w repozytorium; są tylko w lokalnym Solr.
