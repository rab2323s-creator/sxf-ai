#!/usr/bin/env python3
"""Decision Lab discovery contracts, checked after site regeneration."""
import json
from datetime import date
from html import unescape
from pathlib import Path
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/tools/ai-decision-lab/"
CANONICAL = "https://sxf.si" + ROUTE
TITLE = "AI Model Selector & Workflow Cost Calculator | SXF AI"
H1 = "AI Decision Lab: Model Selector & Workflow Cost Calculator"
DESCRIPTION = "Choose AI models, simulate multi-model workflows, compare cloud and local costs, and calculate project ROI. Free AI decision tool with no signup required."
SUBTITLE = "Find the right AI models for your project, design your architecture, and estimate the real cost of running it before you deploy."
HEADINGS = (
    "Find the Right AI Model for Your Project", "AI Workflow and Architecture Cost Calculator",
    "Compare Single-Model and Multi-Model Workflows", "Cloud vs Local AI Deployment Costs",
    "Calculate AI Project ROI and Break-Even", "AI Project Cost Examples", "How the AI Decision Lab Works",
    "Pricing Sources and Calculation Methodology", "Frequently Asked Questions",
)
INBOUND = (
    "/", "/tools/", "/guides/how-to-choose-ai-model/", "/compare/", "/models/pricing/",
    "/tools/ai-model-cost-calculator/", "/guides/ai-agent-cost/", "/ai-agent-cost/",
    "/tools/local-llm-vram-finder/", "/models/claude-haiku-5-5/", "/models/claude-sonnet-5-5/",
    "/compare/claude-haiku-5-5-vs-claude-sonnet-5-5/",
)


def html(route):
    return (ROOT / route.lstrip("/") / "index.html").read_text(encoding="utf-8")


def meta(page, attribute, value):
    return unescape(re.search(rf'<meta {attribute}="{re.escape(value)}" content="([^"]*)">', page)[1])


def main():
    page = html(ROUTE)
    assert unescape(re.search(r"<title>([^<]+)</title>", page)[1]) == TITLE
    headings = re.findall(r"<h1>(.*?)</h1>", page)
    assert [unescape(re.sub(r"<[^>]+>", "", heading)) for heading in headings] == [H1]
    assert meta(page, "name", "description") == DESCRIPTION
    assert f"<p>{SUBTITLE}</p>" in page
    assert meta(page, "name", "robots").split(",") == ["index", "follow", "max-image-preview:large"]
    assert re.findall(r'<link rel="canonical" href="([^"]+)">', page) == [CANONICAL]
    assert meta(page, "property", "og:url") == CANONICAL
    reference = page.split('class="methodology"', 1)[1].split("</main>", 1)[0]
    assert tuple(re.findall(r"<h2>([^<]+)</h2>", reference)) == HEADINGS
    assert page.index('id="workspace"') < page.index('id="model-selection"')
    image = meta(page, "property", "og:image")
    assert image == meta(page, "name", "twitter:image")
    assert image == "https://sxf.si/assets/og/ai-decision-lab.webp"
    signature = (ROOT / urlsplit(image).path.lstrip("/")).read_bytes()
    assert signature.startswith(b"RIFF") and signature[8:12] == b"WEBP"
    schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1])["@graph"]
    app, breadcrumbs = schema
    assert app["@type"] == "WebApplication" and app["url"] == CANONICAL and app["image"] == image
    assert app["description"] == DESCRIPTION and app["isAccessibleForFree"] is True
    assert app["offers"] == {"@type": "Offer", "price": 0, "priceCurrency": "USD", "url": CANONICAL}
    assert "aggregateRating" not in app and "review" not in app
    assert breadcrumbs["@type"] == "BreadcrumbList"
    assert [x["item"] for x in breadcrumbs["itemListElement"]] == ["https://sxf.si/", "https://sxf.si/tools/", CANONICAL]
    assert [x["position"] for x in breadcrumbs["itemListElement"]] == [1, 2, 3]
    for route in INBOUND:
        main_html = html(route).split("</main>", 1)[0]
        assert re.search(rf'<a\b[^>]+href="{ROUTE}(?:#[^"]+)?"[^>]*>\s*[^<\s]|<a\b[^>]+href="{ROUTE}"[^>]*>\s*<span>', main_html), route
    assert f'<a class="primary-cta" href="{ROUTE}">' in html("/")
    assert "Disallow: /tools/" not in (ROOT / "robots.txt").read_text()
    sitemap = ElementTree.parse(ROOT / "sitemap.xml")
    entries = [row for row in sitemap.findall("{*}url") if row.findtext("{*}loc") == CANONICAL]
    assert len(entries) == 1
    assert date(2026, 12, 4) <= date.fromisoformat(entries[0].findtext("{*}lastmod")) <= date.today()
    print("PASS: Decision Lab metadata, static sections, social asset, free app schema, inbound links and sitemap")


if __name__ == "__main__":
    main()
