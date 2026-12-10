# Rynek Infrastruktury: asocjacje słów

Reguły asocjacyjne (algorytm Apriori) między słowami w newsach z kanału RSS portalu [Rynek Infrastruktury](https://www.rynekinfrastruktury.pl/). Newsy trafiają automatycznie, co godzinę, do bazy dokumentów Apache Solr.

Projekt 2 z Laboratorium zastosowań SI. Ustalenia projektowe: [docs/decyzje.md](docs/decyzje.md).

**Stan:** etap 2 z 6 (automat pobierania do Solr, import z Wayback Machine). Plan i postęp: [kamienie milowe](https://github.com/Snolfed/rynek-infrastruktury-asocjacje/milestones). Analiza i wizualizacja w kolejnych etapach.

## Uruchomienie (Linux)

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
sudo scripts/install_system.sh      # jednorazowo: Solr, kolekcja „rynek”, timer co godzinę
.venv/bin/python harvest.py         # ręczne pobranie
.venv/bin/python wayback.py         # jednorazowo: starsze newsy z kopii RSS w Wayback Machine (od 2024, wznawialny)
.venv/bin/python -m unittest        # testy
```

Historia przebiegów: `logs/pobrania.jsonl`. Solr: <http://localhost:8983/solr/#/rynek>.

Teksty artykułów są chronione prawem autorskim, więc nie ma ich w repozytorium; są tylko w lokalnym Solr.
