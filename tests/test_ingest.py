"""Testy automatu pobierania na wymyślonych newsach (prawdziwe teksty są chronione prawem autorskim)."""

import json
import tempfile
import unittest
from pathlib import Path

import httpx

import harvest
from ingest.parse import normalize_link, parse_article, parse_feed

BASE = "https://www.rynekinfrastruktury.pl/wiadomosci/drogi-i-autostrady"

RSS = f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Test</title>
<item>
  <title><![CDATA[S99 Nowa Wieś – Stara Wieś. Umowa podpisana]]></title>
  <link>{BASE}/s99-umowa-1001.html</link>
  <pubDate>Thu, 10 Dec 2026 10:00:00 +0100</pubDate>
  <category>Drogi i autostrady</category>
  <description><![CDATA[<p><img src="x.jpg" alt="" />GDDKiA podpisała umowę na&nbsp;budowę S99.<a href="{BASE}/s99-umowa-1001.html">S99 Nowa Wieś – Stara Wieś. Umowa podpisana</a></p>]]></description>
</item>
<item>
  <title>Tramwaj na nowej trasie</title>
  <link>http://rynekinfrastruktury.pl/wiadomosci/miasto/tramwaj-1002.html?utm=rss#top</link>
  <pubDate>Wed, 09 Dec 2026 23:30:00 +0100</pubDate>
  <category>Miasto</category>
  <description>Miasto ogłosiło przetarg na torowisko.</description>
