# Decyzje projektowe

Ustalone w czterech rundach pytań przed rozpoczęciem pracy (10.12.2026). Termin oddania: koniec semestru, czyli zakładamy koniec stycznia 2027.

## Zadanie

„Rozwiąż problem znalezienia asocjacji słów w aktualnościach kanału RSS portalu Rynek Infrastruktury” (`https://www.rynekinfrastruktury.pl/rss/rss.xml`).

- 3.0: dane z wcześniej utworzonego pliku;
- 4.0: dane z bazy dokumentów Apache Solr uzupełnianej automatycznie;
- 5.0: jak 4.0 oraz wizualizacja asocjacji.

## Dane

- **Źródło:** bieżący RSS (ok. 50 newsów z 7 dni, ok. 7 dziennie) oraz jednorazowy import starych kopii tego samego RSS z Wayback Machine (39 kopii od 01.2024, do ok. 1900 newsów). Pole `zrodlo` w Solr: `rss` albo `wayback`.
- **Pełna treść:** dla każdego nowego newsa automat pobiera stronę artykułu (co 1 s) i zapisuje treść, tagi redakcji i tagi miejsc. Artykuły, których już nie ma (404), zostają z samym leadem.
- **Grzeczność:** RSS pobierany warunkowo (`ETag`, `If-Modified-Since`), User-Agent bez danych osobowych.
- **Prawa autorskie:** repo jest publiczne. Leady i pełne teksty są tylko w lokalnym Solr. Plik dla 3.0 (`data/artykuly.json`) zawiera tylko id, tytuł, link, datę, kategorię, tagi i gotowe zbiory słów. Testy używają wymyślonych newsów.

## Solr

- Solr 10.1 z AUR, tryb SolrCloud (domyślny w Solr 10), kolekcja `rynek`.
- Ustawienia w nakładce systemd `solr.service.d/rynek.conf` (moduł `analysis-extras` z Morfologikiem, sterta 256 MB, limit 600 MB dla całej usługi, Java 21) oraz poprawki usterek paczki: flagi startu Solr 10, wyłączony Security Manager, `mincore` dopuszczone w filtrze wywołań systemowych. Nie w `/etc/solr/solr.in.sh`, bo skrypt `solr` najpierw znajduje `/usr/share/solr/bin/solr.in.sh` i plik z `/etc` jest pomijany.
- Schemat i konfiguracja w repo (`solr/conf/`), wgrywane przez API.
- Pola: `id` (adres artykułu), `tytul`, `lead`, `tresc`, `link`, `data`, `kategoria`, `tagi`, `geotagi`, `zrodlo`, `pobrano`, `elementy_lead`, `elementy_tresc` (gotowe transakcje), `tekst_pl` (kopia tytułu, leadu i treści analizowana Morfologikiem, do wyszukiwania; podświetlanie na polach `tytul`, `lead`, `tresc`). Bez autora.
- Polecenie `przelicz` odświeża pola `elementy_*` po zmianie słownika fraz.
- Apriori liczone na podzbiorze wybranym w Solr: kategoria (z liczbą newsów), zakres dat, źródło, wyszukiwanie pełnotekstowe.

## Automat

- Timer systemd co godzinę (`Persistent=true`, nadrabia po wyłączeniu laptopa). Usługa pobierania ciągnie za sobą `solr.service`, więc Solr startuje sam, gdy nie działa. Solr zostaje włączony do wyłączenia komputera (ok. 600 MB).
- Każdy przebieg dopisuje linię do `logs/pobrania.jsonl` (czas, nowe, duplikaty, bez treści, błędy).
- W aplikacji przycisk „Pobierz teraz” i zakładka Dane z historią.

## Przetwarzanie tekstu

