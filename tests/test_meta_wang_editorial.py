#!/usr/bin/env python3
"""Regression checks for the owner-approved, complete Meta AI news analysis."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from content_ownership import is_authored_html, preserve_authored_pages
from meta_wang_discovery import (
    SLUG, ROUTE, COVER, RELATED_GENERATED_PAGES, RELATED_AUTHORED_PAGES,
    apply_meta_wang_discovery,
)

CANONICAL = "https://sxf.si" + ROUTE
IMAGE = "https://sxf.si" + COVER
PAGE = ROOT / "signals" / SLUG / "index.html"
HEADLINE = "Meta AI Chief Alexandr Wang Says AI Will Outperform Humans at Building Businesses in Leaked Audio"
SOURCE = "https://www.inquirer.com/news/nation-world/meta-ai-chief-private-speech-ai-replace-humans-alexandr-wang-zuckerberg-20261229.html"
# Hash of the supplied manuscript's 155 content blocks, with Markdown syntax
# and list numbering omitted (the requested new headline/metadata are separate).
TEXT_SHA256 = "eaadc623232d4fb114067acd5a7c311c4e72617df1e6627d66572541b50cf812"
SUPPLEMENTAL = {
    "CNN (republished by KVIA) — Reporting on the apology and the remarks.",
    "The Verge — Reporting on the recording and statements from Wang and Greenoaks.",
}


class ArticleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.inside = False
        self.block = None
        self.buffer = []
        self.blocks = []
        self.headlines = []
        self.links = []
        self.meta = {}
        self.canonicals = []
        self.covers = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if "id" in props:
            self.ids.append(props["id"])
        if tag == "div" and props.get("id") == "wang-article-content":
            self.inside = True
        if tag == "meta":
            key = props.get("name") or props.get("property")
            if key:
                self.meta.setdefault(key, []).append(props.get("content"))
        if tag == "link" and props.get("rel") == "canonical":
            self.canonicals.append(props.get("href"))
        if tag == "img" and props.get("src") == COVER:
            self.covers.append(props)
        if tag == "a":
            self.links.append(props["href"])
        if tag == "h1" or (self.inside and tag in {"p", "h2", "h3", "li"}):
            assert self.block is None
            self.block = tag
            self.buffer = []

    def handle_data(self, data):
        if self.block:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if self.block == tag:
            text = "".join(self.buffer)
            if tag == "h1":
                self.headlines.append(text)
            else:
                self.blocks.append(text)
            self.block = None
        if tag == "div" and self.inside:
            self.inside = False


def test_meta_wang_editorial():
    page = PAGE.read_text(encoding="utf-8")
    parsed = ArticleText()
    parsed.feed(page)
    approved_blocks = [b for b in parsed.blocks if b not in SUPPLEMENTAL]
    assert len(approved_blocks) == 155
    assert hashlib.sha256("\n".join(approved_blocks).encode()).hexdigest() == TEXT_SHA256
    assert parsed.headlines == [HEADLINE]
    assert len(parsed.ids) == len(set(parsed.ids))
    assert parsed.canonicals == [CANONICAL]
    for key in ("robots", "googlebot"):
        assert len(parsed.meta[key]) == 1
        assert parsed.meta[key][0].startswith("index,follow,max-image-preview:large")
    for key in ("og:image", "twitter:image"):
        assert parsed.meta[key] == [IMAGE]
    for key in ("og:title", "twitter:title"):
        assert parsed.meta[key] == [HEADLINE]
    assert parsed.meta["og:url"] == [CANONICAL]
    assert parsed.meta["og:image:width"] == ["1200"]
    assert parsed.meta["og:image:height"] == ["630"]
    assert len(parsed.covers) == 1 and parsed.covers[0]["alt"]
    assert (ROOT / COVER.lstrip("/")).read_bytes()[:4] == b"RIFF"
    nodes = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1])["@graph"]
    schema = {node["@type"]: node for node in nodes}
    news = schema["NewsArticle"]
    assert news["url"] == CANONICAL and news["headline"] == HEADLINE
    assert news["image"] == [IMAGE]
    assert news["datePublished"] == news["dateModified"] == "2026-12-30"
    assert news["description"] == parsed.meta["description"][0] == parsed.meta["og:description"][0] == parsed.meta["twitter:description"][0]
    assert SOURCE in news["citation"] and len(news["citation"]) == 7
    assert set(news["citation"]) <= set(parsed.links)
    assert schema["ImageObject"]["width"] == 1200 and schema["ImageObject"]["height"] == 630
    faq = schema["FAQPage"]["mainEntity"]
    assert len(faq) == 11
    for entry in faq:
        idx = parsed.blocks.index(entry["name"])
        assert parsed.blocks[idx+1] == entry["acceptedAnswer"]["text"]
    for p in (*RELATED_GENERATED_PAGES, *RELATED_AUTHORED_PAGES):
        assert "/" + str(Path(p).parent) + "/" in parsed.links
    for href in parsed.links:
        if href.startswith("/") and href not in ("/",):
            path = urlsplit(href).path
            if path.endswith("/"):
                assert (ROOT / path.lstrip("/") / "index.html").is_file(), href
    ledger = json.loads((ROOT / "data/editorial-authored-signals.json").read_text())
    matches = [r for r in ledger["editorially_approved"] if r["slug"] == SLUG]
    assert len(matches) == 1
    assert matches[0]["canonical_url"] == CANONICAL and matches[0]["decision"] == "approved"
    assert matches[0]["source_of_record"] == SOURCE and matches[0]["news_article"] is True
    assert is_authored_html(PAGE.relative_to(ROOT))
    builder = (ROOT / "scripts/update_news.py").read_text()
    retire = builder.split("retire_unapproved_signal_routes(\n", 1)[1].split("\n    )", 1)[0]
    assert f'"{SLUG}"' in retire
    assert "apply_meta_wang_discovery(ROOT)" in builder
    assert f'sitemap_image_entry(f"{{BASE_URL}}{ROUTE}", "2026-12-30", f"{{BASE_URL}}{COVER}")' in (ROOT / "scripts/sitemap_generation.py").read_text()
    xml = ET.parse(ROOT / "sitemap.xml")
    ns = {"s":"http://www.sitemaps.org/schemas/sitemap/0.9","image":"http://www.google.com/schemas/sitemap-image/1.1"}
    matches = [e for e in xml.findall("s:url",ns) if e.findtext("s:loc",namespaces=ns) == CANONICAL]
    assert len(matches) == 1
    assert matches[0].findtext("image:image/image:loc",namespaces=ns) == IMAGE
    assert matches[0].findtext("s:lastmod",namespaces=ns) == "2026-12-30"
    for p in ("signals/index.html", *RELATED_GENERATED_PAGES, *RELATED_AUTHORED_PAGES):
        assert (ROOT / p).read_text().count(f'href="{ROUTE}"') == 1, p
    if (ROOT / "data/archive.json").is_file():
        archive = json.loads((ROOT / "data/archive.json").read_text())["items"]
        assert not any(r.get("signal_slug") == SLUG or r.get("url") == SOURCE for r in archive)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        article = root / "signals" / SLUG / "index.html"
        article.parent.mkdir(parents=True)
        article.write_text(page)
        for p in ("signals/index.html", *RELATED_GENERATED_PAGES):
            target = root / p
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('<main><section class="shell signals-snapshot"></section></main>')
        with preserve_authored_pages(root):
            article.write_text("accidental generated overwrite")
            apply_meta_wang_discovery(root)
        assert article.read_text() == page
        apply_meta_wang_discovery(root)
        for p in ("signals/index.html", *RELATED_GENERATED_PAGES):
            assert (root / p).read_text().count(f'href="{ROUTE}"') == 1
    print("PASS: Meta Wang full article text, SEO, social cover, FAQ, source ownership, sitemap and persistent discovery")


if __name__ == "__main__":
    test_meta_wang_editorial()