</item>
<item><title>Bez linku</title><description>pominięty</description></item>
</channel></rss>""".encode()

ARTICLE = """<html><body><div class='wiadTresc'>
<div class='WiadomoscLead' style='margin-top:25px;'>GDDKiA podpisała umowę na budowę S99. </div><br>
<div style='margin-bottom:15px;'>Odcinek ma 12 km.<br>Prace &bdquo;ruszą&rdquo; wiosną.<script>ads()</script></div>
<div>Wyświetl większą mapę</div>
<div class='szablonModul'><div class="Wklejka"></div></div>
<div id='divTagi'><a href="/szukaj.html?searchVal=tag: GDDKiA"><span>GDDKiA</span></a>,
<a href="/szukaj.html?searchVal=tag: S99"><span>S99</span></a></div>
<div id='divTagi'><a href="/szukaj.html?searchVal=geotag: Mazowieckie">x</a></div>
<div id='divTagi'><a href="/szukaj.html?searchVal=tag: GDDKiA"><span>GDDKiA</span></a></div>
</div></body></html>"""


class ParseTest(unittest.TestCase):
    def test_normalize_link(self):
        self.assertEqual(normalize_link("http://RynekInfrastruktury.pl/a/b-1.html?x=1#k"),
                         "https://www.rynekinfrastruktury.pl/a/b-1.html")

    def test_feed(self):
        items = parse_feed(RSS)
        self.assertEqual(len(items), 2)  # news bez linku pominięty
        a, b = items
        self.assertEqual(a["id"], f"{BASE}/s99-umowa-1001.html")
        self.assertEqual(a["lead"], "GDDKiA podpisała umowę na budowę S99.")  # bez obrazka i linku z tytułem
        self.assertEqual(a["data"], "2026-12-10T09:00:00Z")
        self.assertEqual(a["kategoria"], "Drogi i autostrady")
        self.assertEqual(b["id"], "https://www.rynekinfrastruktury.pl/wiadomosci/miasto/tramwaj-1002.html")
        self.assertEqual(b["data"], "2026-12-09T22:30:00Z")

    def test_article(self):
        art = parse_article(ARTICLE)
        self.assertEqual(art["lead"], "GDDKiA podpisała umowę na budowę S99.")
        self.assertEqual(art["tresc"], "Odcinek ma 12 km.\nPrace „ruszą” wiosną.")
        self.assertEqual(art["tagi"], ["GDDKiA", "S99"])
        self.assertEqual(art["geotagi"], ["Mazowieckie"])

    def test_article_without_body(self):
        self.assertIsNone(parse_article("<html><body>Strona główna</body></html>"))


class FakeSolr:
    def __init__(self, ids=()):
        self.docs = {i: {"id": i} for i in ids}

    def existing_ids(self, ids):
        return {i for i in ids if i in self.docs}

    def add(self, docs):
        self.docs.update({d["id"]: d for d in docs})

    def count(self):
        return len(self.docs)


def web(routes, seen=None):
    """Klient HTTP z odpowiedziami z tabeli zamiast sieci."""
    def handle(req):
        if seen is not None:
            seen.append(req)
        url = str(req.url).split("?")[0]
        resp = routes.get(url, 404)
        return resp(req) if callable(resp) else httpx.Response(resp) if isinstance(resp, int) else resp
    return httpx.Client(transport=httpx.MockTransport(handle))


class HarvestTest(unittest.TestCase):
    def setUp(self):
        self.logs = Path(tempfile.mkdtemp())

    def run_once(self, solr, routes, seen=None):
        with web(routes, seen) as client:
            return harvest.harvest_rss(solr, client, logs=self.logs, sleep=lambda s: None)

    def test_new_duplicate_and_missing_article(self):
        solr = FakeSolr([f"{BASE}/s99-umowa-1001.html"])
        entry = self.run_once(solr, {harvest.RSS_URL: httpx.Response(200, content=RSS)})
        self.assertEqual((entry["nowe"], entry["duplikaty"], entry["bez_tresci"]), (1, 1, 1))
        self.assertEqual(entry["bledy"], [])  # 404 to nie błąd: zostaje sam lead
        doc = solr.docs["https://www.rynekinfrastruktury.pl/wiadomosci/miasto/tramwaj-1002.html"]
        self.assertEqual((doc["zrodlo"], doc["lead"]), ("rss", "Miasto ogłosiło przetarg na torowisko."))
        log = [json.loads(l) for l in (self.logs / "pobrania.jsonl").read_text().splitlines()]
        self.assertEqual(log[-1]["w_solr"], 2)

    def test_article_body_and_tags_stored(self):
        solr = FakeSolr()
        self.run_once(solr, {harvest.RSS_URL: httpx.Response(200, content=RSS),
                             f"{BASE}/s99-umowa-1001.html": httpx.Response(200, text=ARTICLE)})
        doc = solr.docs[f"{BASE}/s99-umowa-1001.html"]
        self.assertEqual(doc["tagi"], ["GDDKiA", "S99"])
        self.assertIn("12 km", doc["tresc"])

    def test_transient_error_is_retried_next_run(self):
        solr = FakeSolr()
        routes = {harvest.RSS_URL: httpx.Response(200, content=RSS),
                  f"{BASE}/s99-umowa-1001.html": httpx.Response(503)}
        entry = self.run_once(solr, routes)
        self.assertEqual((entry["nowe"], entry["do_ponowienia"]), (1, 1))
        self.assertNotIn(f"{BASE}/s99-umowa-1001.html", solr.docs)

    def test_conditional_get(self):
        solr, seen = FakeSolr(), []
        rss = httpx.Response(200, content=RSS, headers={"ETag": '"v1"'})
        self.run_once(solr, {harvest.RSS_URL: rss})
        not_modified = lambda req: httpx.Response(304 if req.headers.get("If-None-Match") == '"v1"' else 200,
                                                  content=RSS)
        entry = self.run_once(solr, {harvest.RSS_URL: not_modified}, seen)
        self.assertTrue(entry["bez_zmian"])
        self.assertEqual(len(seen), 1)  # bez pobierania artykułów

    def test_rss_failure_is_logged(self):
        entry = self.run_once(FakeSolr(), {harvest.RSS_URL: httpx.Response(500)})
        self.assertIn("blad", entry)
        self.assertTrue((self.logs / "pobrania.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