- Transakcja = jeden news. Domyślnie słowa z tytułu i leadu (treść kanału RSS); pełny tekst jako drugi wariant w przełączniku.
- Lematyzacja w Pythonie: spaCy `pl_core_news_sm` (lepszy niż `md` w teście, mniej RAM).
- Elementy: rzeczowniki, nazwy własne i przymiotniki. Słowa puste ze spaCy plus lista dziedzinowa (rok, proc., mln, zł, tys., ciąg, strona…) i lista ogólnych przymiotników (nowy, duży, pierwszy, drugi, ostatni, kolejny…).
- Słownik fraz `data/frazy.json`: warianty nazw zamieniane na jedną (GDDKiA, PKP PLK, ZDW, UE, droga ekspresowa/krajowa/wojewódzka, linia kolejowa). Skrypt wypisuje najczęstsze nazwy i pary, użytkownik zatwierdza. Numery dróg rozpoznaje reguła (`A1`, `S7`, `DK12`; „S12/S17” → S12 i S17).

## Apriori

- Własna implementacja (łączenie i przycinanie, poziomy L1, C2→L2…), sprawdzona testami na wynikach `efficient-apriori` (przykład z podręcznika, losowe transakcje, dane prowadzącego o surowcach Afryki z naprawionymi spacjami).
- Miary: wsparcie, ufność, lift, conviction. Domyślnie reguły z liftem > 1, sortowane po lifcie. Suwaki: wsparcie, ufność, maksymalna długość. Domyślne progi dobrane na zebranych danych.
- Zakładka „Apriori krok po kroku”: na każdym poziomie liczba kandydatów, odrzuconych przy przycinaniu, odrzuconych przez wsparcie, czas i przykłady.

## Aplikacja

- FastAPI i czysty JS, D3 7.9 (`d3-force`), jedno polecenie `.venv/bin/python app.py` z wolnym portem. Stan Solr w nagłówku; gdy Solr nie działa, aplikacja przechodzi na plik i mówi o tym wprost.
- Wygląd A: kontynuacja projektu 1 (kolory, odstępy, Instrument Sans i JetBrains Mono, panele jak szkło, motyw jasny i ciemny, ruch Glide 280 ms wejście / 220 ms wyjście, wybrana reguła w kolorze ceglastym). Pliki kopiowane, bez wspólnej paczki.
- Nagłówek: „Asocjacje słów”, podpis „Rynek Infrastruktury · kanał RSS”.
- Układ: lewy panel (źródło Plik/Solr, filtry Solr, lead/pełny tekst, progi), środek z zakładkami **Graf | Wykres | Reguły | Apriori krok po kroku | Dane**, prawy panel wysuwany ze szczegółami reguły lub słowa i newsami z podświetleniem.
- Wizualizacje: graf asocjacji (węzeł = słowo, rozmiar = wsparcie; strzałka = reguła, grubość = ufność, kolor = lift; reguły z kilkoma poprzednikami przez małe węzły pośrednie), wykres punktowy wsparcie × ufność (kolor = lift), tabela reguł. Bez macierzy.
- Graf pokazuje N najmocniejszych reguł według liftu (suwak, domyślnie 30); tabela pokazuje wszystkie.
- Interakcje: najechanie podświetla reguły słowa (160 ms), kliknięcie słowa otwiera panel i zawęża graf do sąsiedztwa, kliknięcie strzałki otwiera regułę, przeciąganie, przybliżanie, „Dopasuj”, pełna obsługa klawiaturą.
- Windows: w README tylko tryb z plikiem i ręczne `bin\solr.cmd` + `python harvest.py`.

## Testy (`unittest`)

Apriori zgodne z `efficient-apriori`; normalizacja (przypadek `' złoto'`); parsowanie RSS i stron na wymyślonych danych; usuwanie duplikatów; numery dróg i słownik fraz; endpointy z zastępczym Solr.

## Kolejność budowy

1. Repo, ten plik, Solr, automat pobierania, timer.
2. Import z Wayback, w tle.
3. Przetwarzanie tekstu i słownik fraz.
4. Apriori i testy.
5. API i widoki: Graf → Reguły → Wykres → Apriori krok po kroku → Dane.
6. README, zrzuty, sprawozdanie LaTeX (`docs/LZSI_projekt_2.tex`) w styczniu, na zebranych danych.

Każdy etap kończy się commitem i pushem do publicznego `Snolfed/rynek-infrastruktury-asocjacje`. Kod po angielsku, UI, komentarze i commity po polsku. Bez prezentacji.
