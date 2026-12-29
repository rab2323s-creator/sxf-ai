#!/usr/bin/env python3
"""Regeneration, SEO and evidence checks for the authored Liquid AI LFM3 family page."""
from __future__ import annotations
import json
import re
import sys
from html import escape
from xml.etree import ElementTree
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import update_news
import lfm3_model_page as model

SEO_MARKUP = (
    '<title>LFM3 Models Explained: Specs, Benchmarks &amp; Local Setup | SXF</title>',
    '<meta name="description" content="LFM3 model family explained: Liquid AI&#x27;s 1.7B text, 2B vision, '
    'audio, omni and d1 decision models. Compare specs, benchmarks, fine-tuning and local deployment." />',
    '<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1" />',
    '<link rel="canonical" href="https://sxf.si/models/lfm3/" />',
    '<link rel="alternate" hreflang="en" href="https://sxf.si/models/lfm3/" />',
    '<link rel="alternate" hreflang="x-default" href="https://sxf.si/models/lfm3/" />',
    '<h1>LFM3 models:<br><span>small models, specialized intelligence.</span></h1>',
)
SECTION_IDS = [
    "overview", "definition", "model-finder", "models", "what-changed", "architecture",
    "benchmarks", "hardware", "setup", "finetuning", "comparison", "limitations", "faq", "sources",
]
H2_HEADINGS = [
    "What is LFM3 by Liquid AI?",
    "Which LFM3 model should you actually use?",
    "LFM3 model family comparison: inputs, outputs and use cases",
    "LFM3: what changed.",
    "LFM3 tri-hybrid architecture: 13 + 5 + 6 layers",
    "LFM3 benchmarks: where are the improvements?",
    "Can LFM3 run locally? RAM, VRAM and quantization",
    "How to run LFM3 locally with Python or Ollama",
    "How to fine-tune LFM3 for your own domain",
    "LFM3 vs LFM2.5: what actually improved?",
    "LFM3 limitations, safety and open-weight licensing",
    "Frequently asked questions about Liquid AI LFM3",
    "Official LFM3 documentation and methodology",
    "Latest LFM3 release signal",
]
ORIGINAL_LINKS = {
    "/", "/models/", "/models/lfm2-5-vl-dspark/",
    "/guides/open-source-ai-models/", "/guides/run-ai-models-locally/",
    "/guides/llm-quantization-explained/",
    "/signals/build-specialized-multimodal-models-with-lfm3-db98bf5/",
    *("#" + anchor for anchor in SECTION_IDS if anchor != "overview"),
}
ORIGINAL_VARIANTS = [
    "LFM3-1.7B", "LFM3-VL-2B", "LFM3-Audio-2B", "LFM3-Omni-2B", "d1-2B", "d1-Omni-2B",
]
DRAFTER_SIGNAL = "/signals/lfm3-dflash2-local-ai-speed/"


def assert_editorial_refresh(page):
    for markup in SEO_MARKUP:
        assert markup in page, markup
    main = page.split('<main id="main-content">', 1)[1].split("</main>", 1)[0]
    assert re.findall(r'<section[^>]* id="([^"]+)"', main) == SECTION_IDS
    assert re.findall(r"<h2>(.*?)</h2>", main) == H2_HEADINGS
    assert ORIGINAL_LINKS <= set(re.findall(r'href="([/#][^"]*)"', main))

    update = main.split('id="what-changed"', 1)[1].split("</section>", 1)[0]
    assert "November 24, 2026" in update and "On December 21" in update
    for target in ("LFM3-1.7B", "LFM3-VL-2B"):
        for drafter in ("DFlash2", "DSpark"):
            assert f">{target}-{drafter}</a>" in update
    assert f'href="{DRAFTER_SIGNAL}">LFM3 DFlash2 speed benchmarks and local setup</a>' in update
    recent = main.split('<h2>Latest LFM3 release signal</h2>', 1)[1]
    assert f'href="{DRAFTER_SIGNAL}"' in recent

    benchmarks = main.split('id="benchmarks"', 1)[1].split("</section>", 1)[0]
    assert "<h3>LFM3 local inference speed benchmarks: DFlash2</h3>" in benchmarks
    for before, after, speedup in (
        ("400", "1,353", "3.4"), ("~40", "178", "4.5"),
        ("426", "1,283", "3.0"), ("51", "195", "3.8"),
    ):
        assert f"<td>{before} tok/s</td><td>{after} tok/s</td><td>{speedup}×</td>" in benchmarks
    assert "<h3>LFM3-1.7B RAM requirements</h3>" in main
    assert "REVIEWED DEC 29, 2026" in main and "Research reviewed <strong>December 29, 2026" in main

    graph = json.loads(page.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0])["@graph"]
    assert graph[0]["dateModified"] == graph[1]["dateModified"] == model.MODIFIED
    assert graph[1]["datePublished"] == "2026-10-27"
    assert [item["name"] for item in graph[3]["itemListElement"]] == ORIGINAL_VARIANTS
    comparison = main.split('id="models"', 1)[1].split("</table>", 1)[0]
    assert re.findall(r'<th scope="row"><a [^>]+>(.*?)</a></th>', comparison) == ORIGINAL_VARIANTS
    visible_faq = main.split('id="faq"', 1)[1].split("</section>", 1)[0]
    questions = [item["name"] for item in graph[-1]["mainEntity"]]
    assert questions[-2:] == [
        "How much RAM does LFM3-1.7B require?",
        "What is the difference between LFM3 DFlash2 and DSpark?",
    ]
    for item in graph[-1]["mainEntity"][-2:]:
        question = escape(item["name"])
        answer = escape(item["acceptedAnswer"]["text"])
        assert f"<summary>{question}</summary><p>{answer}</p>" in visible_faq


