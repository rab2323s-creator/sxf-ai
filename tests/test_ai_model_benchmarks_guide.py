#!/usr/bin/env python3
"""Protect the approved AA guide, its historical evidence and interactive lab."""
from __future__ import annotations

import json
import re
import sys
from html import escape, unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from ai_model_benchmarks_guide import guide_html  # noqa: E402

PAGE = ROOT / "guides/ai-model-benchmarks-explained/index.html"
CONTENT = ROOT / "data/guide-content/ai-model-benchmarks-explained.html"
TITLE = "AA Benchmark & AA Score: Artificial Analysis Explained"
HEADLINE = "Artificial Analysis (AA) Benchmarks and Scores Explained"
DESCRIPTION = "What is an AA benchmark and how is the AA score calculated? Understand the Intelligence Index, AA-Briefcase v1.1, AA-LCR and worked scoring examples."
URL = "https://sxf.si/guides/ai-model-benchmarks-explained/"
REVIEW_DATE = "2026-12-29"
REVIEW_LABEL = "December 29, 2026"
SECTION_IDS = ("quick-answer", "aa-benchmark-definition", "aa-score", "aa-index-current",
               "aa-calculator", "overview", "index", "briefcase", "lcr", "gdpval",
               "metrics", "evaluation", "mistakes", "faq", "sources")


def capture(pattern, html):
    match = re.search(pattern, html, re.S)
    assert match, f"Missing required markup: {pattern}"
    return match.group(1)


def text(value):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def assert_benchmark_hero(html):
    hero = capture(r'<header class="guide-article-hero shell">(.*?)</header>', html)
    assert '<span>AI Model Benchmarks Explained</span></nav>' in hero
    assert text(capture(r'<h1>(.*?)</h1>', hero)) == HEADLINE
    assert f'<time datetime="{REVIEW_DATE}">{REVIEW_LABEL}</time>' in hero
    deck = text(capture(r'<p class="guide-deck">(.*?)</p>', hero))
    for term in ("Artificial Analysis", "AA benchmark", "AA score", "AA-Briefcase",
                 "AA-LCR", "GDPval-AA", "Intelligence Index", "calculator"):
        assert term in deck, f"Missing hero term: {term}"
    for unrelated in ("RAG Embeddings", "Gemini Embedding 001", "Cohere Embed 5"):
        assert unrelated not in hero


def assert_benchmark_body(html):
    for anchor in SECTION_IDS:
        assert html.count(f'id="{anchor}"') == 1, f"Missing or duplicated section: {anchor}"
        assert f'href="#{anchor}"' in html, f"Missing TOC link: {anchor}"
    assert '/guides/how-to-choose-ai-model/' in html
    assert "Historical Artificial Analysis Intelligence Index v4.3.2" in html
    assert f"Methodology checked {REVIEW_LABEL}:" in html
    assert "<strong>v5.1.1 with nine evaluations and four equally weighted categories</strong>" in html
    assert 'id="aa-index-current">Artificial Analysis Intelligence Index v5.1.1:' in html
    assert '<th scope="row">v5.1</th><td>Historical</td>' in html
    patch = capture(r'<th scope="row">v5\.1\.1</th><td>Current</td><td>(.*?)</td>', html)
    for detail in ("December 2026.", "mini-swe-agent 3.1.0 with context compaction",
                   "20-hour time limit during a tool call", "four categories at 25% each"):
        assert detail in patch
    assert "Nine evaluations, ten scoring terms" in html
    for image in ("intelligence-index-weights.svg", "benchmark-scoring-metrics.svg"):
        assert f'images/{image}"' in html
        assert (PAGE.parent / "images" / image).is_file()
    for control in ("aa-elo", "aa-knowledge", "aa-coding", "aa-science", "aa-general",
                    "aa-elo-result", "aa-normalized", "aa-composite", "aa-reset"):
        assert html.count(f'id="{control}"') == 1, f"Missing or duplicated score lab control: {control}"
    assert "Math.max(0,Math.min(1,(e-500)/2000))" in html
    assert "(15*n).toFixed(2)" in html and "(sum/4).toFixed(2)" in html
    assert 'addEventListener("input",update)' in html
    assert 'reset.addEventListener("click"' in html
    assert "@media(max-width:760px)" in html
    assert 'Educational calculations only; not live model results.' in html
    assert "SXF interpretation check" in html


