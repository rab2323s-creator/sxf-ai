#!/usr/bin/env python3
"""Regression checks for the full, owner-approved Gemini 4 security analysis."""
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
from gemini_hack_discovery import ROUTE, SLUG, RELATED_GENERATED_PAGES, apply_gemini_hack_discovery

CANONICAL = "https://sxf.si" + ROUTE
PAGE = ROOT / "signals" / SLUG / "index.html"
SOURCE = "https://blog.google/innovation-and-ai/technology/safety-security/unauthorized-exfiltration-testing-environment/"
# Normalized text of the final approved draft, ignoring only markup and list numbering.
TEXT_SHA256 = "6db2cba955766e79129aba06177a1cbb6e04c788f1f3ae5aaf64012e7a59b5f4"


class ArticleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.block = None
        self.buffer = []
        self.blocks = []
        self.headings = []
        self.links = []
    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == "div":
            if props.get("id") == "gemini-article-content":
                self.depth = 1
            elif self.depth:
                self.depth += 1
        if not self.depth:
            return
        if tag == "a":
            self.links.append(props["href"])
        if tag in {"h1", "h2", "h3", "p", "li", "th", "td"}:
            assert self.block is None
            self.block = tag
            self.buffer = []
    def handle_data(self, data):
        if self.depth and self.block is not None:
            self.buffer.append(data)
    def handle_endtag(self, tag):
        if not self.depth:
            return
        if tag == self.block:
            text = " ".join("".join(self.buffer).split())
            self.blocks.append(text)
            if tag in {"h1","h2","h3"}:
                self.headings.append((tag,text))
            self.block = None
        if tag == "div":
            self.depth -= 1


def test_gemini_hack_editorial():
    page = PAGE.read_text(encoding="utf-8")
    parsed = ArticleText()
    parsed.feed(page)
    assert hashlib.sha256(" ".join(parsed.blocks).encode()).hexdigest() == TEXT_SHA256, "Approved article text changed"
    assert parsed.headings[0] == ("h1", "Google Gemini 4 Hack: Stolen Code, Model Weights and the Future of AI Lab Security")
    assert sum(tag == "h1" for tag, _ in parsed.headings) == 1
    assert sum(title.startswith("Scenario ") for _, title in parsed.headings) == 3
    assert page.count("<table>") == 3
    assert f'<link rel="canonical" href="{CANONICAL}">' in page
    assert '<title>Google Gemini 4 Hack: Stolen Code vs. Model Weights | SXF</title>' in page
    for name in ("robots","googlebot"):
        assert f'name="{name}" content="index,follow' in page
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',page,re.S)[1])["@graph"]
    schema = {node["@type"]:node for node in graph}
    assert schema["NewsArticle"]["url"] == CANONICAL
    assert schema["NewsArticle"]["headline"] == parsed.headings[0][1]
    assert schema["NewsArticle"]["datePublished"].startswith("2026-12-30")
    assert SOURCE in schema["NewsArticle"]["citation"]
    faq = schema["FAQPage"]["mainEntity"]
    assert len(faq)==13
    for entry in faq:
        idx=parsed.blocks.index(entry["name"])
        assert parsed.blocks[idx+1] == entry["acceptedAnswer"]["text"]
    assert len({link for link in parsed.links if link.startswith("/")}) == 5
    for link in parsed.links:
        if link.startswith("/"):
            assert (ROOT / urlsplit(link).path.lstrip("/") / "index.html").is_file(), link
    ledger = json.loads((ROOT / "data/editorial-authored-signals.json").read_text())
    rows = [r for r in ledger["editorially_approved"] if r["slug"]==SLUG]
    assert len(rows)==1 and rows[0]["decision"]=="approved" and rows[0]["canonical_url"]==CANONICAL
    assert rows[0]["source_of_record"]==SOURCE
    archive=json.loads((ROOT / "data/archive.json").read_text())["items"]
    assert not any(row.get("signal_slug")==SLUG or row.get("url")==SOURCE for row in archive)
    assert is_authored_html(PAGE.relative_to(ROOT))
    sitemap = ET.parse(ROOT / "sitemap.xml")
    urls = [n.text for n in sitemap.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert urls.count(CANONICAL)==1
    for route in ("signals/index.html",*RELATED_GENERATED_PAGES,"guides/ai-agent-security/index.html"):
        assert f'href="{ROUTE}"' in (ROOT / route).read_text(), route
    # Current edition is linked when this is the lead story; later rollovers
    # transfer that editorial link to the immutable dated issue.
    brief = ROOT / "brief/index.html"
    archived_brief = ROOT / "brief/2026-12-30/index.html"
    assert any(p.is_file() and f'href="{ROUTE}"' in p.read_text() for p in (brief,archived_brief))
    # Exercise reconstruction and protection, not just string presence.
    with TemporaryDirectory() as folder:
        root=Path(folder)
        article=root / "signals" / SLUG / "index.html"
        article.parent.mkdir(parents=True)
        article.write_text(page)
        for route in ("signals/index.html",*RELATED_GENERATED_PAGES):
            target=root/route; target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text('<main><section class="shell signals-snapshot"></section></main>')
        with preserve_authored_pages(root):
            article.write_text("accidental generator overwrite")
            apply_gemini_hack_discovery(root)
        assert article.read_text()==page
        apply_gemini_hack_discovery(root)
        for route in ("signals/index.html",*RELATED_GENERATED_PAGES):
            assert (root/route).read_text().count(f'href="{ROUTE}"')==1,route
    print("PASS: Gemini hack full approved text, metadata, FAQ, source ownership, permanent sitemap and discovery links")


if __name__=="__main__":
    test_gemini_hack_editorial()
