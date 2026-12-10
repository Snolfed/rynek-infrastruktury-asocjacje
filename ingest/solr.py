"""Klient kolekcji Solr: sprawdzanie stanu, wgrywanie konfiguracji, zapis i odczyt newsów."""

import io
import os
import time
import zipfile
from pathlib import Path

import httpx

SOLR_URL = os.environ.get("SOLR_URL", "http://localhost:8983/solr")
COLLECTION = os.environ.get("SOLR_COLLECTION", "rynek")
CONF_DIR = Path(__file__).resolve().parent.parent / "solr" / "conf"


class SolrError(RuntimeError):
    pass


class Solr:
    def __init__(self, url=SOLR_URL, collection=COLLECTION, client=None):
        self.url = url.rstrip("/")
        self.collection = collection
        self.http = client or httpx.Client(timeout=30)

    def _check(self, r):
        if r.status_code >= 400:
            try:
                msg = r.json()["error"]["msg"]
            except Exception:
                msg = r.text[:300]
            raise SolrError(f"Solr {r.status_code}: {msg}")
        return r.json()

    def wait_until_up(self, timeout=120):
        """Czeka, aż Solr odpowie (po starcie usługi trwa to kilkanaście sekund)."""
        end = time.monotonic() + timeout
        while True:
            try:
                return self._check(self.http.get(f"{self.url}/admin/info/system", params={"wt": "json"}))
            except (httpx.TransportError, SolrError):
                if time.monotonic() > end:
                    raise SolrError(f"Solr nie odpowiada pod {self.url} od {timeout} s")
                time.sleep(3)

    def collection_exists(self):
        r = self._check(self.http.get(f"{self.url}/admin/collections", params={"action": "LIST"}))
        return self.collection in r.get("collections", [])

    def setup(self):
        """Wgrywa solr/conf jako configset i zakłada kolekcję (albo przeładowuje istniejącą)."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for f in sorted(CONF_DIR.iterdir()):
                z.write(f, f.name)
        self._check(self.http.post(
            f"{self.url}/admin/configs",
            params={"action": "UPLOAD", "name": self.collection, "overwrite": "true"},
            content=buf.getvalue(), headers={"Content-Type": "application/octet-stream"}))
        if self.collection_exists():
            self._check(self.http.get(f"{self.url}/admin/collections",
                                      params={"action": "RELOAD", "name": self.collection}))
            return "przeładowana"
        self._check(self.http.get(f"{self.url}/admin/collections", params={
            "action": "CREATE", "name": self.collection, "numShards": 1,
            "replicationFactor": 1, "collection.configName": self.collection}))
        return "utworzona"

    def existing_ids(self, ids):
        """Które z podanych id są już w kolekcji (adresy artykułów nie zawierają spacji)."""
        ids = list(ids)
        if not ids:
            return set()
        r = self._check(self.http.post(f"{self.url}/{self.collection}/select", data={
            "q": "*:*", "fq": "{!terms f=id separator=' '}" + " ".join(ids),
            "fl": "id", "rows": len(ids), "wt": "json"}))
        return {d["id"] for d in r["response"]["docs"]}

    def add(self, docs):
        if docs:
            self._check(self.http.post(f"{self.url}/{self.collection}/update",
                                       params={"commit": "true"}, json=docs))

    def select(self, params):
        """Zapytanie /select; wartość listowa daje powtórzony parametr (np. kilka fq)."""
        return self._check(self.http.post(f"{self.url}/{self.collection}/select", data={"wt": "json", **params}))

    def all_docs(self, fl, q="*:*", **params):
        """Wszystkie pasujące newsy (kilka tysięcy mieści się w jednym zapytaniu)."""
        n = self.count()
        return self.select({"q": q, "fl": fl, "rows": max(n, 1), "sort": "data asc", **params})["response"]["docs"]

    def count(self):
        r = self._check(self.http.get(f"{self.url}/{self.collection}/select",
                                      params={"q": "*:*", "rows": 0, "wt": "json"}))
        return r["response"]["numFound"]
