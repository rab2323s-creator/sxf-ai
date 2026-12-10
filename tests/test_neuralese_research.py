#!/usr/bin/env python3
"""Protect the authored Neuralese reference and discovery routes."""
import csv
import json
import re
from pathlib import Path
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from content_ownership import is_authored_html
from sitemap_generation import GuideHeadParser
ROUTE = "/research/neuralese/"
URL = "https://sxf.si" + ROUTE
PAGE = ROOT / "research/neuralese/index.html"
class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.hrefs = []
        self.images = []
        self.h1 = 0
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if "id" in d: self.ids.append(d["id"])
        if tag == "a": self.hrefs.append(d.get("href", ""))
        if tag == "img": self.images.append(d)
        if tag == "h1": self.h1 += 1
def main():
    source = PAGE.read_text(encoding="utf-8")
    assert is_authored_html(PAGE.relative_to(ROOT))
    p = Parser(); p.feed(source)
    assert p.h1 == 1
    assert len(p.ids) == len(set(p.ids))
    assert all(h[1:] in p.ids for h in p.hrefs if h.startswith("#"))
    assert len(re.findall(r"<table\b", source)) >= 8
    for image in p.images:
        assert image.get("alt") and image.get("width") and image.get("height")
        path = ROOT / image["src"].lstrip("/")
        assert path.is_file()
        if path.suffix == ".svg": ET.parse(path)
    meta = GuideHeadParser(); meta.feed(source.split("</head>", 1)[0])
    assert meta.canonical == URL and all("noindex" not in value for value in meta.robots)
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', source, re.S)[1])["@graph"]
    article = next(n for n in graph if n["@type"] == "TechArticle")
    assert article["url"] == URL and article["mainEntityOfPage"]["@id"] == URL + "#webpage"
    assert len(article["citation"]) >= 10 and article["datePublished"] == "2026-12-10"
    assert any(n["@type"] == "BreadcrumbList" for n in graph)
    for href in p.hrefs:
        if href.startswith("/") and not href.startswith("//"):
            path = ROOT / href.split("#")[0].lstrip("/")
            assert path.is_file() or (path / "index.html").is_file(), href
    rows = list(csv.DictReader((ROOT / "research/neuralese/data/latentcommbench-selected.csv").open()))
    assert len(rows) == 9
    d = {(r["setting"], r["method"]):r for r in rows}
    text = d["shared_input_two_agent", "TextMAS"]; dense = d["shared_input_two_agent", "DenseComm"]
    assert round(float(text["gpu_seconds_per_example"])/float(dense["gpu_seconds_per_example"]), 2) == 2.17
    assert round(float(text["mean_score"])-float(dense["mean_score"]), 2) == 11.82
    assert round(float(dense["payload_kib_per_example"])/float(text["payload_kib_per_example"])) == 12731
    tree = ET.parse(ROOT / "sitemap.xml")
    ns = {"s":"http://www.sitemaps.org/schemas/sitemap/0.9"}
    assert sum(x.text == URL for x in tree.findall(".//s:loc", ns)) == 1
    for target in ["research/index.html","guides/ai-agent-security/index.html","guides/ai-agent-observability/index.html","research/ai-coding-agent-architecture/index.html"]:
        assert 'href="' + ROUTE + '"' in (ROOT / target).read_text(encoding="utf-8")
    review = json.loads((ROOT / "data/signal-editorial-reviews.json").read_text(encoding="utf-8"))["items"]["microsoft-ai-safety-neuralese-warning"]
    assert any(r["url"] == ROUTE for r in review["internal_links"])
    if "--post-build" in sys.argv:
        news = (ROOT / "signals/microsoft-ai-safety-neuralese-warning/index.html").read_text(encoding="utf-8")
        assert 'href="' + ROUTE + '"' in news
    print("PASS: authored Neuralese research, source data, sitemap and contextual discovery")
if __name__ == "__main__": main()
