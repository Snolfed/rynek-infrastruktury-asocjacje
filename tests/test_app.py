"""Endpointy aplikacji z zastępczym Solr i plikiem z wymyślonymi newsami."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx
from fastapi.testclient import TestClient

import app

DOCS = [
    {"id": f"n{i}", "tytul": f"News {i}", "link": f"https://example.org/{i}", "data": f"2025-0{1 + i % 3}-10T10:00:00Z",
     "kategoria": "Drogi" if i % 2 else "Kolej", "zrodlo": "rss", "elementy_lead": items, "elementy_tresc": items + ["most"]}
    for i, items in enumerate([["obwodnica", "przetarg"], ["obwodnica", "przetarg"], ["obwodnica", "przetarg", "most"],
                               ["tramwaj", "miasto"], ["tramwaj", "miasto"], ["przetarg"]])
]


class FakeSolr:
    url, collection = "http://fake/solr", "rynek"

    def __init__(self, up=True):
        self.up = up
        self.calls = []

    def count(self):
        if not self.up:
            raise httpx.ConnectError("odmowa połączenia")
        return len(DOCS)

    def all_docs(self, fl, q="*:*", **params):
        self.calls.append({"q": q, **params})
        return [{k: d[k] for k in fl.split(",")} for d in DOCS]

    def select(self, params):
        self.calls.append(params)
        docs = DOCS[:2]
        return {"response": {"numFound": 2, "docs": docs},
                "highlighting": {d["id"]: {"tytul": [f"<mark>{d['tytul']}</mark>"]} for d in docs}}


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "artykuly.json"
        self.file.write_text(json.dumps(DOCS), encoding="utf-8")
        self.solr = FakeSolr()
        for target, value in (("SOLR", self.solr), ("FILE", self.file), ("LOGS", Path(self.tmp.name))):
            p = mock.patch.object(app, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.client = TestClient(app.app)

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, path, **body):
        r = self.client.post(path, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_apriori_rules_sorted_by_lift(self):
        r = self.post("/api/apriori", min_support=0.3, min_confidence=0.5)
        self.assertEqual((r["n"], r["zrodlo"], r["uwaga"]), (6, "solr", None))
        lifts = [x["lift"] for x in r["reguly"]]
        self.assertEqual(lifts, sorted(lifts, reverse=True))
        self.assertTrue(all(x > 1 for x in lifts))
        rule = next(x for x in r["reguly"] if x["lhs"] == ["tramwaj"])
        self.assertEqual((rule["rhs"], rule["ufnosc"], rule["conviction"]), (["miasto"], 1.0, None))  # ∞ jako null
        self.assertEqual(r["elementy"]["przetarg"], 4)

    def test_filters_become_solr_queries(self):
        self.post("/api/apriori", kategorie=["Drogi", "Kolej"], od="2025-01-01", do="2025-02-28", kanal="rss", q="obwodnica Kielc")
        call = self.solr.calls[-1]
        self.assertEqual(call["q"], "obwodnica Kielc")
        self.assertEqual(call["defType"], "edismax")
        self.assertEqual(call["fq"], ["{!terms f=kategoria separator='|'}Drogi|Kolej",
                                      "data:[2025-01-01T00:00:00Z TO 2025-02-28T23:59:59Z]", "zrodlo:rss"])

    def test_small_subset_needs_two_news(self):
        r = self.post("/api/apriori", min_support=0.01, min_confidence=0.5)
        self.assertAlmostEqual(r["wsparcie_uzyte"], 2 / 6)

    def test_full_text_support_floor(self):
        r = self.client.post("/api/apriori", json={"pole": "tresc", "min_support": 0.01})
        self.assertEqual(r.status_code, 422)

    def test_falls_back_to_file_when_solr_is_down(self):
        self.solr.up = False
        r = self.post("/api/apriori", min_support=0.3, kategorie=["Kolej"])
        self.assertEqual(r["zrodlo"], "plik")
        self.assertIn("Solr nie odpowiada", r["uwaga"])
        self.assertEqual(r["n"], 3)
        news = self.post("/api/newsy", elementy=["obwodnica", "przetarg"])
        self.assertEqual([n["id"] for n in news["newsy"]], ["n2", "n1", "n0"])  # najnowsze pierwsze
        self.assertNotIn("lead", news["newsy"][0])

    def test_news_from_solr_filter_by_items_with_highlight(self):
        r = self.post("/api/newsy", elementy=["droga krajowa", 'a"b'])
        call = self.solr.calls[-1]
        self.assertIn('elementy_lead:"droga krajowa"', call["fq"])
        self.assertIn('elementy_lead:"a\\"b"', call["fq"])
        self.assertEqual(r["newsy"][0]["tytul_hl"], "<mark>News 0</mark>")

    def test_status_and_history(self):
        (Path(self.tmp.name) / "pobrania.jsonl").write_text(
            '{"czas": "2026-12-10T10:00:00Z", "zrodlo": "rss", "nowe": 3}\n{"czas": "2026-12-10T11:00:00Z", "zrodlo": "wayback", "nowe": 50}\n',
            encoding="utf-8")
        s = self.client.get("/api/stan").json()
        self.assertEqual((s["solr"]["liczba"], s["plik"]["liczba"], s["ostatnie_pobranie"]["nowe"]), (6, 6, 3))
        self.assertEqual([h["zrodlo"] for h in self.client.get("/api/historia").json()], ["wayback", "rss"])


if __name__ == "__main__":
    unittest.main()