def main():
    html=(ROOT/"models/lfm3/index.html").read_text(encoding="utf-8")
    assert update_news.model_page_indexable("LFM3", [])
    assert '<meta name="robots" content="index,follow' in html
    assert f'<link rel="canonical" href="{model.URL}"' in html
    assert 'data-lfm3-finder' in html
    assert 'lfm3-model.css' in html and 'lfm3-model.js' in html
    assert "LFM3-1.7B" in html and "d1-Omni-2B" in html
    assert "not a universal 2B model" in html
    assert "vendor" in html.lower() and "256K" in html
    for source in model.SOURCES.values():
        assert source in html, source
    graph=json.loads(html.split('<script type="application/ld+json">',1)[1].split("</script>",1)[0])["@graph"]
    assert [e["@type"] for e in graph]==["WebPage","TechArticle","Thing","ItemList","BreadcrumbList","FAQPage"]
    assert graph[1]["datePublished"]=="2026-10-27"
    assert graph[1]["citation"]==list(model.SOURCES.values())
    assert graph[3]["numberOfItems"]==6
    assert len(graph[-1]["mainEntity"])==len(model.FAQ) + len(model.NEW_FAQ)
    sitemap = ElementTree.parse(ROOT / "sitemap.xml")
    namespace = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    route = sitemap.find("s:url[s:loc='https://sxf.si/models/lfm3/']", namespace)
    assert route is not None and route.findtext("s:lastmod", namespaces=namespace) == model.MODIFIED
    assert (ROOT / DRAFTER_SIGNAL.strip("/") / "index.html").is_file()
    for p in ["assets/lfm3-model.css","assets/lfm3-model.js"]:
        assert (ROOT/p).is_file()
    archive=json.loads((ROOT/"data/archive.json").read_text(encoding="utf-8"))["items"]
    matched=[x for x in archive if x.get("signal_slug")=="build-specialized-multimodal-models-with-lfm3-db98bf5"]
    assert matched
    regenerated=update_news.model_page_html("LFM3",matched)
    assert 'data-lfm3-finder' in regenerated
    assert model.URL in regenerated
    assert '<meta name="robots" content="index,follow' in regenerated
    assert graph[0]["dateModified"] == graph[1]["dateModified"] == model.MODIFIED
    assert model.MODIFIED >= "2026-11-24"
    contexts = {row[0]: row[4] for row in model.VARIANTS}
    assert contexts["LFM3-Omni-2B"] == "32K"
    assert contexts["d1-Omni-2B"] == "128K"
    js = (ROOT / "assets/lfm3-model.js").read_text(encoding="utf-8")
    assert '"32K tokens","Choose omni' in js
    assert '"128K tokens","Choose this branch' in js
    for page in (html, regenerated):
        assert_editorial_refresh(page)
        assert 'id="what-changed"' in page
        assert '2.17B parameters' in page
        assert 'ollama run lfm3' in page
        assert 'd1.2-ultra' in page and 'OpenVINO' in page and 'NVFP4' in page
        assert 'data-change-models=""' not in page
        assert 'See model card</td>' not in page
        assert f'"dateModified":"{model.MODIFIED}"' in page
    print("PASS: LFM3 model family, primary sources, SEO, UI, schema and regeneration")
if __name__=="__main__":
    main()
