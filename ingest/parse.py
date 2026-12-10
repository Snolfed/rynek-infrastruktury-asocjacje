"""Parsowanie kanału RSS i stron artykułów Rynku Infrastruktury."""

import html
import re
import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit

HOST = "www.rynekinfrastruktury.pl"
BOILERPLATE = {"Wyświetl większą mapę"}  # podpisy osadzonych map, nie treść


def normalize_link(link):
    """Jeden adres na artykuł: https, host z www, bez zapytania i kotwicy (id w Solr)."""
    p = urlsplit(link.strip())
    host = p.netloc.lower()
    if host in ("rynekinfrastruktury.pl", HOST):
        host = HOST
    return urlunsplit(("https", host, p.path, "", ""))


def html_to_text(fragment):
    """Tekst z kawałka HTML: akapity jako nowe linie, bez znaczników i nadmiaru spacji."""
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", fragment)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ")
    lines = (re.sub(r"\s+", " ", line).strip() for line in s.split("\n"))
    return "\n".join(line for line in lines if line)


def to_utc_iso(rfc822):
    return parsedate_to_datetime(rfc822).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_feed(xml_bytes):
    """Newsy z RSS: id, tytul, lead, link, data, kategoria."""
    items = []
    for it in ET.fromstring(xml_bytes).iter("item"):
        link = it.findtext("link") or it.findtext("guid") or ""
        if not link.strip():
            continue
        # W opisie jest obrazek i na końcu link z tytułem; lead to sam tekst między nimi.
        desc = re.sub(r"(?is)<a\b.*?</a>", "", it.findtext("description") or "")
        item = {
            "id": normalize_link(link),
            "tytul": html.unescape((it.findtext("title") or "").strip()),
            "lead": html_to_text(desc),
            "link": link.strip(),
            "kategoria": (it.findtext("category") or "").strip() or None,
        }
        if it.findtext("pubDate"):
            item["data"] = to_utc_iso(it.findtext("pubDate"))
        items.append({k: v for k, v in item.items() if v})
    return items


def parse_article(page):
    """Z HTML strony artykułu: lead, tresc (bez leadu), tagi, geotagi. None, gdy brak treści."""
    # shortcut: wycinanie po klasach szablonu strony, przy zmianie szablonu trzeba poprawić znaczniki
    a = page.find("class='WiadomoscLead'")
    b = page.find("szablonModul", a)
    if a < 0 or b < 0:
        return None
    start = page.find(">", a) + 1
    end_lead = page.find("</div>", start)
    tags = lambda kind: list(dict.fromkeys(
        html.unescape(t).strip() for t in re.findall(rf'searchVal={kind}: ([^"]*)"', page) if t.strip()))
    return {
        "lead": html_to_text(page[start:end_lead]),
        "tresc": "\n".join(line for line in html_to_text(page[end_lead:page.rfind("<", a, b)]).split("\n")
                           if line not in BOILERPLATE),
        "tagi": tags("tag"),
        "geotagi": tags("geotag"),
    }
