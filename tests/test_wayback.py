"""Import z Wayback na wymyślonych kopiach RSS."""

import json
import tempfile
import unittest
from pathlib import Path

import httpx

import wayback
from tests.test_ingest import ARTICLE, BASE, RSS, FakeSolr, web

CDX = [["urlkey", "timestamp", "original", "mimetype", "statuscode", "digest", "length"],
       ["x", "20240101000000", "https://www.rynekinfrastruktury.pl/rss/rss.xml", "", "200", "a", "1"],
       ["x", "20250101000000", "http://www.rynekinfrastruktury.pl/rss/rss.xml", "", "200", "b", "1"]]
SNAP = "https://web.archive.org/web/{}id_/{}"


class WaybackTest(unittest.TestCase):
    def setUp(self):
        self.logs = Path(tempfile.mkdtemp())

    def routes(self, article=None):
        return {wayback.CDX: httpx.Response(200, json=CDX),
                SNAP.format(*CDX[1][1:3]): httpx.Response(200, content=RSS),
                SNAP.format(*CDX[2][1:3]): httpx.Response(200, content=RSS),
                f"{BASE}/s99-umowa-1001.html": article or httpx.Response(200, text=ARTICLE)}

    def run_once(self, solr, routes):
        with web(routes) as client:
            return wayback.import_wayback(solr, client, "2024-01-01", logs=self.logs, sleep=lambda s: None)

    def test_import_and_resume(self):
        solr = FakeSolr()
        self.assertEqual(self.run_once(solr, self.routes()), 2)
        self.assertEqual(len(solr.docs), 2)  # druga kopia ma te same newsy
        self.assertEqual({d["zrodlo"] for d in solr.docs.values()}, {"wayback"})
        log = [json.loads(l) for l in (self.logs / "pobrania.jsonl").read_text().splitlines()]
        self.assertEqual([(e["kopia"], e["nowe"], e["duplikaty"]) for e in log],
                         [("20240101000000", 2, 0), ("20250101000000", 0, 2)])
        self.assertEqual(self.run_once(solr, self.routes()), 0)  # wznowienie: nic do zrobienia

    def test_snapshot_with_transient_error_is_retried(self):
        solr = FakeSolr()
        self.run_once(solr, self.routes(httpx.Response(503)))
        self.assertEqual(self.run_once(solr, self.routes()), 2)  # obie kopie miały news z błędem 503
        self.assertIn(f"{BASE}/s99-umowa-1001.html", solr.docs)


if __name__ == "__main__":
    unittest.main()