def assert_benchmark_meta(html):
    assert unescape(capture(r'<title>(.*?)</title>', html)) == TITLE
    assert unescape(capture(r'<meta name="description" content="([^"]+)"', html)) == DESCRIPTION
    assert capture(r'<link rel="canonical" href="([^"]+)"', html) == URL
    for pattern in (r'<meta property="og:title" content="([^"]+)"',
                    r'<meta name="twitter:title" content="([^"]+)"'):
        assert unescape(capture(pattern, html)) == TITLE
    for pattern in (r'<meta property="og:description" content="([^"]+)"',
                    r'<meta name="twitter:description" content="([^"]+)"'):
        assert unescape(capture(pattern, html)) == DESCRIPTION
    assert '<meta property="og:type" content="article"' in html
    nodes = json.loads(capture(r'<script type="application/ld\+json">(.*?)</script>', html))["@graph"]
    page = next(x for x in nodes if x["@type"] == "WebPage")
    article = next(x for x in nodes if x["@type"] == "TechArticle")
    faq = next(x for x in nodes if x["@type"] == "FAQPage")
    assert page["name"] == TITLE and article["headline"] == HEADLINE
    assert page["description"] == article["description"] == DESCRIPTION
    assert page["url"] == article["url"] == URL
    assert article["datePublished"] == "2026-10-15"
    assert article["dateModified"] == REVIEW_DATE
    for source in ("evaluations/artificial-analysis-long-context-reasoning",
                   "evaluations/gdpval-aa", "data-api/docs"):
        url = f"https://artificialanalysis.ai/{source}"
        assert url in article["citation"] and f'href="{url}"' in html
    visible = capture(r'<section id="faq">(.*?)</section>', html)
    questions = [(text(q), text(a)) for q, a in
                 re.findall(r'<details><summary>(.*?)</summary><p>(.*?)</p></details>', visible, re.S)]
    structured = [(q["name"], q["acceptedAnswer"]["text"]) for q in faq["mainEntity"]]
    assert len(questions) == 12 and questions == structured, "Visible FAQ and JSON-LD differ"


def page_head(title, description, url, schema):
    title, description, url = map(escape, (title, description, url))
    return (
        f'<head><title>{title}</title><meta name="description" content="{description}" />'
        f'<link rel="canonical" href="{url}" />'
        f'<meta property="og:type" content="website" />'
        f'<meta property="og:title" content="{title}" />'
        f'<meta property="og:description" content="{description}" />'
        f'<meta name="twitter:title" content="{title}" />'
        f'<meta name="twitter:description" content="{description}" />'
        '<script type="application/ld+json">' + json.dumps(schema) + '</script></head>'
    )


def main():
    published = PAGE.read_text(encoding="utf-8")
    regenerated = guide_html({"page_head": page_head, "page_header": lambda *a: "",
                              "page_footer": lambda *a: ""})
    for html in (published, regenerated):
        assert_benchmark_hero(html)
        assert_benchmark_body(html)
        assert_benchmark_meta(html)
        body = capture(r'(<section class="guide-answer shell" id="quick-answer">.*?)</article>', html)
        assert body.strip() == CONTENT.read_text(encoding="utf-8").strip(), "Authored article drift"
    assert capture(r'(<script>\(\(\)=>\{"use strict";.*?)</script>', published) == capture(
        r'(<script>\(\(\)=>\{"use strict";.*?)</script>', regenerated), "Calculator JS drift"
    print("PASS: approved AA guide SEO, source parity, historical evidence and score lab")


if __name__ == "__main__":
    main()
