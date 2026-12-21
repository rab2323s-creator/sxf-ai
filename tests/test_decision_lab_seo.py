#!/usr/bin/env python3
"""AI Project Cost Calculator discovery contracts, checked after site regeneration."""
import json
from datetime import date
from html import unescape
from pathlib import Path
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/tools/ai-project-cost-calculator/"
CANONICAL = "https://sxf.si" + ROUTE
TITLE = "AI Project Cost Estimation & ROI Calculator | SXF AI"
H1 = "AI Project Cost Estimation & ROI Calculator"
DESCRIPTION = "Estimate AI project costs, compare models and workflows, calculate infrastructure and operating expenses, and evaluate TCO and ROI. Free, no signup."
SUBTITLE = "Plan AI projects, choose models, simulate workflows, optimize budgets and compare deployment costs before you build."
HEADINGS = (
    "How Much Does an AI Project Cost?",
    "How to Calculate the Total Cost of an AI System",
    "Find the Right AI Model for Your Project",
    "AI Agent and Multi-Model Workflow Cost Calculator",
    "AI Project Budget Planning and Cost Optimization",
    "Compare AI Project Scenarios and Cost per Outcome",
    "AI Total Cost of Ownership: Cloud vs Local",
    "Calculate AI Project ROI and Break-Even",
    "AI Project Cost Calculation Examples",
    "How the AI Project Cost Calculator Works",
    "Pricing Sources and Calculation Methodology",
    "Frequently Asked Questions About AI Project Costs",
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
    assert image == "https://sxf.si/assets/og/ai-project-cost-calculator.webp"
    assert meta(page, "property", "og:image:type") == "image/webp"
    assert meta(page, "property", "og:image:width") == "1200"
    assert meta(page, "property", "og:image:height") == "630"
    assert meta(page, "property", "og:image:alt") == meta(page, "name", "twitter:image:alt")
    assert meta(page, "property", "og:image:alt") == "SXF / AI Project Cost & ROI Calculator — AI model costs, agent workflows, cloud vs local deployment and budget planning"
    signature = (ROOT / urlsplit(image).path.lstrip("/")).read_bytes()
    assert signature.startswith(b"RIFF") and signature[8:12] == b"WEBP"
    schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1])["@graph"]
    app, breadcrumbs, webpage, faq = schema
    assert app["@type"] == "WebApplication" and app["url"] == CANONICAL and app["image"] == image
    assert app["description"] == DESCRIPTION and app["isAccessibleForFree"] is True
    assert app["offers"] == {"@type": "Offer", "price": 0, "priceCurrency": "USD", "url": CANONICAL}
    assert "aggregateRating" not in app and "review" not in app
    assert app["@id"] == CANONICAL + "#app"
    assert app["inLanguage"] == "en" and len(app["featureList"]) >= 8
    assert webpage["@type"] == "WebPage" and webpage["url"] == CANONICAL
    assert webpage["mainEntity"] == {"@id": app["@id"]}
    assert webpage["breadcrumb"] == {"@id": breadcrumbs["@id"]}
    assert faq["@type"] == "FAQPage" and webpage["hasPart"] == {"@id": faq["@id"]}
    visible_faq = re.findall(r"<details><summary>(.*?)</summary><p>(.*?)</p></details>", reference, re.S)
    assert len(visible_faq) == 18
    assert [ (unescape(q), unescape(a)) for q, a in visible_faq ] == [
        (question["name"], question["acceptedAnswer"]["text"]) for question in faq["mainEntity"]
    ]
    assert all(q["@type"] == "Question" and q["acceptedAnswer"]["@type"] == "Answer" for q in faq["mainEntity"])
    assert "How do I calculate the total cost of an AI system including API calls?" in [q["name"] for q in faq["mainEntity"]]
    for anchor in ("project-cost", "total-system-cost", "budget-planning", "compare-workflows", "local-vs-cloud", "roi", "faq"):
        assert f'id="{anchor}"' in reference
    assert "$1,300 per month" in reference and "2.8 minutes" in reference and "8,550" in reference
    assert "730-hour month" in reference
    # Worked system-cost example: independently verify the displayed assumptions.
    inference = 10_000 * .02
    review = 10_000 * .05 * 4 / 60 * 30
    monthly = inference + review + 100
    assert monthly == 1300 and 12 * monthly + 6000 == 21600
    assert abs((1000 - inference - 100) / (500 * 30 / 60) - 2.8) < 1e-10
    assert abs(10_000 * .95 * .90 - 8550) < 1e-10
    assert round(monthly / 8550, 3) == .152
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
    old_route = "/tools/ai-decision-lab/"
    assert not (ROOT / old_route.lstrip("/") / "index.html").exists()
    assert all(row.findtext("{*}loc") != "https://sxf.si" + old_route for row in sitemap.findall("{*}url"))
    redirects = (ROOT / "_redirects").read_text(encoding="utf-8").splitlines()
    for legacy in (old_route, old_route.rstrip("/"), old_route + "index.html"):
        assert f"{legacy} {ROUTE} 301" in redirects
    for route in INBOUND:
        assert old_route not in html(route), route
    assert meta(page, "property", "og:title") == TITLE
    assert meta(page, "name", "twitter:title") == TITLE
    assert app["name"] == "SXF " + H1
    assert webpage["name"] == H1 and webpage["description"] == DESCRIPTION
    assert meta(page, "property", "og:description") == DESCRIPTION
    assert meta(page, "name", "twitter:description") == DESCRIPTION
    assert date(2026, 12, 4) <= date.fromisoformat(entries[0].findtext("{*}lastmod")) <= date.today()
    print("PASS: AI Project Cost Calculator metadata, static sections, social asset, free app schema, inbound links and sitemap")


if __name__ == "__main__":
    main()
