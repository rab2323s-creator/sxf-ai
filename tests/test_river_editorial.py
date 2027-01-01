#!/usr/bin/env python3
"""Editorial, search and regeneration contract for the River-1-Base news analysis."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from content_ownership import is_authored_html, preserve_authored_pages
from river_discovery import SLUG, ROUTE, COVER, apply_river_discovery
from sitemap_lastmod import content_fingerprint
from editorial_approval import retire_unapproved_signal_routes

BASE = "https://sxf.si"
CANONICAL = BASE + ROUTE
IMAGE = BASE + COVER
TITLE = "River-1-Base: 2.66T AI Model, Benchmarks & Download"
DESCRIPTION = "Explore River-1-Base: 2.66T parameters, 52.8B active, 1M context, training cost, GPU requirements, benchmarks, download, and DeepSeek comparison."
HEADLINE = "River-1-Base: The 2.66 Trillion-Parameter AI Model Challenging DeepSeek"
DATE = "2027-01-01"
SOURCE = "https://river.ai/river-1-base"
# SHA-256 of visible approved Markdown body after conversion; adding
# hyperlinks must not silently change a word of the approved manuscript.
TEXT_HASH = "d5d9d45e03ba532fe16ca1edfc844ffdbf013afedb7fa7fef4ef9a190bd48e72"
INTERNAL = {
    "/models/deepseek-v4-pro/",
    "/guides/ai-model-benchmarks-explained/",
    "/guides/run-ai-models-locally/",
    "/research/google-ai-mode-vs-chatgpt-search/",
}


class Scan(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links, self.ids, self.images = [], [], [], []
        self.meta = {}
        self.canonicals = []

    def handle_starttag(self, tag, attrs):
        p = dict(attrs)
        if p.get("id"):
            self.ids.append(p["id"])
        if tag == "a":
            self.links.append(p.get("href"))
        if tag == "img":
            self.images.append(p)
        if tag == "meta" and (key := p.get("name") or p.get("property")):
            self.meta.setdefault(key, []).append(p.get("content"))
        if tag == "link" and p.get("rel") == "canonical":
            self.canonicals.append(p.get("href"))

    def handle_data(self, data):
        self.parts.append(data)

    @property
    def text(self):
        return " ".join("".join(self.parts).split())


def scan(html):
    parser = Scan()
    parser.feed(html)
    return parser


def test_river_editorial():
    page_path = ROOT / ROUTE.lstrip("/") / "index.html"
    page = page_path.read_text(encoding="utf-8")
    parsed = scan(page)
    body = page.split('<div id="river-article-content">', 1)[1].split('</div>\n<p class="story-meta">Last updated:', 1)[0]
    content = scan(body)
    assert hashlib.sha256(content.text.encode()).hexdigest() == TEXT_HASH
    assert {link for link in content.links if link.startswith("/")} == INTERNAL
    for route in INTERNAL:
        target = ROOT / route.lstrip("/") / "index.html"
        assert target.is_file(), route
        target_meta = scan(target.read_text(encoding="utf-8"))
        assert target_meta.canonicals == [BASE + route]
        assert not any("noindex" in v for v in target_meta.meta.get("robots", []) + target_meta.meta.get("googlebot", []))
    assert parsed.canonicals == [CANONICAL]
    assert len(parsed.ids) == len(set(parsed.ids))
    assert scan(re.search(r"<title>(.*?)</title>",page,re.S)[1]).text == TITLE
    assert re.findall(r"<h1>(.*?)</h1>", page, re.S) == [HEADLINE]
    for k in ("description", "og:description", "twitter:description"):
        assert parsed.meta[k] == [DESCRIPTION]
    for k in ("og:title", "twitter:title"):
        assert parsed.meta[k] == [TITLE]
    for k in ("robots", "googlebot"):
        assert len(parsed.meta[k]) == 1
        assert parsed.meta[k][0].startswith("index,follow,max-image-preview:large")
    for k in ("og:image", "twitter:image"):
        assert parsed.meta[k] == [IMAGE]
    assert parsed.meta["twitter:card"] == ["summary_large_image"]
    assert parsed.meta["og:url"] == [CANONICAL]
    assert parsed.meta["og:image:width"] == ["1199"]
    assert parsed.meta["og:image:height"] == ["675"]
    covers = [x for x in parsed.images if x["src"] == COVER]
    assert len(covers) == 1 and covers[0]["alt"] and covers[0]["fetchpriority"] == "high"
    image_bytes = (ROOT / COVER.lstrip("/")).read_bytes()
    assert image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP"
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',page,re.S)[1])["@graph"]
    nodes = {node["@type"]:node for node in graph}
    assert set(nodes) == {"WebPage", "NewsArticle", "BreadcrumbList", "ImageObject", "FAQPage"}
    article = nodes["NewsArticle"]
    assert article["headline"] == HEADLINE and article["url"] == CANONICAL
    assert article["image"] == [IMAGE] and article["description"] == DESCRIPTION
    assert article["datePublished"] == article["dateModified"] == DATE
    assert SOURCE in article["citation"] and len(article["citation"]) == 6
    assert set(article["citation"]) <= set(content.links)
    image = nodes["ImageObject"]
    assert image["contentUrl"] == IMAGE and (image["width"],image["height"]) == (1199,675)
    faq = nodes["FAQPage"]["mainEntity"]
    assert len(faq) == 7
    for answer in faq:
        assert answer["name"] + " " + answer["acceptedAnswer"]["text"] in content.text
    ledger = json.loads((ROOT / "data/editorial-authored-signals.json").read_text())
    rows = [r for r in ledger["editorially_approved"] if r["slug"] == SLUG]
    assert len(rows) == 1 and rows[0]["canonical_url"] == CANONICAL
    assert rows[0]["decision"] == "approved" and rows[0]["source_of_record"] == SOURCE and rows[0]["news_article"] is True
    assert is_authored_html(page_path.relative_to(ROOT))
    builder = (ROOT / "scripts/update_news.py").read_text()
    retire = builder.split("retire_unapproved_signal_routes(\n", 1)[1].split("\n    )", 1)[0]
    assert f'"{SLUG}"' in retire
    assert "apply_river_discovery(ROOT)" in builder
    assert f'sitemap_image_entry(f"{{BASE_URL}}{ROUTE}", "{DATE}", f"{{BASE_URL}}{COVER}")' in (ROOT / "scripts/sitemap_generation.py").read_text()
    ns = {"s":"http://www.sitemaps.org/schemas/sitemap/0.9","image":"http://www.google.com/schemas/sitemap-image/1.1"}
    matches = [r for r in ET.parse(ROOT/"sitemap.xml").findall("s:url",ns) if r.findtext("s:loc",namespaces=ns) == CANONICAL]
    assert len(matches) == 1
    assert matches[0].findtext("image:image/image:loc",namespaces=ns) == IMAGE
    assert matches[0].findtext("s:lastmod",namespaces=ns) == DATE
    assert (ROOT/"signals/index.html").read_text().count(f'href="{ROUTE}"') == 1
    state = json.loads((ROOT/"data/sitemap-lastmod-state.json").read_text())["pages"]
    assert state[CANONICAL] == {"hash":content_fingerprint(ROOT,CANONICAL,BASE),"lastmod":DATE}
    if (ROOT/"data/archive.json").is_file():
        archive = json.loads((ROOT/"data/archive.json").read_text())["items"]
        assert not any(r.get("signal_slug") == SLUG or r.get("url") == SOURCE for r in archive)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        article_path = root / ROUTE.lstrip("/") / "index.html"
        article_path.parent.mkdir(parents=True)
        article_path.write_text(page)
        index = root/"signals/index.html"
        index.write_text('<main><section class="shell signals-snapshot"></section></main>')
        with preserve_authored_pages(root):
            article_path.write_text("simulated automated overwrite")
            apply_river_discovery(root)
        assert article_path.read_text() == page
        apply_river_discovery(root)
        assert index.read_text().count(f'href="{ROUTE}"') == 1
        assert retire_unapproved_signal_routes(root/"signals", {SLUG}) == 0
        assert article_path.read_text() == page
    print("PASS: River manuscript, 4 links, metadata, FAQ, image, sitemap and rebuild protection")


if __name__ == "__main__":
    test_river_editorial()
