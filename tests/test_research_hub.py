"""Guard the Research hub's indexing, accessibility and generated feed contracts."""
from __future__ import annotations

import json
import re
from pathlib import Path
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "research" / "index.html"
CSS = ROOT / "section.css"
JS = ROOT / "section.js"

class ResearchParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.links = []
        self.h1 = 0
        self.images = []
        self.headers = []
    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if "id" in attr:
            self.ids.append(attr["id"])
        if tag == "h1":
            self.h1 += 1
        if tag == "a":
            self.links.append(attr.get("href", ""))
        if tag == "img":
            self.images.append(attr)
        if tag in ("h1", "h2", "h3"):
            self.headers.append(tag)


def main():
    source = HTML.read_text(encoding="utf-8")
    p = ResearchParser()
    p.feed(source)
    assert p.h1 == 1, "Research must have one clear H1"
    assert len(p.ids) == len(set(p.ids)), "Duplicate HTML id"
    assert source.count('<link rel="canonical" href="https://sxf.si/research/">') == 1
    assert '<meta name="robots" content="index,follow' in source
    assert 'id="research-main"' in source and 'href="#research-main"' in source
    assert source.count('<!-- SXF:SECTION_FEED_START -->') == 1
    assert source.count('<!-- SXF:SECTION_FEED_END -->') == 1
    assert source.count('<!-- SXF:SECTION_SCHEMA_START -->') == 1
    assert source.count('<!-- SXF:SECTION_SCHEMA_END -->') == 1
    assert re.search(r'<strong id="sectionCount">\d+</strong>', source)
    assert source.index('id="featured-research-title"') < source.index('id="signals"')
    assert source.index('id="signals"') < source.index('id="benchmark-evidence"')
    assert source.index('class="research-jump shell"') < source.index('id="featured-research-title"')
    assert source.count('class="research-faq-item"') == 3
    # Curated cards and the structured ItemList must agree as studies are added.
    assert source.count('class="research-featured-card research-featured-card-lead"') == 1
    featured_card_urls = re.findall(
        r'<article class="research-featured-card(?: research-featured-card-lead)?">\s*'
        r'<a class="research-featured-link" href="([^"]+)"', source
    )
    assert len(featured_card_urls) >= 7, "Previously published studies must stay discoverable"
    assert len(featured_card_urls) == len(set(featured_card_urls)), "Duplicate featured study"
    assert source.count('class="research-featured-grid"') == 1
    assert '/research/ai-agent-payment-negotiation/' in p.links
    assert '<details class="research-method-disclosure">' in source
    for required in (
        "/research/speech-to-text-benchmark/",
        "/research/google-ai-mode-vs-chatgpt-search/",
        "/research/ai-agent-payment-negotiation/",
        "/research/ai-agent-memory/",
        "/research/ai-agent-reliability/",
        "/research/microsoft-mai-dxo-ai-diagnosis-science/",
        "/research/ai-coding-agent-architecture/",
        "/evaluations/",
        "/evaluations/explorer/",
        "/guides/ai-agent-evaluation-checklist/",
        "/guides/ai-agent-security/",
        "/guides/ai-agent-authorization/",
        "/about/",
    ):
        assert required in p.links, f"Missing important research destination: {required}"
        if required.endswith("/") and required.startswith("/"):
            assert (ROOT / required.strip("/") / "index.html").exists(), f"Broken internal destination: {required}"
    for img in p.images:
        assert img.get("alt"), "Image alt text required"
        assert img.get("width") and img.get("height"), "Dimensions required to avoid layout shift"
        image_path = ROOT / img["src"].lstrip("/")
        assert image_path.exists(), "Research image missing: " + img["src"]
        if image_path.suffix.lower() == ".svg":
            svg = ET.parse(image_path).getroot()
            assert svg.tag == "{http://www.w3.org/2000/svg}svg", "Invalid SVG root: " + img["src"]
            assert svg.get("viewBox") or (svg.get("width") and svg.get("height")), "SVG missing dimensions: " + img["src"]
    scripts = re.findall(r'<script type="application/ld\+json"(?:[^>]*)>(.*?)</script>', source, re.S)
    assert len(scripts) == 2
    schemas = [json.loads(x) for x in scripts]
    collection = next(x for x in schemas[0]["@graph"] if x.get("@type") == "CollectionPage")
    assert collection["url"] == "https://sxf.si/research/"
    featured = next(x for x in schemas[0]["@graph"] if x.get("@id", "").endswith("#featured-research"))
    assert featured["numberOfItems"] == len(featured_card_urls)
    assert len(featured["itemListElement"]) == len(featured_card_urls)
    assert [row["position"] for row in featured["itemListElement"]] == list(range(1, len(featured_card_urls) + 1))
    assert [row["url"].replace("https://sxf.si", "") for row in featured["itemListElement"]] == featured_card_urls, "Featured cards and JSON-LD URLs must match in order"
    assert all(row["url"].replace("https://sxf.si", "") in p.links for row in featured["itemListElement"]), "Indexed research articles must also be linked from visible cards"
    assert any("microsoft-mai-dxo-ai-diagnosis-science" in row["url"] for row in featured["itemListElement"])
    assert any("ai-agent-payment-negotiation" in row["url"] for row in featured["itemListElement"])
    assert any(x.get("@id", "").endswith("#featured-research") for x in schemas[0]["@graph"])
    assert schemas[1]["@type"] == "ItemList"
    assert "section-signals-schema" in source
    assert ".mode-research .research-hero-grid" in CSS.read_text(encoding="utf-8")
    assert "@media(max-width:680px)" in CSS.read_text(encoding="utf-8")
    js = JS.read_text(encoding="utf-8")
    assert "if(!feedReady)return;" in js, "Never erase server-rendered research links while loading"
    assert "x.setAttribute('aria-pressed'" in js
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from sitemap_generation import GuideHeadParser

    # Both original speech-to-text pages must survive every feed regeneration.
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
          "i": "http://www.google.com/schemas/sitemap-image/1.1"}
    sitemap = ET.parse(ROOT / "sitemap.xml").getroot()
    for route, images in (
        ("/guides/best-speech-to-text-apis/", ["/assets/og/speech-to-text-benchmark.webp","/guides/best-speech-to-text-apis/images/decision.svg","/guides/best-speech-to-text-apis/images/latency.svg"]),
        ("/research/speech-to-text-benchmark/", ["/assets/og/speech-to-text-benchmark.webp","/research/speech-to-text-benchmark/images/accuracy.svg","/research/speech-to-text-benchmark/images/robustness.svg","/research/speech-to-text-benchmark/images/efficiency.svg"]),
    ):
        canonical = "https://sxf.si" + route
        matches = [node for node in sitemap.findall("s:url", ns)
                   if node.findtext("s:loc", namespaces=ns) == canonical]
        assert len(matches) == 1, f"Missing or duplicated sitemap URL: {canonical}"
        actual = {node.text for node in matches[0].findall("i:image/i:loc", ns)}
        for image in images:
            assert "https://sxf.si" + image in actual, f"Missing sitemap image: {image}"
            assert (ROOT / image.lstrip("/")).is_file(), f"Missing image asset: {image}"
        page = (ROOT / route.strip("/") / "index.html").read_text(encoding="utf-8")
        metadata = GuideHeadParser()
        metadata.feed(page.split("</head>", 1)[0])
        assert metadata.canonical == canonical, f"Wrong canonical: {route}"
        assert not any("noindex" in value for value in metadata.robots), f"Noindex: {route}"
    print("PASS: research hub SEO, internal links, JSON-LD, image/accessibility and generator contracts")


if __name__ == "__main__":
    main()
