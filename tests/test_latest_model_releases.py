#!/usr/bin/env python3
"""Verify the manually curated release tracker and its durable discovery."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from html.parser import HTMLParser
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from content_ownership import is_authored_html
PAGE = ROOT / "models/latest/index.html"
URL = "https://sxf.si/models/latest/"
html = PAGE.read_text(encoding="utf-8")
assert is_authored_html(PAGE.relative_to(ROOT))
assert html.count("<h1>") == 1
assert '<h1>Latest AI Model Releases</h1>' in html
assert '<title>Latest AI Model Releases – New AI Models Today | SXF</title>' in html
assert '<option value="1">Today (UTC)</option>' in html
assert 'Discover the latest AI model releases today and this week' in html
assert 'No verified AI model releases recorded for today (UTC)' in (PAGE.parent / "releases.js").read_text()
assert '<link rel="canonical" href="' + URL + '"' in html
assert 'name="robots" content="index,follow' in html
assert 'href="/models/latest/"' in (ROOT / "models/index.html").read_text()
assert 'section.js' not in html and 'fetch(' not in (PAGE.parent / "releases.js").read_text()
cards = re.findall(r'<article class="release-card" id="([^"]+)" data-release-date="([^"]+)"[^>]*>(.*?)</article>', html, re.S)
assert cards and len({c[0] for c in cards}) == len(cards)
dates = [date.fromisoformat(c[1]) for c in cards]
assert dates == sorted(dates, reverse=True)
assert all('Official source' in c[2] and re.search(r'href="https://[^"]+"', c[2]) for c in cards)
assert all(c[1] in c[2] for c in cards)
graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',html,re.S).group(1))["@graph"]
collection, crumbs, listing = graph
assert collection["@type"] == "CollectionPage" and collection["url"] == URL
assert collection["description"] == re.search(r'<meta name="description" content="([^"]+)"',html).group(1)
assert crumbs["@type"] == "BreadcrumbList"
assert listing["@type"] == "ItemList"
assert listing["numberOfItems"] == len(cards)
assert [x["item"]["url"] for x in listing["itemListElement"]] == [URL + "#" + c[0] for c in cards]
assert [x["position"] for x in listing["itemListElement"]] == list(range(1,len(cards)+1))
from html import unescape
for entry, (_, _, body) in zip(listing["itemListElement"], cards):
    source = re.search(r'href="(https://[^"]+)"[^>]*>Official source', body)
    assert source and entry["item"]["sameAs"] == unescape(source.group(1)), entry
    summary = re.search(r'<p class="release-summary">(.*?)</p>', body, re.S)
    assert summary and entry["item"]["description"] == unescape(summary.group(1)), entry
    assert len(unescape(summary.group(1))) >= 100
    assert 'data-release-date' not in body
assert len(cards) >= 21
assert len({x["item"]["name"] for x in listing["itemListElement"]}) == len(cards)
stamp = re.search(r'id="release-updated" datetime="([^"]+)"',html).group(1)
assert collection["dateModified"] == stamp and max(dates) <= date.fromisoformat(stamp)
assert f"{len(cards)} selected releases" in html
for link in re.findall(r'href="(/[^"#]+/)(?:#[^"]*)?"',html):
    assert (ROOT / link.lstrip("/") / "index.html").is_file(), link
if "--post-build" in sys.argv:
    ns = {"s":"http://www.sitemaps.org/schemas/sitemap/0.9"}
    nodes = ET.parse(ROOT/"sitemap.xml").findall("s:url",ns)
    assert sum(n.findtext("s:loc",namespaces=ns)==URL for n in nodes)==1
print(f"PASS: {len(cards)} manual model releases, sorted dates, schema, links and editorial ownership")
