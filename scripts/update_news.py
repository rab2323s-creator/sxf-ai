#!/usr/bin/env python3
from __future__ import annotations

import email.utils
import hashlib
import json
import re
import urllib.request
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone, timedelta
from html import escape, unescape
from pathlib import Path
from build_reverification_queue import review_interval
from pricing_rate_review import active_rate_reviews, reviewed_standard_period, observation_rates
from content_ownership import preserve_authored_pages
from evaluation_sources import evidence_source_html
from model_editorial_guard import protect_model_pages
from gemini_family_page import enrich_gemini_family_page, add_gemini_discovery_links
from zoneinfo import ZoneInfo
from urllib.parse import urlparse

from source_adapters import ADAPTER_CONTRACT_VERSION, run_source_adapter
from editorial_approval import (read_decisions, read_legacy_urls, read_legacy_indexable_urls,
    exact_decision, is_rejected, publication_decision, load_inbox, build_inbox,
    approved_inbox_items, retire_unapproved_signal_routes)
from signal_processing import partition_source_quality
from news_relevance import assess_news, primary_category, partition_news_rows
from news_importance import assess_editorial_news
from editorial_review import reviewed_category
from ai_security_topic_template import AI_SECURITY_DESCRIPTION, AI_SECURITY_MAIN_TEMPLATE, AI_SECURITY_STYLES, AI_SECURITY_TITLE
from topics_hub import render_topics_hub
from topic_crosslinks import apply_topic_crosslinks
from gemini_hack_discovery import apply_gemini_hack_discovery
from meta_wang_discovery import apply_meta_wang_discovery
from river_discovery import apply_river_discovery
from banyan_discovery import apply_banyan_discovery
from feed_card_rendering import FeedCardContext, featured_html as render_featured_card, cards_html as render_story_cards, section_cards_html as render_section_cards
from html_shell import page_header as render_page_header, page_footer as render_page_footer, page_head as render_page_head
from signal_page_rendering import SignalPageContext, signal_row as render_signal_row, signals_index_html as render_signals_index_html
from signal_article_rendering import SignalArticleContext, signal_page_html as render_signal_article
from open_source_signals import select_open_source_signals
from model_provider_index_rendering import ProviderIndexContext, provider_index_html as render_provider_index_html
from gemini_live_extended_page import enrich_gemini_live_extended_page
from gemini_38_live_model_page import enrich_gemini_38_live_page
from lfm25_vl_dspark_model_page import render_page as render_lfm25_vl_dspark_page
from lfm3_model_page import render_page as render_lfm3_model_page
from lfm25_24b_model_page import render_page as render_lfm25_24b_model_page
from gemini4_model_page import render_page as render_gemini4_model_page
from gpt_live_transcribe_model_page import render_page as render_gpt_live_transcribe_page

# Authored model references own their canonical routes, even if a future
# pricing-catalog update starts tracking the same model. Feed and catalog
# rendering must use *one* durable editorial source of truth.
AUTHORED_MODEL_ROUTE_RENDERERS = {
    "/models/lfm2-5-vl-dspark/": render_lfm25_vl_dspark_page,
    "/models/lfm3/": render_lfm3_model_page,
    "/models/lfm2-5-24b-a2b/": render_lfm25_24b_model_page,
    "/models/gemini-4/": render_gemini4_model_page,
    "/models/gpt-live-transcribe/": render_gpt_live_transcribe_page,
}


def render_authored_model_route(route, items):
    """Render an authored model reference from its canonical route, if owned."""
    renderer = AUTHORED_MODEL_ROUTE_RENDERERS.get(route)
    if renderer is None:
        return None
    return renderer(
        items, page_head=page_head, page_header=page_header, page_footer=page_footer
    )
from gemini_38_flash_tts_model_page import enrich_gemini_38_flash_tts_page
from gemini_38_flash_lite_tts_model_page import enrich_gemini_38_flash_lite_tts_page
from gpt6_family_model_page import enrich_gpt6_family_page
from gpt61_release_page import enrich_gpt61_release_page
from gpt6_luna_model_page import enrich_gpt6_luna_page
from gpt6_astra_model_page import enrich_gpt6_astra_page
from gpt6_sol_model_page import enrich_gpt6_sol_page
from gpt56_sol_model_page import enrich_gpt56_sol_page
from claude_sonnet5_model_page import enrich_claude_sonnet5_page
from runway_gen45_model_page import enrich_runway_gen45_page
from flux2_max_model_page import enrich_flux2_max_page
from flux2_klein_9b_model_page import enrich_flux2_klein_9b_page
from voxtral_mini_transcribe_2_page import enrich_voxtral_mini_transcribe_2_page
from claude_haiku_45_model_page import enrich_claude_haiku_45_page
from llama4_scout_model_page import enrich_llama_4_scout_page
from mistral_ocr41_model_page import enrich_mistral_ocr_41_page
from command_a_plus_page import enrich_command_a_plus_page
from mistral_embed_model_page import enrich_mistral_embed_page
from nano_banana_pro_model_page import enrich_nano_banana_pro_page
from nano_banana_21_model_page import enrich_nano_banana_21_page
from deepseek_v4_pro_model_page import enrich_deepseek_v4_pro_page
from gpt_rosalind_research_page import enrich_gpt_rosalind_research_page
from amazon_nova_2_lite_page import enrich_amazon_nova_2_lite
from mistral_large_4_page import enrich_mistral_large_4
from gemini_embedding_001_page import enrich_gemini_embedding_001

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "news.json"
ARCHIVE_OUT = ROOT / "data" / "archive.json"
OPEN_SOURCE_FEED_OUT = ROOT / "data" / "open-source.json"
SLUG_ALIASES_PATH = ROOT / "data" / "slug_aliases.json"
MODEL_PRICING_PATH = ROOT / "data" / "model-pricing.json"
MODEL_HISTORY_PATH = ROOT / "data" / "model-history.json"
MODEL_COMPARISONS_PATH = ROOT / "data" / "model-comparisons.json"
MODEL_EVALUATIONS_PATH = ROOT / "data" / "model-evaluations.json"
SOURCE_CONFIG_PATH = ROOT / "data" / "source-config.json"
SOURCE_SHADOW_PATH = ROOT / "data" / "source-shadow.json"
EDITORIAL_REVIEW_QUEUE_PATH = ROOT / "data" / "editorial-review-queue.json"
EDITORIAL_DECISIONS_PATH = ROOT / "data" / "editorial-decisions.json"
EDITORIAL_BASELINE_PATH = ROOT / "data" / "editorial-legacy-published.json"
EDITORIAL_INDEX_BASELINE_PATH = ROOT / "data" / "editorial-legacy-indexable.json"
EDITORIAL_INBOX_PATH = ROOT / "data" / "editorial-inbox.json"
INDEX = ROOT / "index.html"
SITEMAP = ROOT / "sitemap.xml"
SECTION_PAGES = {
    "Models": ROOT / "models" / "index.html",
    "Tools": ROOT / "tools" / "index.html",
    "Research": ROOT / "research" / "index.html",
    "Open Source": ROOT / "open-source" / "index.html",
}

STATIC_SHELL_PAGES = {
    INDEX: "",
    ROOT / "about" / "index.html": "about",
    ROOT / "models" / "index.html": "models",
    ROOT / "tools" / "index.html": "tools",
    ROOT / "tools" / "ai-model-cost-calculator" / "index.html": "tools",
    ROOT / "research" / "index.html": "research",
    ROOT / "open-source" / "index.html": "open-source",
    ROOT / "guides" / "ai-agent-security" / "index.html": "guides",
    ROOT / "guides" / "how-to-build-ai-super-agent" / "index.html": "guides",
    ROOT / "guides" / "will-ai-take-over-the-world" / "index.html": "guides",
    ROOT / "guides" / "what-is-agentic-ai" / "index.html": "guides",
    ROOT / "guides" / "can-ai-become-conscious" / "index.html": "guides",
    ROOT / "guides" / "ai-deception-alignment-faking" / "index.html": "guides",
    ROOT / "guides" / "ai-shutdown-resistance" / "index.html": "guides",
    ROOT / "guides" / "can-ai-replicate-itself" / "index.html": "guides",
    ROOT / "guides" / "ai-agent-collusion-secret-communication" / "index.html": "guides",
    ROOT / "guides" / "ai-browser-agents-comparison" / "index.html": "guides",
    ROOT / "guides" / "open-weight-llm-hosting" / "index.html": "guides",
    ROOT / "guides" / "ai-procurement-negotiation-software" / "index.html": "guides",
    ROOT / "guides" / "ai-negotiation-agents" / "index.html": "guides",
    ROOT / "guides" / "ai-agent-authorization" / "index.html": "guides",
    ROOT / "guides" / "ai-agent-discovery" / "index.html": "guides",
    ROOT / "guides" / "github-copilot-alternatives" / "index.html": "guides",
    ROOT / "guides" / "model-context-protocol-mcp" / "index.html": "guides",
    ROOT / "guides" / "github-copilot-memory" / "index.html": "guides",
    ROOT / "guides" / "prompt-injection" / "index.html": "guides",
}

SOURCE_STATUSES = {"shadow", "canary", "live", "disabled"}
SHADOW_RETENTION_DAYS = 14
SHADOW_MAX_ITEMS_PER_SOURCE = 50
SHADOW_REJECTED_MAX_ITEMS_PER_SOURCE = 20


# Specialized editorial model pages; retained from the original generator.
def gemini_37_flash_reference_html():
    model = model_catalog_entry("gemini-3.7-flash")
    price = active_standard_price("gemini-3.7-flash")
    verified = model["provenance"]["verified_at"]
    sources = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(urlparse(url).netloc + urlparse(url).path)}</span><b>↗</b></a>'
        for url in model["official_sources"]
    )
    faq = [
        ("What is Gemini 3.7 Flash?", "Gemini 3.7 Flash was Google's stable Flash model released in August 2026 for coding, agentic workflows and multimodal reasoning. Since October 8, its API requests route to Gemini 3.8 Flash."),
        ("What is the Gemini 3.7 Flash context window?", "Google documents an input token limit of 1,048,576 tokens and an output token limit of 65,536 tokens."),
        ("How much does Gemini 3.7 Flash cost?", "Through December 31, 2026, Standard paid pricing is $0.75 per million input tokens, $0.075 per million cached input tokens and $3.75 per million output tokens. Starting January 1, 2027, those rates become $1.50, $0.15 and $7.50."),
        ("What thinking levels does Gemini 3.7 Flash support?", "Gemini 3.7 Flash supports low, medium and high thinking levels. Google documents medium as the default. The minimal thinking level is not supported."),
        ("What input types does Gemini 3.7 Flash support?", "The model accepts text, images, video, audio and PDFs, and produces text output."),
        ("Does Gemini 3.7 Flash support function calling?", "Yes. Google lists function calling, structured outputs, code execution, file search, URL context, Google Search grounding and Google Maps grounding among its supported capabilities."),
        ("Does Gemini 3.7 Flash support computer use?", "Yes, Google lists computer use as supported in preview."),
        ("Does Gemini 3.7 Flash support Batch API?", "Yes. Google lists Batch API, Flex inference and Priority inference as supported consumption options."),
        ("How much does Gemini 3.7 Flash Batch cost?", "Through December 31, 2026, Batch and Flex paid pricing is $0.375 per million input tokens and $1.875 per million output tokens, with cached input at $0.0375 per million. Starting January 1, 2027, those token rates double."),
        ("Is Gemini 3.7 Flash still supported after Gemini 3.8 Flash?", "No longer as an independent endpoint: Google deprecated Gemini 3.7 Flash on October 8, 2026. Requests now route to Gemini 3.8 Flash. Migrate the model ID and retest your integration."),
        ("Is Gemini 3.7 Flash better than Gemini 3.6 Flash?", "Google reported clear launch-time gains for 3.7 Flash over 3.6 Flash, including FrontierCode 1.1 Main 43.6% vs 34.4%, DeepSWE v1.1 65.3% vs 49.0%, GDP.pdf 34.0% vs 22.0%, AutomationBench 30.4% vs 17.0%, and WebDev Arena Elo 1588 vs 1538."),
        ("Does Gemini 3.7 Flash have a published knowledge cutoff?", "The official Gemini 3.7 Flash model page does not publish a knowledge cutoff, so SXF leaves it unknown rather than inferring one."),
    ]
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "@id": BASE_URL + "/models/gemini-3-7-flash/#article",
                "headline": "Gemini 3.7 Flash — Pricing, 1M Context, Benchmarks & API",
                "description": "Gemini 3.7 Flash reference with Google API pricing, 1M context, multimodal inputs, thinking levels, tools, Batch/Flex/Priority inference, benchmarks and 3.8 comparison.",
                "url": BASE_URL + "/models/gemini-3-7-flash/",
                "mainEntityOfPage": BASE_URL + "/models/gemini-3-7-flash/",
                "datePublished": "2026-08-13",
                "dateModified": verified,
                "about": {
                    "@type": "Thing",
                    "name": "Gemini 3.7 Flash",
                    "sameAs": "https://ai.google.dev/gemini-api/docs/models/gemini-3.7-flash",
                },
                "citation": model["official_sources"],
                "isPartOf": {"@id": BASE_URL + "/#website"},
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "@id": BASE_URL + "/models/gemini-3-7-flash/#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": BASE_URL + "/models/"},
                    {"@type": "ListItem", "position": 3, "name": "Gemini 3.7 Flash", "item": BASE_URL + "/models/gemini-3-7-flash/"},
                ],
            },
            {
                "@type": "FAQPage",
                "@id": BASE_URL + "/models/gemini-3-7-flash/#faq",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in faq
                ],
            },
        ],
    }
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq
    )
    return f'''<!doctype html><html lang="en">{page_head(
        "Gemini 3.7 Flash: Pricing, 1M Context, Benchmarks & API | SXF / AI",
        "Gemini 3.7 Flash pricing, 1M context, 64K output, multimodal inputs, thinking levels, tools, benchmarks and Gemini 3.8 comparison.",
        BASE_URL + "/models/gemini-3-7-flash/",
        schema,
    )}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Gemini 3.7 Flash</span></nav>
        <p class="eyebrow">MODEL REFERENCE / GOOGLE</p>
        <h1>Gemini 3.7 Flash<br><span>pricing, benchmarks & API reference.</span></h1>
        <p>Google's former high-speed Flash model for coding, multimodal reasoning and agentic tool use — historical reference; requests now route to Gemini 3.8 Flash.</p>
        <div class="collection-stats">
          <div><strong>1,048,576</strong><span>input context tokens</span></div>
          <div><strong>65,536</strong><span>max output tokens</span></div>
          <div><strong>$0.75 / $3.75</strong><span>intro input / output per 1M</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">QUICK ANSWER</p>
            <h2>Gemini 3.7 Flash at a glance.</h2>
            <p><strong>Gemini 3.7 Flash</strong> is a stable, generally available Gemini 3 model built for production coding, agents and multimodal workflows. It accepts text, images, video, audio and PDFs; supports a 1,048,576-token input window and up to 65,536 output tokens; and exposes low, medium and high thinking levels with <strong>medium as the default</strong>.</p>
            <p>Through December 31, 2026, Google lists Standard paid pricing at <strong>$0.75 input</strong>, <strong>$0.075 cached input</strong> and <strong>$3.75 output</strong> per million tokens. Google has already published the January 1, 2027 rates, so production cost models should account for the scheduled increase.</p>
            <p class="reference-note">Released August 13, 2026 · Model ID <code>gemini-3.7-flash</code> · Stable / GA · Knowledge cutoff not published · Last SXF verification {escape(verified)}</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>gemini-3.7-flash</strong></div>
            <div><span>INPUT LIMIT</span><strong>1,048,576</strong><small>tokens</small></div>
            <div><span>OUTPUT LIMIT</span><strong>65,536</strong><small>tokens</small></div>
            <div><span>THINKING</span><strong>low · medium · high</strong><small>default: medium</small></div>
            <div><span>INPUTS</span><strong>Text · image · video · audio · PDF</strong></div>
            <div><span>LIFECYCLE</span><strong>Stable / GA</strong></div>
          </div>
        </div>

        <section class="model-deep-section" aria-labelledby="gemini37-navigation">
          <div class="model-section-head"><p class="eyebrow">ON THIS PAGE</p><h2 id="gemini37-navigation">Gemini 3.7 Flash reference map.</h2><p>Jump directly to pricing, capabilities, benchmarks or the model-choice decision.</p></div>
          <div class="model-related-links">
            <a href="#pricing"><span>ECONOMICS</span><strong>Pricing & caching</strong><b>↓</b></a>
            <a href="#api"><span>DEVELOPERS</span><strong>Tools & API capabilities</strong><b>↓</b></a>
            <a href="#benchmarks"><span>EVALUATION</span><strong>Google-reported benchmarks</strong><b>↓</b></a>
            <a href="#gemini-3-8"><span>MODEL CHOICE</span><strong>3.7 vs 3.8 Flash</strong><b>↓</b></a>
            <a href="#faq"><span>ANSWERS</span><strong>Gemini 3.7 Flash FAQ</strong><b>↓</b></a>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">POSITIONING</p>
            <h2>A Flash model optimized for useful production throughput.</h2>
            <p>Google launched Gemini 3.7 Flash as its most intelligent workhorse model at the time, emphasizing coding, agentic workflows, software engineering, knowledge work and web development. The model is designed to combine broad multimodal input with a large context window and a tool stack that can search, execute code, call functions and work with files.</p>
            <p>At launch, 3.7 was an efficiency-oriented Flash option. Google deprecated it on October 8, 2026 and automatically routes requests to 3.8 Flash. The earlier specification and pricing tables remain useful for historical comparisons, not for choosing an independently served 3.7 deployment.</p>
          </div>
          <aside class="model-side-note">
            <span>CURRENT STATUS</span>
            <strong>Deprecated; API calls route to 3.8 Flash.</strong>
            <p>Google AI Studio no longer offers 3.7 Flash as a selectable model. Update API clients to gemini-3.8-flash and validate migration requirements.</p>
          </aside>
        </section>

        <section class="model-deep-section" id="pricing">
          <div class="model-section-head"><p class="eyebrow">API PRICING</p><h2>Original Gemini 3.7 Flash pricing reference and scheduled rates.</h2><p>Google's introductory rates expire December 31, 2026. The scheduled January 2027 price should be visible in any long-lived production cost model.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Standard paid tier</th><th>Through Dec 31, 2026</th><th>From Jan 1, 2027</th></tr></thead>
            <tbody>
              <tr><th scope="row">Input / 1M tokens</th><td><strong>$0.75</strong></td><td>$1.50</td></tr>
              <tr><th scope="row">Output / 1M tokens</th><td><strong>$3.75</strong></td><td>$7.50</td></tr>
              <tr><th scope="row">Cached input / 1M tokens</th><td><strong>$0.075</strong></td><td>$0.15</td></tr>
              <tr><th scope="row">Cache storage / 1M tokens / hour</th><td><strong>$0.50</strong></td><td>$1.00</td></tr>
            </tbody>
          </table></div>
          <p class="reference-note">Google states that output pricing includes thinking tokens. Free-tier availability is separate from the paid rates above.</p>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">BATCH, FLEX & PRIORITY</p><h2>Choose a serving tier around latency and cost.</h2><p>Gemini 3.7 Flash supports Batch API, Flex inference and Priority inference. The tradeoff is explicit: lower-cost asynchronous/flexible processing versus a premium for priority serving.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Paid tier through Dec 31, 2026</th><th>Input / 1M</th><th>Cached / 1M</th><th>Output / 1M</th></tr></thead>
            <tbody>
              <tr><th scope="row">Standard</th><td>$0.75</td><td>$0.075</td><td>$3.75</td></tr>
              <tr><th scope="row">Batch</th><td><strong>$0.375</strong></td><td>$0.0375</td><td><strong>$1.875</strong></td></tr>
              <tr><th scope="row">Flex</th><td><strong>$0.375</strong></td><td>$0.0375</td><td><strong>$1.875</strong></td></tr>
              <tr><th scope="row">Priority</th><td>$1.35</td><td>$0.135</td><td>$6.75</td></tr>
            </tbody>
          </table></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>Batch/Flex:</strong> roughly half the Standard token price during the introductory period, useful when immediate latency is not the primary requirement.</p></div>
            <div><span>02</span><p><strong>Priority:</strong> a premium serving option for workloads where faster or more predictable processing is worth higher token cost.</p></div>
            <div><span>03</span><p><strong>Search and Maps grounding:</strong> Google documents 5,000 free monthly requests shared across Gemini 3.x models, then $14 per 1,000 applicable search queries/prompts on the paid tier.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">COST EXAMPLES</p><h2>Historical cost examples at published Standard rates.</h2></div>
          <div class="model-decision-grid">
            <article><span>10K IN + 2K OUT</span><h3>$0.015</h3><p>10K input is $0.0075 and 2K output is $0.0075.</p></article>
            <article><span>100K IN + 10K OUT</span><h3>$0.1125</h3><p>100K input is $0.075 and 10K output is $0.0375.</p></article>
            <article><span>80K CACHED + 20K NEW + 10K OUT</span><h3>$0.0585</h3><p>20K new input is $0.015, 80K cached input is $0.006, and 10K output is $0.0375.</p></article>
            <article><span>BATCH: 1M IN + 100K OUT</span><h3>$0.5625</h3><p>At the introductory Batch rates, 1M input is $0.375 and 100K output is $0.1875.</p></article>
          </div>
        </section>

        <section class="model-deep-section" id="api">
          <div class="model-section-head"><p class="eyebrow">API & CAPABILITIES</p><h2>A broad multimodal and tool-use surface.</h2><p>Google's official model page exposes a unusually wide set of production capabilities for a high-throughput Flash model.</p></div>
          <div class="model-api-grid">
            <div><span>FUNCTION CALLING</span><strong>Supported</strong><p>Connect Gemini to application functions and external actions.</p></div>
            <div><span>STRUCTURED OUTPUTS</span><strong>Supported</strong><p>Constrain results into machine-readable structures for downstream systems.</p></div>
            <div><span>CODE EXECUTION</span><strong>Supported</strong><p>Use Google-provided code execution for computational and verification tasks.</p></div>
            <div><span>COMPUTER USE</span><strong>Preview</strong><p>Google lists computer use as available in preview.</p></div>
            <div><span>FILE SEARCH</span><strong>Supported</strong><p>Useful for retrieval and document-heavy workflows.</p></div>
            <div><span>GOOGLE SEARCH</span><strong>Grounding supported</strong><p>Ground responses with current Google Search information when the workflow requires it.</p></div>
            <div><span>GOOGLE MAPS</span><strong>Grounding supported</strong><p>Use Maps grounding for location-aware information workflows.</p></div>
            <div><span>URL CONTEXT</span><strong>Supported</strong><p>Supply web resources as context without reducing the workflow to plain copied text.</p></div>
            <div><span>CONTEXT CACHING</span><strong>Supported</strong><p>Reuse stable large prefixes to reduce repeated input-token economics.</p></div>
            <div><span>LIVE API</span><strong>Not supported</strong><p>The model page currently marks Live API as unsupported.</p></div>
            <div><span>IMAGE GENERATION</span><strong>Not supported</strong><p>Gemini 3.7 Flash understands images but is not an image-generation model.</p></div>
            <div><span>AUDIO GENERATION</span><strong>Not supported</strong><p>Audio is accepted as input; native audio generation is not supported.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">MULTIMODAL INPUT</p><h2>One model for text, images, video, audio and PDFs.</h2></div>
          <div class="model-decision-grid">
            <article><span>IMAGES</span><h3>Vision and design workflows</h3><p>Use screenshots, UI mocks, diagrams or visual evidence alongside text. Google specifically highlights stronger design adherence and web-development work.</p></article>
            <article><span>VIDEO</span><h3>Long-form visual understanding</h3><p>Video input plus a 1M-token context window supports workflows that need temporal visual context rather than single-frame inspection.</p></article>
            <article><span>AUDIO</span><h3>Audio understanding</h3><p>Audio can be supplied as input and combined with other modalities in the same reasoning workflow.</p></article>
            <article><span>PDF</span><h3>Knowledge-dense documents</h3><p>Google reports strong gains on GDP.pdf, making complex document understanding one of the clearest launch-time improvements over 3.6 Flash.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">THINKING LEVELS</p><h2>Use reasoning effort as a latency and quality control.</h2></div>
          <div class="model-decision-grid">
            <article><span>LOW</span><h3>Latency-critical work</h3><p>Google recommends low for real-time chat, incident-response pipelines, drafts and fast analysis where time-to-answer matters most.</p></article>
            <article><span>MEDIUM</span><h3>Default for most tasks</h3><p>Medium is the documented default and Google's recommended balance for complex code and agentic workflows.</p></article>
            <article><span>HIGH</span><h3>Difficult reasoning and tools</h3><p>High gives the model more room for difficult code, math, planning and tool calls, with higher token consumption and cost.</p></article>
          </div>
          <p class="reference-note"><code>minimal</code> is not supported on Gemini 3.7 Flash and returns an error.</p>
        </section>

        <section class="model-deep-section" id="benchmarks">
          <div class="model-section-head"><p class="eyebrow">GOOGLE-REPORTED BENCHMARKS</p><h2>Where 3.7 Flash improved over 3.6 Flash.</h2><p>These are launch-time figures reported by Google, not independent SXF evaluations. They are useful for understanding the release target and should be followed by workload-specific testing.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Evaluation</th><th>Gemini 3.7 Flash</th><th>Gemini 3.6 Flash</th><th>Change</th></tr></thead>
            <tbody>
              <tr><th scope="row">FrontierCode 1.1 Main</th><td><strong>43.6%</strong></td><td>34.4%</td><td>+9.2 pts</td></tr>
              <tr><th scope="row">DeepSWE v1.1</th><td><strong>65.3%</strong></td><td>49.0%</td><td>+16.3 pts</td></tr>
              <tr><th scope="row">WebDev Arena</th><td><strong>1588 Elo</strong></td><td>1538 Elo</td><td>+50 Elo</td></tr>
              <tr><th scope="row">GDP.pdf</th><td><strong>34.0%</strong></td><td>22.0%</td><td>+12.0 pts</td></tr>
              <tr><th scope="row">AutomationBench</th><td><strong>30.4%</strong></td><td>17.0%</td><td>+13.4 pts</td></tr>
            </tbody>
          </table></div>
          <p class="reference-note">Google attributes the gains to better debugging and issue resolution, higher first-pass code accuracy, stronger design adherence, improved complex-document reasoning and more reliable enterprise workflow automation.</p>
        </section>

        <section class="model-deep-section" id="gemini-3-8">
          <div class="model-section-head"><p class="eyebrow">GEMINI 3.7 FLASH VS 3.8 FLASH</p><h2>3.7 vs 3.8: historical comparison and migration.</h2><p>At launch Google positioned Gemini 3.8 Flash for long-horizon software engineering and complex agents. Its predecessor 3.7 was deprecated on October 8 and now routes to 3.8.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Attribute</th><th>Gemini 3.7 Flash</th><th>Gemini 3.8 Flash</th></tr></thead>
            <tbody>
              <tr><th scope="row">Lifecycle</th><td>Deprecated / routes to 3.8</td><td>Stable / newer generation</td></tr>
              <tr><th scope="row">Context</th><td>1,048,576</td><td>1M class</td></tr>
              <tr><th scope="row">Max output</th><td>65,536</td><td>64K class</td></tr>
              <tr><th scope="row">Thinking</th><td>low · medium · high</td><td>low · medium · high</td></tr>
              <tr><th scope="row">Intro Standard input / output</th><td>$0.75 / $3.75</td><td>$0.75 / $3.75</td></tr>
              <tr><th scope="row">Best fit</th><td>Efficiency-first coding, multimodal and agentic work</td><td>Long-horizon engineering and autonomous agents</td></tr>
            </tbody>
          </table></div>
          <div class="model-split">
            <div><p>Because the introductory headline pricing is the same, the model-choice question is mostly about token behavior and task difficulty. Google notes that 3.8 can deliberately use more tokens on long-running complex goals as it takes smaller reasoning steps, calls tools iteratively and verifies its work.</p><p>Test the actual 3.8 endpoint and measure cost per accepted task. Do not use the historical 3.7 benchmark as a measurement of today's routed requests.</p></div>
            <aside class="model-side-note"><span>DECISION</span><strong>Benchmark both on cost per successful task.</strong><p>Same headline token price does not guarantee the same total request cost if one model uses materially more reasoning and tool iterations.</p></aside>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">BEST-FIT WORKLOADS</p><h2>Original Gemini 3.7 Flash release workloads.</h2></div>
          <div class="model-decision-grid">
            <article><span>CODING</span><h3>Debugging, issue resolution and production code</h3><p>Google's launch evidence centers on stronger first-pass code quality and real-world software engineering improvements.</p></article>
            <article><span>WEB & UI</span><h3>Design adherence from visual references</h3><p>The model was specifically highlighted for turning screenshots, images and design systems into more functional web applications with fewer prompts.</p></article>
            <article><span>AGENTS</span><h3>Multi-step tool workflows</h3><p>Broad tool support plus configurable thinking makes 3.7 useful where an agent needs to search, execute, call functions and recover from roadblocks.</p></article>
            <article><span>DOCUMENTS</span><h3>PDF-heavy professional knowledge work</h3><p>Large context, native PDF input and stronger GDP.pdf results support finance, law, research and other document-dense workflows.</p></article>
            <article><span>ENTERPRISE AUTOMATION</span><h3>Business workflow execution</h3><p>Google reports a large AutomationBench gain over 3.6 Flash, targeting more reliable real-world workflow completion.</p></article>
            <article><span>MULTIMODAL</span><h3>Mixed image, video, audio and text context</h3><p>Use one reasoning model when the working set crosses modality boundaries instead of building separate preprocessing paths for every input type.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">MIGRATION NOTES</p><h2>Gemini 3.x API differences can break older integrations.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>Use <code>thinking_level</code>, not <code>thinking_budget</code>.</strong> Supported values for 3.7 Flash are low, medium and high.</p></div>
            <div><span>02</span><p><strong>Remove deprecated sampling parameters.</strong> Google's migration guide tells developers to remove <code>temperature</code>, <code>top_p</code> and <code>top_k</code> for the relevant Gemini 3 migration path.</p></div>
            <div><span>03</span><p><strong><code>candidate_count</code> is unsupported.</strong> Google also documents prefilled model turns as incompatible with the newer Gemini 3 API behavior.</p></div>
            <div><span>04</span><p><strong>Preserve thought signatures and function-call matching.</strong> Agent loops should follow Gemini 3.x turn-validation requirements rather than assuming Gemini 2.x behavior.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to know before standardizing on 3.7 Flash.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>3.8 Flash is newer.</strong> For new long-horizon agent systems, include 3.8 in the evaluation instead of assuming 3.7 is still the best Flash generation.</p></div>
            <div><span>02</span><p><strong>Pricing changes January 1, 2027.</strong> The introductory Standard, Batch, Flex and Priority token rates should not be treated as permanent.</p></div>
            <div><span>03</span><p><strong>Thinking tokens are billed as output.</strong> Higher reasoning effort can improve hard tasks while increasing both latency and spend.</p></div>
            <div><span>04</span><p><strong>No published knowledge cutoff.</strong> SXF intentionally leaves this field unknown rather than inventing a date.</p></div>
            <div><span>05</span><p><strong>Live API and generation modalities are separate.</strong> The model accepts audio/video/image input, but Google does not list Live API, image generation or audio generation as supported.</p></div>
          </div>
        </section>

        <section class="model-deep-section" id="faq">
          <div class="model-section-head"><p class="eyebrow">FAQ</p><h2>Gemini 3.7 Flash questions, answered.</h2></div>
          <div class="model-faq">{faq_html}</div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL SOURCES</p><h2>Primary-source verification.</h2><p>Specifications, pricing, launch benchmarks, migration behavior and successor status are tied to Google's official Gemini API documentation and Google launch material.</p></div>
          <div class="model-sources">{sources}</div>
        </section>
      </section>
      {model_change_watch_html(["gemini-3.7-flash"], "Gemini 3.7 Flash: what changed.")}
      {model_history_html(["gemini-3.7-flash"], "Gemini 3.7 Flash verified history.")}
    </main>{page_footer()}</body></html>'''


def gpt_61_sol_reference_html():
    model = model_catalog_entry("gpt-6.1-sol")
    price = active_standard_price("gpt-6.1-sol")
    verified = model["provenance"]["verified_at"]
    long_context = model.get("pricing", {}).get("long_context", {})
    threshold = int(long_context.get("threshold_input_tokens", 272000))
    multipliers = long_context.get("multipliers", {})
    long_input = float(price["input"]) * float(multipliers.get("input", 2))
    long_cached = float(price["cached_input"]) * float(multipliers.get("cached_input", 2))
    long_output = float(price["output"]) * float(multipliers.get("output", 1.5))
    cache_write = price.get("cache_write")
    long_cache_write = (float(cache_write) * float(multipliers.get("cache_write", 2))) if cache_write is not None else None
    sources = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(urlparse(url).netloc + urlparse(url).path)}</span><b>↗</b></a>'
        for url in model["official_sources"]
    )
    faq = [
        ("What is GPT-6.1 Sol?", "GPT-6.1 Sol is OpenAI's September 2026 near-Astra model for complex coding, computer use, agentic workflows and professional knowledge work at materially lower cost than GPT-6 Astra."),
        ("What is the GPT-6.1 Sol context window?", "OpenAI documents a 1,050,000-token context window for GPT-6.1 Sol, with up to 128,000 output tokens."),
        ("How much does GPT-6.1 Sol cost?", "At standard context lengths, GPT-6.1 Sol is priced at $2 per million input tokens, $0.10 per million cached input tokens and $10 per million output tokens. Prompts above 272,000 input tokens use higher rates across the full request."),
        ("What happens above 272K input tokens?", "OpenAI documents long-context multipliers above 272,000 input tokens: input, cached input and cache write double, while output is billed at 1.5x the standard rate. The higher pricing applies to the full request."),
        ("Does GPT-6.1 Sol support reasoning controls?", "Yes. OpenAI documents low, medium, high, xhigh and max reasoning effort levels, with medium as the default."),
        ("Does GPT-6.1 Sol support images?", "Yes. GPT-6.1 Sol accepts text and image input and produces text output."),
        ("Can GPT-6.1 Sol call tools?", "Yes, but OpenAI documents tool calling for GPT-6.1 Sol through the Responses API. Chat Completions is supported without tool calling."),
        ("What is the GPT-6.1 Sol maximum output?", "OpenAI documents a maximum output of 128,000 tokens."),
        ("What is the GPT-6.1 Sol knowledge cutoff?", "OpenAI documents a knowledge cutoff of April 30, 2026."),
        ("Is GPT-6.1 Sol cheaper than GPT-6 Astra?", "Yes. SXF's verified OpenAI catalog lists GPT-6.1 Sol at $2 input and $10 output per million tokens versus $10 input and $50 output for GPT-6 Astra at standard context lengths."),
        ("When should I use GPT-6.1 Sol instead of Astra?", "Use GPT-6.1 Sol when you want near-frontier reasoning, coding, computer-use and agent performance but Astra's higher token cost is difficult to justify. Use your own evaluations to decide whether Astra's incremental quality is worth the premium."),
        ("Does GPT-6.1 Sol support EU data residency?", "OpenAI documents US and EU data residency for GPT-6.1 Sol. Its Fast mode is not available with EU data residency."),
    ]
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "@id": BASE_URL + "/models/gpt-6-1-sol/#article",
                "headline": "GPT-6.1 Sol — Pricing, 1.05M Context, API & Specs",
                "description": "GPT-6.1 Sol reference with OpenAI API pricing, 1.05M context, 128K output, reasoning levels, long-context pricing, tool calling, availability and comparisons.",
                "url": BASE_URL + "/models/gpt-6-1-sol/",
                "mainEntityOfPage": BASE_URL + "/models/gpt-6-1-sol/",
                "datePublished": "2026-09-29",
                "dateModified": verified,
                "about": {
                    "@type": "Thing",
                    "name": "GPT-6.1 Sol",
                    "sameAs": "https://developers.openai.com/api/docs/models/gpt-6.1-sol",
                },
                "citation": model["official_sources"],
                "isPartOf": {"@id": BASE_URL + "/#website"},
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "@id": BASE_URL + "/models/gpt-6-1-sol/#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": BASE_URL + "/models/"},
                    {"@type": "ListItem", "position": 3, "name": "GPT-6.1 Sol", "item": BASE_URL + "/models/gpt-6-1-sol/"},
                ],
            },
            {
                "@type": "FAQPage",
                "@id": BASE_URL + "/models/gpt-6-1-sol/#faq",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in faq
                ],
            },
        ],
    }
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq
    )
    return f'''<!doctype html><html lang="en">{page_head(
        "GPT-6.1 Sol: Pricing, 1.05M Context, API & Specs | SXF / AI",
        "GPT-6.1 Sol API pricing, 1.05M context window, 128K output, reasoning levels, long-context rates, tool calling and verified OpenAI sources.",
        BASE_URL + "/models/gpt-6-1-sol/",
        schema,
    )}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>GPT-6.1 Sol</span></nav>
        <p class="eyebrow">MODEL REFERENCE / OPENAI</p>
        <h1>GPT-6.1 Sol<br><span>pricing, context & API reference.</span></h1>
        <p>OpenAI's near-Astra GPT-6 tier for complex coding, computer use, agentic workflows and professional knowledge work — verified against primary OpenAI sources.</p>
        <div class="collection-stats">
          <div><strong>1,050,000</strong><span>context tokens</span></div>
          <div><strong>128,000</strong><span>max output tokens</span></div>
          <div><strong>$2 / $10</strong><span>input / output per 1M</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">QUICK ANSWER</p>
            <h2>GPT-6.1 Sol at a glance.</h2>
            <p><strong>GPT-6.1 Sol</strong> is OpenAI's newer Sol-tier model, released September 29, 2026. It targets difficult coding, computer-use, agentic and professional tasks while sitting below Astra on price. It accepts text and images, supports configurable reasoning, has a 1.05M-token context window and can return up to 128K output tokens.</p>
            <p>At standard context lengths, OpenAI lists {escape(catalog_price_label(price["input"]))} input, {escape(catalog_price_label(price["cached_input"]))} cached input and {escape(catalog_price_label(price["output"]))} output per million tokens. Long-context pricing begins only once total input exceeds {threshold:,} tokens.</p>
            <p class="reference-note">Released September 29, 2026 · Model ID <code>gpt-6.1-sol</code> · Knowledge cutoff April 30, 2026 · Last SXF verification {escape(verified)}</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>gpt-6.1-sol</strong></div>
            <div><span>CONTEXT WINDOW</span><strong>1,050,000</strong><small>tokens</small></div>
            <div><span>MAX OUTPUT</span><strong>128,000</strong><small>tokens</small></div>
            <div><span>KNOWLEDGE CUTOFF</span><strong>2026-04-30</strong></div>
            <div><span>REASONING</span><strong>low · medium · high · xhigh · max</strong><small>default: medium</small></div>
            <div><span>MODALITIES</span><strong>Text + image → text</strong></div>
          </div>
        </div>

        <section class="model-deep-section" aria-labelledby="gpt61-navigation">
          <div class="model-section-head"><p class="eyebrow">ON THIS PAGE</p><h2 id="gpt61-navigation">GPT-6.1 Sol reference map.</h2><p>Jump directly to the specification or decision you need.</p></div>
          <div class="model-related-links">
            <a href="#pricing"><span>ECONOMICS</span><strong>Pricing & long context</strong><b>↓</b></a>
            <a href="#api"><span>DEVELOPERS</span><strong>API, tools & reasoning</strong><b>↓</b></a>
            <a href="#sol-vs-astra"><span>MODEL CHOICE</span><strong>Sol vs Astra</strong><b>↓</b></a>
            <a href="#use-cases"><span>WORKLOADS</span><strong>Best-fit use cases</strong><b>↓</b></a>
            <a href="#faq"><span>ANSWERS</span><strong>GPT-6.1 Sol FAQ</strong><b>↓</b></a>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">POSITIONING</p>
            <h2>Near-Astra capability at a much lower token price.</h2>
            <p>OpenAI positions GPT-6.1 Sol for demanding coding, computer-use and professional work where a high-end model is justified but Astra's price is not. In SXF's verified catalog, Sol's standard input and output rates are one-fifth of GPT-6 Astra's headline rates.</p>
            <p>That makes Sol especially interesting for agent loops that may consume many tool calls, retries or long contexts. The correct comparison is not only raw quality: it is quality per successful task, latency, reasoning effort and total token consumption.</p>
          </div>
          <aside class="model-side-note">
            <span>BEST DEFAULT</span>
            <strong>Evaluate Sol first when Astra is too expensive.</strong>
            <p>Move to Astra only when your own workload shows that the incremental quality or reliability justifies the price premium.</p>
            <a href="/models/gpt-6-astra/">Open GPT-6 Astra ↗</a>
          </aside>
        </section>

        <section class="model-deep-section" id="pricing">
          <div class="model-section-head"><p class="eyebrow">API PRICING</p><h2>GPT-6.1 Sol pricing, including long-context rates.</h2><p>OpenAI documents a pricing threshold above {threshold:,} input tokens. Once crossed, the higher multipliers apply across the full request.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Prompt size</th><th>Input / 1M</th><th>Cached input / 1M</th><th>Cache write / 1M</th><th>Output / 1M</th></tr></thead>
            <tbody>
              <tr><th scope="row">Up to {threshold:,} input tokens</th><td>{escape(catalog_price_label(price["input"]))}</td><td>{escape(catalog_price_label(price["cached_input"]))}</td><td>{escape(catalog_price_label(cache_write) if cache_write is not None else "—")}</td><td>{escape(catalog_price_label(price["output"]))}</td></tr>
              <tr><th scope="row">Above {threshold:,} input tokens</th><td>{escape(catalog_price_label(long_input))}</td><td>{escape(catalog_price_label(long_cached))}</td><td>{escape(catalog_price_label(long_cache_write) if long_cache_write is not None else "—")}</td><td>{escape(catalog_price_label(long_output))}</td></tr>
            </tbody>
          </table></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>Long-context rule:</strong> input, cached input and cache-write rates double above the threshold, while output moves to 1.5× its standard rate.</p></div>
            <div><span>02</span><p><strong>Applies to the full request:</strong> OpenAI's long-context rule is not a marginal surcharge on only the tokens beyond 272K.</p></div>
            <div><span>03</span><p><strong>Cache economics matter:</strong> standard cached input is only {escape(catalog_price_label(price["cached_input"]))} per million tokens, so stable reusable prefixes can materially reduce large agent-loop costs.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">COST EXAMPLES</p><h2>Example GPT-6.1 Sol request costs.</h2><p>These examples use the verified standard token rates and exclude optional product-specific fees.</p></div>
          <div class="model-decision-grid">
            <article><span>10K IN + 2K OUT</span><h3>$0.04</h3><p>10K input is $0.02 and 2K output is $0.02.</p></article>
            <article><span>100K IN + 10K OUT</span><h3>$0.30</h3><p>100K input is $0.20 and 10K output is $0.10.</p></article>
            <article><span>80K CACHED + 20K NEW + 10K OUT</span><h3>$0.148</h3><p>20K uncached input is $0.04, 80K cached input is $0.008 and 10K output is $0.10.</p></article>
            <article><span>300K IN + 20K OUT</span><h3>$1.50</h3><p>Because input exceeds 272K, 300K input is billed at $4/M ($1.20) and 20K output at $15/M ($0.30).</p></article>
          </div>
        </section>

        <section class="model-deep-section" id="api">
          <div class="model-section-head"><p class="eyebrow">API & CAPABILITIES</p><h2>How GPT-6.1 Sol behaves in production.</h2></div>
          <div class="model-api-grid">
            <div><span>RESPONSES API</span><strong>Primary tool-capable surface</strong><p>OpenAI documents tool calling for GPT-6.1 Sol through the Responses API.</p></div>
            <div><span>CHAT COMPLETIONS</span><strong>Supported without tool calling</strong><p>Use Chat Completions for compatible text/image workflows that do not require tools.</p></div>
            <div><span>REASONING</span><strong>low → max</strong><p>Reasoning effort supports low, medium, high, xhigh and max; medium is the documented default.</p></div>
            <div><span>VISION</span><strong>Text + image input</strong><p>GPT-6.1 Sol accepts image input alongside text and produces text output.</p></div>
            <div><span>LONG CONTEXT</span><strong>1.05M tokens</strong><p>The model supports one of the largest context windows in the current OpenAI catalog.</p></div>
            <div><span>OUTPUT</span><strong>128K tokens</strong><p>OpenAI documents a 128,000-token maximum output.</p></div>
            <div><span>TOOL USE</span><strong>Supported via Responses</strong><p>Useful for coding agents, computer-use loops and other workflows that need external actions.</p></div>
            <div><span>DATA RESIDENCY</span><strong>US + EU</strong><p>OpenAI documents US and EU data residency for this model.</p></div>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">WHY RESPONSES API MATTERS</p>
            <h2>Tool use is not interchangeable across API surfaces.</h2>
            <p>For GPT-6.1 Sol, OpenAI explicitly documents tool calling on the Responses API. Chat Completions remains supported, but without tool calling. That distinction should be visible before a developer starts an integration, because choosing the wrong API surface can force a later migration.</p>
            <p>For new agentic systems, prefer Responses when the workflow will use tools, computer interaction or multi-step orchestration. Keep Chat Completions for simpler compatibility paths where tools are unnecessary.</p>
          </div>
          <aside class="model-side-note">
            <span>DEVELOPER RULE</span>
            <strong>Need tools? Start with Responses API.</strong>
            <p>Do not design a tool-heavy workflow around Chat Completions for this model and assume parity later.</p>
          </aside>
        </section>

        <section class="model-deep-section" id="sol-vs-astra">
          <div class="model-section-head"><p class="eyebrow">GPT-6.1 SOL VS GPT-6 ASTRA</p><h2>Cost is the clearest structural difference.</h2><p>Both models target hard reasoning, coding and agent work, but their standard token economics are very different.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Attribute</th><th>GPT-6.1 Sol</th><th>GPT-6 Astra</th></tr></thead>
            <tbody>
              <tr><th scope="row">Context</th><td>1.05M</td><td>1.05M</td></tr>
              <tr><th scope="row">Max output</th><td>128K</td><td>128K</td></tr>
              <tr><th scope="row">Standard input / 1M</th><td>$2</td><td>$10</td></tr>
              <tr><th scope="row">Standard cached input / 1M</th><td>$0.10</td><td>$1</td></tr>
              <tr><th scope="row">Standard output / 1M</th><td>$10</td><td>$50</td></tr>
              <tr><th scope="row">Positioning</th><td>Near-Astra value tier</td><td>Top GPT-6 frontier tier</td></tr>
            </tbody>
          </table></div>
          <div class="model-related-links">
            <a href="/models/gpt-6-astra/"><span>MODEL REFERENCE</span><strong>Open GPT-6 Astra</strong><b>↗</b></a>
            <a href="/models/gpt-6/"><span>FAMILY</span><strong>Explore GPT-6 models</strong><b>↗</b></a>
            <a href="/compare/"><span>COMPARE</span><strong>Open Compare Engine</strong><b>↗</b></a>
          </div>
        </section>

        <section class="model-deep-section" id="use-cases">
          <div class="model-section-head"><p class="eyebrow">BEST-FIT WORKLOADS</p><h2>Where GPT-6.1 Sol makes the strongest economic case.</h2></div>
          <div class="model-decision-grid">
            <article><span>CODING AGENTS</span><h3>Large codebases and multi-step changes</h3><p>1.05M context, 128K output and tool support make Sol a strong candidate for repository-scale coding and iterative engineering workflows.</p></article>
            <article><span>COMPUTER USE</span><h3>Longer interaction loops</h3><p>OpenAI positions Sol for computer-use workloads where many steps can amplify both latency and token cost.</p></article>
            <article><span>PROFESSIONAL WORK</span><h3>Complex documents and analysis</h3><p>The model targets demanding knowledge work where stronger reasoning is valuable but Astra's price may be difficult to justify at scale.</p></article>
            <article><span>AGENTIC SYSTEMS</span><h3>Tools, retries and orchestration</h3><p>Sol's price profile becomes especially relevant when one user task fans out into multiple model calls or tool interactions.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">REASONING STRATEGY</p><h2>Do not default every request to max reasoning.</h2></div>
          <div class="model-decision-grid">
            <article><span>LOW / MEDIUM</span><h3>Routine production work</h3><p>Start lower for straightforward extraction, transformation or ordinary coding where latency and cost matter.</p></article>
            <article><span>HIGH / XHIGH</span><h3>Difficult multi-step work</h3><p>Increase effort when the workload needs more planning, verification or deep reasoning and the quality gain is measurable.</p></article>
            <article><span>MAX</span><h3>Use selectively</h3><p>Reserve the highest effort for cases where your evaluation shows it materially changes success rate; otherwise it can become an expensive default.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">DATA RESIDENCY & FAST MODE</p><h2>Deployment geography can change your serving options.</h2></div>
          <div class="model-split">
            <div><p>OpenAI documents US and EU data residency for GPT-6.1 Sol. This matters for organizations that need regional processing controls alongside frontier model access.</p><p>OpenAI also documents that Fast mode is not available when EU data residency is required. Teams should therefore test both latency and compliance requirements before assuming the same serving profile is available in every region.</p></div>
            <aside class="model-side-note"><span>EU RESIDENCY</span><strong>Supported.</strong><p>Fast mode: unavailable with EU data residency.</p></aside>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to account for before standardizing on Sol.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>Long context has a price cliff.</strong> Crossing 272K input tokens reprices the full request, so prompt design can matter more than headline context capacity.</p></div>
            <div><span>02</span><p><strong>Tool calling requires Responses API.</strong> Chat Completions support should not be mistaken for feature parity.</p></div>
            <div><span>03</span><p><strong>Max reasoning is not automatically optimal.</strong> Higher effort can increase latency and usage; benchmark the lowest effort that meets your acceptance target.</p></div>
            <div><span>04</span><p><strong>Knowledge cutoff is April 30, 2026.</strong> Later facts need retrieval, tools or supplied context.</p></div>
            <div><span>05</span><p><strong>Astra can still win difficult tasks.</strong> Sol's strongest proposition is value, not a guarantee of equal capability on every workload.</p></div>
          </div>
        </section>

        <section class="model-deep-section" id="faq">
          <div class="model-section-head"><p class="eyebrow">FAQ</p><h2>GPT-6.1 Sol questions, answered.</h2></div>
          <div class="model-faq">{faq_html}</div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL SOURCES</p><h2>Primary-source verification.</h2><p>Core model, pricing, lifecycle, product and safety claims are tied to OpenAI's official documentation and release material.</p></div>
          <div class="model-sources">{sources}</div>
        </section>
      </section>
      {model_change_watch_html(["gpt-6.1-sol"], "GPT-6.1 Sol: what changed.")}
      {model_history_html(["gpt-6.1-sol"], "GPT-6.1 Sol verified history.")}
    </main>{page_footer()}</body></html>'''


def grok_46_reference_html():
    model = model_catalog_entry("grok-4.6")
    price = active_standard_price("grok-4.6")
    verified = model["provenance"]["verified_at"]
    long_context = model.get("pricing", {}).get("long_context", {})
    threshold = int(long_context.get("threshold_input_tokens", 200000))
    multipliers = long_context.get("multipliers", {})
    long_input = float(price["input"]) * float(multipliers.get("input", 2))
    long_cached = float(price["cached_input"]) * float(multipliers.get("cached_input", 2))
    long_output = float(price["output"]) * float(multipliers.get("output", 2))
    sources = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(urlparse(url).netloc + urlparse(url).path)}</span><b>↗</b></a>'
        for url in model["official_sources"]
    )
    faq = [
        ("What is Grok 4.6?", "Grok 4.6 is xAI's frontier reasoning model released on August 12, 2026 for coding, long-running agents, knowledge work and ambitious interactive or visual projects."),
        ("What is the Grok 4.6 context window?", "xAI documents a 500,000-token context window for Grok 4.6, with text and image input and text output."),
        ("How much does Grok 4.6 cost?", "For prompts below 200,000 input tokens, Grok 4.6 costs $2 per million input tokens, $0.50 per million cached input tokens and $6 per million output tokens. At 200,000 input tokens and above, the documented rates are $4, $1 and $12 respectively, and those rates apply to the entire request."),
        ("Does Grok 4.6 support function calling?", "Yes. xAI lists function calling and structured outputs as supported Grok 4.6 capabilities."),
        ("What reasoning levels does Grok 4.6 support?", "Grok 4.6 supports low, medium, high and xhigh reasoning effort. xAI documents high as the default."),
        ("Does Grok 4.6 support images?", "Yes. Grok 4.6 accepts text and image input and returns text output."),
        ("What are the Grok 4.6 API rate limits?", "The xAI model page currently lists 150 requests per second and 50,000,000 tokens per minute for Grok 4.6."),
        ("Does Grok 4.6 support the Batch API?", "No. xAI currently lists Batch API support as not supported for Grok 4.6."),
        ("Is Grok 4.6 better than Grok 4.5?", "xAI reported higher Grok 4.6 scores than Grok 4.5 across every benchmark in its Grok 4.6 launch table, with especially large gains on long-running agentic and coding evaluations."),
        ("Should I use Grok 4.6 or Grok 4.7?", "Grok 4.7 is the newer generation and should usually be evaluated first for new deployments. Grok 4.6 remains available and can still be appropriate for existing integrations, regression-sensitive workloads or cases where your own evaluations favor it."),
    ]
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "@id": BASE_URL + "/models/grok-4-6/#article",
                "headline": "Grok 4.6 — Pricing, 500K Context, Benchmarks & API",
                "description": "Grok 4.6 reference with xAI API pricing, 500K context window, long-context rates, reasoning modes, benchmarks, capabilities, rate limits and verified official sources.",
                "url": BASE_URL + "/models/grok-4-6/",
                "datePublished": "2026-08-12",
                "dateModified": verified,
                "about": {"@type": "Thing", "name": "Grok 4.6"},
                "citation": model["official_sources"],
                "isPartOf": {"@id": BASE_URL + "/#website"},
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": BASE_URL + "/models/"},
                    {"@type": "ListItem", "position": 3, "name": "Grok 4.6", "item": BASE_URL + "/models/grok-4-6/"},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": question,
                        "acceptedAnswer": {"@type": "Answer", "text": answer},
                    }
                    for question, answer in faq
                ],
            },
        ],
    }
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq
    )
    return f'''<!doctype html><html lang="en">{page_head(
        "Grok 4.6: Pricing, 500K Context, Benchmarks & API | SXF / AI",
        "Grok 4.6 API pricing, 500K context window, long-context costs, reasoning modes, benchmarks, function calling, rate limits and capabilities — verified against official xAI sources.",
        BASE_URL + "/models/grok-4-6/",
        schema,
    )}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Grok 4.6</span></nav>
        <p class="eyebrow">MODEL REFERENCE / XAI</p>
        <h1>Grok 4.6<br><span>pricing, benchmarks & API reference.</span></h1>
        <p>xAI frontier reasoning model for coding, long-running agents, knowledge work and ambitious interactive or visual projects — verified against primary xAI sources.</p>
        <div class="collection-stats">
          <div><strong>500,000</strong><span>context tokens</span></div>
          <div><strong>$2 / $6</strong><span>input / output per 1M</span></div>
          <div><strong>{escape(verified)}</strong><span>last verified</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">QUICK ANSWER</p>
            <h2>Grok 4.6 at a glance.</h2>
            <p><strong>Grok 4.6</strong> is xAI's August 2026 frontier model for coding, agentic work and knowledge tasks. It accepts text and images, has a 500K-token context window, supports configurable reasoning, function calling and structured outputs, and has no separately documented text-output cap.</p>
            <p>For short-context API requests, xAI lists {escape(catalog_price_label(price["input"]))} input, {escape(catalog_price_label(price["cached_input"]))} cached input and {escape(catalog_price_label(price["output"]))} output per million tokens. Long-context requests use higher rates once the prompt reaches the documented threshold.</p>
            <p class="reference-note">Released August 12, 2026 · Model ID <code>grok-4.6</code> · Current xAI API model · Last verified {escape(verified)}</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>grok-4.6</strong></div>
            <div><span>CONTEXT WINDOW</span><strong>500,000</strong><small>tokens</small></div>
            <div><span>MAX OUTPUT</span><strong>No separate limit</strong><small>xAI documentation</small></div>
            <div><span>KNOWLEDGE CUTOFF</span><strong>2026-02-01</strong></div>
            <div><span>REASONING</span><strong>low · medium · high · xhigh</strong><small>default: high</small></div>
            <div><span>MODALITIES</span><strong>Text + image → text</strong></div>
          </div>
        </div>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">CURRENT STATUS</p>
            <h2>Grok 4.6 is still available, but Grok 4.7 is newer.</h2>
            <p>Grok 4.6 remains an xAI API model and is still useful for production integrations that already depend on its behavior, pricing or regression profile. For a new deployment, Grok 4.7 is the newer generation and should normally be included in the evaluation set rather than assuming 4.6 is still the best xAI choice.</p>
            <p>That does not make Grok 4.6 obsolete as a reference target: existing applications, benchmark baselines, partner integrations and cost models still need a precise 4.6 record.</p>
          </div>
          <aside class="model-side-note">
            <span>UPGRADE DECISION</span>
            <strong>Starting fresh? Benchmark Grok 4.7 first.</strong>
            <p>Already on 4.6? Compare your own acceptance rate, latency, tool reliability and cost before migrating.</p>
            <a href="/compare/grok-4-7-vs-grok-4-6/">Grok 4.7 vs Grok 4.6 ↗</a>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">API PRICING</p><h2>Grok 4.6 pricing, including long context.</h2><p>xAI uses a second token-rate tier when the request reaches the long-context threshold. The long-context rates apply to the entire request, not only the tokens beyond the threshold.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Prompt size</th><th>Input / 1M</th><th>Cached input / 1M</th><th>Output / 1M</th></tr></thead>
            <tbody>
              <tr><th scope="row">Below {threshold:,} input tokens</th><td>{escape(catalog_price_label(price["input"]))}</td><td>{escape(catalog_price_label(price["cached_input"]))}</td><td>{escape(catalog_price_label(price["output"]))}</td></tr>
              <tr><th scope="row">At / above {threshold:,} input tokens</th><td>{escape(catalog_price_label(long_input))}</td><td>{escape(catalog_price_label(long_cached))}</td><td>{escape(catalog_price_label(long_output))}</td></tr>
            </tbody>
          </table></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>Long-context rule:</strong> once the prompt reaches the threshold, xAI documents the higher token rates for all tokens in that request.</p></div>
            <div><span>02</span><p><strong>US regional endpoint:</strong> xAI currently documents a 10% premium for requests sent to its US regional endpoint.</p></div>
            <div><span>03</span><p><strong>Priority processing:</strong> xAI documents a 2× token-price multiplier when priority processing is selected and the request is served at that tier.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">COST EXAMPLES</p><h2>What a Grok 4.6 request can cost.</h2><p>These examples use the documented global Standard token rates and exclude any regional or priority-processing premium.</p></div>
          <div class="model-decision-grid">
            <article><span>50K IN + 5K OUT</span><h3>$0.13</h3><p>50,000 input tokens cost $0.10 and 5,000 output tokens cost $0.03 at the short-context rate.</p></article>
            <article><span>100K IN + 10K OUT</span><h3>$0.26</h3><p>100,000 input tokens cost $0.20 and 10,000 output tokens cost $0.06.</p></article>
            <article><span>250K IN + 10K OUT</span><h3>$1.12</h3><p>The prompt is in the long-context tier, so 250,000 input tokens cost $1.00 and 10,000 output tokens cost $0.12.</p></article>
            <article><span>CACHED INPUT</span><h3>$0.50 / 1M</h3><p>Below the long-context threshold, cached input is one quarter of the normal input-token rate.</p></article>
          </div>
          <p class="reference-note">Examples are arithmetic illustrations, not invoices. Actual spend depends on measured token usage and the service tier or endpoint used.</p>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">API CAPABILITIES</p><h2>What Grok 4.6 supports.</h2></div>
          <div class="model-api-grid">
            <div><span>FUNCTION CALLING</span><strong>Supported</strong><p>Connect the model to external functions, tools and application actions.</p></div>
            <div><span>STRUCTURED OUTPUTS</span><strong>Supported</strong><p>Return responses in constrained, machine-readable structures for production workflows.</p></div>
            <div><span>REASONING</span><strong>low · medium · high · xhigh</strong><p>xAI documents high as the default reasoning effort for Grok 4.6.</p></div>
            <div><span>VISION</span><strong>Text + image input</strong><p>Grok 4.6 can consume images alongside text and produces text output.</p></div>
            <div><span>RATE LIMIT</span><strong>150 requests / second</strong><p>The current xAI model page lists 150 requests per second.</p></div>
            <div><span>THROUGHPUT LIMIT</span><strong>50M tokens / minute</strong><p>The current xAI model page lists 50,000,000 tokens per minute.</p></div>
            <div><span>BATCH API</span><strong>Not supported</strong><p>xAI currently lists Batch API support as unavailable for Grok 4.6.</p></div>
            <div><span>TEXT OUTPUT CAP</span><strong>No separate limit</strong><p>xAI's release notes state that Grok 4.6 has no separate text output limit within the model context.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">WHAT IT IS FOR</p><h2>Where Grok 4.6 is strongest by design.</h2><p>xAI describes 4.6 as a model built especially for long-running agents and more ambitious interactive and visual work.</p></div>
          <div class="model-decision-grid">
            <article><span>CODING AGENTS</span><h3>Work across a codebase</h3><p>Grok 4.6 was trained and evaluated for software-engineering trajectories that span planning, implementation, testing and refinement rather than one-shot code completion.</p></article>
            <article><span>LONG-RUNNING AGENTS</span><h3>Stay with multi-step tasks</h3><p>xAI emphasizes workflows that require sustained progress across many steps, with more self-testing and verification observed on longer trajectories.</p></article>
            <article><span>KNOWLEDGE WORK</span><h3>Research and analyze information</h3><p>The model is positioned for complex research and knowledge tasks where large context, reasoning and tool use need to work together.</p></article>
            <article><span>INTERACTIVE / VISUAL WORK</span><h3>Turn ideas into working projects</h3><p>xAI reports stronger first passes on interactive and visual projects than Grok 4.5, including application structure and visual language.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL BENCHMARKS</p><h2>Grok 4.6 benchmark results reported by xAI.</h2><p>These are xAI's launch-time results, not SXF-run evaluations. Third-party competitor values in the launch table were taken by xAI from developer disclosures or public leaderboards.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Evaluation</th><th>Grok 4.6 High</th><th>Grok 4.5 High</th><th>GPT-5.6 Sol Max</th><th>Fable 5 Max</th></tr></thead>
            <tbody>
              <tr><th scope="row">AA Intelligence Index</th><td><strong>61</strong></td><td>56</td><td>61</td><td>62</td></tr>
              <tr><th scope="row">GDPVal-AA v2</th><td><strong>1753</strong></td><td>1526</td><td>1728</td><td>1741</td></tr>
              <tr><th scope="row">CursorBench v3.2</th><td><strong>69.9%</strong></td><td>66.7%</td><td>67.2%</td><td>70.5%</td></tr>
              <tr><th scope="row">DeepSWE v1.1</th><td><strong>65.9%</strong></td><td>54%</td><td>73%</td><td>70%</td></tr>
              <tr><th scope="row">FrontierCode v1.1 Extended</th><td><strong>61.3%</strong></td><td>56.6%</td><td>60.6%</td><td>63.6%</td></tr>
              <tr><th scope="row">APEX-Agents</th><td><strong>57.5%</strong></td><td>47.1%</td><td>56.7%</td><td>59.2%</td></tr>
              <tr><th scope="row">Terminal-Bench v3.0</th><td><strong>26%</strong></td><td>15.7%</td><td>34.6%</td><td>34.1%</td></tr>
              <tr><th scope="row">APEX-SWE</th><td><strong>56.4%</strong></td><td>53.6%</td><td>—</td><td>58.8%</td></tr>
              <tr><th scope="row">AA-Briefcase</th><td><strong>1577</strong></td><td>1313</td><td>1502</td><td>1574</td></tr>
              <tr><th scope="row">Harvey LAB (Vals)</th><td><strong>15.8%</strong></td><td>12.9%</td><td>2.5%</td><td>11.3%</td></tr>
            </tbody>
          </table></div>
          <p class="reference-note">Do not treat a vendor benchmark table as a substitute for workload-specific evaluation. Use it as evidence of the model's intended capability profile, then test your own tasks.</p>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">GROK 4.6 VS 4.5</p>
            <h2>The 4.6 release targeted longer agentic work.</h2>
            <p>xAI says Grok 4.6 builds on Grok 4.5 with a longer supplemental training run, curated reasoning and engineering data, and additional agentic reinforcement learning. In xAI's launch table, Grok 4.6 scored above Grok 4.5 on every listed evaluation.</p>
            <p>The largest practical distinction is not a headline context-window increase—both generations were positioned for large-context work—but the stronger emphasis on sustained coding, knowledge-work and self-verifying agent trajectories.</p>
          </div>
          <aside class="model-side-note">
            <span>PRICE DIFFERENCE</span>
            <strong>Headline input/output pricing stayed at $2 / $6.</strong>
            <p>Current xAI pricing lists Grok 4.5 cached input at $0.30 per 1M versus $0.50 for Grok 4.6, while both use higher rates at the long-context tier.</p>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">AVAILABILITY</p><h2>Where Grok 4.6 has been made available.</h2></div>
          <div class="model-decision-grid">
            <article><span>XAI API</span><h3>Direct API access</h3><p>The canonical model ID is <code>grok-4.6</code> and xAI continues to list it in its model documentation.</p></article>
            <article><span>GITHUB COPILOT</span><h3>Developer workflow</h3><p>xAI announced Grok 4.6 availability in GitHub Copilot for supported users and organizations.</p></article>
            <article><span>AMAZON BEDROCK</span><h3>Managed enterprise access</h3><p>xAI announced Grok 4.6 as generally available through Amazon Bedrock.</p></article>
            <article><span>MICROSOFT FOUNDRY</span><h3>Enterprise model catalog</h3><p>xAI announced Grok 4.6 on Microsoft Foundry for evaluation and managed deployment workflows.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">DECISION GUIDE</p><h2>When Grok 4.6 still makes sense.</h2></div>
          <div class="model-decision-grid">
            <article><span>USE 4.6</span><h3>Existing production behavior matters</h3><p>Keep 4.6 in the evaluation set when an application is already tuned to its responses, tool behavior or cost profile and migration risk matters.</p></article>
            <article><span>USE 4.6</span><h3>You need a stable benchmark baseline</h3><p>Historical evaluation and regression pipelines may need the exact 4.6 model rather than silently moving to a newer Grok generation.</p></article>
            <article><span>TEST 4.7</span><h3>Building a new high-capability system</h3><p>Grok 4.7 is newer and xAI positions it as more capable for coding and knowledge work. New systems should benchmark it directly.</p></article>
            <article><span>COMPARE</span><h3>Quality, latency and total cost</h3><p>Choose using representative tasks and total workflow economics, not model generation numbers alone.</p><a href="/compare/grok-4-7-vs-grok-4-6/">Open the full comparison ↗</a></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to keep in mind.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>No separate output cap</strong> does not mean infinite generation. Input, reasoning and output still share the model's finite context budget.</p></div>
            <div><span>02</span><p><strong>Long context changes economics:</strong> a request at the threshold moves the entire request to the higher token-rate tier.</p></div>
            <div><span>03</span><p><strong>Vendor benchmarks need context:</strong> xAI's launch scores are useful evidence, but they are not a replacement for task-specific evaluation.</p></div>
            <div><span>04</span><p><strong>4.7 is the successor:</strong> check the newer model before standardizing 4.6 for a new application.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">FAQ</p><h2>Grok 4.6 questions, answered.</h2></div>
          <div class="model-faq">{faq_html}</div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL SOURCES</p><h2>Primary-source verification.</h2><p>SXF separates provider-published facts from interpretation and keeps the model record tied to the underlying evidence.</p></div>
          <div class="model-sources">{sources}</div>
        </section>
      </section>
      {model_change_watch_html(["grok-4.6"], "Grok 4.6: what changed.")}
      {model_history_html(["grok-4.6"], "Grok 4.6 verified history.")}
    </main>{page_footer()}</body></html>'''


def load_source_registry():
    data = json.loads(SOURCE_CONFIG_PATH.read_text(encoding="utf-8"))
    statuses = set(data.get("statuses", []))
    if statuses != SOURCE_STATUSES:
        raise RuntimeError(f"source-config statuses must be {sorted(SOURCE_STATUSES)}")
    sources = data.get("sources")
    if not isinstance(sources, list) or not sources:
        raise RuntimeError("source-config.json must contain a non-empty sources array")

    names = []
    for source in sources:
        name = source.get("name")
        status = source.get("status")
        max_current = source.get("max_current")
        if not name or not isinstance(name, str):
            raise RuntimeError("Every source must have a name")
        if status not in SOURCE_STATUSES:
            raise RuntimeError(f"{name}: invalid source status {status!r}")
        if not isinstance(max_current, int) or max_current < 0:
            raise RuntimeError(f"{name}: max_current must be a non-negative integer")
        if status == "shadow" and max_current != 0:
            raise RuntimeError(f"{name}: shadow sources must have max_current=0")
        if status == "disabled" and max_current != 0:
            raise RuntimeError(f"{name}: disabled sources must have max_current=0")
        quality_gate = source.get("quality_gate")
        if quality_gate not in {None, "seo-signal-v1"}:
            raise RuntimeError(f"{name}: unsupported source quality gate {quality_gate!r}")
        adapter = source.get("adapter")
        if adapter not in {"rss", "pending", "anthropic-sitemap", "meta-blog", "xai-news"}:
            raise RuntimeError(f"{name}: unsupported adapter {adapter!r}")
        if adapter in {"rss", "anthropic-sitemap", "meta-blog", "xai-news"} and not source.get("url"):
            raise RuntimeError(f"{name}: {adapter} adapter requires a URL")
        names.append(name)
    if len(names) != len(set(names)):
        raise RuntimeError("source-config.json contains duplicate source names")
    return data, sources

SOURCE_REGISTRY, SOURCE_CONFIGS = load_source_registry()
SOURCE_LIFECYCLE_VERSION = SOURCE_REGISTRY["version"]
SOURCE_BY_NAME = {config["name"]: config for config in SOURCE_CONFIGS}
SOURCES = [config for config in SOURCE_CONFIGS if config["status"] in {"canary", "live"}]
SOURCE_EXPANSION_VERSION = "sxf-source-expansion-v1"
SOURCE_EXPANSION_NAMES = {"Google Research"}
SOURCE_EXPANSION_MAX_CURRENT_PER_SOURCE = 10
SOURCE_EXPANSION_MAX_CURRENT_TOTAL = 16
GOOGLE_RESEARCH_AI_PATTERN = re.compile(
    r"\bai\b|\bartificial intelligence\b|\bmachine learning\b|\bml\b|"
    r"\blanguage models?\b|\bllms?\b|\bgenerative\b|\btransformers?\b|"
    r"\bneural\b|\bmultimodal\b|\bvision\b|\bspeech\b|\bagents?\b|"
    r"\brobotics?\b|\breinforcement learning\b|\bdiffusion\b|\bembeddings?\b|"
    r"\bdeep learning\b|\bfoundation models?\b|\bgemini\b",
    re.I,
)
MICROSOFT_AI_PATTERN = re.compile(
    r"\bai\b|\bartificial intelligence\b|\bcopilot\b|\bmachine learning\b|"
    r"\blanguage models?\b|\bllms?\b|\bgenerative\b|\bmodels?\b|\bagents?\b|"
    r"\bazure ai\b|\bphi[- ]?\d|\bdeep learning\b",
    re.I,
)
USER_AGENT = "SXF-AI-Radar/1.1 (+https://sxf.si/)"
MAX_ITEMS = 80
MAX_AGE_DAYS = 21
MAX_META_ENRICH_PER_RUN = 8
INITIAL_ARCHIVE_DAYS = 35

def text(node, *names):
    for name in names:
        found = node.find(name)
        if found is not None and found.text:
            return found.text.strip()
    return ""

def clean_title(title):
    return re.sub(r"\s+", " ", title).strip()[:240]

def clean_summary(value):
    if not value:
        return ""
    value = unescape(value)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    # RSS feeds sometimes append publisher boilerplate that adds no editorial value.
    value = re.sub(r"\s*The post .+? appeared first on The GitHub Blog\s*\.?$", "", value, flags=re.I)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:900]

def load_model_pricing_catalog():
    data = json.loads(MODEL_PRICING_PATH.read_text(encoding="utf-8"))
    models = data.get("models")
    if not isinstance(models, list) or not models:
        raise RuntimeError("model-pricing.json must contain a non-empty models array")
    by_id = {}
    for model in models:
        model_id = model.get("model_id")
        if not model_id or model_id in by_id:
            raise RuntimeError(f"Invalid or duplicate model_id in model-pricing.json: {model_id}")
        by_id[model_id] = model
    return data, by_id


MODEL_PRICING_CATALOG, MODEL_PRICING_BY_ID = load_model_pricing_catalog()


def load_model_comparisons():
    data = json.loads(MODEL_COMPARISONS_PATH.read_text(encoding="utf-8"))
    comparisons = data.get("comparisons")
    if not isinstance(comparisons, list) or not comparisons:
        raise RuntimeError("model-comparisons.json must contain a non-empty comparisons array")
    by_slug = {}
    for comparison in comparisons:
        slug = comparison.get("slug")
        if not slug or slug in by_slug:
            raise RuntimeError(f"Invalid or duplicate comparison slug: {slug}")
        by_slug[slug] = comparison
    return data, by_slug


MODEL_COMPARISON_CATALOG, MODEL_COMPARISON_BY_SLUG = load_model_comparisons()


def load_model_evaluations():
    data = json.loads(MODEL_EVALUATIONS_PATH.read_text(encoding="utf-8"))
    benchmarks = data.get("benchmarks")
    observations = data.get("observations")
    if not isinstance(benchmarks, list) or not benchmarks:
        raise RuntimeError("model-evaluations.json must contain benchmarks")
    if not isinstance(observations, list):
        raise RuntimeError("model-evaluations.json must contain observations")
    benchmark_by_id = {}
    for benchmark in benchmarks:
        benchmark_id = benchmark.get("benchmark_id")
        if not benchmark_id or benchmark_id in benchmark_by_id:
            raise RuntimeError(f"Invalid or duplicate benchmark_id: {benchmark_id}")
        benchmark_by_id[benchmark_id] = benchmark
    return data, benchmark_by_id, observations


MODEL_EVALUATION_CATALOG, MODEL_BENCHMARK_BY_ID, MODEL_EVALUATION_OBSERVATIONS = load_model_evaluations()
EVALUATION_SOURCE_AVAILABILITY = MODEL_EVALUATION_CATALOG.get("source_availability", {})


def load_model_history():
    if not MODEL_HISTORY_PATH.exists():
        raise RuntimeError("model-history.json must exist before rendering model intelligence")
    data = json.loads(MODEL_HISTORY_PATH.read_text(encoding="utf-8"))
    if not isinstance(data.get("events"), list) or not isinstance(data.get("state"), dict):
        raise RuntimeError("model-history.json is missing events/state")
    return data


def catalog_model_ids_for_name(name):
    exact = [
        model_id for model_id, model in MODEL_PRICING_BY_ID.items()
        if model.get("model", "").lower() == name.lower()
    ]
    if exact:
        return exact
    if name == "GPT-6.1":
        return ["gpt-6.1-sol"]
    if name == "GPT-6":
        return ["gpt-6-astra", "gpt-6-sol", "gpt-6-luna"]
    if name == "GPT-5.6":
        return ["gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"]
    return []


def model_history_events(model_ids):
    history = load_model_history()
    wanted = set(model_ids)
    return [event for event in history["events"] if event.get("model_id") in wanted]


def compact_token_count(value):
    if value == "unlimited":
        return "No separate limit"
    if value is None:
        return "Not published"
    value = int(value)
    if value >= 1_000_000:
        rendered = f"{value / 1_000_000:.3f}".rstrip("0").rstrip(".")
        return f"{rendered}M tokens"
    if value >= 1_000:
        rendered = f"{value / 1_000:.1f}".rstrip("0").rstrip(".")
        return f"{rendered}K tokens"
    return f"{value:,} tokens"


def percent_delta(before, after):
    if not isinstance(before, (int, float)) or not isinstance(after, (int, float)):
        return None
    if before == 0:
        return None
    return (after - before) / before * 100


def percent_delta_label(before, after):
    delta = percent_delta(before, after)
    if delta is None:
        return ""
    rendered = f"{abs(delta):.1f}".rstrip("0").rstrip(".")
    sign = "+" if delta > 0 else "−" if delta < 0 else "±"
    return f"{sign}{rendered}%"


def pricing_period_from_snapshot(pricing, on_date):
    schedule = pricing.get("standard", []) if isinstance(pricing, dict) else []
    if not schedule:
        return {}
    target = datetime.fromisoformat(on_date).date() if isinstance(on_date, str) else on_date
    observations = [row for row in pricing.get("standard_observations", []) if row["observed_at"] <= target.isoformat()]
    if observations:
        return observation_rates(observations[-1])
    for period in schedule:
        try:
            start = datetime.fromisoformat(period["start"]).date()
            end = datetime.fromisoformat(period["end"]).date() if period.get("end") else None
        except Exception:
            continue
        if target >= start and (end is None or target <= end):
            return period
    return schedule[-1]


def summarize_collection(value):
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or "none"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            label = key.replace("_", " ")
            if isinstance(item, list):
                parts.append(f"{label}: {', '.join(str(x) for x in item)}")
            elif isinstance(item, (str, int, float, bool)):
                parts.append(f"{label}: {item}")
        return " · ".join(parts[:5]) or "configuration"
    if value is None:
        return "not listed"
    return str(value)


def change_delta_items(change, verified_at, native_basis=None):
    field = change.get("field")
    before = change.get("before")
    after = change.get("after")
    items = []

    if field in {"context_window", "max_output"}:
        label = "Context window" if field == "context_window" else "Max output"
        delta = percent_delta_label(before, after)
        items.append({
            "label": label,
            "before": compact_token_count(before),
            "after": compact_token_count(after),
            "delta": delta,
        })
        return items

    if field == "pricing":
        old_period = pricing_period_from_snapshot(before or {}, verified_at)
        new_period = pricing_period_from_snapshot(after or {}, verified_at)
        labels = {
            "input": "Input / MTok",
            "cached_input": "Cached input / MTok",
            "cache_write": "Cache write / MTok",
            "cache_write_5m": "5m cache write / MTok",
            "cache_write_1h": "1h cache write / MTok",
            "cache_write_12h": "12h cache write / MTok",
            "output": "Output / MTok",
        }
        for key, label in labels.items():
            old = old_period.get(key)
            new = new_period.get(key)
            if old is None and new is None:
                continue
            if old == new:
                continue
            items.append({
                "label": label,
                "before": catalog_price_label(old) if old is not None else "—",
                "after": catalog_price_label(new) if new is not None else "—",
                "delta": percent_delta_label(old, new),
            })
        if native_basis:
            dimension = native_basis["dimensions"][0]
            old = old_period.get("rates", {}).get(dimension)
            new = new_period.get("rates", {}).get(dimension)
            if old != new:
                items.append({
                    "label": "Standard rate " + native_basis["display_unit"],
                    "before": catalog_price_label(old) if old is not None else "—",
                    "after": catalog_price_label(new) if new is not None else "—",
                    "delta": percent_delta_label(old, new),
                })
        observations = (after or {}).get("standard_observations", [])
        previous_observations = (before or {}).get("standard_observations", [])
        if observations != previous_observations and observations:
            items.append({"label": "Official price observation (effective date unknown)",
                          "before": previous_observations[-1]["observed_at"] if previous_observations else "Not recorded",
                          "after": observations[-1]["observed_at"], "delta": ""})
        # A billing boundary can change while all Standard token rates remain
        # identical. Show the actual documented condition instead of a
        # misleading unchanged pricing schedule date.
        old_long = (before or {}).get("long_context") or {}
        new_long = (after or {}).get("long_context") or {}
        for key, label in (
            ("condition", "Long-context billing condition"),
            ("threshold_input_tokens", "Long-context input threshold"),
            ("applies_to_entire_request", "Long-context whole-request billing"),
            ("multipliers", "Long-context rate multipliers"),
        ):
            if old_long.get(key) != new_long.get(key):
                items.append({
                    "label": label,
                    "before": summarize_collection(old_long.get(key)),
                    "after": summarize_collection(new_long.get(key)),
                    "delta": "",
                })
        if not items:
            old_schedule = (before or {}).get("standard", [])
            new_schedule = (after or {}).get("standard", [])
            def schedule_label(schedule):
                if not schedule:
                    return "No recorded Standard period"
                return "; ".join(
                    f'{period["start"]} to {period.get("end") or "open-ended"}'
                    for period in schedule
                )
            items.append({
                "label": "Pricing schedule",
                "before": schedule_label(old_schedule),
                "after": schedule_label(new_schedule),
                "delta": "",
            })
        return items

    if field == "knowledge_cutoff":
        return [{"label": "Knowledge cutoff", "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]

    if field == "status":
        return [{"label": "Model status", "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]

    if field == "availability":
        return [{"label": "Availability", "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]

    if field == "modalities":
        return [{"label": "Modalities", "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]

    if field == "reasoning":
        return [{"label": "Reasoning controls", "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]

    if field in {"provider", "family", "model", "aliases"}:
        return [{"label": field.replace("_", " ").title(), "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]

    return [{"label": field.replace("_", " ").title(), "before": summarize_collection(before), "after": summarize_collection(after), "delta": ""}]


def change_event_items(event):
    result = []
    model_id = event.get("model_id")
    native_basis = MODEL_PRICING_BY_ID[model_id]["pricing_basis"] if model_id in ELEVENLABS_LIST_PRICE_IDS else None
    for change in event.get("changes", []):
        for item in change_delta_items(change, event["verified_at"], native_basis):
            result.append({
                **item,
                "change_type": change.get("change_type", "model_change"),
                "source_url": change.get("source_url", ""),
            })
    return result


def change_event_summary(event):
    items = change_event_items(event)
    if not items:
        return "Verified model facts changed."
    chunks = []
    for item in items[:4]:
        text_value = f'{item["label"]}: {item["before"]} → {item["after"]}'
        if item.get("delta"):
            text_value += f' ({item["delta"]})'
        chunks.append(text_value)
    if len(items) > 4:
        chunks.append(f"+{len(items) - 4} more")
    return " · ".join(chunks)


def history_evidence_display_url(source):
    """Resolve moved official evidence links without modifying the historical ledger."""
    return {
        "https://api.bfl.ai/docs": "https://docs.bfl.ai/quick_start/introduction",
        "https://docs.mistral.ai/studio/conversations/reasoning": "https://docs.mistral.ai/inference/conversations/reasoning",
        "https://docs.mistral.ai/studio/knowledge-rag/embeddings/code_embeddings": "https://docs.mistral.ai/inference/embeddings/code-embeddings",
        "https://docs.mistral.ai/models/mistral-large-latest": "https://docs.mistral.ai/models/mistral-large-4-0",
    }.get(source, source)


def model_change_watch_html(model_ids, heading="What changed"):
    history = load_model_history()
    wanted = set(model_ids)
    all_events = [event for event in history["events"] if event.get("model_id") in wanted]
    changes = [event for event in all_events if event.get("type") == "model_changed"]
    baseline_dates = [event["verified_at"] for event in all_events if event.get("type") in {"baseline", "model_added"}]
    baseline = min(baseline_dates) if baseline_dates else history.get("baseline_verified_at", MODEL_PRICING_CATALOG["source_verified"])

    if not changes:
        model_names = [MODEL_PRICING_BY_ID[mid]["model"] for mid in model_ids if mid in MODEL_PRICING_BY_ID]
        names = ", ".join(model_names)
        return f'''<section class="model-change-watch shell" data-what-changed data-change-count="0" data-change-models="{escape(",".join(model_ids), quote=True)}">
          <div class="change-watch-empty"><div><p class="eyebrow">WHAT CHANGED</p><h2>{escape(heading)}</h2><p>No post-baseline factual changes recorded for {escape(names)} since {escape(baseline)}.</p></div>
          <div class="change-watch-status"><span>HISTORICAL BASELINE</span><strong>{escape(baseline)}</strong><small>Original ledger snapshot, not the latest source check. See Last verified above.</small></div></div>
        </section>'''

    cards = []
    for event in reversed(changes[-6:]):
        model = MODEL_PRICING_BY_ID.get(event["model_id"], {})
        items = change_event_items(event)
        item_html = "".join(
            f'''<div class="change-delta" data-change-type="{escape(item["change_type"], quote=True)}">
              <span>{escape(item["label"])}</span>
              <div><del>{escape(item["before"])}</del><b>→</b><ins>{escape(item["after"])}</ins>{f'<em>{escape(item["delta"])}</em>' if item.get("delta") else ""}</div>
            </div>'''
            for item in items
        )
        source = next((item.get("source_url") for item in items if item.get("source_url")), model.get("official_sources", [""])[0])
        cards.append(
            f'''<article class="change-watch-card" data-change-event="{escape(event["event_id"], quote=True)}" data-model-id="{escape(event["model_id"], quote=True)}">
              <div class="change-watch-meta"><span>{escape(model.get("model", event["model_id"]))}</span><time datetime="{escape(event["verified_at"], quote=True)}">{escape(event["verified_at"])}</time></div>
              <div class="change-deltas">{item_html}</div>
              <a href="{escape(history_evidence_display_url(source), quote=True)}" target="_blank" rel="noopener noreferrer">Verify at official source ↗</a>
            </article>'''
        )

    return f'''<section class="model-change-watch shell" data-what-changed data-change-count="{len(changes)}" data-change-models="{escape(",".join(model_ids), quote=True)}">
      <div class="intel-section-head"><div><p class="eyebrow">WHAT CHANGED</p><h2>{escape(heading)}</h2></div><span>{len(changes)} verified change{"s" if len(changes) != 1 else ""} since {escape(baseline)}</span></div>
      <div class="change-watch-grid">{"".join(cards)}</div>
      <div class="change-watch-status"><span>HISTORICAL BASELINE</span><strong>{escape(baseline)}</strong><small>Original ledger snapshot, not the latest source check. See Last verified above.</small></div>
      <div class="compare-live-foot"><span>Only source-backed factual changes enter this view.</span><a href="/data/model-history.json">Open full ledger ↗</a></div>
    </section>'''


def compare_change_watch_html(model_ids):
    names = [MODEL_PRICING_BY_ID[mid]["model"] for mid in model_ids if mid in MODEL_PRICING_BY_ID]
    return model_change_watch_html(model_ids, "Changes affecting this comparison.")


def model_output_label(model):
    value = model.get("max_output")
    if value == "unlimited":
        return "No separate limit"
    if value is None:
        return "Not published"
    return f"{int(value):,}"


def model_reasoning_label(model):
    reasoning = model.get("reasoning")
    if not isinstance(reasoning, dict):
        return "Not published"
    levels = [str(level) for level in reasoning.get("levels", []) if level is not None]
    label = " · ".join(levels) if levels else str(reasoning.get("type") or "Published")
    default = reasoning.get("default")
    if default:
        label += f" · default {default}"
    return label


def catalog_owns_model_route(name):
    for model in MODEL_PRICING_CATALOG["models"]:
        if model.get("model", "").lower() != name.lower():
            continue
        return model.get("page_template") != "family-reference" and model.get("sxf_url") == f"/models/{slugify(name)}/"
    return False


def model_history_html(model_ids, heading="Verified model history"):
    if not model_ids:
        return ""
    history = load_model_history()
    events = [event for event in history["events"] if event.get("model_id") in set(model_ids)]
    if not events:
        return ""

    latest_by_model = {}
    for event in events:
        latest_by_model[event["model_id"]] = event
    selected = list(events[-12:])
    selected_ids = {event["event_id"] for event in selected}
    for event in latest_by_model.values():
        if event["event_id"] not in selected_ids:
            selected.append(event)
    selected.sort(key=lambda event: event["sequence"], reverse=True)

    rows = []
    for event in selected:
        model = MODEL_PRICING_BY_ID.get(event["model_id"], {})
        model_name = model.get("model", event["model_id"])
        if event["type"] in {"baseline", "model_added"}:
            snapshot = event.get("snapshot", {})
            price = (snapshot.get("pricing", {}).get("standard") or [{}])[-1]
            context = snapshot.get("context_window")
            context_label = "context not published" if context is None else f"{int(context):,} context"
            summary = f'Baseline verified: {context_label} · {model_output_label(snapshot)} max output'
            basis = model.get("pricing_basis", {})
            meter = basis.get("meter")
            display_unit = basis.get("display_unit", "")
            if meter == "tokens":
                token_parts = []
                if price.get("input") is not None:
                    token_parts.append(f'{catalog_price_label(price["input"])} input')
                if price.get("cached_input") is not None:
                    token_parts.append(f'{catalog_price_label(price["cached_input"])} cached')
                if price.get("output") is not None:
                    token_parts.append(f'{catalog_price_label(price["output"])} output')
                if token_parts:
                    summary += f' · {" / ".join(token_parts)} {display_unit}'.rstrip()
            else:
                dimensions = basis.get("dimensions", [])
                rates = price.get("rates", {})
                if dimensions and rates.get(dimensions[0]) is not None:
                    summary += f' · {catalog_price_label(rates[dimensions[0]])} {display_unit}'.rstrip()
            source = event.get("evidence", {}).get("model_identity") or model.get("official_sources", [""])[0]
            kind = "BASELINE"
        else:
            changes = event.get("changes", [])
            summary = change_event_summary(event)
            source = changes[0]["source_url"] if changes else model.get("official_sources", [""])[0]
            kind = "CHANGE"

        rows.append(
            f'''<article class="model-history-event" data-history-event="{escape(event["event_id"], quote=True)}" data-model-id="{escape(event["model_id"], quote=True)}">
              <div class="model-history-meta"><span>{kind}</span><time datetime="{escape(event["verified_at"], quote=True)}">{escape(event["verified_at"])}</time></div>
              <h3>{escape(model_name)}</h3><p>{escape(summary)}</p>
              <a href="{escape(history_evidence_display_url(source), quote=True)}" target="_blank" rel="noopener noreferrer">Official evidence ↗</a>
            </article>'''
        )

    chain_head = history.get("chain_head", "")[:12]
    section = f'''<section class="model-history shell" data-model-history data-history-models="{escape(",".join(model_ids), quote=True)}">
      <div class="intel-section-head"><div><p class="eyebrow">VERIFIED CHANGE HISTORY</p><h2>{escape(heading)}</h2></div><a href="/data/model-history.json">Open ledger JSON ↗</a></div>
      <div class="model-history-grid">{"".join(rows)}</div>
      <p class="reference-note">Append-only SXF ledger · {len(events)} verified event{"s" if len(events) != 1 else ""} · chain head {escape(chain_head)}…</p>
    </section>'''

    if len(model_ids) == 1 and (model := MODEL_PRICING_BY_ID.get(model_ids[0])):
        path = ROOT / model["sxf_url"].strip("/") / "index.html"
        if path.is_file():
            published = path.read_text(encoding="utf-8")
            checkpoint = re.search(r"chain head ([a-f0-9]{12})…", published)
            if checkpoint and any(event["event_hash"].startswith(checkpoint[1]) for event in history["events"]):
                # Retain a valid ledger checkpoint when the model's rendered history
                # is identical. Events for other models need not change this page.
                previous = section.replace(f"chain head {chain_head}…", f"chain head {checkpoint[1]}…")
                if previous in published:
                    return previous
    return section


def comparison_price_snapshot(model_id, on_date=None):
    model = model_catalog_entry(model_id)
    if not model_has_official_paid_pricing(model):
        return None
    return catalog_period_for_date(model, on_date)


ELEVENLABS_LIST_PRICE_IDS = {"scribe_v2", "scribe_v2_realtime", "eleven_v4", "eleven_v4_turbo"}


def elevenlabs_list_price(model, on_date=None):
    period = catalog_period_for_date(model, on_date)
    if not period:
        return "Standard rate unavailable for this date"
    basis = model["pricing_basis"]
    rate = period["rates"][basis["dimensions"][0]]
    return f'{catalog_price_label(rate)} {basis["display_unit"]}'


def render_scribe_current_price(page, model_id, *, update_history=False):
    model = model_catalog_entry(model_id)
    marker = "<!-- SXF_SCRIBE_CURRENT_RATE -->"
    if page.count(marker) != 1:
        raise RuntimeError(f"{model_id}: expected one current Scribe rate marker")
    rate = elevenlabs_list_price(model)
    changelog = model["provenance"]["evidence"]["pricing"]
    answer = f"The current base API rate is {rate} on self-serve and Business plans. Enterprise pricing is unchanged."
    fragment = (
        f'<p data-sxf-current-scribe-rate>{escape(answer)} '
        f'<a href="{escape(changelog, quote=True)}">Provider pricing change ↗</a></p>'
    )
    page = page.replace(marker, fragment)
    faq_marker = "<!-- SXF_SCRIBE_CURRENT_RATE_FAQ -->"
    if page.count(faq_marker) != 1:
        raise RuntimeError(f"{model_id}: expected one current Scribe FAQ marker")
    question = f'How much does {model["model"]} currently cost?'
    page = page.replace(faq_marker, f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>')
    schema_pattern = r'<script type="application/ld\+json">(.*?)</script>'
    def add_faq(match):
        schema = json.loads(match[1])
        faq = next(node for node in schema["@graph"] if node["@type"] == "FAQPage")
        faq["mainEntity"].append({
            "@type": "Question", "name": question,
            "acceptedAnswer": {"@type": "Answer", "text": answer},
        })
        return '<script type="application/ld+json">' + json.dumps(
            schema, ensure_ascii=False, separators=(",", ":")
        ).replace("<", r"\u003c") + "</script>"
    page, count = re.subn(schema_pattern, add_faq, page, count=1, flags=re.S)
    if count != 1:
        raise RuntimeError(f"{model_id}: missing authored structured data")
    if update_history:
        for attribute, fragment in (
            ("data-what-changed", model_change_watch_html([model_id], "What changed.")),
            ("data-model-history", model_history_html([model_id])),
        ):
            pattern = rf"<section\b(?=[^>]*\s{attribute}(?:\s|>))[^>]*>.*?</section>"
            page, count = re.subn(pattern, lambda _: fragment, page, flags=re.S)
            if count != 1:
                raise RuntimeError(f"{model_id}: expected one {attribute} module")
    return page


def comparison_price_text(model_id, on_date=None):
    model = model_catalog_entry(model_id)
    if model_id in ELEVENLABS_LIST_PRICE_IDS and on_date is None:
        return elevenlabs_list_price(model)
    price = comparison_price_snapshot(model_id, on_date)
    if price and not {"input", "output"} <= price.keys():
        return "Standard rates under review"
    if not price:
        if model.get("pricing_status") == "official-paid" and not model.get("calculator_eligible"):
            return "media-specific pricing"
        return model_pricing_status(model)
    return f'{catalog_price_label(price["input"])}/{catalog_price_label(price["output"])}'


def compare_live_facts_html(model_ids, video_facts=None):
    verified = MODEL_PRICING_CATALOG["source_verified"]
    cards = []
    for model_id in model_ids:
        model = model_catalog_entry(model_id)
        price = comparison_price_snapshot(model_id)
        evidence = model["provenance"]["evidence"]
        modalities = " + ".join(model.get("modalities", {}).get("input", [])) or "Not published"
        specialist = model.get("pricing_status") == "official-paid" and not model.get("calculator_eligible")
        input_price = catalog_price_label(price["input"]) if price else ("See native rates" if specialist else "Not published")
        cached_price = catalog_price_label(price.get("cached_input")) if price and price.get("cached_input") is not None else "—"
        output_price = catalog_price_label(price["output"]) if price else ("See native rates" if specialist else "Not published")
        pricing_facts = [("Input / MTok", input_price), ("Cached / MTok", cached_price), ("Output / MTok", output_price)]
        if model_id in ELEVENLABS_LIST_PRICE_IDS:
            pricing_facts = [("Standard API rate", elevenlabs_list_price(model))]
        if video_facts:
            video = video_facts[model_id]
            pricing_facts = [("Single-clip duration", video["duration"])]
            if video.get("pricing"):
                pricing_facts.extend(video["pricing"])
            else:
                period = catalog_period_for_date(model)
                pricing_facts.extend((
                    ("Gemini API input / MTok", catalog_price_label(period["input"])),
                    ("Gemini API video output / MTok", catalog_price_label(period["output"])),
                ))
            pricing_facts.append(("API serving model", video["serving_model"]))
        pricing_html = "\n                ".join(
            f'<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>' for label, value in pricing_facts
        )
        cards.append(
            f'''<article class="compare-live-card" data-compare-model="{escape(model_id, quote=True)}"
              data-context="{"unknown" if model.get("context_window") is None else int(model["context_window"])}" data-max-output="{escape(str(model.get("max_output")), quote=True)}"
              data-pricing-status="{escape(model_pricing_status(model), quote=True)}">
              <div class="compare-live-meta"><span>{escape(model["provider"])}</span><small>Verified {escape(model["provenance"]["verified_at"])}</small></div>
              <h3>{escape(model["model"])}</h3>
              <dl>
                <div><dt>Context</dt><dd>{"Not published" if model.get("context_window") is None else format(int(model["context_window"]), ",")}</dd></div>
                <div><dt>Max output</dt><dd>{escape(model_output_label(model))}</dd></div>
                {pricing_html}
                <div><dt>Input types</dt><dd>{escape(modalities)}</dd></div>
              </dl>
              <div class="compare-live-sources"><a href="{escape(evidence["model_identity"], quote=True)}" target="_blank" rel="noopener noreferrer">Specs ↗</a><a href="{escape(evidence["pricing"], quote=True)}" target="_blank" rel="noopener noreferrer">Pricing status ↗</a></div>
            </article>'''
        )
    latest = []
    history = load_model_history()
    for model_id in model_ids:
        model_events = [event for event in history["events"] if event.get("model_id") == model_id]
        if model_events:
            latest.append(model_events[-1])
    latest_verified = max((event["verified_at"] for event in latest), default=verified)
    return f'''<section class="compare-live-facts shell" data-compare-contract data-model-ids="{escape(",".join(model_ids), quote=True)}">
      <div class="intel-section-head"><div><p class="eyebrow">LIVE VERIFIED FACTS</p><h2>Current facts from the SXF model database.</h2></div><span>Catalog {escape(verified)} · History {escape(latest_verified)}</span></div>
      <div class="compare-live-grid">{"".join(cards)}</div>
      <div class="compare-live-foot"><span>Facts are generated from the canonical model catalog, not copied into this comparison.</span><a href="/data/model-pricing.json">Current data ↗</a><a href="/data/model-history.json">Change ledger ↗</a></div>
    </section>'''


def compare_pair_fact_line(model_ids):
    parts = []
    for model_id in model_ids:
        model = model_catalog_entry(model_id)
        context = model.get("context_window")
        context_label = (f"{context / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M") if context is not None else "not published"
        price_text = comparison_price_text(model_id)
        parts.append(f'{model["model"]}: {price_text} · {context_label}')
    return " | ".join(parts)


def compare_workload_cost(model_id, input_tokens=100000, output_tokens=10000, cached_tokens=0):
    model = model_catalog_entry(model_id)
    price = comparison_price_snapshot(model_id)
    if not price or not {"input", "output"} <= price.keys() or (cached_tokens and "cached_input" not in price):
        return None
    return estimate_standard_cost(
        model_id,
        uncached_input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_tokens,
        on_date=None,
    )[0]


def compare_decision_items(model_ids):
    models = [model_catalog_entry(model_id) for model_id in model_ids]
    if len(models) != 2:
        return []
    left, right = models
    items = []

    left_context, right_context = left.get("context_window"), right.get("context_window")
    if left_context is None or right_context is None:
        if left_context is None and right_context is None:
            items.append(("Context capacity", "Neither provider publishes a comparable token-based context limit for this video-generation service."))
        else:
            published = left if left_context is not None else right
            items.append(("Context capacity", f'{published["model"]} publishes a {published["context_window"]:,}-token context; the other model does not publish a comparable context limit.'))
    elif left_context != right_context:
        winner = left if left_context > right_context else right
        loser = right if winner is left else left
        ratio = winner["context_window"] / loser["context_window"]
        items.append(("Context capacity", f'{winner["model"]} publishes the larger context window: {winner["context_window"]:,} vs {loser["context_window"]:,} tokens ({ratio:.1f}×).'))
    else:
        items.append(("Context capacity", f'Both publish a {left_context:,}-token context window.'))

    left_inputs = set(left.get("modalities", {}).get("input", []))
    right_inputs = set(right.get("modalities", {}).get("input", []))
    if left_inputs != right_inputs:
        left_only = sorted(left_inputs - right_inputs)
        right_only = sorted(right_inputs - left_inputs)
        chunks = []
        if left_only:
            chunks.append(f'{left["model"]} additionally lists {", ".join(left_only)}')
        if right_only:
            chunks.append(f'{right["model"]} additionally lists {", ".join(right_only)}')
        items.append(("Input modalities", "; ".join(chunks) + "."))
    else:
        items.append(("Input modalities", f'Both list {", ".join(sorted(left_inputs)) or "no published input modalities"} as input types.'))

    left_cost = compare_workload_cost(left["model_id"])
    right_cost = compare_workload_cost(right["model_id"])
    if left_cost is not None and right_cost is not None:
        today = datetime.now(timezone.utc).date()
        needs_review = []
        for model in models:
            checked = date.fromisoformat(model["provenance"]["verified_at"])
            if checked > today or (today - checked).days >= review_interval(model)[1]:
                needs_review.append(model["model"])
        if needs_review:
            text = (f'Reverification required for {", ".join(needs_review)}. For 100K uncached input + 10K output tokens, '
                    f'the provisional estimates are {catalog_money(left_cost)} and {catalog_money(right_cost)}, respectively. '
                    'No confirmed cost winner.')
        elif abs(left_cost - right_cost) < 1e-12:
            text = f'For 100K uncached input + 10K output tokens, both calculate to {catalog_money(left_cost)} at the catalog verification date.'
        else:
            cheaper = left if left_cost < right_cost else right
            cheaper_cost = min(left_cost, right_cost)
            expensive_cost = max(left_cost, right_cost)
            ratio = expensive_cost / cheaper_cost if cheaper_cost else 0
            text = f'For 100K uncached input + 10K output tokens, {cheaper["model"]} is lower at {catalog_money(cheaper_cost)} vs {catalog_money(expensive_cost)} ({ratio:.1f}× difference).'
        items.append(("Direct token cost", text))
    else:
        unavailable = [model["model"] for model in models if not model_has_official_paid_pricing(model)]
        items.append(("Direct token cost", "These specialist modalities do not have a directly comparable text-token cost. Check model-specific image, video, credit and service-token pricing instead." if any("image-generation" in m.get("capabilities", []) or "video-generation" in m.get("capabilities", []) for m in models) else f'Direct Standard token-cost comparison is unavailable because {", ".join(unavailable)} does not have a calculator-eligible provider-published paid rate in the SXF catalog.'))

    left_output = left.get("max_output")
    right_output = right.get("max_output")
    if left_output != right_output:
        items.append(("Output policy", f'{left["model"]}: {model_output_label(left)}. {right["model"]}: {model_output_label(right)}.'))
    return items


def ensure_catalog_model_histories():
    grouped = {}
    for model_id, model in MODEL_PRICING_BY_ID.items():
        path = model.get("sxf_url", "")
        if not path.startswith("/models/") or path == "/models/pricing/":
            continue
        grouped.setdefault(path, []).append(model_id)

    for url, model_ids in grouped.items():
        target = ROOT / url.strip("/") / "index.html"
        if not target.exists():
            continue
        html = target.read_text(encoding="utf-8")
        if "data-model-history" in html and "data-what-changed" in html:
            continue
        title = " / ".join(MODEL_PRICING_BY_ID[mid]["model"] for mid in model_ids)
        fragment = ""
        if "data-what-changed" not in html:
            fragment += model_change_watch_html(model_ids, f"{title}: what changed.")
        if "data-model-history" not in html:
            fragment += model_history_html(model_ids, f"{title} verified history.")
        html = inject_before_main_end(html, fragment)
        target.write_text(html, encoding="utf-8")


def inject_before_main_end(html, fragment):
    if not fragment:
        return html
    marker = "</main>"
    if marker not in html:
        raise RuntimeError("Could not inject model intelligence block: </main> missing")
    return html.replace(marker, fragment + marker, 1)


def inject_compare_contract(html, model_ids):
    fragment = compare_live_facts_html(model_ids) + comparison_evidence_html(model_ids) + compare_change_watch_html(model_ids)
    hero_end = "</section>"
    hero_start = html.find('<section class="comparison-hero')
    if hero_start < 0:
        raise RuntimeError("Comparison page is missing comparison-hero")
    end = html.find(hero_end, hero_start)
    if end < 0:
        raise RuntimeError("Comparison hero section is not closed")
    end += len(hero_end)
    return html[:end] + fragment + html[end:]


def model_catalog_entry(model_id):
    try:
        return MODEL_PRICING_BY_ID[model_id]
    except KeyError as exc:
        raise KeyError(f"Model is missing from canonical pricing catalog: {model_id}") from exc


def model_pricing_status(model):
    return model.get("pricing_status", "not-published")


def model_has_official_paid_pricing(model):
    return (
        model_pricing_status(model) == "official-paid"
        and model.get("calculator_eligible") is True
        and model.get("pricing_basis", {}).get("meter") == "tokens"
        and bool(model.get("pricing", {}).get("standard"))
    )


def catalog_period_for_date(model, on_date=None):
    """Return the effective Standard period for any pricing meter using inclusive UTC dates.

    The source_verified field is verification metadata, never the billing date.
    Invalid and overlapping schedules raise rather than silently choosing a rate.
    """
    schedule = model.get("pricing", {}).get("standard", [])
    target = datetime.now(timezone.utc).date() if on_date is None else on_date
    if isinstance(target, str):
        target = datetime.fromisoformat(target).date()
    ordered = sorted(schedule, key=lambda period: period["start"])
    previous_end = None
    for index, period in enumerate(ordered):
        start = datetime.fromisoformat(period["start"]).date()
        end = datetime.fromisoformat(period["end"]).date() if period.get("end") else None
        if end is not None and end < start:
            raise RuntimeError(f"Invalid Standard pricing period for {model.get('model_id')}: end before start")
        if index and (previous_end is None or start <= previous_end):
            raise RuntimeError(f"Overlapping Standard pricing periods for {model.get('model_id')}")
        previous_end = end
    for period in ordered:
        start = datetime.fromisoformat(period["start"]).date()
        end = datetime.fromisoformat(period["end"]).date() if period.get("end") else None
        if target >= start and (end is None or target <= end):
            observed = model["pricing"].get("cache_write_12h_observed_at")
            if observed and target.isoformat() < observed:
                period = {k: v for k, v in period.items() if k != "cache_write_12h"}
            return reviewed_standard_period(model, period, target)
    return None


def active_standard_price(model_id, on_date=None):
    model = model_catalog_entry(model_id)
    if not model_has_official_paid_pricing(model):
        raise RuntimeError(
            f"{model_id} is not calculator-eligible: pricing_status={model_pricing_status(model)!r}"
        )
    period = catalog_period_for_date(model, on_date)
    if period is not None:
        return period
    target = datetime.now(timezone.utc).date() if on_date is None else on_date
    if isinstance(target, str):
        target = datetime.fromisoformat(target).date()
    raise RuntimeError(f"No Standard pricing period for {model_id} on {target.isoformat()}")


def effective_standard_price(model_id, input_tokens=0, on_date=None):
    model = model_catalog_entry(model_id)
    rates = dict(active_standard_price(model_id, on_date))
    long_context = model.get("pricing", {}).get("long_context")
    if long_context and (input_tokens > int(long_context["threshold_input_tokens"]) or (input_tokens == int(long_context["threshold_input_tokens"]) and "at or above" in long_context.get("condition", ""))):
        multipliers = long_context["multipliers"]
        for key in ("input", "cached_input", "cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h", "output"):
            if key in rates:
                if key in multipliers and rates[key] is not None:
                    rates[key] *= multipliers[key]
                else:
                    rates.pop(key)
        rates["long_context_applied"] = True
    else:
        rates["long_context_applied"] = False
    return rates


def catalog_price_label(value):
    """Display exact vendor precision (including $4.951), not fixed cents."""
    from decimal import Decimal, ROUND_HALF_UP
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"Invalid Standard price: {value!r}")
    if amount.as_tuple().exponent < -8:
        amount = amount.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
    rendered = format(amount, "f")
    if "." not in rendered:
        rendered += ".00"
    else:
        whole, fraction = rendered.split(".", 1)
        rendered = whole + "." + fraction.ljust(2, "0")
    return "$" + rendered


def catalog_regional_rates(model):
    from regional_pricing import DIMENSIONS, regional_rate_rows

    for scope, regions, band, rates, observed, unit, source in regional_rate_rows(model):
        amounts = " · ".join(f"{DIMENSIONS[key]} {catalog_price_label(value)}" for key, value in rates.items())
        yield f'{scope} ({", ".join(regions)}) · {band} · {observed}', f"{amounts} {unit}", source


def catalog_regional_summary(model):
    snapshot = model.get("pricing", {}).get("regional")
    if not snapshot:
        return None
    rows = list(catalog_regional_rates(model))
    label, price, _ = next((row for row in rows if row[0].startswith("Global (")), rows[0])
    return f"{price} · {label}"


def catalog_tiered_global(model):
    """Return explicitly scoped list-price tiers, never a fictitious flat rate."""
    tiered = model.get("pricing", {}).get("tiered")
    if not tiered or model_pricing_status(model) != "official-paid":
        return None
    scope = next((s for s in tiered["scopes"] if s["scope"] == "Global"), None)
    return (tiered, scope) if scope else None


def catalog_tiered_short_label(model):
    resolved = catalog_tiered_global(model)
    if not resolved:
        return None
    _tiered, global_scope = resolved
    tier = global_scope["tiers"][0]
    boundary = tier.get("max_input_tokens")
    qualifier = f"≤{boundary:,} input/request" if boundary else "all supported input lengths"
    return (
        f'Tiered Global · from {catalog_price_label(tier["input"])} in · '
        f'{catalog_price_label(tier["output"])} out / MTok '
        f'({qualifier}; see documented scopes)'
    )


def catalog_tiered_detail_html(model):
    resolved = catalog_tiered_global(model)
    if not resolved:
        return ""
    tiered, _global_scope = resolved
    rows = []
    for scope in tiered["scopes"]:
        regions = ", ".join(scope["regions"])
        for tier in scope["tiers"]:
            lower, upper = tier["min_input_tokens"], tier["max_input_tokens"]
            tokens = (
                f'{lower:,}–{upper:,} input tokens/request'
                if upper is not None else f'{lower:,}+ input tokens/request (within model limits)'
            )
            cache = "".join(
                f' · {escape(catalog_price_label(tier[key]))} {label}'
                for key, label in (("cached_input", "cache read"), ("cache_write", "30m write"),
                                   ("cache_write_12h", "12h write"), ("cache_write_5m", "5m write"),
                                   ("cache_write_1h", "1h write")) if key in tier
            )
            rows.append(
                f'<div><span>{escape(scope["scope"])} · {escape(regions)} · {escape(tokens)}</span>'
                f'<p>{escape(catalog_price_label(tier["input"]))} input · '
                f'{escape(catalog_price_label(tier["output"]))} output{cache} per 1 million tokens</p></div>'
            )
    return (
        '<section class="model-deep-section"><div class="model-section-head">'
        '<p class="eyebrow">REGIONAL TIERED PRICING</p>'
        '<h2>Published list rates depend on request input length and region.</h2></div>'
        f'<div class="model-caveat-list">{"".join(rows)}</div>'
        f'<p class="reference-note">Official list prices verified {escape(tiered["verified_at"])}; '
        'no historical effective-start date is claimed. Promotion prices are excluded. '
        f'<a href="{escape(tiered["source_url"], quote=True)}" target="_blank" '
        'rel="noopener noreferrer">Official pricing evidence ↗</a></p></section>'
    )


def catalog_reference_variant(variant):
    model = model_catalog_entry(variant["model_id"])
    price = catalog_period_for_date(model) or {}
    cutoff = model.get("knowledge_cutoff")
    if cutoff and len(cutoff) == 10:
        cutoff = datetime.fromisoformat(cutoff).strftime("%b %-d, %Y")
    elif cutoff and len(cutoff) == 7:
        cutoff = datetime.fromisoformat(cutoff + "-01").strftime("%b %Y")
    else:
        cutoff = cutoff or "Not listed"

    return {
        **variant,
        "context": f'{"Not published" if model.get("context_window") is None else format(int(model["context_window"]), ",")}',
        "max_output": model_output_label(model),
        "knowledge_cutoff": cutoff,
        "input_price": catalog_price_label(price["input"]) if price.get("input") is not None else "Not verified",
        "cached_price": catalog_price_label(price["cached_input"]) if price.get("cached_input") is not None else "—",
        "output_price": catalog_price_label(price["output"]) if price.get("output") is not None else "Not verified",
        "source": model["official_sources"][0],
    }


def estimate_standard_cost(model_id, uncached_input_tokens=0, output_tokens=0, cached_input_tokens=0, on_date=None, pricing_input_tokens=None, *, cache_write_tokens=0, cache_write_kind="cache_write"):
    if type(cache_write_tokens) is not int or cache_write_tokens < 0:
        raise ValueError("Cache write tokens must be a non-negative integer")
    uncached_input_tokens = int(uncached_input_tokens)
    cached_input_tokens = int(cached_input_tokens)
    output_tokens = int(output_tokens)
    if min(uncached_input_tokens, cached_input_tokens, output_tokens) < 0:
        raise ValueError("Token counts must be non-negative")

    total_input_tokens = uncached_input_tokens + cached_input_tokens + cache_write_tokens
    tier_input_tokens = total_input_tokens if pricing_input_tokens is None else int(pricing_input_tokens)
    if tier_input_tokens < 0:
        raise ValueError("pricing_input_tokens must be non-negative")
    model = model_catalog_entry(model_id)
    quantity = float(model.get("pricing_basis", {}).get("quantity", 1_000_000))
    if model.get("pricing_basis", {}).get("meter") != "tokens" or quantity <= 0:
        raise RuntimeError(f"{model_id} does not use calculator-compatible token pricing")
    rates = effective_standard_price(model_id, tier_input_tokens, on_date)
    if not {"input", "output"} <= rates.keys():
        raise RuntimeError(f"No confirmed input and output rates for {model_id}")
    if cached_input_tokens and rates.get("cached_input") is None:
        raise RuntimeError(f"No published cached-input rate for {model_id}")
    if cache_write_tokens and (cache_write_kind not in {"cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h"}
                               or rates.get(cache_write_kind) is None):
        raise RuntimeError(f"No published rate for the selected cache write for {model_id}")
    cost = (
        uncached_input_tokens / quantity * rates["input"]
        + cached_input_tokens / quantity * (rates.get("cached_input") or 0)
        + (cache_write_tokens / quantity * rates[cache_write_kind] if cache_write_tokens else 0)
        + output_tokens / quantity * rates["output"]
    )
    return cost, rates


def catalog_money(value, precision=4):
    rendered = f"{float(value):,.{precision}f}".rstrip("0").rstrip(".")
    return "$" + (rendered or "0")


def catalog_display_model(model_id, **overrides):
    model = model_catalog_entry(model_id)
    price = catalog_period_for_date(model) or {}
    cutoff = model.get("knowledge_cutoff")
    if cutoff and len(cutoff) == 10:
        cutoff = datetime.fromisoformat(cutoff).strftime("%b %-d, %Y")
    elif cutoff and len(cutoff) == 7:
        cutoff = datetime.fromisoformat(cutoff + "-01").strftime("%b %Y")
    else:
        cutoff = cutoff or "Not listed"

    cache_write = None
    if "cache_write" in price:
        cache_write = catalog_price_label(price["cache_write"])
    elif "cache_write_5m" in price:
        one_hour = price.get("cache_write_1h")
        cache_write = catalog_price_label(price["cache_write_5m"])
        if one_hour is not None:
            cache_write += " / " + catalog_price_label(one_hour)

    row = {
        "name": model["model"],
        "provider": model["provider"],
        "model_id": model["model_id"],
        "positioning": model["positioning"],
        "context": f'{"Not published" if model.get("context_window") is None else format(int(model["context_window"]), ",")}',
        "max_output": model_output_label(model),
        "knowledge_cutoff": cutoff,
        "input_price": catalog_price_label(price["input"]) if price.get("input") is not None else "Not verified",
        "cached_price": catalog_price_label(price["cached_input"]) if price.get("cached_input") is not None else "—",
        "cache_write": cache_write or "—",
        "output_price": catalog_price_label(price["output"]) if price.get("output") is not None else "Not verified",
        "source": model["official_sources"][0],
        "sxf_url": model["sxf_url"],
    }
    row.update(overrides)
    return row

def parse_date(value):
    if not value:
        return None
    try:
        d = email.utils.parsedate_to_datetime(value)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        return None

def categorize(title, source):
    correction = reviewed_category(title, source)
    if correction:
        return correction
    t = title.replace("‑", "-").replace("–", "-").replace("—", "-").lower()

    # Product and developer surfaces beat incidental model mentions.
    if re.search(r"\bcopilot\b|\bchatgpt\b|\bagents? api\b|\bsandbox(?:ing)?\b|\bcode reviews?\b|\bgithub actions\b", t):
        if re.search(r"\bresearch\b|\bbenchmark\b|\bevaluation\b|\bstudy\b|\bsafety\b|\bmisalignment\b", t):
            return "Research"
        return "Tools"

    if re.search(r"\bresearch\b|\bpaper\b|\bstudy\b|\bbenchmark\b|\bevaluation\b|\bscience\b|\bsafety\b|\bmisalignment\b|\bassessment\b", t):
        return "Research"

    if re.search(r"\bopen[- ]source\b|\bopen weights?\b|\bweights\b|\bcheckpoint\b|\bllama\.cpp\b|\bmlx\b|\bquants?\b|\brepository release\b", t):
        return "Open Source"

    if re.search(r"\bgpt[- ]\d+(?:\.\d+)?\b|\bclaude(?:\s+[a-z]+)?\s+\d+(?:\.\d+)?\b|\bgemini(?:\s+\d+(?:\.\d+)?)?\b|\blfm\d+(?:\.\d+)?\b|\bllm\b|\bfoundation models?\b|\bvision-language model\b|\bmultimodal model\b|\breasoning model\b|\bembedding model\b", t):
        return "Models"

    source_config = SOURCE_BY_NAME.get(source, {})
    return primary_category(title, source, default=source_config.get("default_category", "Tools"))

def classify_tags(title, source, category):
    t = title.replace("‑", "-").replace("–", "-").replace("—", "-").lower()
    tags = []
    rules = [
        ("GitHub Copilot", r"\bcopilot\b"),
        ("Coding AI", r"\bcode\b|\bcoding\b|\bcodex\b|\bdeveloper\b|\brepository\b|\bjetbrains\b"),
        ("AI Agents", r"\bagents?\b|\bagentic\b"),
        ("Security", r"\bsecurity\b|\bsafety\b|\bsandbox(?:ing)?\b|\bcyber\b|\bproof of presence\b"),
        ("Multimodal AI", r"\bmultimodal\b|\bvision\b|\bimage\b|\bvideo\b|\bvoice\b|\baudio\b"),
        ("Open Source AI", r"\bopen[- ]source\b|\bopen weights?\b|\bweights\b|\bcheckpoint\b|\bllama\.cpp\b|\bmlx\b|\bquants?\b"),
        ("Research", r"\bresearch\b|\bpaper\b|\bstudy\b|\bbenchmark\b|\bevaluation\b|\bscience\b"),
    ]
    for label, pattern in rules:
        if re.search(pattern, t):
            tags.append(label)
    if source == "OpenAI":
        tags.append("OpenAI")
    elif source == "Google AI":
        tags.append("Google AI")
    if category == "Open Source" and "Open Source AI" not in tags:
        tags.append("Open Source AI")
    return list(dict.fromkeys(tags))

def fetch(url, attempts=3):
    last_error = None
    for attempt in range(attempts):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read()
        except Exception as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(1.0 * (2 ** attempt))
    raise last_error

def source_accepts_item(source_config, title, summary):
    filter_name = source_config.get("filter")
    if not filter_name:
        return True
    if filter_name == "google-research-ai":
        return bool(GOOGLE_RESEARCH_AI_PATTERN.search(f"{title} {summary}"))
    if filter_name == "microsoft-ai":
        return bool(MICROSOFT_AI_PATTERN.search(f"{title} {summary}"))
    raise RuntimeError(f"Unknown source filter: {filter_name}")


def parse_feed_with_metrics(source, body, *, rejected_rows=None):
    root = ET.fromstring(body)
    rows = []
    for item in root.findall(".//item"):
        title = clean_title(text(item, "title"))
        link = text(item, "link")
        published = parse_date(text(item, "pubDate", "date"))
        summary = clean_summary(text(item, "description", "summary", "content"))
        if title and link and published is not None:
            rows.append((title, link, published, summary))
    if not rows:
        for entry in root.findall(".//{*}entry"):
            title = clean_title(text(entry, "{*}title"))
            link = ""
            for ln in entry.findall("{*}link"):
                href = ln.attrib.get("href", "")
                rel = ln.attrib.get("rel", "alternate")
                if href and rel in ("alternate", ""):
                    link = href
                    break
            published = parse_date(text(entry, "{*}published", "{*}updated"))
            summary = clean_summary(text(entry, "{*}summary", "{*}content"))
            if title and link and published is not None:
                rows.append((title, link, published, summary))

    output = []
    source_config = SOURCE_BY_NAME.get(source, {"name": source})
    relevance_rejected = 0
    for title, link, published, summary in rows:
        if not source_accepts_item(source_config, title, summary):
            relevance_rejected += 1
            if rejected_rows is not None:
                category = categorize(title, source)
                rejected_rows.append({
                    "title": title, "url": link, "source": source,
                    "published": published.isoformat().replace("+00:00", "Z"),
                    "category": category, "tags": classify_tags(title, source, category),
                    "summary": summary, "rejection_stage": "source_topic",
                    "rejection_reason": "source_filter",
                })
            continue
        category = categorize(title, source)
        output.append({
            "title": title,
            "url": link,
            "source": source,
            "published": published.isoformat().replace("+00:00", "Z"),
            "category": category,
            "tags": classify_tags(title, source, category),
            "summary": summary,
        })
    return output, {
        "parsed_candidate_count": len(rows),
        "relevance_accepted_count": len(output),
        "relevance_rejection_count": relevance_rejected,
    }

def parse_feed(source, body):
    items, _metrics = parse_feed_with_metrics(source, body)
    return items

def fetch_meta_description(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"})
        with urllib.request.urlopen(req, timeout=12) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "html" not in ctype:
                return ""
            raw = r.read(350000).decode("utf-8", "ignore")
        patterns = [
            r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:name|property)=["\'](?:description|og:description)["\']',
        ]
        for pattern in patterns:
            m = re.search(pattern, raw, re.I | re.S)
            if m:
                value = clean_summary(m.group(1))
                if 40 <= len(value) <= 900:
                    return value
    except Exception:
        pass
    return ""

def enrich_summaries(items, existing_by_url):
    enriched = 0
    floor = datetime.min.replace(tzinfo=timezone.utc)
    for item in sorted(items, key=lambda x: parse_date(x["published"]) or floor, reverse=True):
        if enriched >= MAX_META_ENRICH_PER_RUN:
            break
        previous = existing_by_url.get(item["url"], {})
        if item.get("summary") or previous.get("summary"):
            continue
        summary = fetch_meta_description(item["url"])
        if summary:
            item["summary"] = summary
            item["summary_origin"] = "source-meta"
            enriched += 1
    return enriched

def valid_url(url):
    p = urlparse(url)
    return p.scheme in ("http", "https") and bool(p.netloc)

def relative_time(date_str):
    d = parse_date(date_str)
    if d is None:
        return ""
    diff = max(timedelta(0), datetime.now(timezone.utc) - d)
    minutes = int(diff.total_seconds() // 60)
    if minutes < 2:
        return "just now"
    if minutes < 60:
        return f"{minutes}m ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    if days < 7:
        return f"{days}d ago"
    return d.strftime("%b %-d")

def featured_html(item):
    """Compatibility entrypoint for the featured homepage card."""
    return render_featured_card(item, FeedCardContext(relative_time=relative_time))

def brief_issue_date(brief_html=None):
    """Read the edited issue's date from the canonical Brief JSON-LD.

    Never infer the issue date from feed timestamps or the site build time.
    The Brief is a separately curated publication.
    """
    if brief_html is None:
        brief_html = (BRIEF_DIR / "index.html").read_text(encoding="utf-8")
    blocks = re.findall(
        r"<script[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
        brief_html, flags=re.I | re.S,
    )
    pages = []
    for block in blocks:
        payload = json.loads(block)
        nodes = payload.get("@graph", [payload])
        pages.extend(
            node for node in nodes
            if isinstance(node, dict)
            and node.get("@type") == "CollectionPage"
            and node.get("url") == BASE_URL + "/brief/"
        )
    if len(pages) != 1:
        raise RuntimeError("Expected exactly one canonical SXF Brief CollectionPage")
    raw_date = pages[0].get("datePublished")
    try:
        issued = date.fromisoformat(raw_date)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("SXF Brief requires an ISO issue date in its JSON-LD") from exc
    return issued


def brief_featured_title(issued, *, today=None):
    # Brief's editorial publication date is Europe/Berlin, not CI runner UTC.
    today = today or datetime.now(ZoneInfo("Europe/Berlin")).date()
    return (
        "The 5 AI Stories That Matter Today"
        if issued == today else
        "5 Essential AI Stories — Latest Brief"
    )


def hero_brief_html(issued, *, today=None):
    """Refresh the top radar Hero using the independently published Brief date."""
    heading = brief_featured_title(issued, today=today)
    label = issued.strftime("%b %d, %Y").replace(" 0", " ").upper()
    return f'''<a class="hero-live-signal" id="heroSignalLink" href="/brief/">
            <div class="hero-live-top">
              <span>DAILY AI BRIEF</span>
              <b><i></i> 5 STORIES</b>
            </div>
            <div class="hero-live-source">
              <strong id="heroSignalSource">SXF BRIEF</strong>
              <span id="heroSignalTime">{escape(label)}</span>
            </div>
            <h3 id="heroSignalTitle">{escape(heading)}</h3>
            <div class="hero-live-foot">
              <span class="category-pill" id="heroSignalCategory">AI NEWS</span>
              <span>Explore the brief ↗</span>
            </div>
          </a>'''


def brief_featured_html(issued, *, today=None):
    """Keep the exact existing Featured card classes, linking to the daily Brief."""
    heading = brief_featured_title(issued, today=today)
    label = issued.strftime("%b %d, %Y").replace(" 0", " ").upper()
    return f'''<a class="featured-story" href="{BASE_URL}/brief/">
  <div class="featured-main">
    <div>
      <div class="featured-topline"><strong>SXF BRIEF</strong><i></i><span>{escape(label)}</span></div>
      <h3 class="featured-title">{escape(heading)}</h3>
    </div>
    <div class="featured-footer"><span class="category-pill">5 ESSENTIAL STORIES</span><span class="open-label">Explore the brief <b>↗</b></span></div>
  </div>
  <div class="featured-visual" aria-hidden="true"><span class="signal-cross">+</span><span class="signal-number">05</span></div>
</a>'''


def cards_html(items):
    """Compatibility entrypoint for the homepage story cards."""
    return render_story_cards(items, FeedCardContext(relative_time=relative_time))

def replace_block(source, start, end, body):
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    replacement = f"{start}\n{body}\n{end}"
    return pattern.sub(lambda _m: replacement, source, count=1)

HOMEPAGE_SIGNAL_LIMIT = 8
HOMEPAGE_SOURCE_LIMIT = 2

HOMEPAGE_AGENT_PATTERN = re.compile(
    r"\bagents?\b|\bagentic\b|multi-agent|computer use|tool use|"
    r"agent memory|agent reliability|agent security|autonomous agent",
    re.I,
)
HOMEPAGE_MODEL_PATTERN = re.compile(
    r"\bmodels?\b|gpt[- .]?\\d|claude|gemini|grok|llama|"
    r"reasoning model|context window|token pricing|multimodal model",
    re.I,
)
HOMEPAGE_RESEARCH_PATTERN = re.compile(
    r"\bresearch\b|benchmark|evaluation|evals?|safety|alignment|"
    r"paper|study|science|methodology|reproducib",
    re.I,
)
HOMEPAGE_HIGH_IMPACT_PATTERN = re.compile(
    r"introduc|launch|release|generally available|new generation|"
    r"pricing|price|context window|capabilit|reasoning|multimodal|"
    r"benchmark|evaluation|safety|security|memory|reliability|"
    r"open[- ]sourc|frontier",
    re.I,
)
HOMEPAGE_LOW_IMPACT_PATTERN = re.compile(
    r"retention|saved views?|new fields?|runner image|node \\d+|"
    r"permissions?|comments? api|dashboard|default enablement|"
    r"minor|maintenance|deprecat(?:e|ed|ion)",
    re.I,
)

def homepage_signal_text(item):
    return " ".join(
        str(item.get(key, "") or "")
        for key in ("title", "summary", "category", "source")
    )

def homepage_signal_bucket(item):
    text = homepage_signal_text(item)
    if HOMEPAGE_AGENT_PATTERN.search(text):
        return "Agents"
    if item.get("category") == "Models" or HOMEPAGE_MODEL_PATTERN.search(text):
        return "Models"
    if item.get("category") == "Research" or HOMEPAGE_RESEARCH_PATTERN.search(text):
        return "Research"
    return "Other"

def homepage_signal_score(item, now=None):
    now = now or datetime.now(timezone.utc)
    text = homepage_signal_text(item)
    bucket = homepage_signal_bucket(item)
    score = {"Models": 34, "Agents": 36, "Research": 32, "Other": 8}[bucket]

    published = parse_date(item.get("published", ""))
    if published:
        age_hours = max(0.0, (now - published).total_seconds() / 3600)
        if age_hours <= 12:
            score += 18
        elif age_hours <= 24:
            score += 15
        elif age_hours <= 72:
            score += 10
        elif age_hours <= 168:
            score += 5
        elif age_hours > 336:
            score -= 8

    if HOMEPAGE_HIGH_IMPACT_PATTERN.search(text):
        score += 16
    if HOMEPAGE_LOW_IMPACT_PATTERN.search(text):
        score -= 18

    source = (item.get("source") or "").strip()
    if source in {"OpenAI", "Anthropic", "Google AI", "Google Research", "Meta", "xAI", "Hugging Face"}:
        score += 6
    elif source == "GitHub":
        score += 2

    if item.get("signal_url"):
        score += 2
    if item.get("summary"):
        score += 2
    return score

def select_homepage_signals(items, limit=HOMEPAGE_SIGNAL_LIMIT):
    if not items:
        return []

    now = datetime.now(timezone.utc)
    ranked = sorted(
        items,
        key=lambda item: (
            homepage_signal_score(item, now),
            parse_date(item.get("published", "")) or datetime.min.replace(tzinfo=timezone.utc),
        ),
        reverse=True,
    )

    # Target mix: 3 Models, 2 Agents, 2 Research, 1 flexible.
    targets = {"Models": 3, "Agents": 2, "Research": 2}
    selected = []
    selected_urls = set()
    source_counts = {}

    def can_add(item):
        url = item.get("signal_url", item.get("url", ""))
        source = item.get("source", "")
        return (
            bool(url)
            and url not in selected_urls
            and source_counts.get(source, 0) < HOMEPAGE_SOURCE_LIMIT
        )

    def add(item):
        url = item.get("signal_url", item.get("url", ""))
        source = item.get("source", "")
        selected.append(item)
        selected_urls.add(url)
        source_counts[source] = source_counts.get(source, 0) + 1

    for bucket, target in targets.items():
        for item in ranked:
            if len([x for x in selected if homepage_signal_bucket(x) == bucket]) >= target:
                break
            if homepage_signal_bucket(item) == bucket and can_add(item):
                add(item)

    # Fill remaining slots by score while preserving source diversity.
    for item in ranked:
        if len(selected) >= limit:
            break
        if can_add(item):
            add(item)

    # If strict source diversity leaves gaps, relax it only as a last resort.
    if len(selected) < limit:
        for item in ranked:
            if len(selected) >= limit:
                break
            url = item.get("signal_url", item.get("url", ""))
            if url and url not in selected_urls:
                add(item)

    selected.sort(
        key=lambda item: (
            homepage_signal_score(item, now),
            parse_date(item.get("published", "")) or datetime.min.replace(tzinfo=timezone.utc),
        ),
        reverse=True,
    )
    return selected[:limit]


def homepage_standard_price(model_id, on_date=None):
    """Return the current Standard price, or None for unpublished/gap dates.

    All displayed rates come from the canonical catalog, not ledger snapshots.
    Unexpected schedule errors (such as overlaps) must fail the build.
    """
    model = MODEL_PRICING_BY_ID.get(model_id, {})
    if not model_has_official_paid_pricing(model):
        return None
    try:
        return active_standard_price(model_id, on_date=on_date)
    except RuntimeError as exc:
        if str(exc).startswith("No Standard pricing period"):
            return None
        raise


def homepage_change_cards(limit=3, on_date=None):
    history = load_model_history()
    candidates = [event for event in history["events"] if event.get("type") != "baseline"]
    candidates.sort(key=lambda event: (event.get("verified_at", ""), event.get("sequence", 0)), reverse=True)

    selected = []
    providers = set()
    for event in candidates:
        model = MODEL_PRICING_BY_ID.get(event.get("model_id"), {})
        provider = model.get("provider") or event.get("snapshot", {}).get("provider") or "Primary source"
        if provider in providers:
            continue
        selected.append(event)
        providers.add(provider)
        if len(selected) >= limit:
            break

    if len(selected) < limit:
        used = {event.get("event_id") for event in selected}
        for event in candidates:
            if event.get("event_id") in used:
                continue
            selected.append(event)
            if len(selected) >= limit:
                break

    cards = []
    for event in selected:
        model_id = event.get("model_id", "")
        snapshot = event.get("snapshot", {})
        model = MODEL_PRICING_BY_ID.get(model_id, {})
        name = model.get("model") or snapshot.get("model") or model_id
        provider = model.get("provider") or snapshot.get("provider") or "Primary source"
        href = model.get("sxf_url") or f"/models/{slugify(name)}/"
        context = snapshot.get("context_window", model.get("context_window"))
        context_text = compact_token_count(context) if context is not None else "Not published"
        active = homepage_standard_price(model_id, on_date=on_date) or {}
        input_price = active.get("input")
        output_price = active.get("output")
        price_text = "Pricing not published"
        if input_price is not None and output_price is not None:
            price_text = f'{catalog_price_label(input_price)} in · {catalog_price_label(output_price)} out / MTok'
        elif model.get("pricing", {}).get("regional") and (
                (str(on_date)[:10] if on_date else datetime.now(timezone.utc).date().isoformat())
                >= model["pricing"]["regional"]["observed_at"]):
            price_text = catalog_regional_summary(model)
        elif catalog_tiered_global(model):
            price_text = catalog_tiered_short_label(model)
        elif model.get("media_billing") and not model.get("pricing", {}).get("standard"):
            price_text = "By modality · see measured rates"
        elif model.get("lifecycle", {}).get("status") == "deprecated" and not on_date:
            price_text = "Historical · no current rate"
        elif model_id in ELEVENLABS_LIST_PRICE_IDS:
            price_text = elevenlabs_list_price(model, on_date)
        elif model.get("availability"):
            unit = model["pricing_basis"]["display_unit"]
            active = catalog_period_for_date(model, on_date) or {}
            if active.get("output") is not None:
                price_text = f'{catalog_price_label(active["output"])} output · {unit}'
            else:
                price_text = unit
        evidence = event.get("evidence", {})
        source = evidence.get("model") or evidence.get("provider") or evidence.get("pricing") or (model.get("official_sources") or [""])[0]
        verified = event.get("verified_at", "")
        event_type = event.get("type", "change")
        if event_type == "model_added":
            label = "NEW MODEL"
            change_text = "Added to the verified SXF model index"
        else:
            label = "VERIFIED CHANGE"
            change_text = "Verified model facts changed"
            availability = next((change for change in event.get("changes", []) if change["field"] == "availability"), None)
            if model_id in ELEVENLABS_LIST_PRICE_IDS or model_id == "gpt-5.6-sol":
                pricing = next((change for change in event.get("changes", []) if change["field"] == "pricing"), None)
                if pricing:
                    source = pricing["source_url"]
                    change_text = "Updated Standard API pricing"
            if availability:
                source = availability["source_url"]
                change_text = availability["after"]

        cards.append(f'''<article class="change-card">
          <div class="change-card-top"><span>{escape(label)}</span><small>{escape(provider)}</small></div>
          <h3><a href="{escape(href, quote=True)}">{escape(name)}</a></h3>
          <p class="change-summary">{escape(change_text)}</p>
          <dl class="change-facts">
            <div><dt>Context</dt><dd>{escape(context_text)}</dd></div>
            <div><dt>API pricing</dt><dd>{escape(price_text)}</dd></div>
          </dl>
          <div class="change-card-foot"><span>Verified {escape(verified)}</span>{f'<a href="{escape(source, quote=True)}" target="_blank" rel="noopener noreferrer">Source ↗</a>' if source else ''}</div>
        </article>''')

    return "\n".join(cards)

def update_index(items):
    if not INDEX.exists() or not items:
        return

    homepage_items = select_homepage_signals(items)
    if not homepage_items:
        return

    issued = brief_issue_date()
    brief_title = brief_featured_title(issued)
    page = INDEX.read_text(encoding="utf-8")
    page, count = re.subn(r'(<strong id="storyCount">)\d+(</strong>)', lambda m: m.group(1) + str(len(items)) + m.group(2), page, count=1)
    if count != 1:
        raise RuntimeError("Missing homepage signal count")
    # Replace only the radar Hero link, keeping its existing surrounding layout.
    hero_pattern = re.compile(
        r'<a class="hero-live-signal" id="heroSignalLink"[^>]*>.*?</a>', re.S
    )
    page, hero_count = hero_pattern.subn(lambda _: hero_brief_html(issued), page, count=1)
    if hero_count != 1:
        raise RuntimeError("Missing top radar Hero card")
    page = replace_block(page, "<!-- SXF:WHAT_CHANGED_START -->", "<!-- SXF:WHAT_CHANGED_END -->", homepage_change_cards())
    page = replace_block(page, "<!-- SXF:FEATURED_START -->", "<!-- SXF:FEATURED_END -->", brief_featured_html(issued))
    page = replace_block(page, "<!-- SXF:FEED_START -->", "<!-- SXF:FEED_END -->", cards_html(homepage_items[1:]))
    item_list = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "@id": "https://sxf.si/#latest-signals",
        "name": "SXF Daily Brief and featured AI signals",
        "description": "Five curated AI news stories in the daily SXF Brief, followed by featured AI model, agent and research signals.",
        "itemListOrder": "https://schema.org/ItemListOrderDescending",
        "mainEntityOfPage": {"@id": "https://sxf.si/#webpage"},
        "numberOfItems": len(homepage_items),
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "item": {"@type": "CollectionPage", "name": brief_title, "url": BASE_URL + "/brief/"},
            },
            *[
                {
                    "@type": "ListItem",
                    "position": i + 2,
                    "item": {"@type": "Thing", "name": item["title"], "url": item.get("signal_url", item["url"])},
                }
                for i, item in enumerate(homepage_items[1:])
            ],
        ],
    }
    schema = '<script type="application/ld+json" id="latest-signals-schema">' + json.dumps(item_list, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>"
    page = replace_block(page, "<!-- SXF:ITEMLIST_START -->", "<!-- SXF:ITEMLIST_END -->", schema)
    INDEX.write_text(page, encoding="utf-8")


def section_cards_html(items):
    """Compatibility entrypoint for category section cards."""
    return render_section_cards(items, FeedCardContext(relative_time=relative_time))

def editorial_public_decision(row):
    return publication_decision(
        row, read_decisions(EDITORIAL_DECISIONS_PATH),
        read_legacy_urls(EDITORIAL_BASELINE_PATH), assess_editorial_news,
    )


def previously_manually_published_signal(item):
    """Respect explicit pre-existing editorial promotions, not auto-ranked news."""
    review_path = ROOT / "data" / "ai-enrichment-review.json"
    if not review_path.is_file():
        return False
    ledger = json.loads(review_path.read_text(encoding="utf-8"))
    if ledger.get("version") != "sxf-ai-enrichment-review-v1":
        raise RuntimeError("Unsupported prior manually reviewed signal ledger")
    return any(
        row.get("signal_slug") == item.get("signal_slug")
        and row.get("signal_url") == item.get("signal_url")
        and row.get("review_status") == "approved"
        and row.get("approved_for_publish") is True
        and row.get("index_decision") == "index"
        and row.get("approved_at")
        for row in ledger.get("items", [])
    )


def is_approved_indexable_signal(item):
    """Preserve already-indexed URLs; explicit human holds/rejections win."""
    decisions = read_decisions(EDITORIAL_DECISIONS_PATH)
    if is_rejected(item, decisions) or exact_decision(item, decisions) == "hold":
        return False
    if item.get("url", "") in read_legacy_indexable_urls(EDITORIAL_INDEX_BASELINE_PATH):
        return True
    return (bool(item.get("seo_eligible", seo_signal_eligible(item)))
            and (exact_decision(item, decisions) == "approved"
                 or previously_manually_published_signal(item)))


def discoverable_news(items):
    """Keep only editorially accepted items in public discovery surfaces.

    This is computed from source evidence, including legacy snapshots that do
    not yet carry a relevance_status field. The complete archive is retained
    for existing URLs and the independently reviewed SEO policy.
    """
    return [
        item for item in items
        if editorial_public_decision(item).status == "accept"
    ]


def open_source_current_signals(archive, updated_at):
    topic = next(topic for topic in TOPICS if topic["slug"] == "open-source-ai")
    return select_open_source_signals(
        discoverable_news(archive), as_of=parse_date(updated_at), days=MAX_AGE_DAYS,
        matches_topic=lambda item: topic_matches(item, topic),
        source_by_name=SOURCE_BY_NAME, parse_date=parse_date,
    )


def update_section_pages(items, archive=None):
    # Reuse the persisted feed timestamp so offline builds remain identical.
    snapshot = json.loads(OUT.read_text(encoding="utf-8"))
    source_items = archive if archive is not None else load_items(ARCHIVE_OUT)
    open_items = open_source_current_signals(source_items, snapshot["updated_at"])
    OPEN_SOURCE_FEED_OUT.write_text(
        json.dumps({
            "updated_at": snapshot["updated_at"],
            "window_days": MAX_AGE_DAYS,
            "items": [
                {**client_item(item), "summary": topic_summary_text(item)}
                for item in open_items
            ],
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    for category, path in SECTION_PAGES.items():
        if not path.exists():
            continue
        filtered = open_items if category == "Open Source" else [
            item for item in items if item["category"] == category
        ]
        page = path.read_text(encoding="utf-8")
        page, count_updates = re.subn(
            r'(<strong id="sectionCount">)\d+(</strong>)',
            lambda match: f'{match.group(1)}{len(filtered)}{match.group(2)}',
            page,
            count=1,
        )
        if count_updates != 1:
            raise RuntimeError(f"Could not update sectionCount in {path}")
        # Other sections retain the existing 12-card preview; Open Source
        # must show every selected item so the count and HTML agree.
        cards = (
            "\n".join(section_cards_html(filtered[i:i + 12]) for i in range(0, len(filtered), 12))
            if category == "Open Source" else section_cards_html(filtered)
        )
        page = replace_block(page, "<!-- SXF:SECTION_FEED_START -->", "<!-- SXF:SECTION_FEED_END -->", cards)
        section_path = category_path(category)
        section_url = BASE_URL + section_path
        schema = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "@id": section_url + "#latest-signals",
            "name": f"Latest {category} AI signals",
            "itemListOrder": "https://schema.org/ItemListOrderDescending",
            "mainEntityOfPage": section_url,
            "numberOfItems": min(len(filtered), 10),
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "item": {"@type": "Thing", "name": item["title"], "url": item.get("signal_url", item["url"])}}
                for i, item in enumerate(filtered[:10])
            ],
        }
        schema_html = '<script type="application/ld+json" id="section-signals-schema">' + json.dumps(schema, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>"
        page = replace_block(page, "<!-- SXF:SECTION_SCHEMA_START -->", "<!-- SXF:SECTION_SCHEMA_END -->", schema_html)
        if category == "Open Source":
            # Server-rendered fallback must match feed emptiness even without JS.
            page, empty_updates = re.subn(
                r'(<div id="sectionEmpty" class="open-hub-empty")(?: hidden)?(>)',
                lambda match: match.group(1) + (" hidden" if filtered else "") + match.group(2),
                page, count=1,
            )
            if empty_updates != 1:
                raise RuntimeError("Open Source page is missing its accessible empty state")
        if category == "Models":
            page = replace_block(page, "<!-- SXF:MODEL_EXPLORER_START -->", "<!-- SXF:MODEL_EXPLORER_END -->", model_explorer_html())
            page = replace_block(page, "<!-- SXF:TRACKED_MODELS_START -->", "<!-- SXF:TRACKED_MODELS_END -->", tracked_models_html(items))
        path.write_text(page, encoding="utf-8")


BASE_URL = "https://sxf.si"
SIGNALS_DIR = ROOT / "signals"
TOPICS_DIR = ROOT / "topics"
BRIEF_DIR = ROOT / "brief"
COMPARE_DIR = ROOT / "compare"
GUIDES_DIR = ROOT / "guides"
SUPERINTELLIGENCE_DIR = ROOT / "superintelligence"
PRICING_DIR = ROOT / "models" / "pricing"
PROVIDERS_DIR = ROOT / "providers"
GPT6_COMPARE_SLUG = "gpt-6-astra-vs-sol-vs-luna"
GPT6_SOL_CLAUDE_COMPARE_SLUG = "gpt-6-sol-vs-claude-opus-5-5"
GPT6_SOL_GEMINI_COMPARE_SLUG = "gpt-6-sol-vs-gemini-3-8-flash"
CLAUDE_OPUS_GEMINI_COMPARE_SLUG = "claude-opus-5-5-vs-gemini-3-8-flash"
GPT6_ASTRA_FABLE_COMPARE_SLUG = "gpt-6-astra-vs-claude-fable-5-1"

TOPIC_RELEVANCE_VERSION = "sxf-topic-relevance-v3"

TOPICS = [
    {
        "slug": "openai",
        "name": "OpenAI",
        "description": "Product, model, research and platform signals published by OpenAI.",
        "source": "OpenAI",
    },
    {
        "slug": "google-ai",
        "name": "Google AI",
        "description": "AI product, research and developer signals published across Google's AI channels.",
        "source": "Google AI",
    },
    {
        "slug": "github-copilot",
        "name": "GitHub Copilot",
        "description": "Copilot product, coding workflow and developer tooling changes from GitHub.",
        "threshold": 55,
        "strong_patterns": [r"\bcopilot\b"],
        "source_boost": {"GitHub": 35},
    },
    {
        "slug": "ai-agents",
        "name": "AI Agents",
        "description": "Agent systems, agentic workflows, APIs and products that act across multi-step tasks.",
        "threshold": 55,
        "strong_patterns": [
            r"\bagentic\b",
            r"\bagents?\b",
        ],
        "supporting_patterns": [
            r"\btool (?:use|calling|approval|approvals)\b",
            r"\bfunction calling\b",
            r"\bmcp\b",
            r"\bmulti[- ]step\b",
            r"\bworkflows?\b",
            r"\bcomputer use\b",
            r"\blong[- ]running\b",
            r"\bagent (?:usage|workflow|system|memory|tool|loop|task)s?\b",
        ],
        "category_boost": {"Tools": 5, "Research": 5},
    },
    {
        "slug": "coding-ai",
        "name": "Coding AI",
        "description": "AI coding systems, developer tools, code intelligence and software engineering workflows.",
        "threshold": 55,
        "require_strong": True,
        "strong_patterns": [
            r"\bcod(?:e|ing|ex)\b",
            r"\bcopilot\b",
            r"\bsoftware engineering\b",
            r"\bdeveloper tools?\b",
            r"\bdevin\b",
        ],
        "supporting_patterns": [
            r"\bdeveloper\b",
            r"\brepositor(?:y|ies)\b",
            r"\bpull requests?\b",
            r"\bcodebase\b",
            r"\bjetbrains\b",
            r"\bvs code\b",
            r"\bide\b",
        ],
        "source_boost": {"GitHub": 10},
        "category_boost": {"Tools": 5, "Research": 5, "Models": 5},
    },
    {
        "slug": "multimodal-ai",
        "name": "Multimodal AI",
        "description": "Vision, image, video, voice and multimodal model or product developments.",
        "threshold": 55,
        "strong_patterns": [
            r"\bmultimodal\b",
            r"\bvision\b",
            r"\bimages?\b",
            r"\bvideos?\b",
            r"\bvoices?\b",
            r"\baudio\b",
        ],
        "supporting_patterns": [
            r"\bspeech\b",
            r"\bvisual\b",
        ],
        "category_boost": {"Models": 5, "Tools": 5},
    },
    {
        "slug": "ai-safety",
        "name": "AI Safety",
        "description": "Safety, evaluation, alignment, risk and responsible deployment signals.",
        "threshold": 55,
        "strong_patterns": [
            r"\bsafety\b",
            r"\balignment\b",
            r"\bmisalignment\b",
        ],
        "supporting_patterns": [
            r"\brisks?\b",
            r"\bevaluations?\b",
            r"\bassessments?\b",
            r"\bresponsible ai\b",
            r"\bsafeguards?\b",
            r"\bstandards?\b",
            r"\bgovernance\b",
            r"\bwell[- ]being\b",
        ],
        "source_boost": {"OpenAI": 5, "Google AI": 5},
        "category_boost": {"Research": 8},
    },
    {
        "slug": "open-source-ai",
        "name": "Open Source AI",
        "description": "Open models, weights, runtimes, frameworks, repositories and local AI tooling.",
        "threshold": 55,
        "category": "Open Source",
        "strong_patterns": [
            r"\bopen[- ]sourc(?:e|ing)\b",
            r"\blocal models?\b",
            r"\bolmo[- ]core\b",
            r"\bopen weights?\b",
            r"\bweights?\b",
            r"\bcheckpoints?\b",
            r"\bllama\.cpp\b",
            r"\bmlx\b",
            r"\bquants?\b",
            r"\bquantization\b",
            r"\bgguf\b",
            r"\blocal ai\b",
            r"\blora\b",
            r"\bgradio\b",
            r"\bautomatic1111\b",
            r"\bsentence transformers?\b",
            r"\btokenizers?\b",
            r"\bopenenv\b",
            r"\btrl\b",
        ],
        "supporting_patterns": [
            r"\brepositor(?:y|ies)\b",
            r"\bruntimes?\b",
            r"\bframeworks?\b",
            r"\blocal inference\b",
            r"\bgrpo\b",
            r"\bleaderboard\b",
            r"\bfinetun(?:e|ing)\b",
            r"\bwebgpu\b",
            r"\btransformers?\b",
        ],
        "source_boost": {"Hugging Face": 30},
    },
    {
        "slug": "ai-security",
        "name": "AI Security",
        "description": "Security controls, sandboxing, cyber defense and deployment safeguards across AI products and infrastructure.",
        "threshold": 55,
        "require_title_strong": True,
        "strong_patterns": [
            r"\bcyber(?:security)?\b",
            r"\bcyber defen[cs]e\b",
            r"\bsandbox(?:ing)?\b",
            r"\bprompt injection\b",
            r"\bjailbreak(?:ing)?\b",
            r"\bai (?:model |agent )?security\b",
            r"\bmodel security\b",
            r"\badvanced security\b",
            r"\bcode security\b",
            r"\bsecret protection\b",
            r"\bsecurity incidents?\b",
            r"\bsecurity vulnerabilit(?:y|ies)\b",
            r"\bfrontier safeguards?\b",
            r"\bproof of presence\b",
            r"\bmcp security\b",
        ],
        "supporting_patterns": [
            r"\bprotect(?:ion|ing)?\b",
            r"\bmonitoring\b",
            r"\bzero trust\b",
            r"\baccess control\b",
            r"\bleast privilege\b",
            r"\bsecrets?\b",
        ],
        "source_boost": {"OpenAI": 5, "GitHub": 5},
        "category_boost": {"Tools": 5, "Research": 5},
    },
]

TOPIC_SUMMARY_NOISE_PATTERNS = [
    re.compile(
        r"We[’']re on a journey to advance and democratize artificial intelligence "
        r"through open source and open science\.?",
        re.I,
    ),
    re.compile(r"^A Blog post by .+ on Hugging Face$", re.I),
]

MODEL_PATTERNS = [
    re.compile(r"\bGPT[- ]\d+(?:\.\d+)?(?:\s+(?:Astra|Sol|Luna|Live))?", re.I),
    re.compile(r"\bClaude\s+[A-Za-z]+\s+\d+(?:\.\d+)?", re.I),
    re.compile(r"\bGemini(?:\s+\d+(?:\.\d+)?)?(?:\s+(?:Pro|Flash|Ultra))?", re.I),
    re.compile(r"\bLFM\d+(?:\.\d+)?(?:-[A-Za-z0-9]+)*\b", re.I),
]

STOPWORDS = {
    "the","a","an","and","or","to","of","for","with","in","on","at","is","are","by",
    "from","how","new","now","more","ai","using","use","your","its","into","as"
}

def slugify(value):
    value = value.replace("‑", "-").replace("–", "-").replace("—", "-")
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")[:82] or "signal"

def load_slug_aliases():
    if not SLUG_ALIASES_PATH.exists():
        return {}
    try:
        data = json.loads(SLUG_ALIASES_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

SLUG_ALIASES = load_slug_aliases()

def signal_slug(item):
    digest = hashlib.sha1(item["url"].encode("utf-8")).hexdigest()[:7]
    return f'{slugify(item["title"])[:70]}-{digest}'

SIGNAL_SCORE_RULES = [
    (re.compile(r"\bintroducing\b|\blaunch(?:ed|es)?\b|\brelease(?:d|s)?\b|\bnow available\b", re.I), 18, "release"),
    (re.compile(r"\bGPT[- ]\d|\bClaude\b|\bGemini\b|\bLFM\d|\bmodel\b", re.I), 14, "model"),
    (re.compile(r"\bagents?\b|\bagentic\b|\bAPI\b|\bCopilot\b|\bdeveloper\b", re.I), 10, "developer"),
    (re.compile(r"\bresearch\b|\bbenchmark\b|\bevaluation\b|\bstudy\b|\bscience\b", re.I), 12, "research"),
    (re.compile(r"\bsafety\b|\balignment\b|\bmisalignment\b|\bassessment\b|\bcyber\b", re.I), 10, "safety"),
    (re.compile(r"\bopen[- ]source\b|\bweights\b|\brepository\b|\bllama\.cpp\b|\bMLX\b", re.I), 10, "open-source"),
    (re.compile(r"\bexpands?\b|\bnew features?\b|\bimproves?\b|\bfaster\b|\bbetter\b", re.I), 7, "product-change"),
]

def signal_score(item, now=None):
    title = item["title"]
    score = 24
    factors = []
    for pattern, points, label in SIGNAL_SCORE_RULES:
        if pattern.search(title):
            score += points
            factors.append(label)

    if item["category"] == "Models":
        score += 8
    elif item["category"] == "Research":
        score += 7
    elif item["category"] == "Open Source":
        score += 6
    else:
        score += 4
    return min(100, score), factors[:5]

def brief_priority(item, now=None):
    now = now or datetime.now(timezone.utc)
    base = item.get("signal_score", 0)
    published = parse_date(item.get("published", ""))
    if published is None:
        return base
    age_hours = max(0.0, (now - published).total_seconds() / 3600)
    freshness = 18 if age_hours <= 12 else 14 if age_hours <= 24 else 9 if age_hours <= 72 else 4 if age_hours <= 168 else 0
    return min(100, base + freshness)

def event_fingerprint(item):
    title = item["title"].replace("‑", "-").replace("–", "-").replace("—", "-").lower()
    models = sorted(set(slugify(name) for name in extract_models(item["title"])))
    if models and re.search(r"\bintroducing\b|\brelease(?:d|s)?\b|\bavailable\b|\blaunch(?:ed|es)?\b", title):
        return "model-release:" + "|".join(models)
    tokens = [
        token for token in re.findall(r"[a-z0-9]+", title)
        if len(token) > 3 and token not in STOPWORDS and token not in {"openai","github","google","hugging","face"}
    ]
    return "title:" + "-".join(tokens[:8])

def editorial_units(item):
    title = item["title"]
    source = item["source"]
    category = item["category"]
    summary = clean_summary(item.get("summary", ""))
    text_value = f"{title} {summary}".lower()
    models = extract_models(title)
    primary_model = models[0] if models else ""

    if summary:
        what_changed = summary
    elif re.search(r"\bintroducing\b|\blaunch(?:ed|es)?\b|\brelease(?:d|s)?\b", title, re.I):
        what_changed = f'{source} published a release-focused update titled “{title}.” SXF is tracking it as a {category.lower()} signal and keeps the original publication as the source of record.'
    elif re.search(r"\bnow available\b|\bavailable\b|\bexpands?\b|\benablement\b", title, re.I):
        what_changed = f'{source} published an availability or rollout update titled “{title}.” The signal is indexed here so changes in access, rollout scope and related product details can be followed over time.'
    elif re.search(r"\bbenchmark\b|\bevaluation\b|\bresearch\b|\bstudy\b|\bscience\b", title, re.I):
        what_changed = f'{source} published a research-oriented update titled “{title}.” SXF places it in the radar as a traceable research signal rather than treating the headline as an independently verified finding.'
    else:
        what_changed = f'{source} published an update titled “{title}.” SXF classifies it under {category} and preserves the direct path to the original publication for the complete context.'

    if re.search(r"\bno longer available\b|\bdeprecated\b|\bdeprecat(?:e|ed|ion)\b|\bremoved\b|\bend of support\b", text_value):
        why = "This is an operational change, not just a product update: existing workflows may stop working or require migration. The practical impact depends on which environments are affected, whether an opt-out exists, and how much lead time users have to move."
        verify = "Check the exact cutoff date, affected runtimes or products, migration path, temporary exceptions, and whether any existing workloads are grandfathered."
    elif re.search(r"\bpricing\b|\bprice\b|\bcost\b|\bdiscount\b|\bbilling\b", text_value):
        why = "Cost changes can alter which workloads are economical to run at scale, especially for high-volume or agentic use. The meaningful signal is not the headline price alone but how the new rates interact with caching, long context, tool use, and production volume."
        verify = "Check the billing unit, context thresholds, cached-input treatment, tool or service charges, regional differences, and the date the new pricing takes effect."
    elif re.search(r"\bbenchmark\b|\bevaluation\b|\bhalf the time\b|\bhalf the cost\b|\b\d+%\b|\bstate-of-the-art\b|\bsota\b", text_value):
        model_note = f" for {primary_model}" if primary_model else ""
        why = f"This update makes a measurable performance claim{model_note}, which is more useful than a generic capability statement if the comparison is reproducible. It can influence model or workflow selection only when the baseline, workload, and evaluation setup are comparable to real use."
        verify = "Check the baseline, sample size, task mix, model and effort settings, token or tool costs, evaluation harness, and whether the reported result comes from controlled testing or a single customer case study."
    elif re.search(r"\bsafety\b|\bmisalignment\b|\bsecurity\b|\bcyber\b|\byouth\b|\bteen\b|\bmental health\b|\bmentalhealth\b", text_value):
        why = "Safety and security updates can change how a system should be evaluated, deployed, or governed even when headline capability is unchanged. The useful signal is whether the work introduces a concrete framework, evidence base, control, or reporting standard that can be applied in practice."
        verify = "Check the scope of the evaluation or policy, who defined the criteria, the underlying evidence, known limitations, whether results were independently reviewed, and which safeguards are actually deployed versus proposed."
    elif category == "Open Source":
        if re.search(r"\bjoins?\b|\bmaintainer\b|\bcommunity\b", text_value):
            why = "Maintainer and stewardship changes can matter for open-source projects because roadmap continuity, review capacity, release cadence, and ecosystem support often depend on a small number of contributors."
            verify = "Check the maintainer’s ongoing role, repository ownership, release plans, governance changes, compatibility commitments, and whether support extends to the broader project or only selected components."
        else:
            why = "This can change what developers are able to run locally or integrate without depending on a hosted API. The practical value depends on whether the release includes usable artifacts, broad hardware or runtime support, and a license that fits real deployment."
            verify = "Check the released code or weights, license, supported quantization or model formats, hardware and memory requirements, runtime compatibility, benchmarks, and reproduction instructions."
    elif re.search(r"\bnow available\b|\bavailable in\b|\bexpands?\b|\benablement\b|\brollout\b|\baccess\b", text_value):
        target = primary_model or "the announced product or capability"
        why = f"The important change is broader access to {target}, which can move a capability from announcement to actual workflow use. The impact depends on who receives access, where it is available, and whether the release is general availability or a limited rollout."
        verify = "Check eligible plans or users, regions, product surfaces, default versus opt-in status, rollout timing, usage limits, and whether any capabilities remain preview-only."
    elif re.search(r"\bintroducing\b|\blaunch(?:ed|es)?\b|\brelease(?:d|s)?\b|\bnew features?\b|\bimprovements?\b", text_value):
        if category == "Models":
            model_name = primary_model or "the model"
            why = f"A new model release such as {model_name} can change capability, latency, cost, or deployment tradeoffs. The practical value comes from what is materially different from the prior generation and which workloads benefit enough to justify switching."
            verify = "Check model availability, context and output limits, pricing, supported modalities and tools, knowledge cutoff, migration guidance, benchmark methodology, and any stated safety or usage restrictions."
        elif category == "Research":
            why = "A new research release matters when it adds evidence, methodology, or reproducible tooling rather than only a headline conclusion. Its value depends on whether others can inspect the setup and test the result outside the original authors’ environment."
            verify = "Check the research question, dataset, methodology, baselines, statistical or evaluation procedure, limitations, artifacts or code, and whether independent reproduction is possible."
        else:
            why = "A product launch or feature release matters when it changes a workflow users can actually perform, not simply the product’s positioning. The impact depends on availability, permissions, integration depth, and whether the feature removes a real operational constraint."
            verify = "Check release status, supported plans and platforms, required permissions, limits or quotas, integration prerequisites, pricing impact, and whether the feature is generally available or still in preview."
    elif re.search(r"\bcase study\b|\bhelps?\b|\busing\b|\bwith gpt\b|\btrusts?\b|\bcuts?\b|\bboost(?:ing|s|ed)?\b", text_value):
        why = "This is primarily a deployment or customer-use signal. It is useful for understanding where the technology is being applied, but the result should not be generalized beyond the described workflow without comparable evidence."
        verify = "Check the customer’s baseline, workflow scope, measurement period, model configuration, human involvement, cost accounting, and whether the reported outcome was independently evaluated."
    elif category == "Models":
        model_name = primary_model or "the model"
        why = f"This signal may affect how {model_name} is positioned or deployed. The useful question is whether it changes capability, access, reliability, or economics enough to alter a real model-selection decision."
        verify = "Check the exact model version, availability, pricing, context and output limits, tool support, benchmark evidence, and differences from the previous release."
    elif category == "Research":
        why = "This research signal is useful if it changes the available evidence around capability, evaluation, safety, or scientific use. The strongest value comes from transparent methods and results that can be inspected or reproduced."
        verify = "Check methodology, dataset or sample selection, baselines, evaluation criteria, limitations, conflicts or vendor involvement, and whether code or data are available for reproduction."
    else:
        why = "This update matters if it changes a concrete workflow, permission boundary, integration, or user capability. The impact should be judged by what becomes possible in practice rather than by the announcement language alone."
        verify = "Check who can use the change, supported platforms and workflows, permissions, rollout status, limits, pricing implications, and any documented technical constraints."

    return {
        "what_changed": clean_summary(what_changed)[:1100],
        "why_it_matters": why,
        "what_to_verify": verify,
    }

def select_brief_items(items, limit=5):
    floor = datetime.min.replace(tzinfo=timezone.utc)
    ranked = sorted(
        items,
        key=lambda item: (brief_priority(item), parse_date(item["published"]) or floor),
        reverse=True,
    )
    selected = []
    source_counts = {}
    category_counts = {}
    events = set()

    for item in ranked:
        source = item["source"]
        category = item["category"]
        event = event_fingerprint(item)
        if event in events:
            continue
        if source_counts.get(source, 0) >= 2:
            continue
        if category_counts.get(category, 0) >= 2 and len(selected) < limit - 1:
            continue
        selected.append(item)
        events.add(event)
        source_counts[source] = source_counts.get(source, 0) + 1
        category_counts[category] = category_counts.get(category, 0) + 1
        if len(selected) == limit:
            return selected

    for item in ranked:
        event = event_fingerprint(item)
        if item in selected or event in events:
            continue
        selected.append(item)
        events.add(event)
        if len(selected) == limit:
            break
    return selected

def signal_processing_context():
    from signal_processing import SignalProcessingContext
    return SignalProcessingContext(
        clean_summary=clean_summary,
        categorize=categorize,
        # Approval is an independent gate; the SEO-quality check uses the
        # prepared record separately and remains mandatory at publication.
        assess_news=lambda title, summary, source, url:
            publication_decision(
                {"title": title, "summary": summary, "source": source,
                 "url": url, "seo_eligible": True},
                read_decisions(EDITORIAL_DECISIONS_PATH),
                read_legacy_urls(EDITORIAL_BASELINE_PATH), assess_editorial_news,
            ),
        classify_tags=classify_tags,
        slug_aliases=SLUG_ALIASES,
        signal_slug=signal_slug,
        base_url=BASE_URL,
        signal_score=signal_score,
        seo_quality=seo_quality,
        seo_signal_eligible=seo_signal_eligible,
        editorial_units=editorial_units,
        valid_url=valid_url,
        parse_date=parse_date,
        source_by_name=SOURCE_BY_NAME,
        source_expansion_names=SOURCE_EXPANSION_NAMES,
        source_expansion_max_current_per_source=SOURCE_EXPANSION_MAX_CURRENT_PER_SOURCE,
        source_expansion_max_current_total=SOURCE_EXPANSION_MAX_CURRENT_TOTAL,
        max_items=MAX_ITEMS,
    )


def prepare_items(items):
    from signal_processing import prepare_items as _prepare_items
    return _prepare_items(items, signal_processing_context())

def load_items(path):
    from signal_processing import load_items as _load_items
    return _load_items(path)

def merge_archive(existing_items, incoming_items):
    from signal_processing import merge_archive as _merge_archive
    return _merge_archive(existing_items, incoming_items, signal_processing_context())

def client_item(item):
    from signal_processing import client_item as _client_item
    return _client_item(item)

def normalize_model_text(value):
    return value.replace("‑", "-").replace("–", "-").replace("—", "-")

def extract_models(title):
    text_value = normalize_model_text(title)
    found = []
    for pattern in MODEL_PATTERNS:
        for match in pattern.findall(text_value):
            name = re.sub(r"\s+", " ", match).strip()
            name = re.sub(r"gpt", "GPT", name, flags=re.I)
            name = re.sub(r"^GPT\s+(?=\d)", "GPT-", name)
            name = re.sub(r"claude", "Claude", name, flags=re.I)
            name = re.sub(r"gemini", "Gemini", name, flags=re.I)
            if name and name not in found:
                found.append(name)
                base = re.match(r"^(GPT-\d+(?:\.\d+)?)\s+", name, re.I)
                if base:
                    parent = re.sub(r"gpt", "GPT", base.group(1), flags=re.I)
                    if parent not in found:
                        found.append(parent)

    # Handle grouped family announcements such as "GPT-6 Sol and Luna".
    grouped = re.search(r"\b(GPT[- ]\d+(?:\.\d+)?)\s+(Astra|Sol|Luna)\s+(?:and|&)\s+(Astra|Sol|Luna)\b", text_value, re.I)
    if grouped:
        family = re.sub(r"^GPT\s+(?=\d)", "GPT-", grouped.group(1), flags=re.I)
        family = re.sub(r"gpt", "GPT", family, flags=re.I)
        for variant in (grouped.group(2), grouped.group(3)):
            full = f"{family} {variant.title()}"
            if full not in found:
                found.append(full)
        if family not in found:
            found.append(family)
    return found

SEO_MIN_SUMMARY_CHARS = 90
SEO_MIN_QUALITY_SCORE = 50
SEO_STRONG_EVENT = re.compile(
    r"\bintroducing\b|\blaunch(?:ed|es)?\b|\brelease(?:d|s)?\b|\bnow available\b|"
    r"\bavailable\b|\bbenchmark\b|\bevaluation\b|\bframework\b|\bpricing\b|"
    r"\bsafety overview\b|\bnew features?\b|\bimprovements?\b|\bexpands?\b|\bprompt caching\b",
    re.I,
)
SEO_HIGH_VALUE_TAGS = {
    "GitHub Copilot", "AI Agents", "Coding AI", "Multimodal AI",
    "Open Source AI", "Research", "Security",
}
MODEL_CASE_STUDY = re.compile(
    r"\bhelps?\b|\btrusts?\b|\bcuts?\b|\bboost(?:ing|s|ed)?\b|\busing\b|\bwith GPT\b",
    re.I,
)

MODEL_REFERENCE = {
    "Claude Opus 5.5": {
        "provider": "Anthropic",
        "summary": "Claude Opus 5.5 is Anthropic’s current Opus model for long-running agentic coding, complex knowledge work and enterprise workflows.",
        "modalities": "Text and image input · text output",
        "sources": [
            ("Anthropic · Claude Opus 5.5 announcement", "https://www.anthropic.com/claude-opus-5-5"),
            ("Claude Platform · Opus 5.5 model page", "https://platform.claude.com/docs/en/models/opus-5-5/overview"),
            ("Claude Platform · Models overview", "https://platform.claude.com/docs/en/models/overview"),
            ("Claude Platform · What’s new in Opus 5.5", "https://platform.claude.com/docs/en/models/opus-5-5/whats-new-opus-5-5"),
            ("Claude Platform · Migration guide", "https://platform.claude.com/docs/en/models/opus-5-5/migration-guide"),
            ("Claude Platform · Prompting Opus 5.5", "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5"),
            ("Anthropic · Model system cards", "https://www.anthropic.com/system-cards"),
            ("GitHub · Claude Opus 5.5 in Copilot", "https://github.blog/changelog/2026-09-22-claude-opus-5-5-is-now-available-in-github-copilot/"),
        ],
        "faq": [
            ("What is Claude Opus 5.5?", "Claude Opus 5.5 is Anthropic’s current Opus model, released September 22, 2026 for long-running agentic coding, complex knowledge work and enterprise tasks."),
            ("What is the Claude Opus 5.5 context window?", "Claude Opus 5.5 has a 1 million token context window and supports up to 128,000 output tokens in standard API use."),
            ("How much does Claude Opus 5.5 cost?", "Claude Opus 5.5 costs $4 per million input tokens and $20 per million output tokens. Cache reads cost $0.20 per million tokens; Fast mode costs $8 input and $40 output per million tokens."),
            ("What is the Claude Opus 5.5 API model ID?", "The Claude API model ID is claude-opus-5-5. Anthropic uses dateless fixed model IDs for current Claude generations."),
            ("Does Claude Opus 5.5 use adaptive thinking?", "Yes. Adaptive thinking is always on for Claude Opus 5.5. The effort parameter controls thinking depth, and the default effort level is medium."),
            ("Is Claude Opus 5.5 available in GitHub Copilot?", "Yes. GitHub lists Claude Opus 5.5 for Copilot Pro+, Max, Business and Enterprise users across supported Copilot surfaces, subject to rollout and product policy."),
            ("What is Claude Opus 5.5 best for?", "Anthropic positions Opus 5.5 for long-running agentic coding and knowledge work. It is a strong starting point for complex coding, enterprise analysis, computer use and multi-step agent workflows."),
            ("Should I use Claude Fable 5.1 instead of Opus 5.5?", "Anthropic recommends starting with Opus 5.5 for most workloads and moving to Fable 5.1 when higher-effort Opus 5.5 evaluations still fall short on demanding reasoning or long-horizon agentic work."),
        ],
    },
    "GPT-5.6": {
        "provider": "OpenAI",
        "summary": "GPT-5.6 is OpenAI’s 2026 production model family, spanning Sol for flagship capability, Terra for balanced intelligence and cost, and Luna for efficient high-volume workloads.",
        "pricing_note": "Current Standard API pricing per 1M text tokens. Prompts above 272K input tokens use higher long-context rates. SXF retains the earlier GPT-5.6 Sol promotional record through November 30, 2026.",
        "modalities": "Text and image input · text output",
        "variants": [
            {
                "name": "GPT-5.6 Sol",
                "model_id": "gpt-5.6-sol",
                "positioning": "Flagship capability",
                "best_for": "Complex professional work, coding, research, computer use and demanding agentic workflows",
            },
            {
                "name": "GPT-5.6 Terra",
                "model_id": "gpt-5.6-terra",
                "positioning": "Intelligence / cost balance",
                "best_for": "Everyday production workloads that need strong reasoning at a lower unit cost than Sol",
            },
            {
                "name": "GPT-5.6 Luna",
                "model_id": "gpt-5.6-luna",
                "positioning": "Efficiency / volume",
                "best_for": "Cost-sensitive, high-volume and latency-conscious workloads",
            },
        ],
        "sources": [
            ("OpenAI · GPT-5.6 launch", "https://openai.com/index/gpt-5-6/"),
            ("OpenAI API · GPT-5.6 model guidance", "https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.6"),
            ("OpenAI API · GPT-5.6 Sol", "https://developers.openai.com/api/docs/models/gpt-5.6-sol"),
            ("OpenAI API · GPT-5.6 Terra", "https://developers.openai.com/api/docs/models/gpt-5.6-terra"),
            ("OpenAI API · GPT-5.6 Luna", "https://developers.openai.com/api/docs/models/gpt-5.6-luna"),
            ("OpenAI API · Multi-agent", "https://developers.openai.com/api/docs/guides/responses-multi-agent"),
            ("OpenAI Help · GPT-5.6 availability", "https://help.openai.com/en/articles/20001354-gpt-5-6"),
        ],
        "faq": [
            ("What is GPT-5.6?", "GPT-5.6 is an OpenAI model family introduced in 2026. It includes Sol for flagship capability, Terra for a balance of intelligence and cost, and Luna for efficient high-volume workloads."),
            ("What does the gpt-5.6 API alias use?", "OpenAI states that the gpt-5.6 alias routes requests to GPT-5.6 Sol."),
            ("What is the GPT-5.6 context window?", "GPT-5.6 Sol, Terra and Luna each list a 1,050,000-token context window and up to 128,000 output tokens."),
            ("How much does GPT-5.6 cost?", "See the Standard API table for Sol, Terra and Luna rates per million tokens. Cached-input rates are lower, and prompts above 272K input tokens use higher rates."),
            ("Which GPT-5.6 model should I use?", "Use Sol when quality and complex reasoning matter most, Terra when you want a stronger cost-performance balance, and Luna when throughput and cost are primary constraints."),
            ("Does GPT-5.6 support reasoning effort?", "Yes. OpenAI documents none, low, medium, high, xhigh and max reasoning effort for the GPT-5.6 family, with medium as the default."),
            ("Does GPT-5.6 support tools and agents?", "Yes. OpenAI documents tool use through the Responses API, including web search, file search, code interpreter, hosted shell, computer use, MCP and beta multi-agent orchestration."),
            ("Is GPT-5.6 still relevant after GPT-6?", "Yes. GPT-6 is the newer generation, but GPT-5.6 remains an available production family across OpenAI products and the API, with lower-cost Terra and Luna tiers that can be useful for cost-sensitive workloads."),
        ],
    },
    "GPT-6": {
        "provider": "OpenAI",
        "summary": "GPT-6 is OpenAI’s current flagship model family, spanning Astra for the hardest end-to-end work, Sol for demanding coding and agentic workflows, and Luna for efficient high-volume tasks.",
        "pricing_note": "Standard API pricing per 1M text tokens for prompts up to 272K input tokens. Longer prompts use higher rates.",
        "modalities": "Text and image input · text output",
        "variants": [
            {
                "name": "GPT-6 Astra",
                "model_id": "gpt-6-astra",
                "positioning": "Highest capability",
                "best_for": "Complex reasoning, coding, computer use, research and document creation",
                "released": "Sep 3, 2026",
            },
            {
                "name": "GPT-6 Sol",
                "model_id": "gpt-6-sol",
                "positioning": "Capability / cost balance",
                "best_for": "Complex coding and agentic workflows",
                "released": "Sep 22, 2026",
            },
            {
                "name": "GPT-6 Luna",
                "model_id": "gpt-6-luna",
                "positioning": "Efficiency",
                "best_for": "Focused, high-volume and cost-sensitive workloads",
                "released": "Sep 22, 2026",
            },
        ],
        "sources": [
            ("OpenAI model catalog", "https://developers.openai.com/api/docs/models"),
            ("OpenAI API pricing", "https://developers.openai.com/api/docs/pricing"),
            ("GPT-6 model guidance", "https://developers.openai.com/api/docs/guides/latest-model"),
            ("OpenAI API changelog", "https://developers.openai.com/api/docs/changelog"),
        ],
        "faq": [
            ("What models are in the GPT-6 family?", "OpenAI currently lists GPT-6 Astra, GPT-6 Sol and GPT-6 Luna as the flagship GPT-6 family."),
            ("What is the GPT-6 context window?", "Astra, Sol and Luna each have a 1,050,000-token context window and support up to 128,000 output tokens."),
            ("How much does GPT-6 cost in the API?", "For Standard API requests up to 272K input tokens, Astra is $10 input / $50 output per 1M tokens, Sol is $2 / $10, and Luna is $0.10 / $0.50. Cached-input rates are lower."),
            ("What is each GPT-6 model for?", "OpenAI positions Astra for the hardest end-to-end work, Sol for complex coding and agentic workflows, and Luna for efficient high-volume tasks."),
        ],
    }
}

def model_reference(name):
    if name == "Claude Opus 5.5":
        return MODEL_REFERENCE["Claude Opus 5.5"]
    if name == "GPT-5.6":
        return MODEL_REFERENCE["GPT-5.6"]
    if name == "GPT-6" or name.startswith("GPT-6 "):
        return MODEL_REFERENCE["GPT-6"]
    return None


def gpt56_reference_html():
    ref = MODEL_REFERENCE["GPT-5.6"]
    verified = datetime.now(timezone.utc).date().isoformat()
    variants = [catalog_reference_variant(v) for v in ref["variants"]]
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label, url in ref["sources"]
    )
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in ref["faq"]
    )
    cards = "".join(
        f'''<article class="model-family-card">
          <span>{escape(v["positioning"])}</span>
          <h3>{escape(v["name"])}</h3>
          <p>{escape(v["best_for"])}.</p>
          <div class="model-family-spec"><b>{escape(v["model_id"])}</b><small>{escape(v["context"])} context · {escape(v["max_output"])} max output</small></div>
          <div class="model-family-price"><strong>{escape(v["input_price"])}</strong><small>input</small><strong>{escape(v["output_price"])}</strong><small>output / 1M</small></div>
          <a href="{escape(v["source"], quote=True)}" target="_blank" rel="noopener noreferrer">Official model page ↗</a>
        </article>'''
        for v in variants
    )
    return f'''<section class="model-reference model-reference-deep shell">
      <div class="model-reference-intro">
        <div class="model-reference-copy">
          <p class="eyebrow">MODEL REFERENCE</p>
          <h2>GPT-5.6 at a glance.</h2>
          <p>GPT-5.6 is OpenAI’s 2026 model family for production reasoning, coding, knowledge work and agentic workflows. The family has three durable tiers: Sol for flagship capability, Terra for a balance of intelligence and cost, and Luna for efficient high-volume work.</p>
          <p>The unsuffixed API alias <code>gpt-5.6</code> routes to <strong>GPT-5.6 Sol</strong>. That distinction matters: “GPT-5.6” can refer to the family in product discussions, while the API alias resolves to the Sol tier.</p>
          <p class="reference-note">Introduced July 9, 2026 · {escape(ref["modalities"])} · Last verified {escape(verified)}</p>
        </div>
        <div class="model-fact-grid">
          <div><span>FAMILY</span><strong>Sol · Terra · Luna</strong></div>
          <div><span>API ALIAS</span><strong>gpt-5.6 → Sol</strong></div>
          <div><span>CONTEXT WINDOW</span><strong>1,050,000</strong><small>tokens across family</small></div>
          <div><span>MAX OUTPUT</span><strong>128,000</strong><small>tokens across family</small></div>
          <div><span>KNOWLEDGE CUTOFF</span><strong>Feb 16, 2026</strong></div>
          <div><span>DEFAULT REASONING</span><strong>Medium</strong><small>none → max supported</small></div>
        </div>
      </div>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">FAMILY MAP</p><h2>Three GPT-5.6 tiers, three cost profiles.</h2><p>The models share the same large context and output limits, but target different quality, latency and cost envelopes.</p></div>
        <div class="model-family-grid">{cards}</div>
        <p class="reference-note">{escape(ref["pricing_note"])}</p>
      </section>

      <section class="model-deep-section model-split">
        <div>
          <p class="eyebrow">WHAT GPT-5.6 IS</p>
          <h2>A production reasoning family, not one single model.</h2>
          <p>OpenAI introduced GPT-5.6 as a family designed to improve performance per dollar across complex work. Sol is the flagship tier and roughly takes the place of the unsuffixed flagship position from earlier GPT-5 families. Terra is the balanced tier, while Luna is optimized for cost-sensitive throughput.</p>
          <p>For developers, that means model selection can happen inside one generation without changing the overall API architecture. You can reserve Sol for the tasks where additional reasoning materially changes the result, move repeatable production work to Terra, and use Luna where volume and unit economics dominate.</p>
          <p>GPT-5.6 is no longer OpenAI’s newest generation—GPT-6 now occupies that position—but GPT-5.6 remains a current production family with documented API support and distinct lower-cost tiers.</p>
        </div>
        <aside class="model-side-note">
          <span>MODEL SELECTION RULE</span>
          <strong>Choose the cheapest tier that passes your real evaluation.</strong>
          <p>Do not select Sol simply because it is the flagship. Benchmark representative tasks at the reasoning effort you actually plan to use, then compare quality, latency and total token cost.</p>
        </aside>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">CAPABILITIES</p><h2>What GPT-5.6 is designed to do well.</h2></div>
        <div class="model-capability-grid">
          <article><span>REASONING</span><h3>Adjustable reasoning effort</h3><p>GPT-5.6 supports none, low, medium, high, xhigh and max reasoning effort. OpenAI recommends medium as a balanced starting point, then measuring whether higher effort creates a real quality gain.</p></article>
          <article><span>CODING</span><h3>Complex software work</h3><p>OpenAI positions GPT-5.6 for coding and production workflows, with stronger token efficiency and improved frontend design judgment compared with earlier models.</p></article>
          <article><span>AGENTS</span><h3>Tool-oriented workflows</h3><p>The Responses API supports programmatic tool calling, persisted reasoning and agent workflows. Multi-agent orchestration is available in beta across GPT-5.6 models.</p></article>
          <article><span>VISION</span><h3>Text + image input</h3><p>The family accepts image input and text input, with text output. Current model pages do not list native audio or video support for these models.</p></article>
          <article><span>LONG CONTEXT</span><h3>1.05M-token context</h3><p>All three variants list a 1,050,000-token context window and up to 128,000 output tokens, enabling large repositories, document sets and long-running workflows.</p></article>
          <article><span>EFFICIENCY</span><h3>Tiered price-performance</h3><p>Sol, Terra and Luna let the same application route different task classes to different cost envelopes instead of treating every request as a flagship-model request.</p></article>
        </div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">API & TOOLS</p><h2>GPT-5.6 in the OpenAI API.</h2><p>For reasoning and tool-calling workflows, OpenAI recommends the Responses API rather than treating the model as a simple text-completion endpoint.</p></div>
        <div class="model-api-grid">
          <div><span>RESPONSES API</span><strong>Recommended for reasoning + tools</strong><p>Use the Responses API for multi-turn reasoning, function calling and agent workflows.</p></div>
          <div><span>PROGRAMMATIC TOOL CALLING</span><strong>Model-written coordination logic</strong><p>GPT-5.6 can coordinate eligible tools and intermediate results in a hosted runtime.</p></div>
          <div><span>MULTI-AGENT</span><strong>Beta across GPT-5.6</strong><p>A root model can delegate parallel work to subagents and synthesize the outputs in one workflow.</p></div>
          <div><span>TOOLS</span><strong>Web, files, code, shell, computer use, MCP</strong><p>OpenAI’s current Sol model page lists web search, file search, code interpreter, hosted shell, computer use, MCP, tool search and more.</p></div>
          <div><span>STRUCTURED OUTPUTS</span><strong>Supported</strong><p>Useful for production applications that need machine-readable model results rather than free-form prose.</p></div>
          <div><span>FINE-TUNING</span><strong>Not currently supported</strong><p>OpenAI’s current GPT-5.6 Sol model page does not list fine-tuning support.</p></div>
        </div>
      </section>

      <section class="model-deep-section model-split">
        <div>
          <p class="eyebrow">REASONING MODES</p>
          <h2>Standard effort, max effort and Pro mode.</h2>
          <p><strong>Reasoning effort</strong> controls how much reasoning the model applies within a request. GPT-5.6 supports six levels from none through max, and defaults to medium. Lower settings generally favor latency and cost; higher settings are appropriate only when the workload shows a measurable quality benefit.</p>
          <p><strong>Pro mode</strong> is separate from reasoning effort. Instead of switching to a separate GPT-5.6 Pro model slug, OpenAI documents <code>reasoning.mode: "pro"</code> on the selected GPT-5.6 model. Pro mode performs more model work and is intended for difficult, quality-first tasks that can tolerate higher latency and token usage.</p>
          <p>GPT-5.6 also changed reasoning persistence: the family can reuse compatible reasoning across turns within the same GPT-5.6 family. That can matter in long, tool-heavy workflows where goals and assumptions remain stable across multiple calls.</p>
        </div>
        <aside class="model-side-note">
          <span>PRACTICAL START</span>
          <strong>Start at medium, then evaluate one level lower and one higher.</strong>
          <p>OpenAI’s migration guidance explicitly recommends testing the same reasoning level used on an earlier model and one level lower, because GPT-5.6 can often reach the target quality with fewer tokens.</p>
        </aside>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>GPT-5.6 API pricing.</h2><p>Current Standard text-token rates per 1M tokens. Cached input is substantially cheaper, while very long prompts use higher rates.</p></div>
        <div class="model-price-grid">
          <article><span>GPT-5.6 SOL</span><strong>$4</strong><small>input / 1M</small><strong>$0.40</strong><small>cached input</small><strong>$20</strong><small>output / 1M</small></article>
          <article><span>GPT-5.6 TERRA</span><strong>$2</strong><small>input / 1M</small><strong>$0.20</strong><small>cached input</small><strong>$12</strong><small>output / 1M</small></article>
          <article><span>GPT-5.6 LUNA</span><strong>$0.20</strong><small>input / 1M</small><strong>$0.02</strong><small>cached input</small><strong>$1.20</strong><small>output / 1M</small></article>
        </div>
        <div class="model-caveat"><strong>Long-context pricing</strong><p>OpenAI’s current model pages state that prompts above 272K input tokens are priced at 2× the input rate and 1.5× the output rate for the full request. Cache writes are billed above ordinary uncached input, while cache reads receive a large discount.</p></div>
        <div class="model-caveat"><strong>Sol promotional pricing</strong><p>SXF’s $4 / $20 historical promotional record runs through November 30, 2026. The table shows the latest verified global Standard rate.</p></div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">AVAILABILITY</p><h2>Where GPT-5.6 is available.</h2></div>
        <div class="model-decision-grid">
          <article><span>OPENAI API</span><h3>Sol, Terra and Luna</h3><p>All three GPT-5.6 tiers are available through the API, with model-specific rate limits and tool support.</p></article>
          <article><span>CODEX</span><h3>GPT-5.6 across coding workflows</h3><p>OpenAI’s current help documentation lists Terra for Free and Go, with Sol, Terra and Luna available to higher plans in Codex.</p></article>
          <article><span>CHATGPT WORK</span><h3>Tier choice on paid plans</h3><p>Current help documentation lists Sol, Terra and Luna in Work for Plus, Pro, Business and Enterprise users.</p></article>
          <article><span>CHAT EXPERIENCE</span><h3>Sol and Luna remain product models</h3><p>OpenAI has continued to update Sol for paid ChatGPT use and Luna for the default Free/Go experience, while availability varies by plan and surface.</p></article>
        </div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">WHICH MODEL?</p><h2>Choose GPT-5.6 by workload, not by name.</h2></div>
        <div class="model-decision-grid">
          <article><span>CHOOSE SOL</span><h3>Quality-first complex work</h3><p>Use Sol for difficult coding, professional analysis, computer use, research and agentic tasks where additional reasoning changes the outcome enough to justify the higher unit cost.</p></article>
          <article><span>CHOOSE TERRA</span><h3>Balanced production workloads</h3><p>Use Terra when the application needs strong reasoning but does not consistently benefit from Sol’s extra capability. It is the natural tier to evaluate for everyday production routing.</p></article>
          <article><span>CHOOSE LUNA</span><h3>High-volume efficiency</h3><p>Use Luna for classification, extraction, focused transformations and other repeatable workloads where throughput and price matter more than maximum reasoning depth.</p></article>
          <article><span>USE GPT-6 INSTEAD</span><h3>When you need the newer frontier</h3><p>GPT-6 is OpenAI’s newer generation. For new high-capability systems, compare GPT-5.6 against GPT-6 rather than assuming the older family remains the best quality choice.</p><a href="/models/gpt-6/">Open GPT-6 reference ↗</a></article>
        </div>
      </section>

      <section class="model-deep-section model-split">
        <div>
          <p class="eyebrow">MIGRATION</p>
          <h2>Moving from GPT-5.5 or GPT-5.4.</h2>
          <p>OpenAI recommends beginning with your current reasoning setting rather than automatically raising effort on GPT-5.6. Test the same setting and one level lower on representative workloads, then compare quality, latency and token use.</p>
          <p>For applications that use tools or multi-step reasoning, migration is also a chance to move toward the Responses API and evaluate persisted reasoning, Programmatic Tool Calling and beta multi-agent orchestration. Do not change model, API architecture and agent permissions all at once unless you can isolate the effect of each change in evaluation.</p>
          <p>Older GPT-5 and o3 snapshots are also on a published deprecation path, with OpenAI listing GPT-5.6 Sol, Terra and Luna as replacement directions for several older GPT-5 tiers.</p>
        </div>
        <aside class="model-side-note">
          <span>MIGRATION CHECK</span>
          <strong>Evaluate on production-like tasks.</strong>
          <p>Compare acceptance rate, token usage, latency, tool errors and human correction—not only a general benchmark score.</p>
        </aside>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to keep in mind.</h2></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>GPT-6 is newer.</strong><p>GPT-5.6 remains useful, but “latest” and “highest capability” now refer to the GPT-6 generation for many workloads.</p></div>
          <div><span>02</span><strong>Long context is not free context.</strong><p>A 1.05M-token window is a capacity limit, not a reason to send unnecessary data. Very long prompts cost more and can increase latency.</p></div>
          <div><span>03</span><strong>Benchmarks are workload-specific.</strong><p>OpenAI’s launch evaluations are useful evidence, but production routing should still be based on your own task distribution and acceptance criteria.</p></div>
          <div><span>04</span><strong>Tool access changes the risk model.</strong><p>Agents that can browse, execute code, use MCP or call business systems need permission, sandboxing and approval controls around the model.</p></div>
          <div><span>05</span><strong>Pricing can change.</strong><p>Production cost models should reference the current official model page.</p></div>
          <div><span>06</span><strong>Fine-tuning is not listed.</strong><p>The current Sol model page lists fine-tuning as unsupported; use prompting, tools, retrieval and model routing where appropriate instead of assuming a fine-tuned GPT-5.6 endpoint exists.</p></div>
        </div>
        <div class="model-related-links">
          <a href="/guides/best-ai-coding-tools/"><span>CODING WORKFLOWS</span><strong>Best AI Coding Tools in 2026</strong><b>↗</b></a>
          <a href="/guides/gpt-6-vs-claude/"><span>NEWER FRONTIER</span><strong>GPT-6 vs Claude</strong><b>↗</b></a>
          <a href="/guides/ai-agent-security/"><span>AGENT CONTROLS</span><strong>AI Agent Security</strong><b>↗</b></a>
        </div>
      </section>

      <div class="model-reference-lower">
        <div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{source_links}</div>
        <div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div>
      </div>
    </section>'''


def claude_opus_55_reference_html():
    ref = MODEL_REFERENCE["Claude Opus 5.5"]
    verified = datetime.now(timezone.utc).date().isoformat()
    catalog = catalog_display_model("claude-opus-5-5")
    standard = active_standard_price("claude-opus-5-5")
    fable = catalog_display_model("claude-fable-5-1")
    sonnet = catalog_display_model("claude-sonnet-5")
    haiku = catalog_display_model("claude-haiku-4-5-20251001")
    sources = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label, url in ref["sources"]
    )
    faq = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in ref["faq"]
    )
    return f'''<section class="model-reference model-reference-deep shell">
      <div class="model-reference-intro">
        <div class="model-reference-copy">
          <p class="eyebrow">MODEL REFERENCE</p>
          <h2>Claude Opus 5.5 at a glance.</h2>
          <p>Claude Opus 5.5 is Anthropic’s current Opus model for long-running agentic coding, complex knowledge work and enterprise workflows. It sits below Claude Fable 5.1 in the current capability ladder, but Anthropic recommends Opus 5.5 as the starting point for most demanding workloads because it combines strong capability with materially lower cost.</p>
          <p>The model uses the fixed API ID <code>claude-opus-5-5</code>. It has a 1 million-token context window, supports up to 128,000 output tokens, accepts text and images, and uses adaptive thinking on every request.</p>
          <p class="reference-note">Released September 22, 2026 · Active / latest Opus · Retirement not sooner than September 22, 2027 · Last verified {escape(verified)}</p>
        </div>
        <div class="model-fact-grid">
          <div><span>MODEL ID</span><strong>claude-opus-5-5</strong></div>
          <div><span>CONTEXT WINDOW</span><strong>{escape(catalog["context"])}</strong><small>tokens</small></div>
          <div><span>MAX OUTPUT</span><strong>{escape(catalog["max_output"])}</strong><small>standard API tokens</small></div>
          <div><span>KNOWLEDGE CUTOFF</span><strong>{escape(catalog["knowledge_cutoff"])}</strong></div>
          <div><span>STANDARD INPUT</span><strong>{escape(catalog["input_price"])}</strong><small>/ 1M tokens</small></div>
          <div><span>STANDARD OUTPUT</span><strong>{escape(catalog["output_price"])}</strong><small>/ 1M tokens</small></div>
        </div>
      </div>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">POSITIONING</p><h2>Where Opus 5.5 sits in the current Claude lineup.</h2><p>Anthropic’s current lineup separates maximum capability, complex production work, everyday speed and low-cost throughput more explicitly than earlier Claude generations.</p></div>
        <div class="model-family-grid">
          <article class="model-family-card">
            <span>HIGHEST AVAILABLE CAPABILITY</span><h3>Claude Fable 5.1</h3>
            <p>Anthropic’s highest-capability generally available model for demanding reasoning and long-horizon agentic work.</p>
            <div class="model-family-spec"><b>{escape(fable["context"])} context · {escape(fable["max_output"])} output</b><small>Adaptive thinking · default effort high</small></div>
            <div class="model-family-price"><strong>{escape(fable["input_price"])}</strong><small>input / 1M</small><strong>{escape(fable["output_price"])}</strong><small>output / 1M</small></div>
          </article>
          <article class="model-family-card">
            <span>CURRENT OPUS / START HERE</span><h3>Claude Opus 5.5</h3>
            <p>Built for long-running agentic coding and knowledge work. Anthropic recommends it as the starting point for most complex workloads.</p>
            <div class="model-family-spec"><b>{escape(catalog["context"])} context · {escape(catalog["max_output"])} output</b><small>Adaptive thinking always on · default effort medium</small></div>
            <div class="model-family-price"><strong>{escape(catalog["input_price"])}</strong><small>input / 1M</small><strong>{escape(catalog["output_price"])}</strong><small>output / 1M</small></div>
          </article>
          <article class="model-family-card">
            <span>SPEED / CAPABILITY BALANCE</span><h3>Claude Sonnet 5</h3>
            <p>Designed for everyday coding, agentic and enterprise workloads where latency and unit economics matter more.</p>
            <div class="model-family-spec"><b>{escape(sonnet["context"])} context · {escape(sonnet["max_output"])} output</b><small>Adaptive thinking · default effort high</small></div>
            <div class="model-family-price"><strong>{escape(sonnet["input_price"])}</strong><small>input / 1M</small><strong>{escape(sonnet["output_price"])}</strong><small>output / 1M</small></div>
          </article>
        </div>
        <p class="reference-note">Claude Haiku 4.5 remains the lower-cost, lower-latency tier at {escape(haiku["input_price"])} input / {escape(haiku["output_price"])} output per 1M tokens with a {escape(haiku["context"])}-token context window.</p>
      </section>

      <section class="model-deep-section model-split">
        <div>
          <p class="eyebrow">WHAT CHANGED</p>
          <h2>Opus 5.5 is an efficiency-focused upgrade over Opus 5.</h2>
          <p>Anthropic introduced Opus 5.5 as a major improvement over Opus 5 while lowering the token price. Standard API pricing fell from $5 input / $25 output per million tokens on Opus 5 to $4 / $20 on Opus 5.5. Anthropic also prices cache reads at $0.20 per million tokens, down from $0.50 on Opus 5.</p>
          <p>The company says typical workloads cost about 40% less to run than Opus 5 once lower per-token pricing and fewer tokens per completed task are considered together. That figure is an Anthropic estimate rather than an independent universal result; actual savings depend on prompt structure, effort level, tool calls and task completion behavior.</p>
          <p>For developers, the more important change is that Opus 5.5 is not simply “Opus 5 but cheaper.” Its thinking behavior, forced tool-use rules and computer-use integration changed in ways that can break existing API code.</p>
        </div>
        <aside class="model-side-note">
          <span>PRACTICAL POSITION</span>
          <strong>Start with Opus 5.5 before paying for Fable 5.1.</strong>
          <p>Anthropic’s current model-selection guidance says most complex workloads should begin with Opus 5.5. Move up only when your own evaluations at higher effort still miss the required quality.</p>
        </aside>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">CAPABILITIES</p><h2>What Claude Opus 5.5 is built for.</h2></div>
        <div class="model-capability-grid">
          <article><span>AGENTIC CODING</span><h3>Long-running software work</h3><p>Anthropic positions Opus 5.5 for multihour coding sessions, large refactors, codebase migrations, audits and complex systems engineering where an agent must stay coherent across many steps.</p></article>
          <article><span>KNOWLEDGE WORK</span><h3>Analysis carried to finished output</h3><p>The model is designed for professional analysis, research, financial and business workflows, and complex tasks that require synthesis rather than a single short answer.</p></article>
          <article><span>TOOL USE</span><h3>Multi-step agent loops</h3><p>Adaptive thinking is designed to work between tool calls, allowing the model to reason after new evidence arrives instead of planning only once at the beginning.</p></article>
          <article><span>VISION</span><h3>Text and image input</h3><p>Opus 5.5 accepts text and images and returns text. Anthropic highlights improved reading of charts, diagrams, screenshots and other dense visual inputs.</p></article>
          <article><span>LONG CONTEXT</span><h3>1M-token context</h3><p>The one-million-token window supports large repositories, long document collections and extended agent histories, although context capacity should not be confused with guaranteed retrieval quality.</p></article>
          <article><span>COMPUTER USE</span><h3>Updated computer-use stack</h3><p>Opus 5.5 supports computer-use workflows, but Claude API and Google Cloud integrations must use Anthropic’s newer computer toolset rather than the older computer_20251124 tool.</p></article>
        </div>
      </section>

      <section class="model-deep-section model-split">
        <div>
          <p class="eyebrow">ADAPTIVE THINKING</p>
          <h2>Thinking is always on; effort is the control.</h2>
          <p>Claude Opus 5.5 uses <strong>adaptive thinking on every request</strong>. Unlike Opus 5, thinking cannot be disabled. Anthropic’s API documentation says requests that explicitly try to disable thinking—or that use the older manual token-budget thinking mode—return an invalid-request error.</p>
          <p>The <strong>effort</strong> parameter controls how much reasoning the model applies. Opus 5.5 defaults to <code>medium</code>, while Opus 5 defaulted to high. That means simply changing the model ID can change both latency and token use even when the rest of the request remains the same.</p>
          <p>Anthropic recommends re-running an effort sweep during migration. The goal is not to maximize effort; it is to find the lowest setting that consistently clears the quality bar on your production tasks.</p>
        </div>
        <aside class="model-side-note">
          <span>EFFORT RULE</span>
          <strong>Medium is the starting point, not a quality ceiling.</strong>
          <p>Evaluate lower settings for cost-sensitive tasks and higher settings for difficult coding, research and long-horizon agent work. Use task-specific evals rather than assuming max effort is always better.</p>
        </aside>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>Claude Opus 5.5 API pricing.</h2><p>Anthropic’s current token pricing separates ordinary inference, prompt caching, batch processing and Fast mode.</p></div>
        <div class="model-price-grid">
          <article><span>STANDARD</span><strong>{escape(catalog["input_price"])}</strong><small>input / 1M</small><strong>{escape(catalog["output_price"])}</strong><small>output / 1M</small></article>
          <article><span>PROMPT CACHE</span><strong>{escape(catalog["cached_price"])}</strong><small>cache read / 1M</small><strong>{escape(catalog_price_label(standard["cache_write_5m"]))}</strong><small>5-minute cache write / 1M</small></article>
          <article><span>FAST MODE</span><strong>{escape(catalog_price_label(standard["input"] * 2))}</strong><small>input / 1M</small><strong>{escape(catalog_price_label(standard["output"] * 2))}</strong><small>output / 1M</small></article>
        </div>
        <div class="model-caveat"><strong>One-hour cache writes</strong><p>The official model page lists 1-hour cache writes at {escape(catalog_price_label(standard["cache_write_1h"]))} per million tokens. Cache economics can matter significantly for long-running agents that repeatedly reuse a large stable prompt or repository context.</p></div>
        <div class="model-caveat"><strong>Batch API</strong><p>Anthropic lists a 50% discount on input and output for Batch API workloads. Opus 5.5 also supports a beta 300K maximum output in Batch API, above the normal 128K output limit.</p></div>
        <div class="model-caveat"><strong>US-only inference</strong><p>Anthropic states that US-only inference is available at 1.1× standard input and output pricing for workloads with that residency requirement.</p></div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">FAST MODE</p><h2>Fast mode trades price for up to 2.5× higher output speed.</h2></div>
        <div class="model-api-grid">
          <div><span>WHERE</span><strong>Claude Code + Claude Platform</strong><p>Anthropic currently offers Fast mode for Opus 5.5 in Claude Code and through the Claude Platform.</p></div>
          <div><span>SPEED</span><strong>Up to 2.5× faster</strong><p>The advertised improvement is output speed, not a separate capability tier. Real end-to-end gains still depend on tools, network latency and task structure.</p></div>
          <div><span>PRICE</span><strong>{escape(catalog_price_label(standard["input"] * 2))} input / {escape(catalog_price_label(standard["output"] * 2))} output</strong><p>Fast mode doubles the standard per-token rates, so it makes the most sense when wall-clock latency is worth more than the extra inference cost.</p></div>
        </div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">MIGRATION</p><h2>Moving from Claude Opus 5 to Opus 5.5.</h2><p>This upgrade has real breaking changes. Treat it as an API migration, not only a model-ID swap.</p></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>Thinking cannot be disabled.</strong><p>Remove disabled-thinking configurations and old manual thinking budgets. Opus 5.5 uses adaptive thinking with effort as the control.</p></div>
          <div><span>02</span><strong>Forced tool choice changed.</strong><p>Requests that force tool use with older tool_choice patterns can error. Anthropic recommends auto tool selection with strict tool use or structured outputs where appropriate.</p></div>
          <div><span>03</span><strong>Thinking blocks are conversation state.</strong><p>Pass thinking blocks back unchanged in tool-use loops. Routing a live conversation across incompatible models can discard or invalidate that reasoning state.</p></div>
          <div><span>04</span><strong>Computer-use integration changed.</strong><p>On the Claude API and Google Cloud, the earlier computer_20251124 tool is not accepted. Use the newer computer toolset documented for Opus 5.5.</p></div>
          <div><span>05</span><strong>Progress-update response shape changed.</strong><p>Text between tool calls can appear inside thinking blocks. Interfaces that previously streamed those text blocks may need an explicit display mode to show user-facing progress.</p></div>
          <div><span>06</span><strong>Refusals have richer categories.</strong><p>Applications should handle stop_reason refusal and the associated stop_details category instead of assuming every HTTP 200 response contains a normal completion.</p></div>
        </div>
        <div class="model-caveat"><strong>Migration practice</strong><p>Update the model ID, re-run effort sweeps, test tool loops and response parsing in development, then re-baseline cost, latency and task acceptance before moving production traffic.</p></div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">AVAILABILITY</p><h2>Where Claude Opus 5.5 is available.</h2></div>
        <div class="model-decision-grid">
          <article><span>CLAUDE</span><h3>Pro, Max, Team & Enterprise</h3><p>Anthropic lists Opus 5.5 for paid Claude users on Pro, Max, Team and Enterprise plans.</p></article>
          <article><span>CLAUDE PLATFORM</span><h3>Native API access</h3><p>Use the fixed model ID <code>claude-opus-5-5</code> on the Claude API. The model is active and currently marked as the latest Opus release.</p></article>
          <article><span>CLOUD PLATFORMS</span><h3>AWS, Google Cloud & Microsoft Foundry</h3><p>Anthropic lists Opus 5.5 across Amazon Bedrock, Claude Platform on AWS, Google Cloud and Microsoft Foundry.</p></article>
          <article><span>GITHUB COPILOT</span><h3>Agentic coding surface</h3><p>GitHub makes Opus 5.5 available to Copilot Pro+, Max, Business and Enterprise users across supported IDE, CLI, coding-agent and GitHub surfaces.</p></article>
        </div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">EVIDENCE</p><h2>How to read the performance claims.</h2><p>Anthropic reports strong gains in coding, agentic work and knowledge work, but benchmark results should be interpreted with their harness and effort settings intact.</p></div>
        <div class="model-capability-grid">
          <article><span>FRONTIERCODE</span><h3>54.6% at default effort</h3><p>Anthropic reports Opus 5.5 at 54.6% on FrontierCode v1.1 at medium effort. The comparison uses Anthropic’s stated evaluation setup and should not be treated as a universal coding score.</p></article>
          <article><span>CURSORBENCH</span><h3>52.5% in Anthropic’s report</h3><p>Anthropic reports a 52.5% result on CursorBench 4.0 and describes fewer tokens and steps than earlier Opus models in several coding workflows.</p></article>
          <article><span>KNOWLEDGE WORK</span><h3>Efficiency is a central claim</h3><p>Across Anthropic’s launch material and early-customer evaluations, the recurring claim is similar quality or higher task success with fewer tokens and shorter agent trajectories.</p></article>
        </div>
        <div class="model-caveat"><strong>SXF interpretation</strong><p>Use vendor benchmarks to identify workloads worth testing, not to select a model automatically. Reproduce representative tasks with your prompts, tools, repository or documents, and measure accepted output, human correction, latency and total cost.</p></div>
      </section>

      <section class="model-deep-section model-split">
        <div>
          <p class="eyebrow">SAFETY & OPERATIONS</p>
          <h2>A stronger model still needs system-level controls.</h2>
          <p>Anthropic says Opus 5.5 improved its internal alignment and prompt-injection evaluations and ships with additional safeguards for high-capability domains. It also supports zero data retention on eligible API configurations and includes watermarking measures for text output.</p>
          <p>Those controls do not replace application security. A long-running coding or computer-use agent can still access files, credentials, tools and external systems. Production deployments should constrain permissions, sandbox execution where practical, require approval for consequential actions and preserve enough telemetry to reconstruct what the agent did.</p>
          <p>For GitHub Copilot specifically, the model inherits GitHub’s product-level policies, supported surfaces and usage-based billing. Treat that as a distinct deployment environment from direct Anthropic API use.</p>
        </div>
        <aside class="model-side-note">
          <span>SECURITY RULE</span>
          <strong>Model resistance is not authorization.</strong>
          <p>Even a model with stronger prompt-injection performance should not receive broader data or tool permissions than the task requires.</p>
          <a href="/guides/ai-agent-security/">AI Agent Security ↗</a>
        </aside>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">WHEN TO USE IT</p><h2>Choose Opus 5.5 by workload.</h2></div>
        <div class="model-decision-grid">
          <article><span>CHOOSE OPUS 5.5</span><h3>Complex agentic coding</h3><p>Use it when a coding agent must remain coherent across a large repository, many tool calls and long execution windows, but Fable-level pricing is difficult to justify.</p></article>
          <article><span>CHOOSE OPUS 5.5</span><h3>High-value knowledge work</h3><p>Use it for research, professional analysis, document-heavy work and complex business tasks where the quality of synthesis matters more than minimum latency.</p></article>
          <article><span>CHOOSE SONNET 5</span><h3>Everyday production work</h3><p>Evaluate Sonnet 5 when speed and cost dominate and the workload does not consistently benefit from Opus 5.5’s additional capability.</p></article>
          <article><span>CHOOSE FABLE 5.1</span><h3>When Opus evals still fail</h3><p>Move up when high-effort Opus 5.5 still misses the quality bar on demanding reasoning, research or long-horizon agentic tasks.</p><a href="/models/claude-fable-5-1/">Open Fable 5.1 reference ↗</a></article>
        </div>
        <div class="model-related-links">
          <a href="/compare/claude-opus-5-5-vs-gemini-3-8-flash/"><span>DIRECT COMPARISON</span><strong>Claude Opus 5.5 vs Gemini 3.8 Flash</strong><b>↗</b></a>
          <a href="/compare/gpt-6-sol-vs-claude-opus-5-5/"><span>DIRECT COMPARISON</span><strong>GPT-6 Sol vs Claude Opus 5.5</strong><b>↗</b></a>
          <a href="/guides/gpt-6-vs-claude/"><span>FRONTIER COMPARISON</span><strong>GPT-6 vs Claude in 2026</strong><b>↗</b></a>
        </div>
      </section>

      <section class="model-deep-section">
        <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to keep in mind.</h2></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>Fable 5.1 is above it in capability.</strong><p>Opus 5.5 is the current Opus model, but Anthropic positions Fable 5.1 as the higher-capability option for the hardest generally available workloads.</p></div>
          <div><span>02</span><strong>Always-on thinking changes integration behavior.</strong><p>This is not a drop-in replacement for configurations that depended on disabling thinking or manually budgeting thinking tokens.</p></div>
          <div><span>03</span><strong>One million tokens is capacity, not an instruction to fill it.</strong><p>Long contexts increase cost and can make retrieval, tool orchestration and debugging harder if applications send unnecessary material.</p></div>
          <div><span>04</span><strong>Vendor benchmarks are not your production benchmark.</strong><p>Anthropic’s launch results are useful evidence, but cost and success rate can change materially with a different harness, tool set, effort level or repository.</p></div>
          <div><span>05</span><strong>Safeguard behavior is part of the API contract.</strong><p>Applications should handle refusals and model-specific fallback behavior explicitly rather than treating them as unexpected text-generation failures.</p></div>
          <div><span>06</span><strong>Cloud and Copilot surfaces differ.</strong><p>Model availability, tool integrations, billing and policy controls depend on whether you use Anthropic directly, a cloud provider or GitHub Copilot.</p></div>
        </div>
      </section>

      <div class="model-reference-lower">
        <div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{sources}</div>
        <div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq}</div>
      </div>
    </section>'''

def model_reference_html(name):
    if name == "Claude Opus 5.5":
        return claude_opus_55_reference_html()
    if name == "GPT-5.6":
        return gpt56_reference_html()
    ref = model_reference(name)
    if not ref:
        return ""

    variants = [catalog_reference_variant(v) for v in ref["variants"]]
    selected = next((v for v in variants if v["name"].lower() == name.lower()), None)
    focus = selected or None
    verified = datetime.now(timezone.utc).date().isoformat()

    if focus:
        facts = f'''<div class="model-fact-grid">
          <div><span>MODEL ID</span><strong>{escape(focus["model_id"])}</strong></div>
          <div><span>CONTEXT WINDOW</span><strong>{escape(focus["context"])}</strong><small>tokens</small></div>
          <div><span>MAX OUTPUT</span><strong>{escape(focus["max_output"])}</strong><small>tokens</small></div>
          <div><span>KNOWLEDGE CUTOFF</span><strong>{escape(focus["knowledge_cutoff"])}</strong></div>
          <div><span>STANDARD INPUT</span><strong>{escape(focus["input_price"])}</strong><small>/ 1M tokens</small></div>
          <div><span>STANDARD OUTPUT</span><strong>{escape(focus["output_price"])}</strong><small>/ 1M tokens</small></div>
        </div>'''
        intro = f'''<div class="model-reference-copy"><p class="eyebrow">MODEL REFERENCE</p><h2>{escape(name)} at a glance.</h2>
          <p>{escape(focus["best_for"])}. OpenAI lists a {escape(focus["context"])}-token context window, up to {escape(focus["max_output"])} output tokens and a {escape(focus["knowledge_cutoff"])} knowledge cutoff.</p>
          <p class="reference-note">Released {escape(focus["released"])} · {escape(ref["modalities"])} · Last verified {escape(verified)}</p></div>'''
    else:
        facts = '''<div class="model-fact-grid">
          <div><span>FAMILY</span><strong>3</strong><small>flagship variants</small></div>
          <div><span>CONTEXT WINDOW</span><strong>1,050,000</strong><small>tokens across family</small></div>
          <div><span>MAX OUTPUT</span><strong>128,000</strong><small>tokens across family</small></div>
          <div><span>INPUT</span><strong>Text + image</strong></div>
          <div><span>OUTPUT</span><strong>Text</strong></div>
          <div><span>PROVIDER</span><strong>OpenAI</strong></div>
        </div>'''
        intro = f'''<div class="model-reference-copy"><p class="eyebrow">MODEL REFERENCE</p><h2>GPT-6 family at a glance.</h2>
          <p>{escape(ref["summary"])}</p>
          <p class="reference-note">{escape(ref["modalities"])} · Last verified {escape(verified)}</p></div>'''

    rows = "".join(
        f'''<tr class="{"is-current" if focus and v["name"] == focus["name"] else ""}">
          <th scope="row"><a href="/models/{escape(slugify(v["name"]), quote=True)}/">{escape(v["name"])}</a><small>{escape(v["model_id"])}</small></th>
          <td>{escape(v["positioning"])}</td><td>{escape(v["context"])}</td><td>{escape(v["max_output"])}</td>
          <td>{escape(v["input_price"])}</td><td>{escape(v["cached_price"])}</td><td>{escape(v["output_price"])}</td>
        </tr>''' for v in variants
    )
    sources = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label, url in ref["sources"]
    )
    faq = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in ref["faq"]
    )
    cross_compare = ""
    if name == "GPT-6 Sol":
        cross_compare = (
            '<div class="model-related-links"><a href="/compare/gpt-6-sol-vs-gemini-3-8-flash/"><span>DIRECT COMPARISON</span><strong>GPT-6 Sol vs Gemini 3.8 Flash</strong><b>↗</b></a>'
            '<a href="/compare/gpt-6-sol-vs-claude-opus-5-5/"><span>DIRECT COMPARISON</span><strong>GPT-6 Sol vs Claude Opus 5.5</strong><b>↗</b></a>'
            '<a href="/guides/best-ai-coding-tools/"><span>CODING WORKFLOWS</span><strong>Best AI Coding Tools</strong><b>↗</b></a></div>'
        )
    elif name == "GPT-6 Astra":
        cross_compare = (
            '<div class="model-related-links"><a href="/compare/gpt-6-astra-vs-claude-fable-5-1/"><span>DIRECT COMPARISON</span><strong>GPT-6 Astra vs Claude Fable 5.1</strong><b>↗</b></a>'
            '<a href="/guides/gpt-6-vs-claude/"><span>FAMILY COMPARISON</span><strong>GPT-6 vs Claude</strong><b>↗</b></a>'
            '<a href="/guides/ai-agent-security/"><span>AGENT CONTROLS</span><strong>AI Agent Security</strong><b>↗</b></a></div>'
        )
    return f'''<section class="model-reference shell">
      <div class="model-reference-intro">{intro}{facts}</div>
      <div class="model-comparison">
        <div class="intel-section-head"><div><p class="eyebrow">FAMILY COMPARISON</p><h2>Astra, Sol and Luna.</h2></div><a class="comparison-cta" href="/compare/{GPT6_COMPARE_SLUG}/">Full decision guide ↗</a></div>
        <div class="model-table-wrap"><table><thead><tr><th>Model</th><th>Positioning</th><th>Context</th><th>Max output</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
        <p class="reference-note">{escape(ref["pricing_note"])}</p>
      </div>
      {cross_compare}
      <div class="model-reference-lower">
        <div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{sources}</div>
        <div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq}</div>
      </div>
    </section>'''

def seo_quality(item):
    summary_len = len(clean_summary(item.get("summary", "")))
    score = 30 if summary_len >= 120 else 24 if summary_len >= 90 else 14 if summary_len >= 60 else 0
    factors = []

    if summary_len >= SEO_MIN_SUMMARY_CHARS:
        factors.append("substantive-source-summary")
    if SEO_STRONG_EVENT.search(item["title"]):
        score += 18
        factors.append("search-worthy-event")
    if extract_models(item["title"]):
        score += 18
        factors.append("named-model")

    signal = item.get("signal_score", 0)
    score += 15 if signal >= 55 else 12 if signal >= 45 else 9 if signal >= 38 else 3

    if item["category"] in {"Models", "Research", "Open Source"}:
        score += 8
        factors.append("durable-intelligence-layer")
    if SEO_HIGH_VALUE_TAGS.intersection(item.get("tags", [])):
        score += 10
        factors.append("high-value-topic")

    if item["category"] == "Models" and not SEO_STRONG_EVENT.search(item["title"]) and MODEL_CASE_STUDY.search(item["title"]):
        score -= 20
        factors.append("case-study-penalty")

    # Only source-backed, independently reviewed briefs receive this quality
    # credit. A short or generic unreviewed feed summary gains nothing.
    from signal_editorial_reviews import get_review
    review = get_review(item)
    if review and len(clean_summary(review.get("summary", ""))) >= 120 and len(review.get("evidence", [])) >= 3:
        score = max(score, 70)
        factors.append("verified-editorial-evidence")

    return max(0, min(100, score)), factors

def seo_signal_eligible(item, quality_score=None):
    summary_len = len(clean_summary(item.get("summary", "")))
    if summary_len < SEO_MIN_SUMMARY_CHARS:
        return False
    if quality_score is None:
        quality_score, _ = seo_quality(item)
    return quality_score >= SEO_MIN_QUALITY_SCORE

def shadow_quality_rejection_record(item, observed_at):
    summary_chars = len(clean_summary(item.get("summary", "")))
    failed_checks = []
    if summary_chars < SEO_MIN_SUMMARY_CHARS:
        failed_checks.append("summary_too_short")
    if item.get("seo_quality_score", 0) < SEO_MIN_QUALITY_SCORE:
        failed_checks.append("quality_score_below_threshold")
    return {
        "title": item["title"],
        "url": item["url"],
        "source": item["source"],
        "published": item["published"],
        "category": item["category"],
        "tags": item.get("tags", []),
        "signal_score": item.get("signal_score", 0),
        "seo_quality_score": item.get("seo_quality_score", 0),
        "seo_quality_factors": item.get("seo_quality_factors", []),
        "summary_chars": summary_chars,
        "rejection_stage": "quality",
        "rejection_reason": "seo_quality_gate",
        "failed_checks": failed_checks,
        "first_rejected_at": observed_at,
        "last_rejected_at": observed_at,
        "provenance": item.get("provenance"),
    }

def model_page_indexable(name, items):
    if slugify(name) == "gpt-live-transcribe":
        return True  # Verified, source-backed streaming audio model reference.
    if slugify(name) == "gemini-4":
        return True  # Source-verified authored Gemini 4 model family reference.
    if slugify(name) == "lfm2-5-24b-a2b":
        return True  # Original, verified MoE model technical guide.
    if slugify(name) == "lfm3":
        return True  # Verified, authored LFM3 model-family reference.
    if slugify(name) == "lfm2-5-vl-dspark":
        return True  # Authored, source-verified reference with dedicated SEO tests.
    substantive = [item for item in items if len(clean_summary(item.get("summary", ""))) >= SEO_MIN_SUMMARY_CHARS]
    if len(items) >= 2 and len(substantive) >= 2:
        return True
    return any(
        item.get("seo_eligible", seo_signal_eligible(item))
        and SEO_STRONG_EVENT.search(item["title"])
        for item in items
    )

def topic_page_indexable(items):
    substantive = sum(
        1 for item in items
        if len(clean_summary(item.get("summary", ""))) >= SEO_MIN_SUMMARY_CHARS
    )
    return len(items) >= 3 and substantive >= 2

def model_groups(items):
    groups = {}
    for item in items:
        for name in extract_models(item["title"]):
            groups.setdefault(name, []).append(item)
    return dict(sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0].lower())))

def tracked_models_html(items):
    groups = model_groups(items)
    cards = [
        '<a class="tracked-model" href="/models/pricing/"><span>DB</span><strong>Model Pricing</strong><small>API rates & calculator</small><b>↗</b></a>',
        '<a class="tracked-model" href="/providers/"><span>ORG</span><strong>Providers</strong><small>Verified model portfolios</small><b>↗</b></a>',
        '<a class="tracked-model" href="/models/claude-fable-5-1/"><span>REF</span><strong>Claude Fable 5.1</strong><small>Model reference</small><b>↗</b></a>',
        '<a class="tracked-model" href="/models/gemini-3-8-flash/"><span>REF</span><strong>Gemini 3.8 Flash</strong><small>Model reference</small><b>↗</b></a>'
    ]
    for name, matched in list(groups.items())[:12]:
        if name == "Gemini 3.8 Flash":
            continue
        cards.append(
            f'<a class="tracked-model" href="/models/{escape(slugify(name), quote=True)}/">'
            f'<span>{len(matched):02d}</span><strong>{escape(name)}</strong>'
            f'<small>{len(matched)} signal{"s" if len(matched) != 1 else ""}</small><b>↗</b></a>'
        )
    return "".join(cards)

def model_explorer_html():
    from build_model_index import build_index, rendered
    day = datetime.now(timezone.utc).date()
    # The full response digest also detects partial or mixed CDN deployments
    # where a price or capability changed without changing the model count.
    checksum = hashlib.sha256(rendered(build_index(MODEL_PRICING_CATALOG, day)).encode()).hexdigest()
    verified = MODEL_PRICING_CATALOG["source_verified"]
    models = MODEL_PRICING_CATALOG["models"]
    providers = sorted({model["provider"] for model in models})

    rows = []
    for index, model in enumerate(models):
        provenance = model["provenance"]
        spec_source = provenance["evidence"]["model_identity"]
        modalities = model.get("modalities", {}).get("input", [])
        pricing_status = model_pricing_status(model)
        basis = model.get("pricing_basis", {})
        meter = basis.get("meter")
        period = catalog_period_for_date(model, day)
        capabilities = model.get("capabilities", [])
        search = " ".join([
            model["model"], model["model_id"], model["provider"], " ".join(model.get("aliases", [])),
            model.get("family", ""), model.get("positioning", ""),
            " ".join(modalities), " ".join(capabilities), pricing_status, str(meter or ""),
        ]).lower()

        input_value = float("inf")
        output_value = float("inf")
        blocked = {item["dimension"] for item in active_rate_reviews(model, day)}
        input_label = "Review required" if blocked & {"input", *basis.get("dimensions", [])[:1]} else "Not published"
        cached_label = "Review required" if "cached_input" in blocked else "—"
        output_label = "Review required" if "output" in blocked else "—"

        if pricing_status == "official-paid" and period:
            if meter == "tokens":
                if period.get("input") is not None:
                    input_value = float(period["input"])
                    input_label = catalog_price_label(period["input"]) + " " + basis.get("display_unit", "")
                if period.get("cached_input") is not None:
                    cached_label = catalog_price_label(period["cached_input"]) + " " + basis.get("display_unit", "")
                if period.get("output") is not None:
                    output_value = float(period["output"])
                    output_label = catalog_price_label(period["output"]) + " " + basis.get("display_unit", "")
            else:
                dimensions = basis.get("dimensions", [])
                rates = period.get("rates", {})
                if dimensions and rates.get(dimensions[0]) is not None:
                    input_label = catalog_price_label(rates[dimensions[0]]) + " " + basis.get("display_unit", "")

        elif catalog_tiered_global(model):
            tier = catalog_tiered_global(model)[1]["tiers"][0]
            boundary = tier.get("max_input_tokens")
            qualifier = f"≤{boundary:,} input tokens" if boundary is not None else "all supported input lengths"
            input_label = f'From {catalog_price_label(tier["input"])} {basis.get("display_unit", "")} (Global {qualifier}; tiered)'
            output_label = f'From {catalog_price_label(tier["output"])} {basis.get("display_unit", "")} (Global {qualifier}; tiered)'
            # Keep numeric sort as unavailable: a conditional tier rate is not a flat price.

        elif model.get("media_billing") and not period:
            input_label = output_label = "By modality"
        if regional := catalog_regional_summary(model):
            input_value = output_value = float("inf")
            input_label = regional
            cached_label = output_label = "—"

        if meter != "tokens" or basis.get("quantity") != 1_000_000 or not model.get("calculator_eligible"):
            input_value = output_value = float("inf")
        context = model.get("context_window")
        context_value = "" if context is None else str(int(context))
        context_label = "Not published" if context is None else f"{int(context):,}<small>tokens</small>"
        output_unit = "tokens" if isinstance(model.get("max_output"), int) else ""
        rows.append(
            f'''<tr data-model-row
              data-model-id="{escape(model["model_id"], quote=True)}"
              data-order="{index}"
              data-provider="{escape(model["provider"], quote=True)}"
              data-search="{escape(search, quote=True)}"
              data-pricing-status="{escape(pricing_status, quote=True)}"
              data-input="{input_value:g}"
              data-output="{output_value:g}"
              data-context="{escape(context_value, quote=True)}">
              <th scope="row"><a href="{escape(model["sxf_url"], quote=True)}">{escape(model["model"])}</a><small>{escape(model["model_id"])}</small></th>
              <td>{escape(model["provider"])}<small>{escape(model.get("family", ""))}</small></td>
              <td>{context_label}</td>
              <td>{escape(model_output_label(model))}{f"<small>{output_unit}</small>" if output_unit else ""}</td>
              <td class="model-price">{escape(input_label)}<small>{escape(pricing_status)}</small></td>
              <td class="model-price">{escape(cached_label)}</td>
              <td class="model-price">{escape(output_label)}</td>
              <td><a class="model-verified" href="{escape(spec_source, quote=True)}" target="_blank" rel="noopener noreferrer"><span>Verified</span><small>{escape(provenance["verified_at"])}</small></a></td>
            </tr>'''
        )

    provider_buttons = ['<button type="button" class="model-filter is-active" data-model-provider="all">All providers</button>']
    provider_buttons += [
        f'<button type="button" class="model-filter" data-model-provider="{escape(provider, quote=True)}">{escape(provider)}</button>'
        for provider in providers
    ]

    return f'''<section class="model-explorer shell" data-model-explorer data-index-sha256="{checksum}" aria-labelledby="model-explorer-title">
      <div class="model-explorer-head">
        <div><p class="eyebrow">SXF MODEL DATABASE</p><h2 id="model-explorer-title">Compare verified model economics and limits.</h2><p>One normalized view of provider-published Standard pricing, native billing units, context windows and output limits.</p></div>
        <div class="model-verification-badge"><span>CATALOG SNAPSHOT</span><strong>{escape(verified)}</strong><small>{len(models)} models · {len(providers)} providers</small></div>
      </div>
      <p class="model-review-summary">PRIMARY-SOURCE VERIFIED · Each row shows its own verification date. <span id="modelReviewSummary" role="status"></span></p>
      <p class="model-calculator-scope">“Calculator eligible” shows models you can select in the <a href="/tools/ai-model-cost-calculator/">AI Model Cost Calculator</a>. Check the billing date, region, access and workload before comparing quotes.</p>
      <div class="model-explorer-toolbar">
        <label class="model-search"><span class="sr-only">Search model database</span><input id="modelExplorerSearch" type="search" placeholder="Search model, provider or family…" autocomplete="off"></label>
        <div class="model-provider-filters" aria-label="Filter models by provider">{"".join(provider_buttons)}</div>
        <label class="model-sort"><span>Sort</span><select id="modelExplorerSort">
          <option value="default">Catalog order</option>
          <option value="input-asc">Lowest token input price</option>
          <option value="output-asc">Lowest token output price</option>
          <option value="context-desc">Largest context</option>
        </select></label>
      </div>
      <div class="model-explorer-table-wrap">
        <table class="model-explorer-table">
          <caption class="sr-only">Verified AI model pricing and specifications</caption>
          <thead><tr><th>Model</th><th>Provider</th><th>Context</th><th>Max output</th><th>Primary rate</th><th>Cached rate</th><th>Output rate</th><th>Evidence</th></tr></thead>
          <tbody id="modelExplorerBody">{"".join(rows)}</tbody>
        </table>
      </div>
      <div class="model-explorer-foot">
        <span id="modelExplorerCount">{len(models)} models shown</span>
        <a href="/models/pricing/">Open calculator & pricing methodology ↗</a>
      </div>
      <div id="modelExplorerEmpty" class="model-explorer-empty" hidden>No models match this filter.</div>
    </section>'''

def topic_summary_text(item):
    value = clean_summary(item.get("summary", ""))
    for pattern in TOPIC_SUMMARY_NOISE_PATTERNS:
        value = pattern.sub(" ", value)
    return re.sub(r"\s+", " ", value).strip()


def topic_pattern_hits(value, patterns):
    return sum(1 for pattern in patterns if re.search(pattern, value, re.I))


def topic_relevance(item, topic):
    source = item.get("source", "")
    category = item.get("category", "")
    title = normalize_model_text(item.get("title", ""))
    summary = topic_summary_text(item)

    if topic.get("source"):
        if source == topic["source"]:
            return 100, ["source-exact"]
        return 0, []

    score = 0
    evidence = []

    category_match = bool(topic.get("category") and " ".join(str(category).split()).casefold() == " ".join(str(topic["category"]).split()).casefold())
    if category_match:
        score += 80
        evidence.append("category-exact")

    title_strong = topic_pattern_hits(title, topic.get("strong_patterns", []))
    title_supporting = topic_pattern_hits(title, topic.get("supporting_patterns", []))
    summary_strong = topic_pattern_hits(summary, topic.get("strong_patterns", []))
    summary_supporting = topic_pattern_hits(summary, topic.get("supporting_patterns", []))

    if title_strong:
        score += 55 + min(15, (title_strong - 1) * 8)
        evidence.append(f"title-strong:{title_strong}")
    if title_supporting:
        score += 25 + min(10, (title_supporting - 1) * 5)
        evidence.append(f"title-supporting:{title_supporting}")
    if summary_strong:
        score += 22 + min(16, (summary_strong - 1) * 8)
        evidence.append(f"summary-strong:{summary_strong}")
    if summary_supporting:
        score += 8 + min(12, (summary_supporting - 1) * 4)
        evidence.append(f"summary-supporting:{summary_supporting}")

    title_evidence = title_strong + title_supporting
    summary_evidence = summary_strong + summary_supporting

    if summary_evidence >= 2:
        score += 20
        evidence.append("summary-diversity")
    if title_evidence and summary_evidence:
        score += 10
        evidence.append("cross-field")

    if category_match or title_evidence or summary_evidence:
        source_boost = topic.get("source_boost", {}).get(source, 0)
        category_boost = topic.get("category_boost", {}).get(category, 0)
        if source_boost:
            score += source_boost
            evidence.append(f"source-context:{source_boost}")
        if category_boost:
            score += category_boost
            evidence.append(f"category-context:{category_boost}")

    strong_evidence = title_strong + summary_strong + (1 if category_match else 0)
    if topic.get("require_strong") and strong_evidence == 0:
        return 0, ["strong-evidence-required"]

    return min(100, score), evidence


def topic_matches(item, topic):
    score, _ = topic_relevance(item, topic)
    if score < int(topic.get("threshold", 55)):
        return False

    if topic.get("slug") == "open-source-ai":
        # RSS boilerplate, source identity or a weak keyword cannot, by itself,
        # establish Open Source membership. Require evidence in the title.
        primary = " ".join(str(item.get("category", "")).split()).casefold() == "open source"
        title = normalize_model_text(item.get("title", ""))
        if not primary and topic_pattern_hits(title, topic.get("strong_patterns", [])) == 0:
            return False

    if topic.get("require_title_strong"):
        title = normalize_model_text(item.get("title", ""))
        title_strong = topic_pattern_hits(title, topic.get("strong_patterns", []))
        item_tags = {str(tag).casefold() for tag in item.get("tags", [])}
        fallback_tags = {str(tag).casefold() for tag in topic.get("title_fallback_tags", [])}
        if title_strong == 0 and not item_tags.intersection(fallback_tags):
            return False

    return True


def topic_groups(items):
    result = {}
    for topic in TOPICS:
        matches = [item for item in items if topic_matches(item, topic)]
        if matches:
            result[topic["slug"]] = (topic, matches)
    return result

def item_topics(item):
    return [topic for topic in TOPICS if topic_matches(item, topic)]

def display_date(value):
    d = parse_date(value)
    return d.strftime("%B %-d, %Y") if d is not None else "Unknown date"

def compact_description(item):
    editorial = item.get("editorial") or editorial_units(item)
    return editorial["what_changed"]

def category_context(category):
    return {
        "Models": "Tracked in the Models layer for model releases, capability shifts and deployment changes.",
        "Tools": "Tracked in the Tools layer for products, APIs, agents and practical AI workflows.",
        "Research": "Tracked in the Research layer for studies, evaluations, benchmarks, safety and scientific work.",
        "Open Source": "Tracked in the Open Source layer for repositories, weights, runtimes, frameworks and local AI.",
    }.get(category, "Tracked as part of the SXF AI signal layer.")

def category_path(category):
    return {
        "Models": "/models/",
        "Tools": "/tools/",
        "Research": "/research/",
        "Open Source": "/open-source/",
    }.get(category, "/signals/")

def page_header(active=""):
    """Compatibility entrypoint for site navigation."""
    return render_page_header(active)

def page_footer(home=False):
    """Compatibility entrypoint for the site footer."""
    return render_page_footer(home=home)



def normalize_primary_navigation():
    """Keep the shared menu consistent across generated and authored public routes."""
    nav_pattern = re.compile(
        r'<nav class="top-nav" aria-label="Primary navigation">.*?</nav>', re.S
    )
    active_sections = {
        "models", "compare", "topics", "tools", "research", "open-source",
        "guides", "superintelligence", "brief", "about",
    }
    for path in sorted(ROOT.rglob("index.html")):
        relative = path.relative_to(ROOT)
        # These two model dossiers are byte-identical copies of authored sources.
        if relative.as_posix() in {"models/mistral-medium-3-5/index.html", "models/scribe-v2/index.html"}:
            continue
        if any(part in {".git", ".github", "tests", "docs", "data", "scripts"}
               for part in relative.parts[:-1]):
            continue
        html = path.read_text(encoding="utf-8")
        if 'class="top-nav"' not in html:
            continue
        active = relative.parts[0] if len(relative.parts) > 1 else ""
        if active not in active_sections:
            active = ""
        desired = nav_pattern.search(page_header(active))
        if desired is None:
            raise RuntimeError("Shared primary navigation template is missing")
        updated, count = nav_pattern.subn(lambda _match: desired.group(0), html, count=1)
        if count != 1:
            raise RuntimeError(f"Unrecognized primary navigation in {relative}")
        if updated != html:
            path.write_text(updated, encoding="utf-8")


def normalize_static_shells():
    header_pattern = re.compile(r'<header class="site-header">.*?</header>', re.S)
    footer_script = re.escape('<script>document.getElementById("year").textContent=new Date().getFullYear();</script>')
    footer_pattern = re.compile(r'<footer class="footer shell">.*?</footer>(?:' + footer_script + r')?', re.S)

    for path, active in STATIC_SHELL_PAGES.items():
        if not path.exists():
            raise RuntimeError(f"Static shell page is missing: {path}")

        page = path.read_text(encoding="utf-8")
        page, header_updates = header_pattern.subn(lambda _match: page_header(active), page, count=1)
        page, footer_updates = footer_pattern.subn(lambda _match: page_footer(home=(path == INDEX)), page, count=1)

        if header_updates != 1:
            raise RuntimeError(f"Expected exactly one site header in {path}, found {header_updates}")
        if footer_updates != 1:
            raise RuntimeError(f"Expected exactly one site footer in {path}, found {footer_updates}")

        path.write_text(page, encoding="utf-8")


def page_head(title, description, canonical, schema, page_type="website", robots="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1"):
    """Compatibility entrypoint for SEO metadata and structured data."""
    return render_page_head(title, description, canonical, schema, page_type, robots)

def related_items(item, items, limit=5):
    base_tokens = set(re.findall(r"[a-z0-9]+", normalize_model_text(item["title"]).lower())) - STOPWORDS
    scored = []
    for other in items:
        if other["url"] == item["url"]:
            continue
        other_tokens = set(re.findall(r"[a-z0-9]+", normalize_model_text(other["title"]).lower())) - STOPWORDS
        score = len(base_tokens & other_tokens)
        if other["source"] == item["source"]:
            score += 2
        if other["category"] == item["category"]:
            score += 1
        if score:
            scored.append((score, parse_date(other["published"]), other))
    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [row[2] for row in scored[:limit]]

def signal_page_context():
    """Supply the current shared presentation dependencies without freezing globals."""
    return SignalPageContext(
        base_url=BASE_URL,
        display_date=display_date,
        relative_time=relative_time,
        page_head=page_head,
        page_header=page_header,
        page_footer=page_footer,
    )


def signal_row(item):
    """Compatibility renderer for signal rows used across specialist pages."""
    return render_signal_row(item, signal_page_context())

def extract_linkable_models(text):
    """Model mentions from title/summary with a verified local model detail page.

    Source summaries can contain boilerplate adjacent to model names. Never
    fabricate a /models/ URL for a name missing from the static catalog.
    """
    return [
        name for name in extract_models(text)
        if (ROOT / "models" / slugify(name) / "index.html").is_file()
    ]


def signal_article_context():
    """Resolve current live dependencies, retaining legacy monkeypatchability."""
    return SignalArticleContext(
        base_url=BASE_URL,
        compact_description=compact_description,
        seo_signal_eligible=seo_signal_eligible,
        category_path=category_path,
        item_topics=item_topics,
        extract_models=extract_linkable_models,
        slugify=slugify,
        related_items=related_items,
        signal_row=signal_row,
        editorial_units=editorial_units,
        display_date=display_date,
        page_head=page_head,
        page_header=page_header,
        page_footer=page_footer,
    )


def signal_page_html(item, items):
    """Render retained URLs with robots directives matching human approval."""
    row = {**item, "seo_eligible": is_approved_indexable_signal(item)}
    return render_signal_article(row, items, signal_article_context())


def signals_index_html(items):
    """Compatibility renderer for the Signals index and its SEO markup."""
    return render_signals_index_html(items, signal_page_context())

def ai_security_topic_page_html(topic, items):
    canonical = f"{BASE_URL}/topics/ai-security/"
    latest_date = display_date(items[0]["published"]) if items else "No signals yet"
    rows = "".join(signal_row(item) for item in items[:30])
    source_count = len({item["source"] for item in items})
    robots = "index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1" if topic_page_indexable(items) else "noindex,follow"
    citations = [
        "https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/",
        "https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html",
        "https://openai.com/index/designing-agents-to-resist-prompt-injection/",
        "https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence",
        "https://blog.modelcontextprotocol.io/posts/2026-07-28/",
        "https://csrc.nist.gov/pubs/ir/8596/iprd",
    ]
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": canonical + "#webpage",
                "url": canonical,
                "name": "AI Security in 2026: Threats, Agent Risks & Defenses",
                "description": AI_SECURITY_DESCRIPTION,
                "isPartOf": {"@id": "https://sxf.si/#website"},
                "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "publishingPrinciples": "https://sxf.si/about/#method",
                "mainEntity": {"@id": canonical + "#authority-article"},
                "about": [
                    {"@type": "Thing", "name": "AI Security"},
                    {"@type": "Thing", "name": "AI Agent Security"},
                    {"@type": "Thing", "name": "Prompt Injection"},
                    {"@type": "Thing", "name": "Model Context Protocol Security"},
                ],
                "dateModified": content_lastmod(items, fallback="2026-10-04"),
                "inLanguage": "en",
            },
            {
                "@type": ["Article", "TechArticle"],
                "@id": canonical + "#authority-article",
                "headline": "AI Security in 2026: Threats, Agent Risks & Defenses",
                "description": AI_SECURITY_DESCRIPTION,
                "url": canonical,
                "mainEntityOfPage": {"@id": canonical + "#webpage"},
                "articleSection": "AI Security",
                "datePublished": "2026-10-04",
                "dateModified": "2026-10-04",
                "author": {
                    "@type": "Organization",
                    "@id": "https://vivamediacreative.com/labs/#organization",
                    "name": "VMC Labs",
                    "url": "https://vivamediacreative.com/labs/",
                },
                "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "publishingPrinciples": "https://sxf.si/about/#method",
                "citation": citations,
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "@id": canonical + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": "https://sxf.si/"},
                    {"@type": "ListItem", "position": 2, "name": "Topics", "item": "https://sxf.si/topics/"},
                    {"@type": "ListItem", "position": 3, "name": "AI Security", "item": canonical},
                ],
            },
        ],
    }
    head = page_head(AI_SECURITY_TITLE, AI_SECURITY_DESCRIPTION, canonical, schema, robots=robots)
    head = head.replace("</head>", f"<style>{AI_SECURITY_STYLES}</style></head>")
    main = (
        AI_SECURITY_MAIN_TEMPLATE
        .replace("__TRACKED_SIGNAL_COUNT__", str(len(items)))
        .replace("__LATEST_DATE__", escape(latest_date))
        .replace("__LIVE_SIGNAL_ROWS__", rows)
        .replace("__PRIMARY_SOURCE_COUNT__", str(source_count))
    )
    return f'''<!doctype html><html lang="en">{head}
    <body class="intel-page topic-page">{page_header()}<main>{main}</main>{page_footer()}</body></html>'''

def topic_page_html(topic, items):
    if topic["slug"] == "ai-security":
        return ai_security_topic_page_html(topic, items)
    canonical = f'{BASE_URL}/topics/{topic["slug"]}/'
    latest = items[0]
    latest_summary = clean_summary(latest.get("summary", "")) or compact_description(latest)
    first_date = display_date(items[-1]["published"])
    latest_date = display_date(latest["published"])
    source_count = len({item["source"] for item in items})
    robots = "index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1" if topic_page_indexable(items) else "noindex,follow"
    schema = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": canonical + "#webpage",
        "name": f'{topic["name"]} AI Signals | SXF / AI',
        "url": canonical,
        "description": topic["description"],
        "isPartOf": {"@id": "https://sxf.si/#website"},
        "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
        "publishingPrinciples": "https://sxf.si/about/#method",
        "about": {"@type": "Thing", "name": topic["name"]},
        "inLanguage": "en"
    }
    rows = "".join(signal_row(item) for item in items[:30])
    older_indexable = [item for item in items[30:] if item.get("seo_eligible", seo_signal_eligible(item))]
    older_rows = "".join(signal_row(item) for item in older_indexable[:12])
    older_section = ""
    if older_rows:
        older_section = f'''<section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">INDEXED HISTORY</p><h2>Earlier {escape(topic["name"])} signals worth keeping reachable.</h2></div></div><div class="signal-list">{older_rows}</div></section>'''
    security_reference = ""
    if topic["slug"] == "ai-security":
        security_reference = '''<section class="topic-reference shell"><div class="guide-choice-grid"><article><span>AGENT SECURITY</span><p>Permissions, MCP, sandboxing, memory integrity and production controls.</p><div class="tool-links"><a href="/guides/ai-agent-security/">AI Agent Security ↗</a></div></article><article><span>PROMPT INJECTION</span><p>Direct vs indirect injection, agent hijacking, RAG, browser and tool defenses.</p><div class="tool-links"><a href="/guides/prompt-injection/">Prompt Injection guide ↗</a></div></article></div></section>'''
    elif topic["slug"] == "github-copilot":
        security_reference = '''<section class="topic-reference shell"><div class="guide-choice-grid"><article><span>COPILOT MEMORY</span><p>Repository facts, user preferences, cross-agent context, 28-day retention, privacy and admin controls.</p><div class="tool-links"><a href="/guides/github-copilot-memory/">Copilot Memory guide ↗</a></div></article><article><span>DEEP COMPARISON</span><p>Cursor, Claude Code, Codex, Cline, JetBrains AI, OpenCode and Devin Desktop compared by workflow and cost.</p><div class="tool-links"><a href="/guides/github-copilot-alternatives/">Compare alternatives ↗</a></div></article></div></section>'''
    elif topic["slug"] == "coding-ai":
        security_reference = '''<section class="topic-reference shell"><div class="guide-choice-grid"><article><span>MCP REFERENCE</span><p>Connect coding agents and IDE assistants to tools and context with MCP, including transports, OAuth and production security.</p><div class="tool-links"><a href="/guides/model-context-protocol-mcp/">Model Context Protocol guide ↗</a></div></article><article><span>SECURITY GUIDE</span><p>Prompt injection, MCP, permissions, sandboxing and production controls.</p><div class="tool-links"><a href="/guides/ai-agent-security/">AI Agent Security ↗</a></div></article><article><span>COPILOT ALTERNATIVES</span><p>Compare Cursor, Claude Code, Codex, Cline, JetBrains AI, OpenCode and Devin Desktop.</p><div class="tool-links"><a href="/guides/github-copilot-alternatives/">Open comparison ↗</a></div></article></div></section>'''
    elif topic["slug"] == "ai-agents":
        security_reference = '''<section class="topic-reference shell"><div class="guide-choice-grid"><article><span>MCP REFERENCE</span><p>Understand Model Context Protocol architecture, tools, resources, prompts, OAuth, security and production deployment.</p><div class="tool-links"><a href="/guides/model-context-protocol-mcp/">Model Context Protocol guide ↗</a></div></article><article><span>START HERE</span><p>Understand agentic AI, how agents actually work, real use cases, tools, memory, autonomy and the difference from chatbots.</p><div class="tool-links"><a href="/guides/what-is-agentic-ai/">Agentic AI guide ↗</a></div></article><article><span>BUILDING AGENTS</span><p>Design orchestrators, specialist agents, MCP tools, memory, verification and human approval as one production system.</p><div class="tool-links"><a href="/guides/how-to-build-ai-super-agent/">Build a super agent ↗</a></div></article><article><span>AGENT SECURITY</span><p>Identity, tool boundaries, MCP, sandboxing and human approval.</p><div class="tool-links"><a href="/guides/ai-agent-security/">Open security guide ↗</a></div></article><article><span>PROMPT INJECTION</span><p>Understand direct and indirect injection before expanding agent autonomy.</p><div class="tool-links"><a href="/guides/prompt-injection/">Open prompt injection guide ↗</a></div></article></div></section>'''
    return f'''<!doctype html><html lang="en">{page_head(topic["name"] + " — AI Signals | SXF / AI", topic["description"], canonical, schema, robots=robots)}
    <body class="intel-page topic-page">{page_header()}<main>
      <section class="collection-hero shell"><nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/topics/">Topics</a><span>/</span><span>{escape(topic["name"])}</span></nav>
      <p class="eyebrow">TOPIC INTELLIGENCE</p><h1>{escape(topic["name"])}<br><span>signal history.</span></h1><p>{escape(topic["description"])}</p>
      <div class="collection-stats"><div><strong>{len(items)}</strong><span>tracked signals</span></div><div><strong>{source_count}</strong><span>primary sources</span></div><div><strong>{escape(latest_date)}</strong><span>latest tracked</span></div></div></section>
      <section class="signal-layout shell"><article class="signal-brief"><p class="eyebrow">LATEST DEVELOPMENT</p><h2>{escape(latest["title"])}</h2><p class="signal-summary">{escape(latest_summary)}</p><a class="brief-open" href="/signals/{escape(latest["signal_slug"], quote=True)}/">Open latest signal ↗</a></article>
      <aside class="source-card"><span class="source-card-label">COVERAGE WINDOW</span><strong>{escape(topic["name"])}</strong><p>Tracked from {escape(first_date)} through {escape(latest_date)} across {source_count} primary source{"s" if source_count != 1 else ""}.</p></aside></section>
      {security_reference}
      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">RECENT</p><h2>Latest in {escape(topic["name"])}.</h2></div><a href="/topics/">All topics ↗</a></div><div class="signal-list">{rows}</div></section>
      {older_section}
    </main>{page_footer()}</body></html>'''

def topics_index_html(groups):
    # Durable intent-led directory; never edit the generated HTML in isolation.
    return render_topics_hub(groups, page_head=page_head, page_header=page_header, page_footer=page_footer)


def claude_fable_51_reference_html(items):
    canonical = f"{BASE_URL}/models/claude-fable-5-1/"
    title = "Claude Fable 5.1 — Pricing, Context Window, API & Benchmarks | SXF / AI"
    description = "Claude Fable 5.1 reference: 1M context, 128K output, $10/$50 API pricing, adaptive thinking, effort levels, coding and agent capabilities, migration, benchmarks and availability."
    verified = datetime.now(timezone.utc).date().isoformat()
    catalog = catalog_display_model("claude-fable-5-1")
    standard = active_standard_price("claude-fable-5-1")
    cache_share = standard["cached_input"] / standard["input"] * 100

    faq_data = [
        ("What is Claude Fable 5.1?", "Claude Fable 5.1 is Anthropic’s highest-capability model generally available to all customers. It is designed for demanding reasoning, long-horizon agentic work, coding, research and complex knowledge work."),
        ("What is the Claude Fable 5.1 model ID?", "The Claude API model ID is claude-fable-5-1. Amazon Bedrock uses anthropic.claude-fable-5-1, while Google Cloud, Microsoft Foundry and Claude Platform on AWS use the claude-fable-5-1 name."),
        ("What is the Claude Fable 5.1 context window?", "Claude Fable 5.1 has a 1 million-token context window and supports up to 128,000 output tokens."),
        ("How much does Claude Fable 5.1 cost?", "Claude Fable 5.1 costs $10 per million input tokens and $50 per million output tokens. Five-minute cache writes cost $12.50 per million tokens, one-hour cache writes cost $20, and cache reads cost $0.25."),
        ("Does Claude Fable 5.1 use adaptive thinking?", "Yes. Adaptive thinking is always on. The effort parameter is the primary control for trading off capability, latency and cost. Fable 5.1 supports low, medium, high, xhigh and max effort and defaults to high."),
        ("Is Claude Fable 5.1 better than Claude Opus 5.5?", "Anthropic positions Fable 5.1 as the higher-capability model, but recommends starting with Opus 5.5 for most workloads. Fable 5.1 is intended for demanding reasoning and long-horizon agentic work when Opus 5.5 at higher effort still does not meet the required quality."),
        ("What is Claude Fable 5.1 best for?", "Anthropic positions Fable 5.1 for long-running agentic coding, multistep research, difficult knowledge work, scientific research and complex document, spreadsheet and presentation tasks."),
        ("What is Claude Mythos 5.1?", "Claude Mythos 5.1 uses the same underlying model and specifications as Fable 5.1 but is access-restricted through Project Glasswing and uses different safeguards for approved cybersecurity and life-sciences work."),
        ("Does Claude Fable 5.1 support prompt caching?", "Yes. Cache reads cost $0.25 per million tokens, one quarter of Fable 5’s cache-read price according to Anthropic. This can materially reduce the cost of long-running agents that repeatedly reuse large context."),
        ("What changes when migrating from Claude Fable 5?", "Key changes include unsupported forced tool choice types, stricter handling of thinking blocks and conversation-history edits, lower cache-read pricing, and new beta features such as per-message effort, turn-scoped system messages and readable progress updates."),
    ]
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq_data
    )

    sources = [
        ("Anthropic · Introducing Claude Fable 5.1 and Mythos 5.1", "https://www.anthropic.com/claude-fable-and-mythos-5-1"),
        ("Claude Platform · Fable 5.1 model overview", "https://platform.claude.com/docs/en/models/fable-5-1/overview"),
        ("Claude Platform · Choosing the right model", "https://platform.claude.com/docs/en/about-claude/models/choosing-a-model"),
        ("Claude Platform · Effort", "https://platform.claude.com/docs/en/build-with-claude/effort"),
        ("Claude Platform · Prompting Fable 5.1", "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1"),
        ("Claude Platform · Migration guides", "https://platform.claude.com/docs/en/about-claude/models/migration-guide"),
        ("Claude Platform · Mid-conversation system messages", "https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages"),
        ("Anthropic · Model system cards", "https://www.anthropic.com/system-cards"),
    ]
    sources_html = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label, url in sources
    )

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"CollectionPage",
                "name":"Claude Fable 5.1 reference | SXF / AI",
                "url":canonical,
                "description":description,
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "about":{"@type":"Thing","name":"Claude Fable 5.1"},
                "inLanguage":"en"
            },
            {
                "@type":"BreadcrumbList",
                "itemListElement":[
                    {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL + "/"},
                    {"@type":"ListItem","position":2,"name":"Models","item":BASE_URL + "/models/"},
                    {"@type":"ListItem","position":3,"name":"Claude Fable 5.1","item":canonical},
                ]
            },
            {
                "@type":"FAQPage",
                "mainEntity":[
                    {"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}}
                    for question, answer in faq_data
                ]
            }
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Claude Fable 5.1</span></nav>
        <p class="eyebrow">MODEL INTELLIGENCE</p>
        <h1>Claude Fable 5.1<br><span>model reference.</span></h1>
        <p>{escape(description)}</p>
        <div class="collection-stats">
          <div><strong>{escape(catalog["context"])}</strong><span>context tokens</span></div>
          <div><strong>{escape(catalog["max_output"])}</strong><span>max output</span></div>
          <div><strong>September 1, 2026</strong><span>released</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">MODEL REFERENCE</p>
            <h2>Claude Fable 5.1 at a glance.</h2>
            <p>Claude Fable 5.1 is Anthropic’s highest-capability model generally available to all customers. It is designed for demanding reasoning, long-horizon agentic coding, multistep research and complex knowledge work where a model must remain coherent across many tool calls, documents or hours of execution.</p>
            <p>The important positioning detail is that Anthropic does <strong>not</strong> recommend Fable 5.1 as the default for every workload. Its current guidance says most applications should start with Claude Opus 5.5, then move to Fable 5.1 when higher-effort Opus evaluations still fall short. That makes Fable 5.1 a quality-first escalation tier rather than a universal replacement for cheaper Claude models.</p>
            <p class="reference-note">Model ID: claude-fable-5-1 · Released September 1, 2026 · Active / latest Fable · Retirement not sooner than September 1, 2027 · Last verified {escape(verified)}</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>claude-fable-5-1</strong></div>
            <div><span>STATUS</span><strong>Active / latest</strong></div>
            <div><span>CONTEXT WINDOW</span><strong>{escape(catalog["context"])}</strong><small>tokens</small></div>
            <div><span>MAX OUTPUT</span><strong>{escape(catalog["max_output"])}</strong><small>tokens</small></div>
            <div><span>STANDARD INPUT</span><strong>{escape(catalog["input_price"])}</strong><small>/ 1M tokens</small></div>
            <div><span>STANDARD OUTPUT</span><strong>{escape(catalog["output_price"])}</strong><small>/ 1M tokens</small></div>
          </div>
        </div>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">QUICK DECISION</p><h2>Fable 5.1 vs Opus 5.5: when should you pay more?</h2><p>The most useful way to understand Fable 5.1 is against the model Anthropic recommends for most workloads: Claude Opus 5.5.</p></div>
          <div class="model-decision-grid">
            <article><span>START WITH OPUS 5.5</span><h3>Most complex production work</h3><p>Opus 5.5 costs $4 input / $20 output per million tokens and is Anthropic’s recommended starting point for most coding, analysis and agentic workloads.</p><a href="/models/claude-opus-5-5/">Open Opus 5.5 reference ↗</a></article>
            <article><span>MOVE TO FABLE 5.1</span><h3>When quality still falls short</h3><p>Use Fable when higher-effort Opus 5.5 still misses the acceptance bar on difficult reasoning, long-running coding, multistep research or complex artifact work.</p></article>
            <article><span>KEEP OPUS</span><h3>When latency and economics matter</h3><p>Fable is slower and 2.5× the headline input/output token price of Opus 5.5. If task success is similar, Opus is usually the more efficient production choice.</p></article>
            <article><span>USE FABLE</span><h3>When one hard task is worth more than token cost</h3><p>Fable makes sense when solving a difficult issue correctly is materially more valuable than minimizing inference spend—for example root-cause analysis, deep research or high-value engineering work.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">CLAUDE LINEUP</p><h2>Where Fable 5.1 sits in the current Claude family.</h2><p>Anthropic separates its current lineup by capability, speed and cost rather than presenting one model for every task.</p></div>
          <div class="model-family-grid">
            <article class="model-family-card">
              <span>HIGHEST AVAILABLE CAPABILITY</span><h3>Claude Fable 5.1</h3>
              <p>Demanding reasoning and long-horizon agentic work. Use when cheaper Claude tiers fail your evaluations.</p>
              <div class="model-family-spec"><b>1M context · 128K output</b><small>Adaptive thinking always on · default effort high</small></div>
              <div class="model-family-price"><strong>$10</strong><small>input / 1M</small><strong>$50</strong><small>output / 1M</small></div>
            </article>
            <article class="model-family-card">
              <span>RECOMMENDED STARTING POINT</span><h3>Claude Opus 5.5</h3>
              <p>Long-running agentic coding and knowledge work with a stronger price-performance balance for most complex tasks.</p>
              <div class="model-family-spec"><b>1M context · 128K output</b><small>Adaptive thinking always on · default effort medium</small></div>
              <div class="model-family-price"><strong>$4</strong><small>input / 1M</small><strong>$20</strong><small>output / 1M</small></div>
              <a href="/models/claude-opus-5-5/">Open reference ↗</a>
            </article>
            <article class="model-family-card">
              <span>SPEED / INTELLIGENCE BALANCE</span><h3>Claude Sonnet 5</h3>
              <p>Everyday coding, agents, analysis and enterprise workflows where lower latency and cost matter more.</p>
              <div class="model-family-spec"><b>1M context · 128K output</b><small>Adaptive thinking · default effort high</small></div>
              <div class="model-family-price"><strong>$2</strong><small>input / 1M</small><strong>$10</strong><small>output / 1M</small></div>
            </article>
          </div>
          <p class="reference-note">Claude Haiku 4.5 remains the fastest lower-cost tier at $1 input / $5 output per million tokens with a 200K context window and 64K max output.</p>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">WHAT CHANGED</p>
            <h2>Fable 5.1 improves capability without raising base token prices.</h2>
            <p>Anthropic kept Fable 5.1’s standard input and output prices at the same $10 / $50 per million tokens as Fable 5, but cut prompt-cache reads from $1 to <strong>$0.25 per million tokens</strong>. That matters disproportionately for long-running agents because they repeatedly reuse large prefixes such as repository context, tool definitions, instructions and accumulated task state.</p>
            <p>Anthropic estimates that the new model costs about <strong>25% less than Fable 5 for typical token-billed workloads</strong> and can save up to roughly <strong>45% on highly agentic work</strong>. Those are vendor measurements, not universal savings: actual economics depend on cache hit rate, effort, prompt size, tool loops and how quickly the model completes the task.</p>
            <p>The capability update also targets a specific failure mode of long-running AI work: models that look strong on short benchmarks but lose coherence over many steps. Anthropic’s release emphasizes long-horizon coding, multistep research, complete document/spreadsheet/slide work and extended unattended tasks.</p>
          </div>
          <aside class="model-side-note">
            <span>COST RULE</span>
            <strong>Measure cost per accepted task, not price per token alone.</strong>
            <p>Fable can be more expensive per token while still being economical if it finishes a difficult workflow in fewer retries, fewer tool loops or less human correction. The reverse is also true.</p>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">CAPABILITIES</p><h2>What Claude Fable 5.1 is built to do.</h2></div>
          <div class="model-capability-grid">
            <article><span>AGENTIC CODING</span><h3>Hours-long engineering work</h3><p>Anthropic positions Fable 5.1 for demanding software engineering that spans large repositories, repeated tool calls, verification loops and long execution windows.</p></article>
            <article><span>DEEP RESEARCH</span><h3>Multistep investigation</h3><p>The model is designed to gather evidence, revise hypotheses and continue through research workflows rather than stopping after a shallow first-pass synthesis.</p></article>
            <article><span>KNOWLEDGE WORK</span><h3>Finished artifacts</h3><p>Anthropic highlights complex documents, spreadsheets and slide decks where the model must carry analysis through to a complete deliverable instead of only generating notes.</p></article>
            <article><span>SCIENTIFIC WORK</span><h3>Research-oriented problem solving</h3><p>Anthropic reports gains on agentic scientific research and describes experiments in computational analysis, software optimization and multidisciplinary reasoning.</p></article>
            <article><span>VISION</span><h3>Text and image input</h3><p>Fable 5.1 accepts text and images and returns text, with the same broad Claude vision and tool-use architecture used across current high-end Claude models.</p></article>
            <article><span>LONG CONTEXT</span><h3>1M-token context</h3><p>The context window supports large repositories and document corpora, but long context remains an engineering budget: retrieval quality, caching and context discipline still affect results and cost.</p></article>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">ADAPTIVE THINKING</p>
            <h2>Thinking is always on; effort controls depth.</h2>
            <p>Claude Fable 5.1 uses adaptive thinking on every request. The model decides when and how much internal reasoning to use, while the <code>effort</code> parameter controls the overall capability, latency and cost tradeoff.</p>
            <p>Fable 5.1 supports <strong>low, medium, high, xhigh and max</strong> effort. Anthropic recommends starting at <strong>high</strong>, which is also the API default, then evaluating other levels against the workload. For routine or latency-sensitive work, medium or low can reduce cost. For the most capability-sensitive coding and agent tasks, xhigh or max may improve results.</p>
            <p>One important operational detail is that effort labels are not directly comparable across model generations. Anthropic recommends re-running the effort sweep even if you already optimized Fable 5, because medium on Fable 5.1 can approximately match older Fable performance on some workloads at lower cost.</p>
          </div>
          <aside class="model-side-note">
            <span>EFFORT STRATEGY</span>
            <strong>Default high. Benchmark medium. Reserve xhigh/max.</strong>
            <p>Higher effort is not a free quality switch. It can increase thinking tokens, latency and total cost, so treat effort as a routing parameter backed by evals.</p>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>Claude Fable 5.1 API pricing.</h2><p>Standard token prices are unchanged from Fable 5, but prompt caching is materially cheaper.</p></div>
          <div class="model-price-grid">
            <article><span>STANDARD TOKENS</span><strong>{escape(catalog["input_price"])}</strong><small>input / 1M</small><strong>{escape(catalog["output_price"])}</strong><small>output / 1M</small></article>
            <article><span>PROMPT CACHE</span><strong>{escape(catalog["cached_price"])}</strong><small>cache read / 1M</small><strong>{escape(catalog_price_label(standard["cache_write_5m"]))}</strong><small>5-minute write / 1M</small></article>
            <article><span>LONGER CACHE</span><strong>{escape(catalog_price_label(standard["cache_write_1h"]))}</strong><small>1-hour cache write / 1M</small><strong>50%</strong><small>Batch API token discount</small></article>
          </div>
          <div class="model-caveat"><strong>Cache economics are unusually important</strong><p>At {escape(catalog["cached_price"])} per million tokens, Fable 5.1 cache reads are {cache_share:g}% of its standard input price. Long-running agents that reuse stable context can therefore have a very different effective cost profile from one-shot requests that repeatedly pay full input price.</p></div>
          <div class="model-caveat"><strong>Thinking tokens count as output</strong><p>Always-on adaptive thinking means a difficult task can consume substantial output-token budget even when the visible final answer is short. Set max output high enough for higher effort, then measure total task cost rather than visible-response length.</p></div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">BENCHMARK EVIDENCE</p><h2>Anthropic reports large gains on long-horizon and agentic tasks.</h2><p>These are vendor-reported benchmark results from Anthropic’s Fable 5.1 launch material. They are useful evidence about where to test the model, not a substitute for independent or workload-specific evaluation.</p></div>
          <div class="model-capability-grid">
            <article><span>TERMINAL-BENCH SCIENCE 0.1</span><h3>52.6%</h3><p>Anthropic reports 52.6% for agentic scientific research, compared with 24.7% for Fable 5 and 29.0% for Opus 5 in its reproduced setup.</p></article>
            <article><span>TERMINAL-BENCH 4.0</span><h3>55.8%</h3><p>Anthropic reports 55.8% for Fable 5.1 on agentic terminal coding, with Mythos 5.1 higher in the same table under different safeguards.</p></article>
            <article><span>CURSORBENCH 3.2</span><h3>73.4%</h3><p>The launch page reports 73.4% for Fable 5.1 versus 70.5% for Fable 5, 70.0% for Opus 5 and 67.2% for GPT-5.6 Sol in Anthropic’s comparison.</p></article>
            <article><span>AUTOMATIONBENCH</span><h3>31.4%</h3><p>Anthropic reports 31.4% on business workflows, compared with 17.1% for Fable 5 and 26.9% for Opus 5 in the same evaluation table.</p></article>
            <article><span>HUMANITY'S LAST EXAM</span><h3>65.0% with tools</h3><p>Anthropic reports 60.9% without tools and 65.0% with tools for multidisciplinary reasoning under its evaluation setup.</p></article>
            <article><span>OSWORLD 2.0</span><h3>77.9% partial</h3><p>Anthropic reports 77.9% partial and 41.7% strict on computer use, with production safeguards enabled and explicit caveats about safeguard interventions.</p></article>
          </div>
          <div class="model-caveat"><strong>How to use these numbers</strong><p>Do not turn a benchmark table into a universal ranking. Re-run your own repository, documents, tools and acceptance criteria at the effort levels you can afford. For agent systems, measure task completion, retries, tool errors, latency, human correction and total cost.</p></div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">AGENT OPERATIONS</p><h2>Fable 5.1 adds controls for long-running workflows.</h2><p>Several of the most useful changes are not benchmark features; they are controls for keeping long conversations and tool loops efficient and understandable.</p></div>
          <div class="model-api-grid">
            <div><span>PER-MESSAGE EFFORT</span><strong>Beta</strong><p>Change effort later in a conversation without invalidating the prompt cache, useful when only some stages need maximum reasoning.</p></div>
            <div><span>TURN-SCOPED SYSTEM MESSAGES</span><strong>Beta</strong><p>Add guidance for one turn without rewriting earlier conversation history, helping preserve both cache validity and thinking state.</p></div>
            <div><span>PROGRESS UPDATES</span><strong>Readable between tool calls</strong><p>With the appropriate beta display mode, applications can surface concise model progress during long tool chains instead of leaving users with a silent agent.</p></div>
            <div><span>CONTENT PROVENANCE</span><strong>New in 5.1</strong><p>Anthropic lists content provenance among the additive Fable 5.1 changes, supporting stronger traceability in long agent workflows.</p></div>
            <div><span>PARALLEL TOOLS</span><strong>Prompt for independence</strong><p>Anthropic’s prompting guidance recommends explicitly asking the model to request independent tool inputs together when coding or computer-use loops become unnecessarily serial.</p></div>
            <div><span>APPEND-ONLY HISTORY</span><strong>Important for thinking state</strong><p>Long conversations should avoid rewriting earlier turns because edits can invalidate cached context and later thinking blocks.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">MIGRATION</p><h2>Moving from Claude Fable 5 to Fable 5.1.</h2><p>The model uses the same Messages API family, but several behavior changes are breaking enough to deserve regression tests.</p></div>
          <div class="model-caveat-list">
            <div><span>01</span><strong>Update the model ID.</strong><p>Use <code>claude-fable-5-1</code> on the Claude API. Cloud platform identifiers follow each provider’s documented naming convention.</p></div>
            <div><span>02</span><strong>Do not force tool use with unsupported tool_choice modes.</strong><p>Anthropic states that <code>tool_choice</code> types <code>any</code> and <code>tool</code> return a 400 error on Fable 5.1. Use auto tool selection plus strict tool use or structured outputs when you need schema-conformant calls.</p></div>
            <div><span>03</span><strong>Preserve thinking blocks exactly.</strong><p>Earlier Claude models cannot read Fable 5.1 thinking blocks, and editing prior conversation state can invalidate them. Pass live assistant turns back unchanged in tool loops.</p></div>
            <div><span>04</span><strong>Keep conversation history append-only.</strong><p>Changing the system prompt, tools or earlier messages after thinking blocks were produced can invalidate later thinking state and restart caching.</p></div>
            <div><span>05</span><strong>Re-run effort evaluations.</strong><p>Fable 5.1’s effort levels do not correspond one-to-one with Fable 5’s internal reasoning behavior. Test medium, high and higher levels against representative work.</p></div>
            <div><span>06</span><strong>Update UX for long tool chains.</strong><p>If users need visible progress, opt into readable progress-update thinking blocks and render them as status updates rather than exposing internal reasoning.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">FABLE VS MYTHOS</p><h2>Fable 5.1 and Mythos 5.1 share the model, not the access policy.</h2><p>Anthropic describes Fable 5.1 and Mythos 5.1 as the same underlying model with different safeguards and availability.</p></div>
          <div class="model-decision-grid">
            <article><span>FABLE 5.1</span><h3>Generally available</h3><p>Designed for general coding, knowledge work and research with production safeguards suitable for broad customer access.</p></article>
            <article><span>MYTHOS 5.1</span><h3>Trusted access only</h3><p>Available through Project Glasswing for approved organizations whose cybersecurity or life-sciences work requires a different safeguard profile.</p></article>
            <article><span>SAME CORE SPECS</span><h3>1M context · 128K output</h3><p>Anthropic states that Mythos 5.1 shares Fable 5.1’s underlying capabilities, specifications and token pricing.</p></article>
            <article><span>DO NOT TREAT THEM AS INTERCHANGEABLE</span><h3>Policy and access differ</h3><p>For production planning, model capability is only one dimension. Eligibility, safeguards and deployment controls differ even when the base model is the same.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">AVAILABILITY</p><h2>Where Claude Fable 5.1 is available.</h2></div>
          <div class="model-decision-grid">
            <article><span>CLAUDE API</span><h3>claude-fable-5-1</h3><p>Anthropic’s native API uses the fixed model ID <code>claude-fable-5-1</code>.</p></article>
            <article><span>AMAZON BEDROCK</span><h3>anthropic.claude-fable-5-1</h3><p>Available through Amazon Bedrock with provider-specific identifiers and deployment controls.</p></article>
            <article><span>GOOGLE CLOUD</span><h3>Claude on Google Cloud</h3><p>Anthropic lists Fable 5.1 as available on Google Cloud with the same core model specification.</p></article>
            <article><span>MICROSOFT FOUNDRY</span><h3>Enterprise cloud access</h3><p>Anthropic lists Microsoft Foundry among the supported deployment platforms for Fable 5.1.</p></article>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">SAFETY & ENTERPRISE</p>
            <h2>Capability and safeguards are both part of the deployment decision.</h2>
            <p>Anthropic reports that Fable 5.1 uses updated cybersecurity and biology safeguards intended to reduce false positives while retaining restrictions around higher-risk use. The company also reports stronger performance on an external prompt-injection benchmark for the underlying 5.1 model family, while acknowledging that very long-context and multi-agent settings remain areas where evaluation coverage is less complete.</p>
            <p>For enterprise privacy, Anthropic announced Enterprise Frontier Safeguards, a system intended to let customers retain data in their own cloud infrastructure while enabling misuse detection. The rollout is phased. Organizations with strict retention requirements should verify current eligibility and terms directly with Anthropic or their cloud provider rather than relying on a static model page.</p>
            <p>For agents, the operational rule remains simple: higher model capability should not automatically grant broader permissions. Tool scopes, credentials, execution environments, approval gates and audit trails belong outside the model.</p>
          </div>
          <aside class="model-side-note">
            <span>AGENT SECURITY</span>
            <strong>Capability is not authorization.</strong>
            <p>Use least privilege and deterministic policy controls around long-running agents, especially when they can browse, execute code, edit repositories or interact with external systems.</p>
            <a href="/guides/ai-agent-security/">AI Agent Security ↗</a>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">WHEN TO USE FABLE 5.1</p><h2>Use it when task value justifies the premium.</h2></div>
          <div class="model-decision-grid">
            <article><span>STRONG FIT</span><h3>Long-running coding agents</h3><p>Use Fable when an agent must work across repositories and tools for hours and your Opus 5.5 evaluation shows meaningful quality gaps.</p></article>
            <article><span>STRONG FIT</span><h3>Deep multistep research</h3><p>Use it when a workflow must gather evidence, revisit assumptions and deliver a complete research artifact rather than a quick summary.</p></article>
            <article><span>STRONG FIT</span><h3>High-value professional analysis</h3><p>Use it when the cost of an incomplete or incorrect answer is materially higher than the model’s inference premium.</p></article>
            <article><span>NOT THE DEFAULT</span><h3>Routine production traffic</h3><p>For everyday coding, extraction, standard analysis or high-volume traffic, Opus 5.5, Sonnet 5 or another lower-cost model may deliver better economics.</p></article>
          </div>
          <div class="model-related-links">
            <a href="/compare/gpt-6-astra-vs-claude-fable-5-1/"><span>DIRECT COMPARISON</span><strong>GPT-6 Astra vs Claude Fable 5.1</strong><b>↗</b></a>
            <a href="/models/claude-opus-5-5/"><span>STARTING POINT</span><strong>Claude Opus 5.5 Reference</strong><b>↗</b></a>
            <a href="/guides/gpt-6-vs-claude/"><span>FAMILY COMPARISON</span><strong>GPT-6 vs Claude in 2026</strong><b>↗</b></a>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to keep in mind.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><strong>It is intentionally expensive.</strong><p>At $10/$50 per million tokens, Fable 5.1 should be routed to tasks where its added capability produces measurable business or engineering value.</p></div>
            <div><span>02</span><strong>It is slower than Opus 5.5 and Sonnet 5.</strong><p>Anthropic labels Fable 5.1’s comparative latency as slower. Interactive workflows should test whether the quality gain justifies the wait.</p></div>
            <div><span>03</span><strong>Always-on thinking affects cost.</strong><p>Thinking tokens are part of the output budget. Higher effort and longer tasks can consume significantly more output tokens than the visible answer suggests.</p></div>
            <div><span>04</span><strong>Long context is not free accuracy.</strong><p>A 1M-token window is capacity, not guaranteed retrieval. Use caching, retrieval and context selection rather than blindly filling the window.</p></div>
            <div><span>05</span><strong>Vendor benchmarks need local validation.</strong><p>Anthropic’s launch results are informative but use specific harnesses, safeguards and effort settings. Production routing should be based on your own acceptance tests.</p></div>
            <div><span>06</span><strong>Migration changes can break agent loops.</strong><p>Forced tools, thinking-block preservation and conversation-history rules need regression tests before moving a long-running agent to 5.1.</p></div>
          </div>
        </section>

        <div class="model-reference-lower">
          <div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{sources_html}</div>
          <div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div>
        </div>
      </section>

      <section class="related-signals shell">
        <div class="intel-section-head">
          <div><p class="eyebrow">RELATED SXF INTELLIGENCE</p><h2>Keep the model in context.</h2></div>
          <a href="/models/">All models ↗</a>
        </div>
        <div class="model-related-links">
          <a href="/models/claude-opus-5-5/"><span>CLAUDE</span><strong>Claude Opus 5.5</strong><b>↗</b></a>
          <a href="/guides/gpt-6-vs-claude/"><span>COMPARISON</span><strong>GPT-6 vs Claude</strong><b>↗</b></a>
          <a href="/compare/gpt-6-sol-vs-claude-opus-5-5/"><span>DIRECT MATCHUP</span><strong>GPT-6 Sol vs Claude Opus 5.5</strong><b>↗</b></a>
        </div>
      </section>
    </main>{page_footer()}</body></html>'''

def gemini_38_flash_reference_html(items):
    canonical = f"{BASE_URL}/models/gemini-3-8-flash/"
    title = "Gemini 3.8 Flash — Pricing, Context Window, API & Agents | SXF / AI"
    description = "Gemini 3.8 Flash reference: 1M context window, 64K output, introductory API pricing, thinking levels, multimodal inputs, tools, computer use, migration and availability."
    verified = datetime.now(timezone.utc).date().isoformat()
    catalog = catalog_display_model("gemini-3.8-flash")
    standard_2026 = active_standard_price("gemini-3.8-flash", "2026-09-27")
    standard_2027 = active_standard_price("gemini-3.8-flash", "2027-01-01")
    google_items = [item for item in items if item["source"] == "Google AI"][:6]
    google_rows = "".join(signal_row(item) for item in google_items)

    faq_data = [
        ("What is Gemini 3.8 Flash?", "Gemini 3.8 Flash is Google’s most intelligent stable Flash model. Google positions it for long-horizon software engineering, autonomous agents and complex enterprise workflows while retaining the speed and cost profile of the Flash family."),
        ("What is the Gemini 3.8 Flash model ID?", "The stable Gemini API model ID is gemini-3.8-flash."),
        ("What is the Gemini 3.8 Flash context window?", "Gemini 3.8 Flash supports up to 1,048,576 input tokens and up to 65,536 output tokens."),
        ("How much does Gemini 3.8 Flash cost?", "Through December 31, 2026, Standard paid pricing is $0.75 per million input tokens and $3.75 per million output tokens. Starting January 1, 2027, Google lists $1.50 input and $7.50 output per million tokens."),
        ("Does Gemini 3.8 Flash support thinking?", "Yes. It supports low, medium and high thinking levels, with medium as the default. The minimal level is not supported and returns an error."),
        ("What input types does Gemini 3.8 Flash support?", "It accepts text, images, video, audio and PDF input and produces text output."),
        ("Does Gemini 3.8 Flash support tools and agents?", "Yes. Google lists function calling, code execution, file search, Search grounding, Google Maps grounding, URL context, structured outputs and computer use in preview. It is also the default model for Google’s managed Antigravity agent."),
        ("Is Gemini 3.8 Flash production ready?", "Yes. Google released Gemini 3.8 Flash as generally available on September 2, 2026 and lists the stable model ID gemini-3.8-flash for production use."),
        ("Does Gemini 3.8 Flash support the Live API?", "No. The standard Gemini 3.8 Flash model does not support the Live API. Google provides separate Gemini 3.8 Live models for low-latency audio-to-audio experiences."),
        ("Should I migrate from Gemini 3.7 Flash?", "For new projects, Google recommends using its latest models, including Gemini 3.8 Flash. Existing 3.7 Flash users should evaluate the migration because 3.8 changes some generation and conversation parameters and may use more reasoning tokens on difficult multi-step tasks."),
    ]
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq_data
    )
    sources = [
        ("Google AI · Gemini 3.8 Flash model page", "https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash/"),
        ("Google AI · What’s new in Gemini 3.8 Flash", "https://ai.google.dev/gemini-api/docs/latest-model"),
        ("Google AI · Gemini Developer API pricing", "https://ai.google.dev/gemini-api/docs/pricing"),
        ("Google AI · Models overview", "https://ai.google.dev/gemini-api/docs/models"),
        ("Google AI · Gemini API release notes", "https://ai.google.dev/gemini-api/docs/changelog"),
        ("Google AI · Computer use", "https://ai.google.dev/gemini-api/docs/computer-use"),
        ("Google AI · Gemini 3 developer guide", "https://ai.google.dev/gemini-api/docs/gemini-3"),
        ("Google Cloud · Gemini 3.8 Flash SKU group", "https://cloud.google.com/skus/sku-groups/gen-ai-gemini-3-8-flash"),
    ]
    sources_html = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label, url in sources
    )
    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"CollectionPage",
                "name":"Gemini 3.8 Flash reference | SXF / AI",
                "url":canonical,
                "description":description,
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "about":{"@type":"Thing","name":"Gemini 3.8 Flash"},
                "inLanguage":"en"
            },
            {
                "@type":"BreadcrumbList",
                "itemListElement":[
                    {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL + "/"},
                    {"@type":"ListItem","position":2,"name":"Models","item":BASE_URL + "/models/"},
                    {"@type":"ListItem","position":3,"name":"Gemini 3.8 Flash","item":canonical},
                ]
            },
            {
                "@type":"FAQPage",
                "mainEntity":[
                    {"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}}
                    for question, answer in faq_data
                ]
            }
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Gemini 3.8 Flash</span></nav>
        <p class="eyebrow">MODEL INTELLIGENCE</p>
        <h1>Gemini 3.8 Flash<br><span>model reference.</span></h1>
        <p>{escape(description)}</p>
        <div class="collection-stats">
          <div><strong>GA</strong><span>production status</span></div>
          <div><strong>{escape(catalog["context"])}</strong><span>input tokens</span></div>
          <div><strong>September 2, 2026</strong><span>released</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">MODEL REFERENCE</p>
            <h2>Gemini 3.8 Flash at a glance.</h2>
            <p>Gemini 3.8 Flash is Google’s most intelligent stable Flash model as of September 2026. Google designed it for long-horizon software engineering, autonomous agents and complex enterprise workflows while keeping the faster, lower-cost positioning associated with the Flash line.</p>
            <p>The stable model ID is <code>gemini-3.8-flash</code>. It accepts text, image, video, audio and PDF inputs and returns text. The model is generally available, supports a 1,048,576-token input window and up to 65,536 output tokens, and exposes tunable thinking levels plus a broad set of built-in tools.</p>
            <p class="reference-note">Released September 2, 2026 · Stable GA · Text, image, video, audio and PDF input · text output · Last verified {escape(verified)}</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>gemini-3.8-flash</strong></div>
            <div><span>STATUS</span><strong>Stable / GA</strong></div>
            <div><span>INPUT LIMIT</span><strong>{escape(catalog["context"])}</strong><small>tokens</small></div>
            <div><span>MAX OUTPUT</span><strong>{escape(catalog["max_output"])}</strong><small>tokens</small></div>
            <div><span>DEFAULT THINKING</span><strong>Medium</strong><small>low · medium · high</small></div>
            <div><span>INTRO PRICE</span><strong>{escape(catalog_price_label(standard_2026["input"]))} / {escape(catalog_price_label(standard_2026["output"]))}</strong><small>input / output per 1M</small></div>
          </div>
        </div>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">WHAT IT IS</p>
            <h2>Google’s stable Flash model for longer, more agentic work.</h2>
            <p>The key change in Gemini 3.8 Flash is not simply a larger context window or a new version number. Google is explicitly positioning the model for tasks that require sustained planning: multi-file software engineering, autonomous tool use, repeated verification and complex enterprise workflows that would previously have pushed users toward a larger or slower model.</p>
            <p>“Flash” still signals a price-performance goal. The model is intended to make advanced reasoning and agentic execution practical at higher volume than a premium frontier tier. That makes it relevant for production systems that need more than simple extraction or chat but still have strict latency and unit-cost constraints.</p>
            <p>Google also made Gemini 3.8 Flash the default model for its managed Antigravity agent and the Antigravity SDK, which is a useful product-level signal: this is not presented as an experimental preview model. It is part of Google’s current production agent stack.</p>
          </div>
          <aside class="model-side-note">
            <span>SXF POSITIONING</span>
            <strong>Think “agent-capable Flash,” not “cheap chatbot.”</strong>
            <p>The model makes the most sense when the workload benefits from tools, multimodal context or multi-step reasoning but still needs a lower unit cost than premium frontier models.</p>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">CAPABILITIES</p><h2>What Gemini 3.8 Flash supports.</h2><p>The model combines broad multimodal input support with built-in tools and production inference options.</p></div>
          <div class="model-capability-grid">
            <article><span>SOFTWARE ENGINEERING</span><h3>Long-horizon coding</h3><p>Google positions 3.8 Flash for real-world software engineering, complex multi-file refactors and deterministic tool execution rather than only code completion or short snippets.</p></article>
            <article><span>AUTONOMOUS AGENTS</span><h3>Multi-step planning</h3><p>The model is designed for resilient agent loops that plan, call tools, inspect results and continue over longer tasks with fewer failed loops.</p></article>
            <article><span>MULTIMODAL</span><h3>Text, image, video, audio and PDF</h3><p>A single model can reason over multiple input modalities while returning text, which is useful for document, media and computer-use workflows.</p></article>
            <article><span>GROUNDING</span><h3>Google Search and Maps</h3><p>Paid Gemini API workflows can use Search and Maps grounding so applications can incorporate current web or location evidence rather than relying only on model knowledge.</p></article>
            <article><span>CODE EXECUTION</span><h3>Built-in execution tool</h3><p>Google lists code execution as supported, allowing the model to use executable computation inside supported workflows rather than reasoning only in prose.</p></article>
            <article><span>COMPUTER USE</span><h3>Preview UI interaction</h3><p>Gemini 3.8 Flash is Google’s recommended model for computer use, with the capability currently marked preview on the model page.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">TOOLS</p><h2>A broad built-in tool surface.</h2><p>Tool support is one of the strongest reasons to treat Gemini 3.8 Flash as an agent model rather than a conventional text model.</p></div>
          <div class="model-api-grid">
            <div><span>FUNCTION CALLING</span><strong>Supported</strong><p>Use model-selected functions to connect application logic, APIs and business systems.</p></div>
            <div><span>FILE SEARCH</span><strong>Supported</strong><p>Useful for retrieval over uploaded or indexed files without building every retrieval primitive from scratch.</p></div>
            <div><span>SEARCH GROUNDING</span><strong>Supported</strong><p>Ground model responses in Google Search when freshness and web evidence matter.</p></div>
            <div><span>GOOGLE MAPS</span><strong>Supported</strong><p>Ground location-aware workflows in Google Maps through the paid API tier.</p></div>
            <div><span>URL CONTEXT</span><strong>Supported</strong><p>Bring web-page context directly into supported Gemini workflows.</p></div>
            <div><span>STRUCTURED OUTPUTS</span><strong>Supported</strong><p>Constrain responses for production systems that need predictable machine-readable output.</p></div>
          </div>
          <div class="model-caveat"><strong>Not a Live API model</strong><p>The standard Gemini 3.8 Flash model does not support the Live API or native audio generation. Google provides separate Gemini 3.8 Live and Gemini 3.8 TTS model families for real-time voice and speech generation.</p></div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">THINKING</p>
            <h2>Low, medium and high reasoning levels.</h2>
            <p>Gemini 3.8 Flash supports the <code>thinking_level</code> parameter with <strong>low</strong>, <strong>medium</strong> and <strong>high</strong>. Google sets medium as the default for this model. The levels are relative controls over how much internal reasoning the model is allowed to use, not fixed token budgets.</p>
            <p>This matters for cost because output pricing includes thinking tokens. Google notes that 3.8 Flash may intentionally use more tokens on difficult, long-running tasks: it can take smaller reasoning steps, call tools repeatedly and verify intermediate work. For simpler workflows, lowering the reasoning level can reduce token consumption and latency.</p>
            <p>The older <code>thinking_budget</code> pattern should not be carried forward blindly. Gemini 3.8 Flash expects the newer thinking-level control, and <code>minimal</code> is explicitly unsupported.</p>
          </div>
          <aside class="model-side-note">
            <span>PRACTICAL START</span>
            <strong>Begin at medium, then benchmark low.</strong>
            <p>If a task is routine or highly constrained, low thinking may preserve quality while reducing cost. Use high only where your own evaluation shows a meaningful gain.</p>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>Gemini 3.8 Flash API pricing in 2026.</h2><p>Google is running introductory pricing through December 31, 2026. Standard rates double on January 1, 2027, so long-term cost models should use the post-promotion price unless the workload is short-lived.</p></div>
          <div class="model-price-grid">
            <article><span>STANDARD · THROUGH DEC 31</span><strong>{escape(catalog_price_label(standard_2026["input"]))}</strong><small>input / 1M</small><strong>{escape(catalog_price_label(standard_2026["output"]))}</strong><small>output / 1M</small></article>
            <article><span>BATCH / FLEX · THROUGH DEC 31</span><strong>$0.375</strong><small>input / 1M</small><strong>$1.875</strong><small>output / 1M</small></article>
            <article><span>PRIORITY · THROUGH DEC 31</span><strong>$1.35</strong><small>input / 1M</small><strong>$6.75</strong><small>output / 1M</small></article>
          </div>
          <div class="model-caveat"><strong>January 1, 2027</strong><p>Google lists Standard pricing rising to {escape(catalog_price_label(standard_2027["input"]))} input and {escape(catalog_price_label(standard_2027["output"]))} output per 1M tokens. Batch and Flex rise to $0.75 / $3.75, while Priority rises to $2.70 / $13.50.</p></div>
          <div class="model-caveat"><strong>Context caching</strong><p>Standard cache reads are {escape(catalog_price_label(standard_2026["cached_input"]))} per 1M tokens through December 31, 2026 and {escape(catalog_price_label(standard_2027["cached_input"]))} starting January 1, 2027. Google separately charges cache storage per token-hour.</p></div>
          <div class="model-caveat"><strong>Search and Maps grounding</strong><p>On the paid tier, Google currently includes 5,000 free Search requests per month shared across Gemini 3.x models and then charges $14 per 1,000 requests. Google Maps grounding uses a similar 5,000-prompt free allowance before paid query charges.</p></div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">INFERENCE MODES</p><h2>Standard, Batch, Flex and Priority.</h2><p>Gemini 3.8 Flash can be purchased through several serving modes depending on whether the workload optimizes for price, immediacy or capacity guarantees.</p></div>
          <div class="model-decision-grid">
            <article><span>STANDARD</span><h3>Interactive production traffic</h3><p>The default choice for ordinary API calls when applications need predictable interactive behavior without the premium of Priority inference.</p></article>
            <article><span>BATCH</span><h3>Asynchronous bulk work</h3><p>Batch pricing is 50% below the introductory Standard token rate and suits jobs that do not need immediate responses.</p></article>
            <article><span>FLEX</span><h3>Lower-cost flexible capacity</h3><p>Flex uses the same introductory token rates as Batch for 3.8 Flash and is intended for workloads that can trade strict latency for cost.</p></article>
            <article><span>PRIORITY</span><h3>Premium serving priority</h3><p>Priority costs more but is designed for applications that value prioritized serving and production capacity over minimum token cost.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">API MIGRATION</p><h2>Moving to Gemini 3.8 Flash requires more than changing the model string.</h2><p>Google’s migration checklist includes several API behavior changes that can break older Gemini integrations if they are carried forward unchanged.</p></div>
          <div class="model-caveat-list">
            <div><span>01</span><strong>Use <code>gemini-3.8-flash</code>.</strong><p>Update the target model ID to the stable 3.8 Flash identifier.</p></div>
            <div><span>02</span><strong>Remove legacy sampling parameters.</strong><p>Google says to strip <code>temperature</code>, <code>top_p</code> and <code>top_k</code> from generation configs for this migration path.</p></div>
            <div><span>03</span><strong>Replace thinking budgets.</strong><p>Use the string-based <code>thinking_level</code> control instead of <code>thinking_budget</code>. The <code>minimal</code> level is not accepted by 3.8 Flash.</p></div>
            <div><span>04</span><strong>Remove <code>candidate_count</code>.</strong><p>Google marks candidate count as unsupported in Gemini 3 and later.</p></div>
            <div><span>05</span><strong>Standardize conversation state.</strong><p>For multi-turn workflows, Google recommends server-side <code>previous_interaction_id</code> and removing prefilled model turns.</p></div>
            <div><span>06</span><strong>Audit function responses.</strong><p>When using GenerateContent, function responses should include both <code>call_id</code> and <code>name</code>, and multimodal assets need to be placed correctly in response payloads.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">AVAILABILITY</p><h2>Where Gemini 3.8 Flash fits in Google’s stack.</h2></div>
          <div class="model-decision-grid">
            <article><span>GEMINI API</span><h3>Stable production endpoint</h3><p>The model is available through the Gemini Developer API with the stable ID <code>gemini-3.8-flash</code>.</p></article>
            <article><span>GOOGLE AI STUDIO</span><h3>Interactive development</h3><p>Google exposes 3.8 Flash in AI Studio for testing prompts, tools and multimodal workflows before production deployment.</p></article>
            <article><span>VERTEX AI</span><h3>Google Cloud serving</h3><p>Google Cloud publishes dedicated Gemini 3.8 Flash SKUs across standard, batch, flex, priority and caching modes for enterprise deployments.</p></article>
            <article><span>MANAGED AGENTS</span><h3>Default Antigravity model</h3><p>Google’s latest-model guide says the managed Antigravity agent and Antigravity SDK now use Gemini 3.8 Flash by default.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">MODEL SELECTION</p><h2>When Gemini 3.8 Flash makes sense.</h2></div>
          <div class="model-decision-grid">
            <article><span>CHOOSE 3.8 FLASH</span><h3>Agentic software engineering</h3><p>Use it when the system needs repository-scale context, repeated tool calls and sustained execution but still needs Flash-level unit economics.</p></article>
            <article><span>CHOOSE 3.8 FLASH</span><h3>Multimodal enterprise workflows</h3><p>It is a strong fit when a single workflow must combine documents, images, video, audio and tools while keeping deployment architecture relatively simple.</p></article>
            <article><span>CHOOSE FLASH-LITE</span><h3>High-volume simple work</h3><p>For straightforward classification, translation or data processing, Google’s Flash-Lite line may offer a better price profile than paying for 3.8 Flash reasoning capacity.</p></article>
            <article><span>CHOOSE A LIVE MODEL</span><h3>Real-time voice agents</h3><p>Use Gemini 3.8 Live rather than standard 3.8 Flash when native low-latency audio-to-audio interaction is the primary requirement.</p></article>
          </div>
          <div class="model-related-links">
            <a href="/compare/claude-opus-5-5-vs-gemini-3-8-flash/"><span>DIRECT COMPARISON</span><strong>Claude Opus 5.5 vs Gemini 3.8 Flash</strong><b>↗</b></a>
            <a href="/compare/gpt-6-sol-vs-gemini-3-8-flash/"><span>DIRECT COMPARISON</span><strong>GPT-6 Sol vs Gemini 3.8 Flash</strong><b>↗</b></a>
            <a href="/guides/ai-agent-security/"><span>AGENT CONTROLS</span><strong>AI Agent Security</strong><b>↗</b></a>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">SECURITY & DATA</p>
            <h2>Agent capability increases the importance of system controls.</h2>
            <p>Gemini 3.8 Flash’s tool surface is powerful: it can call functions, execute code, ground on the web, use URL context and interact with computer interfaces in preview. Those features change the security model because model output can influence external systems rather than only produce text.</p>
            <p>Google’s pricing documentation also distinguishes data handling by tier: content on the free tier may be used to improve Google products, while paid-tier content is listed as not used for that purpose. Enterprise deployments should still verify the exact Google Cloud and organizational data-governance terms that apply to their account.</p>
            <p>For agentic deployments, keep tool permissions scoped to the task, validate sensitive actions outside the model, isolate code or browser execution where possible and require human confirmation when a workflow can create consequential external effects.</p>
          </div>
          <aside class="model-side-note">
            <span>SECURITY RULE</span>
            <strong>A smarter agent should not automatically get broader permissions.</strong>
            <p>Capability and authorization are separate design decisions. Use least privilege even when the model has stronger planning or prompt-injection resistance.</p>
            <a href="/guides/prompt-injection/">Prompt Injection guide ↗</a>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What to keep in mind.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><strong>Introductory pricing expires.</strong><p>The attractive 2026 token rates double on January 1, 2027. Use the post-promotion numbers for long-range planning.</p></div>
            <div><span>02</span><strong>Thinking tokens are billable output.</strong><p>High reasoning can materially change output-token cost on complex tasks even when the visible answer is short.</p></div>
            <div><span>03</span><strong>Computer use is still preview.</strong><p>Treat UI automation as a higher-risk capability and test reliability, approvals and sandboxing before production use.</p></div>
            <div><span>04</span><strong>It does not generate images or native audio.</strong><p>The model can understand image, video and audio inputs, but use Google’s dedicated image, Live or TTS models when the required output is not text.</p></div>
            <div><span>05</span><strong>Long context is capacity, not free accuracy.</strong><p>Sending a million tokens can increase cost and complexity. Retrieval, document selection and context quality still matter.</p></div>
            <div><span>06</span><strong>Migration can be breaking.</strong><p>Sampling controls, thinking configuration, multi-turn state and function-call formatting all deserve regression tests before production traffic moves.</p></div>
          </div>
        </section>

        <div class="model-reference-lower">
          <div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{sources_html}</div>
          <div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div>
        </div>
      </section>

      <section class="related-signals shell">
        <div class="intel-section-head">
          <div><p class="eyebrow">GOOGLE AI WATCH</p><h2>Latest Google AI signals.</h2></div>
          <a href="/topics/google-ai/">Google AI topic ↗</a>
        </div>
        <div class="signal-list">{google_rows if google_rows else '<div class="empty-state">No Google AI signals are currently available in the live archive.</div>'}</div>
      </section>
    </main>{page_footer()}</body></html>'''

def model_page_html(name, items):
    # Use the exact same authored source as the pricing-catalog route renderer.
    slug = slugify(name)
    editorial = render_authored_model_route(f"/models/{slug}/", items)
    if editorial is not None:
        return editorial
    slug = slugify(name)
    canonical = f"{BASE_URL}/models/{slug}/"
    ref = model_reference(name)
    if ref:
        if name == "Claude Opus 5.5":
            description = "Claude Opus 5.5 reference: 1M context window, $4/$20 API pricing, adaptive thinking, Fast mode, migration changes, coding and agent capabilities, availability and updates."
            title = "Claude Opus 5.5 — Pricing, Context Window, API & Coding | SXF / AI"
        elif name == "GPT-5.6":
            description = "GPT-5.6 model family reference: Sol, Terra and Luna pricing, 1.05M context window, API aliases, reasoning modes, tools, availability and current primary-source updates."
            title = "GPT-5.6 — Models, Pricing, Context Window & API | SXF / AI"
        else:
            description = (
                f"{name} reference: pricing, context window, API specifications, model family details "
                f"and the latest primary-source updates tracked by SXF / AI."
            )
            title = f"{name} — Pricing, Context Window, API & Updates | SXF / AI" if name != "GPT-6" else "GPT-6 Models — Pricing, Context Window & Updates | SXF / AI"
    else:
        description = f"Track {name} releases, capability changes and related primary-source signals on SXF / AI."
        title = name + " — Releases & Signals | SXF / AI"
    latest = items[0]
    latest_summary = clean_summary(latest.get("summary", "")) or compact_description(latest)
    first_date = display_date(items[-1]["published"])
    latest_date = display_date(latest["published"])
    source_count = len({item["source"] for item in items})
    robots = "index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1" if model_page_indexable(name, items) else "noindex,follow"
    schema_graph = [
        {
            "@type":"CollectionPage","name":f"{name} reference and updates | SXF / AI","url":canonical,
            "description":description,"isPartOf":{"@id":"https://sxf.si/#website"},
            "about":{"@type":"Thing","name":name},"inLanguage":"en"
        },
        {
            "@type":"BreadcrumbList",
            "itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL + "/"},
                {"@type":"ListItem","position":2,"name":"Models","item":BASE_URL + "/models/"},
                {"@type":"ListItem","position":3,"name":name,"item":canonical},
            ]
        }
    ]
    if ref and ref.get("faq"):
        schema_graph.append({
            "@type":"FAQPage",
            "mainEntity":[
                {"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}}
                for question, answer in ref["faq"]
            ]
        })
    if name == "GPT-5.6":
        schema_graph.append({
            "@type":"ItemList","name":"GPT-5.6 model family","numberOfItems":3,
            "itemListElement":[
                {"@type":"ListItem","position":i+1,"name":v["name"]}
                for i, v in enumerate(ref["variants"])
            ]
        })
    schema = {"@context":"https://schema.org","@graph":schema_graph}
    rows = "".join(signal_row(item) for item in items[:30])
    reference = model_reference_html(name)
    page = f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema, robots=robots)}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell"><nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>{escape(name)}</span></nav>
      <p class="eyebrow">MODEL INTELLIGENCE</p><h1>{escape(name)}<br><span>{"model reference." if name == "Claude Opus 5.5" else ("model family reference." if name == "GPT-5.6" else ("reference & signals." if ref else "release signals."))}</span></h1><p>{escape(description)}</p>
      <div class="collection-stats"><div><strong>{len(items)}</strong><span>tracked signals</span></div><div><strong>{source_count}</strong><span>primary sources</span></div><div><strong>{escape(latest_date)}</strong><span>latest tracked</span></div></div></section>
      {reference}
      <section class="signal-layout shell"><article class="signal-brief"><p class="eyebrow">LATEST DEVELOPMENT</p><h2>{escape(latest["title"])}</h2><p class="signal-summary">{escape(latest_summary)}</p><a class="brief-open" href="/signals/{escape(latest["signal_slug"], quote=True)}/">Open latest signal ↗</a></article>
      <aside class="source-card"><span class="source-card-label">MODEL TIMELINE</span><strong>{escape(name)}</strong><p>Tracked from {escape(first_date)} through {escape(latest_date)} across {source_count} primary source{"s" if source_count != 1 else ""}.</p></aside></section>
      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">MODEL TIMELINE</p><h2>Recent {escape(name)} signals.</h2></div><a href="/models/">All models ↗</a></div><div class="signal-list">{rows}</div></section>
    </main>{page_footer()}</body></html>'''
    if name == "Gemini":
        return enrich_gemini_family_page(page)
    if name == "GPT-6.1":
        return enrich_gpt61_release_page(page, MODEL_PRICING_BY_ID)
    return enrich_gpt6_family_page(page, MODEL_PRICING_BY_ID) if name == "GPT-6" else page







def provider_slug(provider):
    return slugify(provider)


def provider_source_names(provider):
    return {
        "OpenAI": {"OpenAI"},
        "Anthropic": {"Anthropic"},
        "Google": {"Google AI", "Google Research"},
        "xAI": {"xAI"},
        "Meta": {"Meta"},
    }.get(provider, {provider})


def catalog_model_reference_html(model_id, items):
    model = model_catalog_entry(model_id)
    verified = model["provenance"]["verified_at"]
    canonical = BASE_URL + model["sxf_url"]
    calculator_eligible = model_has_official_paid_pricing(model)
    pricing_status = model_pricing_status(model)
    basis = model.get("pricing_basis", {})
    meter = basis.get("meter")
    display_unit = basis.get("display_unit", "")
    schedule = model.get("pricing", {}).get("standard", [])
    price = catalog_period_for_date(model)
    calculator_eligible = calculator_eligible and price is not None
    pricing_status_label = {
        "official-paid": "Official paid API",
        "free-preview": "Free preview",
        "partner-priced": "Partner-priced",
        "not-published": "No direct Standard price published",
        "self-hosted": "Self-hosted",
    }.get(pricing_status, pricing_status)

    cutoff = model.get("knowledge_cutoff") or "Not published"
    input_modalities = " + ".join(model.get("modalities", {}).get("input", [])) or "Not published"
    output_modalities = " + ".join(model.get("modalities", {}).get("output", [])) or "Not published"
    reasoning = model_reasoning_label(model)
    output_label = model_output_label(model)

    context = model.get("context_window")
    context_label = "Not published" if context is None else f"{int(context):,}"
    context_sentence = (
        "does not publish a token context window for this service"
        if context is None
        else f"documents a {int(context):,}-token context window"
    )
    pricing_summary = pricing_status_label
    primary_price = "Not published"
    output_price = "—"
    primary_label = "STANDARD RATE"
    output_fact_label = "OUTPUT RATE"
    if pricing_status == "official-paid" and price:
        if meter == "tokens":
            parts = []
            if price.get("input") is not None:
                primary_price = catalog_price_label(price["input"])
                parts.append(f"{primary_price} input")
            if price.get("cached_input") is not None:
                parts.append(f'{catalog_price_label(price["cached_input"])} cached')
            if price.get("output") is not None:
                output_price = catalog_price_label(price["output"])
                parts.append(f"{output_price} output")
            pricing_summary = " · ".join(parts)
            if display_unit:
                pricing_summary += f" {display_unit}"
            primary_label = "STANDARD INPUT"
            output_fact_label = "STANDARD OUTPUT"
        else:
            dimensions = basis.get("dimensions", [])
            rates = price.get("rates", {})
            if dimensions and rates.get(dimensions[0]) is not None:
                primary_price = catalog_price_label(rates[dimensions[0]])
                pricing_summary = f"{primary_price} {display_unit}".strip()
                primary_label = "STANDARD RATE"
                output_price = "—"
                output_fact_label = "OUTPUT RATE"
    tiered_rates = catalog_tiered_global(model)
    tiered_details = catalog_tiered_detail_html(model)
    if tiered_rates:
        tier = tiered_rates[1]["tiers"][0]
        primary_price = catalog_price_label(tier["input"])
        output_price = catalog_price_label(tier["output"])
        boundary = tier.get("max_input_tokens")
        qualifier = (f"≤{boundary // 1000}K" if boundary % 1000 == 0 else f"≤{boundary:,}") if boundary is not None else "all supported"
        primary_label = f"GLOBAL {qualifier} INPUT"
        output_fact_label = f"GLOBAL {qualifier} OUTPUT"
        pricing_summary = (
            f'Tiered Global list rates for {qualifier} input tokens/request: '
            f'{primary_price} input · {output_price} output per MTok. '
            'See the documented request-length tiers and geographic scopes below'
        )

    if regional := catalog_regional_summary(model):
        rows = "".join(
            f'<div><span>{escape(label)}</span><p>{escape(price)} · '
            f'<a href="{escape(source, quote=True)}">Official rates</a></p></div>'
            for label, price, source in catalog_regional_rates(model)
        )
        tiered_details = (
            '<section class="model-deep-section"><div class="model-section-head">'
            '<p class="eyebrow">REGIONAL STANDARD PRICING</p><h2>Verified list-price observations</h2></div>'
            f'<div class="model-caveat-list">{rows}</div><p class="reference-note">'
            'Effective start dates are unknown. Estimates cover the listed billing dimensions.</p></section>'
            + tiered_details
        )
        pricing_summary = regional
        primary_label = "REGIONAL PRICING"
        primary_price = "See rates below"
        output_price = "—"
        display_unit = model["pricing"]["regional"].get("native_unit", {}).get("display_unit", display_unit)
        output_fact_label = "SCOPED RATES"

    if not price and model["lifecycle"]["status"] == "deprecated" and model.get("pricing", {}).get("standard"):
        primary_price = "Historical only"
        pricing_summary = "Historical pricing only. See previously verified periods below."
    media = model.get("media_billing")
    if media:
        if not price and not tiered_rates:
            primary_label, primary_price = "MEDIA BILLING", "By modality"
            pricing_summary = "Rates depend on measured input and output modalities"
        rows = "".join(
            f'<div><span>{escape(d["label"])}</span><p>{escape(catalog_price_label(d["rate"]))} '
            f'per {d["quantity"]:,} {escape(d["unit"])}</p></div>'
            for d in media["dimensions"]
        )
        tiered_details += (
            '<section class="model-deep-section"><div class="model-section-head">'
            '<p class="eyebrow">MEDIA BILLING</p><h2>Rates by measured unit</h2></div>'
            f'<div class="model-caveat-list">{rows}</div><p class="reference-note">'
            f'Observed {escape(media["observed_at"])} · '
            f'<a href="{escape(media["source_url"], quote=True)}">Official rates ↗</a></p></section>'
        )

    if price and price.get("observed_at"):
        pricing_summary += f' · Official price observed {price["observed_at"]}; effective start unknown'
    source_urls = list(model["official_sources"])
    if price and price.get("source_url") and price["source_url"] not in source_urls:
        source_urls.append(price["source_url"])
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
        f'<span>{escape(urlparse(url).netloc + urlparse(url).path)}</span><b>↗</b></a>'
        for url in source_urls
    )
    note_html = "".join(
        f'<div><span>{index:02d}</span><p>{escape(note)}</p></div>'
        for index, note in enumerate(model.get("notes", []), 1)
    )

    related = []
    model_name_lower = model["model"].lower()
    family_lower = model.get("family", "").lower()
    for item in items:
        haystack = f'{item.get("title", "")} {item.get("summary", "")}'.lower()
        if model_name_lower in haystack or (family_lower and family_lower in haystack):
            related.append(item)
    related_rows = "".join(signal_row(item) for item in related[:8])

    description = (
        f'{model["model"]} reference: verified context window, output policy, modalities, '
        f'reasoning controls, knowledge cutoff and pricing availability from official {model["provider"]} sources.'
    )
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "@id": canonical + "#article",
                "headline": f'{model["model"]} — API Specs, Context & Pricing',
                "description": description,
                "url": canonical,
                "dateModified": verified,
                "about": {"@type": "Thing", "name": model["model"]},
                "citation": model["official_sources"],
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": BASE_URL + "/models/"},
                    {"@type": "ListItem", "position": 3, "name": model["model"], "item": canonical},
                ],
            },
        ],
    }

    return f'''<!doctype html><html lang="en">{page_head(
        f'{model["model"]} — API Specs, Context & Pricing | SXF / AI',
        description,
        canonical,
        schema,
    )}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>{escape(model["model"])}</span></nav>
        <p class="eyebrow">MODEL REFERENCE / {escape(model["provider"].upper())}</p>
        <h1>{escape(model["model"])}<br><span>verified model reference.</span></h1>
        <p>{escape(model["positioning"])}</p>
        <div class="collection-stats">
          <div><strong>{escape(context_label)}</strong><span>{"context tokens" if context is not None else "context not published"}</span></div>
          <div><strong>{escape(output_label)}</strong><span>max output</span></div>
          <div><strong>{escape(verified)}</strong><span>last verified</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">PRIMARY-SOURCE VERIFIED</p>
            <h2>{escape(model["model"])} at a glance.</h2>
            <p>{escape(model["provider"])} {escape(context_sentence)}. Input modalities: {escape(input_modalities)}. Output: {escape(output_modalities)}. Pricing status: {escape(pricing_status_label)}.</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>{escape(model_id)}</strong></div>
            <div><span>CONTEXT WINDOW</span><strong>{escape(context_label)}</strong>{f"<small>tokens</small>" if context is not None else ""}</div>
            <div><span>MAX OUTPUT</span><strong>{escape(output_label)}</strong></div>
            <div><span>KNOWLEDGE CUTOFF</span><strong>{escape(str(cutoff))}</strong></div>
            <div><span>{escape(primary_label)}</span><strong>{escape(primary_price)}</strong><small>{escape(display_unit or pricing_status)}</small></div>
            <div><span>{escape(output_fact_label)}</span><strong>{escape(output_price)}</strong><small>{escape(display_unit if meter == "tokens" else pricing_status)}</small></div>
          </div>
        </div>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">CAPABILITY CONTRACT</p><h2>Published model behavior.</h2></div>
          <div class="model-capability-grid">
            <article><span>REASONING</span><h3>{escape(reasoning)}</h3><p>Only provider-documented reasoning controls are shown; missing controls remain unpublished rather than inferred.</p></article>
            <article><span>INPUT</span><h3>{escape(input_modalities)}</h3><p>Input modalities come from the cited official model documentation.</p></article>
            <article><span>OUTPUT</span><h3>{escape(output_modalities)}</h3><p>Output modality and output-limit claims remain separate so an undocumented token cap is not guessed.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">PRICING STATUS</p><h2>{escape(pricing_status_label)}.</h2></div>
          <div class="model-split">
            <div><p>{escape(pricing_summary)}.</p><p>SXF preserves the provider-published native billing basis. Only calculator-eligible generative token models enter token-cost arithmetic; specialist units and input-only embeddings remain visible without forced conversion.</p></div>
            <aside class="model-side-note"><span>CALCULATOR</span><strong>{"Eligible" if calculator_eligible else "Excluded"}</strong><p>{"This model has calculator-compatible generative token input/output rates." if calculator_eligible else "This model is intentionally excluded from generative token-cost arithmetic."}</p></aside>
          </div>
        </section>

        {tiered_details + chr(10) * 2 + "        " if tiered_details else ""}{f'<section class="model-deep-section"><div class="model-section-head"><p class="eyebrow">CAVEATS</p><h2>What the source record does not assume.</h2></div><div class="model-caveat-list">{note_html}</div></section>' if note_html else ""}

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">EXPLORE</p><h2>Keep the model in context.</h2></div>
          <div class="model-related-links">
            <a href="/providers/{escape(provider_slug(model["provider"]), quote=True)}/"><span>PROVIDER</span><strong>{escape(model["provider"])} model portfolio</strong><b>↗</b></a>
            <a href="/models/pricing/"><span>PRICING</span><strong>Compare verified API economics</strong><b>↗</b></a>
            <a href="/compare/"><span>COMPARE</span><strong>Model comparison hub</strong><b>↗</b></a>
            {'<a href="/tools/ai-project-cost-calculator/"><span>WORKFLOW PLANNING</span><strong>Check fit and cost for your project</strong><b>↗</b></a>' if model_id in {"claude-haiku-5-5", "claude-sonnet-5-5"} else ""}
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL SOURCES</p><h2>Verification links.</h2></div>
          <div class="model-sources">{source_links}</div>
        </section>
      </section>

      {model_change_watch_html([model_id], f'{model["model"]}: what changed.')}
      {model_history_html([model_id], f'{model["model"]} verified history.')}
      {f'<section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">RELATED SIGNALS</p><h2>Recent {escape(model["model"])} signals.</h2></div><a href="/signals/">All signals ↗</a></div><div class="signal-list">{related_rows}</div></section>' if related_rows else ""}
    </main>{page_footer()}</body></html>'''

def grok_47_reference_html():
    model = model_catalog_entry("grok-4.7")
    price = active_standard_price("grok-4.7")
    verified = model["provenance"]["verified_at"]
    long_context = model.get("pricing", {}).get("long_context", {})
    threshold = int(long_context.get("threshold_input_tokens", 200000))
    multipliers = long_context.get("multipliers", {})
    long_input = float(price["input"]) * float(multipliers.get("input", 2))
    long_cached = float(price["cached_input"]) * float(multipliers.get("cached_input", 2))
    long_output = float(price["output"]) * float(multipliers.get("output", 2))
    sources = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(urlparse(url).netloc + urlparse(url).path)}</span><b>↗</b></a>'
        for url in model["official_sources"]
    )
    faq = [
        ("What is Grok 4.7?", "Grok 4.7 is xAI's September 2026 frontier model for coding, agentic tasks and knowledge work. xAI says it uses a larger base model than Grok 4.6 and was trained with a longer reinforcement-learning run on harder, multi-hour tasks."),
        ("What is the Grok 4.7 context window?", "xAI documents a 500,000-token context window for Grok 4.7. The model accepts text and image input and returns text output."),
        ("How much does Grok 4.7 cost?", "Below 200,000 prompt tokens, the published xAI API rates are $2 per million input tokens, $0.50 per million cached input tokens and $6 per million output tokens. At 200,000 prompt tokens and above, the published rates are $4, $1 and $12 respectively, and the higher rates apply to the entire request."),
        ("Does Grok 4.7 have an output token limit?", "xAI documents no separate text output limit for Grok 4.7. That does not mean generation is infinite: the model still operates inside its finite 500,000-token context budget and normal API constraints."),
        ("What reasoning levels does Grok 4.7 support?", "Grok 4.7 supports low, medium, high and xhigh reasoning effort. xAI documents high as the default."),
        ("Does Grok 4.7 support function calling and structured outputs?", "Yes. xAI lists function calling and structured outputs as supported capabilities, alongside reasoning. Its Grok 4.7 guide also documents web search, X search and code execution for tool-using workflows."),
        ("What are the Grok 4.7 API rate limits?", "The xAI model page currently lists 150 requests per second and 50,000,000 tokens per minute for Grok 4.7. Actual limits available to a team can depend on its API tier."),
        ("Does Grok 4.7 support the Batch API?", "No. xAI currently lists Batch API support as unavailable for Grok 4.7."),
        ("What is Grok 4.7 Fast?", "Grok 4.7 Fast is the same model served on faster infrastructure. xAI says it costs 2x standard token rates for short-context requests and 1.5x the normal long-context rates. It is available in Cursor and Grok Build, not through the public xAI API."),
        ("Is Grok 4.7 better than Grok 4.6?", "xAI reports higher Grok 4.7 results than Grok 4.6 across its launch benchmark table, including CursorBench 4.0, DeepSWE v1.1, EEBench, AA Briefcase, Terminal-Bench 4.0, Harvey Legal Agent Benchmark and HealthBench Professional. Your own production evaluation should still decide whether the upgrade is worthwhile."),
        ("Does Grok 4.7 support prompt caching?", "Yes. xAI recommends using prompt_cache_key on the Responses API or x-grok-conv-id with Chat Completions so related turns are routed consistently and are more likely to hit prompt cache."),
        ("What happens to reasoning in multi-turn Responses API calls?", "For Grok 4.7, xAI says Responses API outputs include reasoning.encrypted_content even when it is not explicitly requested. Pass those reasoning items back unchanged on later turns to preserve compatible reasoning context."),
    ]
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "@id": BASE_URL + "/models/grok-4-7/#article",
                "headline": "Grok 4.7 — Pricing, 500K Context, Benchmarks & API",
                "description": "Grok 4.7 reference with xAI API pricing, 500K context, long-context rates, benchmarks, reasoning, tools, rate limits, Fast variant and Grok 4.6 comparison.",
                "url": BASE_URL + "/models/grok-4-7/",
                "mainEntityOfPage": BASE_URL + "/models/grok-4-7/",
                "datePublished": "2026-09-21",
                "dateModified": verified,
                "about": {
                    "@type": "Thing",
                    "name": "Grok 4.7",
                    "sameAs": "https://docs.x.ai/developers/grok-4-7",
                },
                "citation": model["official_sources"],
                "isPartOf": {"@id": BASE_URL + "/#website"},
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "@id": BASE_URL + "/models/grok-4-7/#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": BASE_URL + "/models/"},
                    {"@type": "ListItem", "position": 3, "name": "Grok 4.7", "item": BASE_URL + "/models/grok-4-7/"},
                ],
            },
            {
                "@type": "FAQPage",
                "@id": BASE_URL + "/models/grok-4-7/#faq",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": question,
                        "acceptedAnswer": {"@type": "Answer", "text": answer},
                    }
                    for question, answer in faq
                ],
            },
        ],
    }
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq
    )
    return f'''<!doctype html><html lang="en">{page_head(
        "Grok 4.7: Pricing, 500K Context, Benchmarks & API | SXF / AI",
        "Grok 4.7 API pricing, 500K context, long-context rates, benchmarks, reasoning, tools, rate limits, Fast variant and Grok 4.6 comparison.",
        BASE_URL + "/models/grok-4-7/",
        schema,
    )}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Grok 4.7</span></nav>
        <p class="eyebrow">MODEL REFERENCE / XAI</p>
        <h1>Grok 4.7<br><span>pricing, benchmarks & API reference.</span></h1>
        <p>xAI's frontier model for coding, agentic tasks and knowledge work — with verified pricing, long-context economics, API behavior and launch benchmarks separated from interpretation.</p>
        <div class="collection-stats">
          <div><strong>500,000</strong><span>context tokens</span></div>
          <div><strong>$2 / $6</strong><span>input / output per 1M</span></div>
          <div><strong>{escape(verified)}</strong><span>last verified</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-reference-intro">
          <div class="model-reference-copy">
            <p class="eyebrow">QUICK ANSWER</p>
            <h2>Grok 4.7 at a glance.</h2>
            <p><strong>Grok 4.7</strong> is xAI's September 2026 frontier model for coding, long-running agents and professional knowledge work. It accepts text and images, has a 500K-token context window, supports low through xhigh reasoning, function calling and structured outputs, and has no separately documented text-output cap.</p>
            <p>For prompts below 200K input tokens, the xAI API lists {escape(catalog_price_label(price["input"]))} input, {escape(catalog_price_label(price["cached_input"]))} cached input and {escape(catalog_price_label(price["output"]))} output per million tokens. Once a prompt reaches the long-context threshold, the request moves to the higher price band.</p>
            <p class="reference-note">Released September 21, 2026 · Model ID <code>grok-4.7</code> · Knowledge cutoff May 2026 · Last SXF verification {escape(verified)}</p>
          </div>
          <div class="model-fact-grid">
            <div><span>MODEL ID</span><strong>grok-4.7</strong></div>
            <div><span>CONTEXT WINDOW</span><strong>500,000</strong><small>tokens</small></div>
            <div><span>MAX OUTPUT</span><strong>No separate limit</strong><small>xAI documentation</small></div>
            <div><span>KNOWLEDGE CUTOFF</span><strong>May 2026</strong></div>
            <div><span>REASONING</span><strong>low · medium · high · xhigh</strong><small>default: high</small></div>
            <div><span>MODALITIES</span><strong>Text + image → text</strong></div>
          </div>
        </div>

        <section class="model-deep-section" aria-labelledby="grok47-navigation">
          <div class="model-section-head"><p class="eyebrow">ON THIS PAGE</p><h2 id="grok47-navigation">Grok 4.7 reference map.</h2><p>Jump directly to the part of the model decision you need.</p></div>
          <div class="model-related-links">
            <a href="#pricing"><span>ECONOMICS</span><strong>API pricing & long context</strong><b>↓</b></a>
            <a href="#api"><span>DEVELOPERS</span><strong>API, tools & reasoning</strong><b>↓</b></a>
            <a href="#benchmarks"><span>EVALUATION</span><strong>Official benchmark table</strong><b>↓</b></a>
            <a href="#grok-4-7-vs-4-6"><span>UPGRADE</span><strong>Grok 4.7 vs 4.6</strong><b>↓</b></a>
            <a href="#fast"><span>LATENCY</span><strong>Grok 4.7 Fast</strong><b>↓</b></a>
            <a href="#faq"><span>ANSWERS</span><strong>Grok 4.7 FAQ</strong><b>↓</b></a>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">WHAT CHANGED</p>
            <h2>A larger base model trained for harder, longer work.</h2>
            <p>xAI says Grok 4.7 uses a new, larger base model than Grok 4.6 and received a longer reinforcement-learning run over a harder mix of tasks weighted toward work that can take hours to complete. The release emphasizes better self-verification, longer-context management and stronger performance in coding and knowledge work.</p>
            <p>xAI also says the model was trained to understand the Grok Bot harness natively. That matters for conversational and agentic workflows where the model needs to plan, use tools, preserve state and keep working through multi-step tasks rather than stop after one answer.</p>
          </div>
          <aside class="model-side-note">
            <span>POSITIONING</span>
            <strong>xAI's current flagship for code and agentic work.</strong>
            <p>For new xAI deployments, Grok 4.7 is the generation to evaluate first. Grok 4.6 remains useful as a regression and migration baseline.</p>
            <a href="/compare/grok-4-7-vs-grok-4-6/">Full Grok 4.7 vs 4.6 comparison ↗</a>
          </aside>
        </section>

        <section class="model-deep-section" id="pricing">
          <div class="model-section-head"><p class="eyebrow">API PRICING</p><h2>Grok 4.7 pricing, including the 200K long-context threshold.</h2><p>The price cliff is important: when prompt input reaches the documented threshold, xAI applies the higher rates to the entire request rather than only the tokens beyond 200K.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Prompt size</th><th>Input / 1M</th><th>Cached input / 1M</th><th>Output / 1M</th></tr></thead>
            <tbody>
              <tr><th scope="row">Below {threshold:,} prompt tokens</th><td>{escape(catalog_price_label(price["input"]))}</td><td>{escape(catalog_price_label(price["cached_input"]))}</td><td>{escape(catalog_price_label(price["output"]))}</td></tr>
              <tr><th scope="row">At / above {threshold:,} prompt tokens</th><td>{escape(catalog_price_label(long_input))}</td><td>{escape(catalog_price_label(long_cached))}</td><td>{escape(catalog_price_label(long_output))}</td></tr>
            </tbody>
          </table></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>Long-context billing:</strong> crossing 200K prompt tokens reprices all applicable tokens in that request at the long-context rates.</p></div>
            <div><span>02</span><p><strong>Priority processing:</strong> xAI documents a 2× premium over standard token rates when a request is actually served at the priority tier.</p></div>
            <div><span>03</span><p><strong>Regional processing:</strong> xAI's Grok 4.7 guide documents a US regional endpoint with a 10% token-price premium; availability can depend on account and model support.</p></div>
            <div><span>04</span><p><strong>Tool costs:</strong> server-side tools can add separate usage charges, so token prices alone are not always the full cost of an agentic request.</p></div>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">COST EXAMPLES</p><h2>What Grok 4.7 requests cost at list rates.</h2><p>Examples use the published global Standard token rates and exclude optional tool charges, regional premiums and priority processing.</p></div>
          <div class="model-decision-grid">
            <article><span>10K IN + 1K OUT</span><h3>$0.026</h3><p>10,000 input tokens cost $0.020 and 1,000 output tokens cost $0.006.</p></article>
            <article><span>100K IN + 10K OUT</span><h3>$0.26</h3><p>100,000 input tokens cost $0.20 and 10,000 output tokens cost $0.06.</p></article>
            <article><span>80K CACHED OF 100K + 10K OUT</span><h3>$0.14</h3><p>20K uncached input is $0.04, 80K cached input is $0.04, and 10K output is $0.06.</p></article>
            <article><span>250K IN + 10K OUT</span><h3>$1.12</h3><p>The request is in the long-context tier: 250K input costs $1.00 and 10K output costs $0.12.</p></article>
          </div>
          <div class="model-caveat"><strong>Exact cost tracking</strong><p>xAI API responses expose per-request billed cost through <code>usage.cost_in_usd_ticks</code>. One US dollar equals 10 billion ticks, so production systems can log actual billed request cost instead of relying only on estimates.</p></div>
        </section>

        <section class="model-deep-section" id="api">
          <div class="model-section-head"><p class="eyebrow">API & CAPABILITIES</p><h2>What Grok 4.7 supports for production systems.</h2><p>The model is designed for more than plain text completion: xAI documents structured outputs, external tools, configurable reasoning and long-running agent workflows.</p></div>
          <div class="model-api-grid">
            <div><span>RESPONSES API</span><strong>Supported</strong><p>xAI documents Grok 4.7 on the Responses API, including multi-turn reasoning behavior.</p></div>
            <div><span>FUNCTION CALLING</span><strong>Supported</strong><p>Connect the model to application functions, external systems and custom actions.</p></div>
            <div><span>STRUCTURED OUTPUTS</span><strong>Supported</strong><p>Constrain responses into predictable machine-readable structures for production workflows.</p></div>
            <div><span>WEB & X SEARCH</span><strong>Documented tools</strong><p>xAI's Grok 4.7 guide lists web search and X search for information-retrieval workflows.</p></div>
            <div><span>CODE EXECUTION</span><strong>Documented tool</strong><p>Use code execution when a workflow benefits from computation, transformation or verification.</p></div>
            <div><span>REASONING</span><strong>low · medium · high · xhigh</strong><p>High is the documented default. Reasoning cannot be treated as a free extra because reasoning tokens contribute to usage.</p></div>
            <div><span>RATE LIMIT</span><strong>150 requests / second</strong><p>The current model page lists 150 RPS; team-level limits can vary with API tier.</p></div>
            <div><span>THROUGHPUT LIMIT</span><strong>50M tokens / minute</strong><p>The current model page lists 50,000,000 TPM.</p></div>
            <div><span>BATCH API</span><strong>Not supported</strong><p>xAI currently marks Grok 4.7 as unsupported by Batch API.</p></div>
          </div>
        </section>

        <section class="model-deep-section model-split">
          <div>
            <p class="eyebrow">MULTI-TURN REASONING</p>
            <h2>Responses API returns encrypted reasoning automatically.</h2>
            <p>xAI documents a Grok 4.7-specific behavior on the Responses API: responses include <code>reasoning.encrypted_content</code> even when the request does not explicitly ask to include it. For compatible multi-turn reasoning, xAI instructs developers to pass those reasoning items back unchanged in the next request's input.</p>
            <p>Chat Completions does not adopt that automatic encrypted-reasoning behavior. This distinction matters when migrating an agent loop between API surfaces: preserve the response items the Responses API returns rather than flattening every turn into plain visible text.</p>
          </div>
          <aside class="model-side-note">
            <span>IMPLEMENTATION RULE</span>
            <strong>Preserve returned reasoning items unchanged.</strong>
            <p>Do not parse, rewrite or synthesize encrypted reasoning content. Treat it as opaque state passed back to the model when continuing the conversation.</p>
          </aside>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">PROMPT CACHING</p><h2>Stable routing can materially change Grok 4.7 economics.</h2></div>
          <div class="model-split">
            <div>
              <p>xAI recommends a stable conversation-routing key so repeat turns are more likely to reach the same server and reuse cached prompt prefixes. On the Responses API that means <code>prompt_cache_key</code>; with Chat Completions, xAI documents the <code>x-grok-conv-id</code> header.</p>
              <p>For long-running coding or agent workflows, large repeated prefixes can include system instructions, repository context and tool definitions. If those prefixes repeatedly miss cache, the application can pay the full input rate even though the visible workload has barely changed.</p>
            </div>
            <aside class="model-side-note">
              <span>CACHE RATE</span>
              <strong>$0.50 / 1M cached tokens below 200K.</strong>
              <p>At the standard tier, cached input is 75% cheaper than uncached input. At the long-context tier, the stored rate is $1 per 1M cached tokens.</p>
            </aside>
          </div>
        </section>

        <section class="model-deep-section" id="fast">
          <div class="model-section-head"><p class="eyebrow">GROK 4.7 FAST</p><h2>Same model, faster serving, different economics.</h2></div>
          <div class="model-decision-grid">
            <article><span>MODEL</span><h3>Same Grok 4.7</h3><p>xAI describes Fast as the same model served on faster infrastructure rather than a separately trained capability tier.</p></article>
            <article><span>SHORT CONTEXT</span><h3>2× token rates</h3><p>xAI says Fast costs twice the normal token rates for standard short-context requests.</p></article>
            <article><span>LONG CONTEXT</span><h3>1.5× normal long-context rates</h3><p>The Fast multiplier is lower for long-context requests than for the standard short-context price band.</p></article>
            <article><span>AVAILABILITY</span><h3>Cursor + Grok Build</h3><p>Fast is not available through the public xAI API. xAI documents it for Cursor and Grok Build, billed through those product plans.</p></article>
          </div>
        </section>

        <section class="model-deep-section" id="benchmarks">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL BENCHMARKS</p><h2>Grok 4.7 benchmark results reported by xAI.</h2><p>These are xAI's launch-time figures, not SXF-run tests. Competitor values shown here reproduce the comparison table published by xAI; treat vendor benchmarks as one signal, then validate against your own workload.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Evaluation</th><th>Grok 4.7 xHigh</th><th>Grok 4.6 High</th><th>GPT-5.6 Sol Max</th><th>Fable 5.1 Max</th></tr></thead>
            <tbody>
              <tr><th scope="row">CursorBench 4.0</th><td><strong>46.3%</strong></td><td>40.4%</td><td>41.7%</td><td>51.8%</td></tr>
              <tr><th scope="row">DeepSWE v1.1</th><td><strong>71.0%*</strong></td><td>65.2%</td><td>72.7%</td><td>70.0%</td></tr>
              <tr><th scope="row">EEBench</th><td><strong>64.0%</strong></td><td>53.0%</td><td>39.4%</td><td>56.4%</td></tr>
              <tr><th scope="row">AA Briefcase v1.1</th><td><strong>1,657</strong></td><td>1,546</td><td>1,487</td><td>1,678</td></tr>
              <tr><th scope="row">Terminal-Bench 4.0</th><td><strong>37.6%</strong></td><td>20.3%</td><td>37.3%</td><td>57.9%</td></tr>
              <tr><th scope="row">Harvey Legal Agent Benchmark</th><td><strong>19.6%</strong></td><td>15.8%</td><td>2.5%</td><td>6.7%</td></tr>
              <tr><th scope="row">HealthBench Professional</th><td><strong>56.7%</strong></td><td>48.5%</td><td>60.5%</td><td>62.1%</td></tr>
            </tbody>
          </table></div>
          <p class="reference-note">* xAI marks the Grok 4.7 DeepSWE score as high-effort rather than xhigh in the launch table.</p>
        </section>

        <section class="model-deep-section" id="grok-4-7-vs-4-6">
          <div class="model-section-head"><p class="eyebrow">GROK 4.7 VS GROK 4.6</p><h2>Same headline price and context, different capability target.</h2><p>The upgrade decision is not driven by context size or Standard token list price: both models are documented at 500K context with the same $2 input / $0.50 cached / $6 output short-context rates.</p></div>
          <div class="model-table-wrap"><table>
            <thead><tr><th>Attribute</th><th>Grok 4.7</th><th>Grok 4.6</th></tr></thead>
            <tbody>
              <tr><th scope="row">Release</th><td>Sep 21, 2026</td><td>Aug 12, 2026</td></tr>
              <tr><th scope="row">Context</th><td>500K</td><td>500K</td></tr>
              <tr><th scope="row">Short input / output</th><td>$2 / $6</td><td>$2 / $6</td></tr>
              <tr><th scope="row">Reasoning</th><td>low → xhigh</td><td>low → xhigh</td></tr>
              <tr><th scope="row">Base model</th><td>New, larger base model</td><td>Previous generation</td></tr>
              <tr><th scope="row">Training emphasis</th><td>Harder multi-hour tasks, self-verification, long-context management</td><td>Long-running agents, interactive and visual work</td></tr>
              <tr><th scope="row">CursorBench 4.0</th><td>46.3%</td><td>40.4%</td></tr>
              <tr><th scope="row">Terminal-Bench 4.0</th><td>37.6%</td><td>20.3%</td></tr>
            </tbody>
          </table></div>
          <div class="model-related-links">
            <a href="/models/grok-4-6/"><span>MODEL REFERENCE</span><strong>Open Grok 4.6</strong><b>↗</b></a>
            <a href="/compare/grok-4-7-vs-grok-4-6/"><span>FULL COMPARISON</span><strong>Grok 4.7 vs Grok 4.6</strong><b>↗</b></a>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">BEST-FIT WORKLOADS</p><h2>Where Grok 4.7 is designed to be evaluated.</h2></div>
          <div class="model-decision-grid">
            <article><span>CODING AGENTS</span><h3>Longer software-engineering trajectories</h3><p>xAI's release emphasizes difficult coding tasks that require sustained progress, verification and multiple steps rather than single-turn code generation.</p></article>
            <article><span>KNOWLEDGE WORK</span><h3>Research, documents and professional workflows</h3><p>xAI highlights stronger document and presentation work and evaluates the model on multi-hour professional tasks.</p></article>
            <article><span>TOOL-USING AGENTS</span><h3>Search, code and application actions</h3><p>Function calling plus xAI-hosted search and code tools make Grok 4.7 relevant when the workflow must gather evidence or act through external systems.</p></article>
            <article><span>LONG CONTEXT</span><h3>Large repositories and document sets</h3><p>500K context supports large working sets, but long-context billing and cache behavior make prompt architecture economically important.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">SAFETY & CYBERSECURITY</p><h2>xAI also changed the safeguard stack in Grok 4.7.</h2><p>The following numbers are vendor-reported launch metrics and should be read as xAI's evaluation claims rather than independent SXF measurements.</p></div>
          <div class="model-decision-grid">
            <article><span>BIOSAFETY</span><h3>62.4%</h3><p>xAI reports a 62.4% result on LatchBio's biosafety benchmark and describes Grok 4.7 as stronger at balancing benign utility with refusal of dangerous biological requests.</p></article>
            <article><span>HACKERBENCH v0.3</span><h3>3.3% risky prompts allowed</h3><p>xAI reports that 3.3% of risky dual-use prompts were allowed on its HackerBench v0.3 evaluation while aiming to keep false refusals on legitimate security work low.</p></article>
            <article><span>SAFEGUARDS</span><h3>New stack</h3><p>xAI describes Grok 4.7 as using a new safeguard stack and reports stronger refusal and jailbreak-resistance behavior than its earlier models.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">AVAILABILITY</p><h2>Where Grok 4.7 runs.</h2></div>
          <div class="model-decision-grid">
            <article><span>XAI API</span><h3>Public API model</h3><p>Use model ID <code>grok-4.7</code> through xAI's API for metered production inference.</p></article>
            <article><span>GROK BUILD</span><h3>Default coding-agent model</h3><p>xAI documents Grok 4.7 as the default model in Grok Build.</p></article>
            <article><span>CURSOR</span><h3>Available across plans</h3><p>xAI's model guide documents Grok 4.7 in Cursor, with the Fast serving variant also available there.</p></article>
            <article><span>MODEL GATEWAYS</span><h3>OpenRouter · Vercel · Cloudflare</h3><p>xAI lists these gateways as places where Grok 4.7 can be accessed through third-party routing layers.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">DECISION GUIDE</p><h2>When to choose Grok 4.7.</h2></div>
          <div class="model-decision-grid">
            <article><span>CHOOSE 4.7</span><h3>New xAI coding or agent systems</h3><p>Start with 4.7 when you want xAI's current frontier generation and your workload benefits from multi-step coding, tools or professional knowledge work.</p></article>
            <article><span>CHOOSE 4.7</span><h3>Self-verification matters</h3><p>The release specifically targets longer tasks where checking intermediate work can improve final quality.</p></article>
            <article><span>TEST FAST</span><h3>Latency is worth a premium</h3><p>Where Fast is available, evaluate it for user-facing coding or agent interactions where output speed matters more than minimum token cost.</p></article>
            <article><span>KEEP 4.6</span><h3>Regression stability beats novelty</h3><p>Existing systems should migrate only after representative evaluation of quality, latency, tools and total token usage.</p></article>
          </div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What a model spec sheet can hide.</h2></div>
          <div class="model-caveat-list">
            <div><span>01</span><p><strong>No separate output limit is not infinite output.</strong> Generation still shares a finite context budget and remains subject to runtime, account and API constraints.</p></div>
            <div><span>02</span><p><strong>500K context can become expensive.</strong> Reaching the long-context threshold changes the rate applied across the whole request.</p></div>
            <div><span>03</span><p><strong>Reasoning tokens affect real cost.</strong> Higher effort can improve difficult tasks but can also increase usage and latency. Benchmark at the effort level you intend to deploy.</p></div>
            <div><span>04</span><p><strong>Vendor benchmarks are not your benchmark.</strong> The launch table is valuable evidence of positioning, but production acceptance rate, tool reliability and cost per successful task matter more.</p></div>
            <div><span>05</span><p><strong>Knowledge cutoff is May 2026.</strong> Later facts require current context or a search/retrieval tool rather than relying on model memory.</p></div>
          </div>
        </section>

        <section class="model-deep-section" id="faq">
          <div class="model-section-head"><p class="eyebrow">FAQ</p><h2>Grok 4.7 questions, answered.</h2></div>
          <div class="model-faq">{faq_html}</div>
        </section>

        <section class="model-deep-section">
          <div class="model-section-head"><p class="eyebrow">OFFICIAL SOURCES</p><h2>Primary-source verification.</h2><p>Core claims on this page are tied to xAI's model guide, model detail page, release notes and Grok 4.7 launch announcement.</p></div>
          <div class="model-sources">{sources}</div>
        </section>
      </section>
      {model_change_watch_html(["grok-4.7"], "Grok 4.7: what changed.")}
      {model_history_html(["grok-4.7"], "Grok 4.7 verified history.")}
    </main>{page_footer()}</body></html>'''

def model_comparison_links_html(model_id, limit=4):
    matches = [
        comparison for comparison in MODEL_COMPARISON_CATALOG["comparisons"]
        if comparison.get("indexable") is True and model_id in comparison.get("model_ids", [])
    ]
    if not matches:
        return ""
    matches.sort(key=lambda comparison: (
        0 if len({MODEL_PRICING_BY_ID[mid]["provider"] for mid in comparison.get("model_ids", [])}) > 1 else 1,
        0 if comparison.get("template") == "editorial" else 1,
        comparison.get("title", ""),
    ))
    links = "".join(
        f'''<a href="/compare/{escape(comparison["slug"], quote=True)}/">
          <span>{escape(comparison["kicker"])}</span>
          <strong>{escape(comparison["title"])}</strong><b>↗</b>
        </a>'''
        for comparison in matches[:limit]
    )
    model = model_catalog_entry(model_id)
    return f'''<section class="model-compare-bridge shell" data-model-comparisons="{escape(model_id, quote=True)}">
      <div class="intel-section-head"><div><p class="eyebrow">COMPARE {escape(model["model"].upper())}</p><h2>Put this model in context.</h2></div><a href="/compare/">Open Compare Engine ↗</a></div>
      <div class="model-related-links">{links}</div>
    </section>'''


def render_catalog_model_page(model_id, items):
    if model_id == "north-small-translate-1-0":
        # Canonical editorial HTML is durable across scheduled news/catalog
        # regeneration. Never fall back to the generic model template.
        source = ROOT / "models/north-small-translate-1-0/editorial.html"
        page = source.read_text(encoding="utf-8")
        canonical = "https://sxf.si/models/north-small-translate-1-0/"
        if (
            page.count("<h1") != 1
            or page.count('data-north-guide') != 1
            or 'id="north-benchmarks"' not in page
            or 'id="north-faq"' not in page
            or 'data-north-lab' not in page
            or '"@type":"TechArticle"' not in page
            or '"@type":"FAQPage"' not in page
            or f'rel="canonical" href="{canonical}"' not in page
        ):
            raise RuntimeError("North Small Translate editorial source invalid; refusing thin catalog fallback")
        page = inject_before_main_end(
            page, model_change_watch_html([model_id], "North Small Translate: what changed.")
        )
        page = inject_before_main_end(
            page, model_history_html([model_id], "North Small Translate verified history.")
        )
        comparisons = model_comparison_links_html(model_id)
        if comparisons:
            page = inject_before_main_end(page, comparisons)
        evaluations = evaluation_model_block_html(model_id)
        if evaluations:
            page = inject_before_main_end(page, evaluations)
        return page
    if model_id == "scribe_v2":
        # This model is a native audio-hour speech recognition service, not
        # a generative token-priced model. Preserve the authored SXF dossier
        # through scheduled catalog/news regeneration.
        source = ROOT / "scripts" / "scribe_v2_dossier.html"
        page = source.read_text(encoding="utf-8")
        if (
            page.count("<h1") != 1
            or 'data-sv2-lab' not in page
            or '"@type":"TechArticle"' not in page
            or '"@type":"FAQPage"' not in page
            or 'data-model-history' not in page
            or 'data-model-comparisons' not in page
            or 'rel="canonical" href="https://sxf.si/models/scribe-v2/"' not in page
        ):
            raise RuntimeError("Scribe v2 editorial dossier invalid; refusing catalog fallback")
        return render_scribe_current_price(page, model_id, update_history=True)
    if model_id == "mistral-medium-3-5":
        # Authored model dossier is the durable source, not a generated thin
        # catalog fallback. The source lives under scripts/ to keep it out of
        # the deployed static assets and avoid a duplicate public page.
        source = ROOT / "scripts" / "mistral_medium35_dossier.html"
        page = source.read_text(encoding="utf-8")
        if (
            page.count("<h1") != 1
            or 'data-mm35-calculator' not in page
            or '"@type":"TechArticle"' not in page
            or 'data-model-history' not in page
            or 'data-model-evaluations' not in page
        ):
            raise RuntimeError("Mistral Medium 3.5 editorial source invalid; refusing generated fallback")
        return page
    if model_id == "grok-4.3":
        source = ROOT / "models" / "grok-4-3" / "editorial.html"
        html = source.read_text(encoding="utf-8")
        if html.count("<title>Grok 4.3") != 1 or 'id="sxf-grok43-original-guide"' not in html or "data-model-history" not in html:
            raise RuntimeError("Grok 4.3 editorial source invalid; refusing generated fallback")
        # Only the two generated ledger modules are volatile. The authored
        # guide, its SEO, tools and all other markup remain the source of truth.
        for marker, fragment in (
            ("data-what-changed", model_change_watch_html([model_id], "Grok 4.3: what changed.")),
            ("data-model-history", model_history_html([model_id], "Grok 4.3 verified history.")),
        ):
            pattern = r"<section\b(?=[^>]*\s" + marker + r"(?:\s|>))[^>]*>.*?</section>"
            html, count = re.subn(pattern, lambda match: fragment, html, flags=re.S)
            if count != 1:
                raise RuntimeError(f"Grok 4.3 editorial source must contain exactly one {marker} module")
        return html
    if model_id == "scribe_v2_realtime":
        # Preserve the editorial Scribe Realtime reference and its SEO metadata.
        # Edit models/scribe-v2-realtime/editorial.html instead of generated index.html.
        source = ROOT / "models" / "scribe-v2-realtime" / "editorial.html"
        page = source.read_text(encoding="utf-8")
        if page.count("<title>ElevenLabs Scribe v2 Realtime") != 1 or 'id="scribe-v2-realtime-guide"' not in page:
            raise RuntimeError("Scribe Realtime editorial model page invalid: refusing thin fallback")
        return render_scribe_current_price(page, model_id, update_history=True)
    model = model_catalog_entry(model_id)
    template = model.get("page_template")

    # Catalog pages render after news-model pages. Always preserve authored
    # routes, including if one of these four models is added to pricing later.
    # A fallback catalog-reference would otherwise overwrite the editorial.
    editorial = render_authored_model_route(model.get("sxf_url", ""), items)
    if editorial is not None:
        page = editorial
    elif template == "editorial-reference":
        if model_id == "gemini-3.7-flash":
            page = gemini_37_flash_reference_html()
        elif model_id == "gpt-6.1-sol":
            page = gpt_61_sol_reference_html()
        elif model_id == "claude-fable-5-1":
            page = claude_fable_51_reference_html(items)
        elif model_id == "gemini-3.8-flash":
            page = gemini_38_flash_reference_html(items)
        elif model_id == "grok-4.6":
            page = grok_46_reference_html()
        elif model_id == "grok-4.7":
            page = grok_47_reference_html()
        elif model_id == "grok-5-beta":
            from grok5_model_page import render_page
            price = catalog_period_for_date(model)
            review = MODEL_PRICING_CATALOG.get("provenance", {}).get("pricing_contract_reviews", {}).get(model_id, {}).get("components", {}).get("standard", {})
            page = render_page(
                model, price, review.get("verified_at", model["provenance"]["verified_at"]),
                page_head=page_head, page_header=page_header, page_footer=page_footer,
                change_watch=model_change_watch_html([model_id], "Grok 5: what changed."),
                history=model_history_html([model_id], "Grok 5 verified history."),
            )
        else:
            page = catalog_model_reference_html(model_id, items)
    elif template == "catalog-reference":
        page = catalog_model_reference_html(model_id, items)
    else:
        return None

    if model_id == "gpt-realtime-2.1":
        from gpt_realtime_21_page import enrich_gpt_realtime_21
        page = enrich_gpt_realtime_21(page, model)
    if model_id == "gemini-embedding-001":
        page = enrich_gemini_embedding_001(page, model)
    if model_id == "mistral-large-4":
        page = enrich_mistral_large_4(page, model)
    if model_id == "amazon.nova-2-lite-v1:0":
        page = enrich_amazon_nova_2_lite(page, model)
    if model_id == "gpt-6-luna":
        page = enrich_gpt6_luna_page(page, MODEL_PRICING_BY_ID)
    if model_id == "gpt-6-astra":
        page = enrich_gpt6_astra_page(page, MODEL_PRICING_BY_ID)
    if model_id == "gpt-6-sol":
        page = enrich_gpt6_sol_page(page, MODEL_PRICING_BY_ID)
    if model_id == "gpt-5.6-sol":
        page = enrich_gpt56_sol_page(page, MODEL_PRICING_BY_ID)
    if model_id == "claude-sonnet-5":
        page = enrich_claude_sonnet5_page(page, MODEL_PRICING_BY_ID)
    if model_id == "claude-haiku-4-5-20251001":
        page = enrich_claude_haiku_45_page(page)
    if model_id == "llama-4-scout":
        page = enrich_llama_4_scout_page(page)
    if model_id == "mistral-ocr-4-1":
        page = enrich_mistral_ocr_41_page(page)
    if model_id == "command-a-plus-05-2026":
        page = enrich_command_a_plus_page(page)
    if model_id == "mistral-embed-2312":
        page = enrich_mistral_embed_page(page)
    if model_id == "codestral-embed-2505":
        page = inject_before_main_end(page, "<section class=\"model-compare-bridge shell\" data-membed-code-bridge>\n  <div class=\"intel-section-head\"><div><p class=\"eyebrow\">RELATED MISTRAL EMBEDDING MODELS</p>\n  <h2>Need general text retrieval instead of code embeddings?</h2></div></div>\n  <p>Codestral Embed targets source code, but Mistral Embed is the separate 8K context, $0.10/MTok general text embedding model. Compare vector dimensions, Python API calls, RAG pipelines and an original SXF indexing and raw storage cost calculator before choosing a searchable embedding space.</p>\n  <div class=\"model-related-links\"><a href=\"/models/mistral-embed/\">\n  <span>GENERAL TEXT EMBEDDINGS</span><strong>Mistral Embed: 1024-d vectors, API pricing and RAG</strong><b>↗</b></a></div>\n</section>")
    if model_id == "command-a-reasoning-08-2025":
        # Reciprocal topical link to Cohere's newer MoE and pricing research.
        page = inject_before_main_end(page, '''<section class="model-compare-bridge shell" data-caplus-reasoning-bridge>
          <div class="intel-section-head"><div><p class="eyebrow">COHERE COMMAND A MODELS</p>
          <h2>Compare Command A Reasoning with the newer Command A+.</h2></div></div>
          <p>Command A+ has 128K context, 64K output, 218B total/25B active MoE weights and 48-language coverage. The SXF reference distinguishes Cohere free API limits from managed Model Vault instance-hours, includes Python Chat v2 examples and original cost-per-accepted-task analysis.</p>
          <div class="model-related-links"><a href="/models/command-a-plus/">
          <span>NEWER COHERE MODEL</span><strong>Command A+: pricing, 128K context and deployment research</strong><b>↗</b></a></div>
          </section>''')
    if model_id == "llama-4-maverick":
        page = inject_before_main_end(page, "<section class=\"model-compare-bridge shell\" data-scout-reciprocal-link>\n  <div class=\"intel-section-head\"><div><p class=\"eyebrow\">LLAMA 4 SCOUT AND MAVERICK</p>\n  <h2>Compare Scout's 10M context and smaller 109B total-weight footprint.</h2></div></div>\n  <p>Maverick contains 400B total parameters with 128 experts, while Llama 4 Scout contains 109B total and 16 experts. Both activate 17B parameters per token. For 80GB H100 INT4 constraints, EU license eligibility, theoretical VRAM math and a reproducible long-context testing protocol, read the dedicated Scout reference.</p>\n  <div class=\"model-related-links\"><a href=\"/models/llama-4-scout/\"><span>LONG CONTEXT / GPU</span><strong>Llama 4 Scout: 109B weights, 10M context and VRAM</strong><b>↗</b></a></div>\n</section>")
    if model_id == "claude-haiku-5-5":
        # Durable reciprocal editorial link to the previous Haiku generation.
        page = inject_before_main_end(page, '''<section class="model-compare-bridge shell" data-haiku45-legacy-bridge>
          <div class="intel-section-head"><div><p class="eyebrow">HAIKU GENERATION COMPARISON</p>
          <h2>Migrating from Claude Haiku 4.5?</h2></div></div>
          <p>Compare the Haiku 4.5 pinned API ID, manual extended thinking, $1/$5 per-million-token rates and 200K context with Haiku 5.5's adaptive thinking, new tokenizer and prompt-length-tiered prices. The legacy-reference page includes an original caching break-even analysis and a token-cost simulator.</p>
          <div class="model-related-links"><a href="/models/claude-haiku-4-5/">
          <span>PREVIOUS GENERATION</span><strong>Claude Haiku 4.5: API pricing and migration guide</strong><b>↗</b></a></div>
          </section>''')

    if model_id == "gemini-3.8-flash-lite-tts":
        page = enrich_gemini_38_flash_lite_tts_page(page, MODEL_PRICING_BY_ID)
    if model_id == "gemini-3.8-flash-tts":
        page = enrich_gemini_38_flash_tts_page(page)
    if model_id == "gemini-3.8-live-extended-thinking":
        page = enrich_gemini_live_extended_page(page)
    if model_id == "gemini-3.8-live":
        page = enrich_gemini_38_live_page(page)
    if model_id == "gen4.5":
        page = enrich_runway_gen45_page(page)
    if model_id == "flux-2-max":
        page = enrich_flux2_max_page(page)
    if model_id == "flux-2-klein-9b":
        page = enrich_flux2_klein_9b_page(page)
    if model_id == "voxtral-mini-2602":
        page = enrich_voxtral_mini_transcribe_2_page(page)
    if model_id == "voxtral-mini-transcribe-realtime-2602":
        # Contextual reciprocal link: distinguish offline V2 transcription from
        # its separate realtime offering, also preserved on regenerated pages.
        page = inject_before_main_end(page, '''<section class="model-compare-bridge shell" data-voxtral2-offline-bridge>
          <div class="intel-section-head"><div><p class="eyebrow">RELATED MISTRAL SPEECH TO TEXT</p>
          <h2>Need recorded-file transcription instead of realtime captions?</h2></div></div>
          <p>Voxtral Mini Transcribe Realtime handles live streaming. For prerecorded files, version-pinned Python and cURL calls, diarization, historical $0.003/min transcription, word timestamps, and the 2026 Voxtral 3 migration, use the dedicated offline guide.</p>
          <div class="model-related-links"><a href="/models/voxtral-mini-transcribe-2/"><span>OFFLINE MODEL</span>
          <strong>Voxtral Mini Transcribe 2: API, pricing and migration guide</strong><b>↗</b></a></div>
          </section>''')

    if model_id == "gemini-3-pro-image":
        page = enrich_nano_banana_pro_page(page)
    if model_id == "gemini-nano-banana-2.1":
        page = enrich_nano_banana_21_page(page)
    if model_id == "deepseek-v4-pro":
        page = enrich_deepseek_v4_pro_page(page)
    if model_id == "gpt-rosalind-research":
        page = enrich_gpt_rosalind_research_page(page)
    if model_id in {"gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"}:
        tts_link = ('<aside class="shell" aria-label="TTS model selection guide" '
                    'style="margin-top:1.5rem;margin-bottom:1.5rem">'
                    '<a href="/guides/best-ai-text-to-speech-models/" '
                    'style="display:block;padding:1rem;border:1px solid #49677e;border-radius:12px;text-decoration:none">'
                    '<strong>Compare the best AI text-to-speech models ↗</strong>'
                    '<span style="display:block;margin-top:.5rem">'
                    'Explore Gemini Flash versus Flash-Lite TTS, audio-minute pricing, '
                    'API examples and WER/latency benchmarks.</span></a></aside>')
        page = inject_before_main_end(page, tts_link)
    if "data-what-changed" not in page:
        page = inject_before_main_end(
            page,
            model_change_watch_html([model_id], f'{model["model"]}: what changed.')
        )
    if "data-model-history" not in page:
        page = inject_before_main_end(
            page,
            model_history_html([model_id], f'{model["model"]} verified history.')
        )
    if model_id == "gemini-3.8-flash" and 'data-gf-comparison-bridge' not in page:
        page = inject_before_main_end(page, '''<aside class="shell" data-gf-comparison-bridge
          aria-label="Gemini Flash generation comparison">
          <div class="model-related-links"><a href="/compare/gemini-3-8-flash-vs-gemini-3-7-flash/">
          <span>GEMINI FLASH UPGRADE</span><strong>Gemini 3.8 Flash vs 3.7 Flash:
          pricing, benchmarks, coding and migration</strong><b>↗</b></a></div></aside>''')
    if model_id in {"grok-4.7", "grok-4.6"} and "grok-5-beta" in MODEL_PRICING_BY_ID:
        page = inject_before_main_end(page, """<section class="model-compare-bridge shell" data-grok5-upgrade>
          <div class="intel-section-head"><div><h2>Grok 5 Beta: compare the next generation.</h2></div></div>
          <p>Review Grok 5's official 576K context, restricted API access, pricing bands, independent benchmarks and reasoning modes before upgrading.</p>
          <div class="model-related-links"><a href="/models/grok-5/"><strong>Grok 5 benchmarks, API pricing and technical analysis</strong><b>↗</b></a></div>
          </section>""")
    if "data-model-comparisons" not in page:
        page = inject_before_main_end(page, model_comparison_links_html(model_id))
    if "data-model-evaluations" not in page:
        page = inject_before_main_end(page, evaluation_model_block_html(model_id))
    return page


def build_catalog_model_pages(items):
    rendered = 0
    for model in MODEL_PRICING_CATALOG["models"]:
        page = render_catalog_model_page(model["model_id"], items)
        if page is None:
            continue
        path = ROOT / model["sxf_url"].strip("/")
        path.mkdir(parents=True, exist_ok=True)
        (path / "index.html").write_text(page, encoding="utf-8")
        rendered += 1
    return rendered


def provider_index_context():
    """Resolve the current model registry and page-shell dependencies."""
    return ProviderIndexContext(
        base_url=BASE_URL,
        model_pricing_catalog=MODEL_PRICING_CATALOG,
        model_has_official_paid_pricing=model_has_official_paid_pricing,
        provider_slug=provider_slug,
        page_head=page_head,
        page_header=page_header,
        page_footer=page_footer,
    )


def provider_index_html(items):
    """Compatibility entrypoint for the indexed model provider directory."""
    return render_provider_index_html(items, provider_index_context())


def provider_page_html(provider, items):
    if provider == "Alibaba Cloud":
        from alibaba_cloud_provider_page import render
        return render(
            [model for model in MODEL_PRICING_CATALOG["models"] if model["provider"] == provider],
            currency=MODEL_PRICING_CATALOG["currency"],
            base=BASE_URL, head=render_page_head, header=render_page_header, footer=render_page_footer,
            history=load_model_history(), evaluations=MODEL_EVALUATION_CATALOG,
            comparisons=MODEL_COMPARISON_CATALOG["comparisons"], signals=items,
            is_approved=is_approved_indexable_signal,
        )
    if provider == "Runway":
        from runway_provider_page import enrich_runway_provider
        models = [model for model in MODEL_PRICING_CATALOG["models"] if model["provider"] == "Runway"]
        return enrich_runway_provider(generic_provider_page_html(provider, items), models)
    if provider == "Cohere":
        from cohere_provider_page import enrich_cohere_provider
        models = [model for model in MODEL_PRICING_CATALOG["models"] if model["provider"] == "Cohere"]
        return enrich_cohere_provider(generic_provider_page_html(provider, items), models)
    return generic_provider_page_html(provider, items)


def generic_provider_page_html(provider, items):
    if provider == "Anthropic":
        from anthropic_provider import render_anthropic_provider_html
        return render_anthropic_provider_html(globals(), items)

    models = [model for model in MODEL_PRICING_CATALOG["models"] if model["provider"] == provider]
    if not models:
        raise RuntimeError(f"No catalog models for provider {provider}")

    source_names = provider_source_names(provider)
    signals = [item for item in items if item.get("source") in source_names][:12]
    verified = max(model["provenance"]["verified_at"] for model in models)
    paid_count = sum(1 for model in models if model_has_official_paid_pricing(model))

    model_cards = []
    for model in models:
        pricing_status = model_pricing_status(model)
        basis = model.get("pricing_basis", {})
        meter = basis.get("meter")
        display_unit = basis.get("display_unit", "")
        period = catalog_period_for_date(model)
        pricing = "Review required" if pricing_status == "official-paid" else pricing_status
        if pricing_status == "official-paid" and period:
            if meter == "tokens":
                parts = []
                if period.get("input") is not None:
                    parts.append(f'{catalog_price_label(period["input"])} input')
                if period.get("output") is not None:
                    parts.append(f'{catalog_price_label(period["output"])} output')
                pricing = " · ".join(parts) if parts else "Review required"
                if parts and display_unit:
                    pricing += f" {display_unit}"
            else:
                dimensions = basis.get("dimensions", [])
                rates = period.get("rates", {})
                if dimensions and rates.get(dimensions[0]) is not None:
                    pricing = f'{catalog_price_label(rates[dimensions[0]])} {display_unit}'.strip()
        elif catalog_tiered_global(model):
            pricing = catalog_tiered_short_label(model)
        elif model.get("media_billing") and not period:
            pricing = "By modality · see measured rates"
        if regional := catalog_regional_summary(model):
            pricing = regional
        context = model.get("context_window")
        context_label = "Not published" if context is None else f"{int(context):,}"
        model_cards.append(
            f'''<article class="model-family-card">
              <span>{escape(model.get("family", provider))}</span>
              <h3><a href="{escape(model["sxf_url"], quote=True)}">{escape(model["model"])}</a></h3>
              <p>{escape(model["positioning"])}</p>
              <div class="model-family-spec"><b>{escape(context_label)} context</b><small>{escape(model_output_label(model))} max output</small></div>
              <div class="model-family-price"><strong>{escape(pricing)}</strong><small>{escape(pricing_status)}</small></div>
            </article>'''
        )

    signal_rows = "".join(signal_row(item) for item in signals)
    provider_model_ids = {model["model_id"] for model in models}
    provider_comparisons = [
        comparison for comparison in MODEL_COMPARISON_CATALOG["comparisons"]
        if comparison.get("indexable") is True
        and provider_model_ids.intersection(comparison.get("model_ids", []))
    ]
    provider_comparisons.sort(key=lambda comparison: (
        -len(provider_model_ids.intersection(comparison.get("model_ids", []))),
        comparison.get("title", ""),
    ))
    provider_compare_links = "".join(
        f'''<a href="/compare/{escape(comparison["slug"], quote=True)}/">
          <span>{escape(comparison["kicker"])}</span><strong>{escape(comparison["title"])}</strong><b>↗</b>
        </a>'''
        for comparison in provider_comparisons[:6]
    )
    canonical = f'{BASE_URL}/providers/{provider_slug(provider)}/'
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": f'{provider} AI models | SXF / AI',
                "url": canonical,
                "description": f'Verified {provider} model specifications, pricing availability, official sources and related primary-source signals.',
                "about": {"@type": "Organization", "name": provider},
                "isPartOf": {"@id": BASE_URL + "/#website"},
                "inLanguage": "en",
            },
            {
                "@type": "ItemList",
                "name": f'{provider} models tracked by SXF / AI',
                "numberOfItems": len(models),
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": index + 1,
                        "name": model["model"],
                        "url": BASE_URL + model["sxf_url"],
                    }
                    for index, model in enumerate(models)
                ],
            },
        ],
    }

    return f'''<!doctype html><html lang="en">{page_head(
        f'{provider} AI Models — Specs, Pricing & History | SXF / AI',
        f'Verified {provider} model portfolio with context windows, output policies, pricing availability, official sources and model history.',
        canonical,
        schema,
    )}
    <body class="intel-page model-page">{page_header("models")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/providers/">Providers</a><span>/</span><span>{escape(provider)}</span></nav>
        <p class="eyebrow">PROVIDER INTELLIGENCE</p>
        <h1>{escape(provider)}.<br><span>Verified model portfolio.</span></h1>
        <p>Specs, pricing availability and source-backed change history are normalized from the same canonical database used across SXF / AI.</p>
        <div class="collection-stats">
          <div><strong>{len(models)}</strong><span>tracked models</span></div>
          <div><strong>{paid_count}</strong><span>calculator-priced</span></div>
          <div><strong>{escape(verified)}</strong><span>last verified</span></div>
        </div>
      </section>

      <section class="model-reference model-reference-deep shell">
        <div class="model-section-head"><p class="eyebrow">MODEL PORTFOLIO</p><h2>{escape(provider)} models in the canonical DB.</h2></div>
        <div class="model-family-grid">{"".join(model_cards)}</div>
        <div class="model-related-links">
          <a href="/models/pricing/"><span>ECONOMICS</span><strong>Pricing explorer</strong><b>↗</b></a>
          <a href="/compare/"><span>DECISIONS</span><strong>Comparison hub</strong><b>↗</b></a>
          <a href="/data/model-history.json"><span>PROVENANCE</span><strong>Open change ledger</strong><b>↗</b></a>
        </div>
      </section>

      {f'<section class="provider-compare-bridge shell" data-provider-comparisons="{escape(provider_slug(provider), quote=True)}"><div class="intel-section-head"><div><p class="eyebrow">COMPARE {escape(provider.upper())}</p><h2>High-value model matchups.</h2></div><a href="/compare/">Compare Engine ↗</a></div><div class="model-related-links">{provider_compare_links}</div></section>' if provider_compare_links else ""}
      {f'<section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">PRIMARY-SOURCE WATCH</p><h2>Latest {escape(provider)} signals.</h2></div><a href="/signals/">All signals ↗</a></div><div class="signal-list">{signal_rows}</div></section>' if signal_rows else ""}
    </main>{page_footer()}</body></html>'''

def best_ai_coding_tools_html(items):
    canonical = f"{BASE_URL}/guides/best-ai-coding-tools/"
    published = "2026-09-25"
    verified = "2026-09-25"
    title = "Best AI Coding Tools in 2026: Features, Pricing & Comparison | SXF / AI"
    description = "Compare Claude Code, OpenAI Codex, GitHub Copilot, Cursor and Windsurf/Devin Desktop in 2026 by agent workflow, pricing, IDE support, autonomy and team fit."

    tools = [
        {
            "name": "Claude Code",
            "best": "Terminal-first autonomous engineering",
            "surface": "CLI + IDE",
            "agent": "High",
            "free": "No",
            "starting": "$20/mo",
            "pricing": "Claude Pro is $20/month ($17/month equivalent on annual billing); Max starts at $100/month. Claude Code is included in paid Claude plans.",
            "source": "https://claude.com/pricing",
            "internal": "/topics/coding-ai/",
        },
        {
            "name": "OpenAI Codex",
            "best": "OpenAI / ChatGPT coding workflows",
            "surface": "Desktop + CLI + IDE + cloud",
            "agent": "High",
            "free": "Yes",
            "starting": "$0",
            "pricing": "Codex is available across ChatGPT plans. Free access exists for short coding tasks; Plus is $20/month, with higher-capacity Pro plans starting at $100/month. API-key usage is billed separately.",
            "source": "https://developers.openai.com/docs/pricing",
            "internal": "/topics/coding-ai/",
        },
        {
            "name": "GitHub Copilot",
            "best": "GitHub-native teams and broad IDE coverage",
            "surface": "IDE + GitHub + CLI + cloud",
            "agent": "High",
            "free": "Yes",
            "starting": "$0",
            "pricing": "Free includes limited usage. Individual paid plans currently start at Pro $10/month, with Pro+ at $39 and Max at $100.",
            "source": "https://github.com/features/copilot/plans",
            "internal": "/topics/github-copilot/",
        },
        {
            "name": "Cursor",
            "best": "AI-native editor with local and cloud agents",
            "surface": "AI IDE + cloud agents",
            "agent": "High",
            "free": "Yes",
            "starting": "$0",
            "pricing": "Hobby is free. Cursor Pro is $20/month and Teams starts at $40/user/month. Cloud Agents are billed using the selected model's API pricing.",
            "source": "https://cursor.com/pricing",
            "internal": "/topics/coding-ai/",
        },
        {
            "name": "Windsurf / Devin Desktop",
            "best": "Multi-agent command-center workflows",
            "surface": "AI IDE + local/cloud agents",
            "agent": "High",
            "free": "Yes",
            "starting": "$0",
            "pricing": "Windsurf has been renamed Devin Desktop. Current listed plans are Free $0, Pro $20/month and Max $200/month; team pricing is separate.",
            "source": "https://windsurf.com/editor",
            "internal": "/topics/coding-ai/",
        },
    ]

    rows = "".join(
        f'''<tr>
          <th scope="row"><a href="#{escape(slugify(t["name"]), quote=True)}">{escape(t["name"])}</a></th>
          <td>{escape(t["best"])}</td><td>{escape(t["surface"])}</td><td>{escape(t["agent"])}</td>
          <td>{escape(t["free"])}</td><td>{escape(t["starting"])}</td>
        </tr>'''
        for t in tools
    )

    toc = [
        ("quick-comparison", "Quick comparison"),
        ("how-we-evaluated", "How we evaluated"),
        ("claude-code", "Claude Code"),
        ("openai-codex", "OpenAI Codex"),
        ("github-copilot", "GitHub Copilot"),
        ("cursor", "Cursor"),
        ("windsurf-devin-desktop", "Windsurf / Devin Desktop"),
        ("large-codebases", "Best for large codebases"),
        ("autonomous-agents", "Best autonomous coding agent"),
        ("github-workflows", "Best for GitHub workflows"),
        ("free-tools", "Best free option"),
        ("claude-code-vs-cursor-vs-copilot", "Claude Code vs Cursor vs Copilot"),
        ("agent-vs-autocomplete", "AI agent vs autocomplete"),
        ("pricing", "Pricing explained"),
        ("faq", "FAQ"),
    ]
    toc_html = "".join(f'<a href="#{escape(anchor, quote=True)}">{escape(label)}</a>' for anchor,label in toc)

    source_links = "".join(
        f'<a href="{escape(t["source"], quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(t["name"])} official pricing/product page</span><b>↗</b></a>'
        for t in tools
    )

    faq = [
        ("What is the best AI coding tool in 2026?", "There is no universal winner because the products optimize different workflows. Claude Code is strongest as a terminal-first agent, Codex spans local and cloud OpenAI workflows, GitHub Copilot is deeply integrated with GitHub and many IDEs, Cursor is an AI-native editor with cloud agents, and Devin Desktop builds on Windsurf as a multi-agent command center."),
        ("What is the best AI coding tool for large codebases?", "For large repositories, the critical factors are context retrieval, environment setup, test execution and the ability to keep long tasks coherent. Claude Code, Codex and Cursor Cloud Agents are especially relevant when the task requires multi-file planning and verification rather than just completion."),
        ("Which AI coding tool is best for GitHub?", "GitHub Copilot has the most native GitHub surface area because it is built directly into GitHub workflows, including code review and cloud-agent features. Codex, Cursor and Claude Code can also work with GitHub repositories, but through different delegation models."),
        ("Are free AI coding tools good enough?", "Yes for evaluation and light work. GitHub Copilot, Cursor, Codex and Devin Desktop all have free entry points as of the verification date. Heavy agent sessions, premium models and team workflows usually require paid usage."),
        ("Is an AI coding agent the same as autocomplete?", "No. Autocomplete predicts or generates code around the current edit. An agent can inspect a repository, plan work, edit multiple files, run commands and tests, use tools, and sometimes continue remotely in its own development environment."),
        ("Should teams use one coding agent for everything?", "Usually not. The better architecture is to standardize security, review and repository rules, then choose the agent surface that fits each workflow. Inline coding, local debugging, cloud delegation and pull-request review have different operational requirements."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "@id": canonical + "#article",
                "headline": "Best AI Coding Tools in 2026: Features, Pricing & Comparison",
                "description": description,
                "url": canonical,
                "mainEntityOfPage": canonical,
                "datePublished": published,
                "dateModified": verified,
                "author": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "creator": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "isPartOf": {"@id": "https://sxf.si/#website"},
                "articleSection": "AI Coding",
                "keywords": [
                    "best AI coding tools 2026", "AI coding agents", "Claude Code", "OpenAI Codex",
                    "GitHub Copilot", "Cursor", "Windsurf", "Devin Desktop"
                ],
                "about": [{"@type": "SoftwareApplication", "name": t["name"], "url": t["source"]} for t in tools],
                "citation": [t["source"] for t in tools],
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Guides", "item": BASE_URL + "/guides/"},
                    {"@type": "ListItem", "position": 3, "name": "Best AI Coding Tools in 2026", "item": canonical},
                ],
            },
            {
                "@type": "ItemList",
                "name": "AI coding tools compared",
                "numberOfItems": len(tools),
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": t["name"], "url": t["source"]}
                    for i,t in enumerate(tools)
                ],
            },
            {
                "@type": "FAQPage",
                "@id": canonical + "#faq",
                "mainEntityOfPage": {"@id": canonical + "#webpage"},
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q,a in faq
                ],
            },
        ],
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema, page_type="article")}
    <body class="intel-page guide-article-page">{page_header("guides")}<main>
      <article>
        <header class="guide-article-hero shell">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/guides/">Guides</a><span>/</span><span>AI Coding Tools</span></nav>
          <p class="eyebrow">SXF GUIDE / AI CODING</p>
          <h1>Best AI Coding Tools in 2026:<br><span>Features, Pricing & Comparison</span></h1>
          <p class="guide-deck">Claude Code, Codex, GitHub Copilot, Cursor and Windsurf have converged on the same destination — agentic software development — but they approach the job from very different surfaces. This guide compares the architecture of the workflow, not just the model name in the picker.</p>
          <div class="guide-byline">
            <div><span>Published</span><strong>September 25, 2026</strong></div>
            <div><span>Last verified</span><strong>September 25, 2026</strong></div>
            <div><span>Reading time</span><strong>18 min</strong></div>
            <div><span>Research standard</span><strong>Primary-source first</strong></div>
          </div>
        </header>

        <section class="guide-answer shell">
          <div class="guide-answer-label">QUICK ANSWER</div>
          <div><h2>There is no single “best” AI coding tool. The best choice depends on where you want the agent to work.</h2>
          <p><strong>Claude Code</strong> is the cleanest terminal-first agent. <strong>Codex</strong> is strongest when you want OpenAI’s coding stack across desktop, CLI, IDE and cloud. <strong>GitHub Copilot</strong> is the natural fit for GitHub-centric organizations. <strong>Cursor</strong> is the most integrated AI-first editor in this group, with local and cloud agents in one product. <strong>Windsurf, now Devin Desktop,</strong> is evolving toward a command center for managing multiple agents while retaining a full IDE.</p></div>
        </section>

        <div class="guide-reading shell">
          <aside class="guide-toc"><span>IN THIS GUIDE</span>{toc_html}<a class="guide-toc-top" href="#top">Back to top ↑</a></aside>

          <div class="guide-prose" id="top">
            <section id="quick-comparison">
              <p class="eyebrow">QUICK COMPARISON</p>
              <h2>Best AI coding tools in 2026 at a glance</h2>
              <p>The coding-tool market has moved beyond autocomplete. The important distinction in 2026 is whether a product can <em>close the loop</em>: understand the repository, make coordinated edits, execute tools, run tests, inspect failures and keep working until a task is actually verified.</p>
              <div class="guide-table-wrap"><table class="guide-table"><thead><tr><th>Tool</th><th>Best fit</th><th>Main surface</th><th>Agentic workflow</th><th>Free entry</th><th>Starts at</th></tr></thead><tbody>{rows}</tbody></table></div>
              <p class="guide-fact-note">Pricing and product availability verified September 25, 2026. Subscription limits, model availability and usage-based charges can change independently of base plan prices.</p>
            </section>

            <section id="how-we-evaluated">
              <p class="eyebrow">METHODOLOGY</p>
              <h2>How we evaluated the best AI coding tools</h2>
              <p>A useful coding agent is not just a model wrapped in a chat panel. SXF evaluates the system around the model. We focus on seven things that determine whether an agent survives real engineering work:</p>
              <div class="guide-criteria">
                <article><span>01</span><h3>Repository understanding</h3><p>Can it retrieve the right files, symbols and history without flooding the context window?</p></article>
                <article><span>02</span><h3>Execution loop</h3><p>Can it edit, run commands, test, inspect failures and iterate instead of stopping after code generation?</p></article>
                <article><span>03</span><h3>Autonomy</h3><p>Can work continue across many steps or in a remote environment without constant human prompting?</p></article>
                <article><span>04</span><h3>Reviewability</h3><p>Can engineers see diffs, logs, test results and artifacts before accepting changes?</p></article>
                <article><span>05</span><h3>Workflow fit</h3><p>Does it live where the developer already works: terminal, IDE, GitHub, cloud or all four?</p></article>
                <article><span>06</span><h3>Cost model</h3><p>Is the economics predictable for daily use, or does heavy agent activity become usage-based?</p></article>
                <article><span>07</span><h3>Team controls</h3><p>Does it support policy, permissions, secrets, auditability and repeatable engineering instructions?</p></article>
              </div>
              <div class="guide-callout"><strong>Expert note</strong><p>We do not rank tools by vendor benchmark charts alone. Coding benchmarks can use different models, harnesses, reasoning settings and evaluation rules. Product architecture matters because the same model can perform very differently when retrieval, tools and verification loops change.</p></div>
            </section>

            <section class="tool-review" id="claude-code">
              <div class="tool-review-head"><span>01</span><div><p class="eyebrow">ANTHROPIC</p><h2>Claude Code: best for terminal-first autonomous engineering</h2></div></div>
              <p>Claude Code is fundamentally different from an editor assistant. Its center of gravity is the terminal and the repository, which makes it feel closer to a software-engineering agent than an AI feature inside an IDE. Anthropic also supports Claude Code in IDEs, but the mental model remains task delegation with tools rather than inline completion.</p>
              <p>That architecture is particularly effective for work that crosses many files: migrations, debugging, dependency changes, test repair, refactors and implementation tasks where the agent needs to inspect the codebase before it can decide what to change. Anthropic has also expanded the product with agent management, scheduled routines, computer use and multi-agent workflows.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>Repo-scale terminal workflows</strong></div><div><span>Primary surface</span><strong>CLI + IDE</strong></div><div><span>Paid access</span><strong>Pro from $20/mo</strong></div><div><span>Workflow style</span><strong>Agent-first</strong></div></div>
              <h3>Where Claude Code is strongest</h3>
              <p>Its advantage is not that “Claude writes better code” in every scenario. The advantage is that the product is comfortable operating as a long-running collaborator with direct access to development tools. For engineers who already live in a shell, that reduces interface friction and makes complex tasks feel natural.</p>
              <h3>What to watch</h3>
              <p>Usage limits are shared across Claude products on subscription plans, and heavy coding can consume capacity quickly. Teams should also design permission boundaries carefully because terminal agents become more useful as they receive more command, network and credential access.</p>
              <div class="tool-links"><a href="https://claude.com/product/claude-code" target="_blank" rel="noopener noreferrer">Claude Code official page ↗</a><a href="https://claude.com/pricing" target="_blank" rel="noopener noreferrer">Official pricing ↗</a><a href="/topics/coding-ai/">SXF Coding AI signals ↗</a></div>
            </section>

            <section class="tool-review" id="openai-codex">
              <div class="tool-review-head"><span>02</span><div><p class="eyebrow">OPENAI</p><h2>OpenAI Codex: best for OpenAI-native coding across local and cloud workflows</h2></div></div>
              <p>Codex is no longer one interface. It spans the desktop app, CLI, IDE extension and cloud execution, and OpenAI exposes related automation surfaces such as the Codex SDK, GitHub Action and cloud agent infrastructure. That makes Codex less like a single editor plugin and more like a coding layer across local and remote environments.</p>
              <p>The important architectural point is delegation. You can work interactively when the problem needs steering, or hand off a task to a cloud environment when you want the agent to keep running, test its changes and return with results. For teams already using ChatGPT and OpenAI models, this lowers the operational cost of introducing a separate coding stack.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>OpenAI / ChatGPT workflows</strong></div><div><span>Primary surface</span><strong>Desktop + CLI + IDE + cloud</strong></div><div><span>Entry</span><strong>Free plan available</strong></div><div><span>Workflow style</span><strong>Local + delegated cloud</strong></div></div>
              <h3>Where Codex is strongest</h3>
              <p>Codex makes sense when software work is part of a broader OpenAI workflow rather than an isolated coding feature. The product can move between interactive development, remote execution and automation, and API-key users can also build Codex into CI or shared engineering systems.</p>
              <h3>What to watch</h3>
              <p>There are two economics to understand: subscription usage when signing in with ChatGPT, and token/API pricing when using an API key. Those are not interchangeable. Teams should decide which path they are standardizing before they compare headline subscription prices.</p>
              <div class="tool-links"><a href="https://developers.openai.com/docs/" target="_blank" rel="noopener noreferrer">Codex documentation ↗</a><a href="https://developers.openai.com/docs/pricing" target="_blank" rel="noopener noreferrer">Official pricing ↗</a><a href="/topics/openai/">OpenAI intelligence ↗</a></div>
            </section>

            <section class="tool-review" id="github-copilot">
              <div class="tool-review-head"><span>03</span><div><p class="eyebrow">GITHUB</p><h2>GitHub Copilot: best for GitHub-native teams and broad IDE coverage</h2></div></div>
              <p>Copilot has evolved from completion into a portfolio of coding surfaces: inline suggestions, chat, agent mode, CLI, code review and cloud agents. Its structural advantage is GitHub itself. Repository hosting, pull requests, code review and agent delegation can live inside the same platform that already owns the team’s development workflow.</p>
              <p>GitHub also offers model choice and access to third-party coding agents on higher plans, so Copilot increasingly acts as an orchestration layer rather than a bet on one model. For organizations with many developers and mixed IDE preferences, that breadth is difficult to ignore.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>GitHub-centric organizations</strong></div><div><span>Primary surface</span><strong>IDE + GitHub + CLI</strong></div><div><span>Entry</span><strong>Free · Pro $10/mo</strong></div><div><span>Workflow style</span><strong>Assist + review + agents</strong></div></div>
              <h3>Where GitHub Copilot is strongest</h3>
              <p>The product is strongest when the organization wants one coding layer that follows developers from the editor to pull requests and review. It also has a lower individual paid entry price than several AI-first editors in this comparison.</p>
              <h3>What to watch</h3>
              <p>The new AI-credit model means “subscription price” is not the complete cost story for agent-heavy usage. Code completions remain unlimited on paid plans, but chats, agents and other AI features draw from credits depending on model and task complexity.</p>
              <div class="tool-links"><a href="https://github.com/features/copilot" target="_blank" rel="noopener noreferrer">GitHub Copilot ↗</a><a href="https://github.com/features/copilot/plans" target="_blank" rel="noopener noreferrer">Official plans ↗</a><a href="/topics/github-copilot/">SXF GitHub Copilot intelligence ↗</a></div>
            </section>

            <section class="tool-review" id="cursor">
              <div class="tool-review-head"><span>04</span><div><p class="eyebrow">CURSOR</p><h2>Cursor: best AI coding editor for integrated local and cloud agent workflows</h2></div></div>
              <p>Cursor’s advantage is product coherence. The editor, agent, model selection, codebase search and cloud agents are designed as one system. That matters because agentic development creates context switching: inspect locally, delegate remotely, review results, continue debugging. Cursor tries to keep those modes inside the same interface and account model.</p>
              <p>Its Cloud Agents run in isolated development environments with repositories, dependencies, secrets and network access. They can build, test and create pull requests without keeping your laptop online, and can be started from the editor, web, mobile, Slack, GitHub, Linear or API.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>AI-first editor workflows</strong></div><div><span>Primary surface</span><strong>Editor + cloud agents</strong></div><div><span>Entry</span><strong>Free · Pro $20/mo</strong></div><div><span>Cloud agent cost</span><strong>Model API pricing</strong></div></div>
              <h3>Where Cursor is strongest</h3>
              <p>Cursor is compelling for developers who want the AI agent to be the editor experience rather than an extension layered on top of an existing IDE. The cloud-agent system also makes parallel work and remote delegation a first-class workflow instead of an add-on.</p>
              <h3>What to watch</h3>
              <p>Cloud-agent economics can differ from the base subscription because remote runs are billed at the selected model’s API rate. Teams should measure real token use on their repositories rather than assume the $20 subscription is the ceiling.</p>
              <div class="tool-links"><a href="https://cursor.com/" target="_blank" rel="noopener noreferrer">Cursor ↗</a><a href="https://cursor.com/pricing" target="_blank" rel="noopener noreferrer">Official pricing ↗</a><a href="https://cursor.com/docs/cloud-agent" target="_blank" rel="noopener noreferrer">Cloud Agents docs ↗</a></div>
            </section>

            <section class="tool-review" id="windsurf-devin-desktop">
              <div class="tool-review-head"><span>05</span><div><p class="eyebrow">COGNITION</p><h2>Windsurf / Devin Desktop: best for managing multiple coding agents from one editor</h2></div></div>
              <p>There is an important naming change in 2026: Windsurf is now called <strong>Devin Desktop</strong>. The underlying IDE experience remains, but the product direction is explicitly moving toward an agent command center where engineers plan, delegate, review and manage local and cloud agents from one surface.</p>
              <p>This makes it less useful to think of Windsurf as “another AI editor.” The strategic idea is multi-agent supervision: the developer stays in a full IDE while several agents can do implementation work around them. Cognition also highlights Fast Context for codebase retrieval and unlimited access to its SWE-1.7 model on the current product page.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>Multi-agent supervision</strong></div><div><span>Primary surface</span><strong>IDE + agent command center</strong></div><div><span>Entry</span><strong>Free · Pro $20/mo</strong></div><div><span>Current name</span><strong>Devin Desktop</strong></div></div>
              <h3>Where Devin Desktop is strongest</h3>
              <p>The product is interesting for engineers who expect the future workflow to involve several agents rather than one chat session. The IDE stays available for deep inspection while the command-center layer is designed for delegation and review.</p>
              <h3>What to watch</h3>
              <p>The rebrand is recent, so search results, documentation and user language still mix “Windsurf” and “Devin Desktop.” For discovery, both names matter. For purchasing decisions, use the current Devin Desktop pricing and documentation rather than older Windsurf plan comparisons.</p>
              <div class="tool-links"><a href="https://windsurf.com/editor" target="_blank" rel="noopener noreferrer">Devin Desktop / Windsurf official page ↗</a><a href="/topics/coding-ai/">SXF Coding AI signals ↗</a></div>
            </section>

            <section id="large-codebases">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best AI coding tool for large codebases?</h2>
              <p>Large repositories expose the weakness of simplistic “context window” comparisons. A coding agent rarely succeeds by loading the entire repository into one prompt. It succeeds by retrieving the right slices of code, preserving task state, running the software and validating its own edits.</p>
              <p>For that reason, <strong>Claude Code, Codex and Cursor Cloud Agents</strong> are the most relevant tools in this group for repo-scale implementation work. Claude Code is attractive when the terminal and local environment are central. Codex is attractive when you want to move between local interaction and delegated cloud work. Cursor is attractive when the editor itself should coordinate both local and remote agents.</p>
              <div class="guide-callout"><strong>What to test on your own repository</strong><p>Give each tool the same multi-file bug or migration. Measure files inspected, unnecessary edits, test execution, recovery from a failing test, total review time and how often a human must re-explain repository context. That tells you more than a generic leaderboard.</p></div>
            </section>

            <section id="autonomous-agents">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>Which AI coding tool is best for autonomous coding agents?</h2>
              <p>All five products now have agentic capabilities, so “has agent mode” is no longer a meaningful differentiator. The useful question is where the agent runs and what verification loop surrounds it.</p>
              <p><strong>Cursor</strong> and <strong>Codex</strong> have clear local-to-cloud delegation stories. <strong>Claude Code</strong> is strong when autonomy lives close to the terminal and development environment. <strong>GitHub Copilot</strong> is compelling when delegation should start from issues, pull requests or the GitHub platform. <strong>Devin Desktop</strong> is explicitly designed around supervising multiple agents.</p>
            </section>

            <section id="github-workflows">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best AI coding tool for GitHub workflows and pull requests?</h2>
              <p>For a team whose engineering system already revolves around GitHub, <strong>GitHub Copilot</strong> has the structural advantage. Code review, cloud-agent work, repository context and account governance live inside the same platform. That reduces integration work and gives organizations a single control plane.</p>
              <p>The alternative is not “GitHub or another tool.” Codex, Cursor and Claude Code can all work with GitHub repositories. The tradeoff is whether GitHub should be the agent interface itself or simply the source-control system the agent hands work back to.</p>
            </section>

            <section id="free-tools">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best free AI coding tool in 2026?</h2>
              <p>If the goal is to evaluate the category before paying, there are multiple credible free entry points. <strong>GitHub Copilot Free</strong> includes limited completions and agent/chat usage. <strong>Cursor Hobby</strong> is free with limited agent requests. <strong>Codex</strong> has a free-plan entry for short coding tasks. <strong>Devin Desktop</strong> lists a free plan. Claude Code, by contrast, is included in paid Claude plans rather than Claude Free.</p>
              <p>Free tiers are useful for testing interaction design, but they are poor proxies for the economics of daily autonomous work. Agent sessions consume more model inference, tools and execution time than autocomplete, so serious evaluation should include a paid month and a real repository.</p>
            </section>

            <section id="claude-code-vs-cursor-vs-copilot">
              <p class="eyebrow">CHOOSING BETWEEN LEADERS</p>
              <h2>Claude Code vs Cursor vs GitHub Copilot: how should developers choose?</h2>
              <div class="guide-choice-grid">
                <article><span>Choose Claude Code when…</span><p>You want the terminal to be the primary interface, you delegate complex multi-file work, and you value an agent that feels close to the development environment.</p></article>
                <article><span>Choose Cursor when…</span><p>You want an AI-native editor where chat, editing, model selection and cloud agents feel like one integrated product.</p></article>
                <article><span>Choose GitHub Copilot when…</span><p>Your organization is standardized on GitHub, developers use mixed IDEs, and you want AI assistance, agents and review to share the existing repository platform.</p></article>
              </div>
              <p>Many advanced teams will use more than one. The key is to avoid overlapping tools without a reason. Define which tool owns inline assistance, which owns delegated implementation and which owns automated review.</p>
            </section>

            <section id="agent-vs-autocomplete">
              <p class="eyebrow">FOUNDATION</p>
              <h2>AI coding agent vs autocomplete: what changed?</h2>
              <p>Autocomplete answers a local question: <em>what code probably comes next?</em> An agent answers a systems question: <em>what sequence of actions completes this engineering task?</em></p>
              <div class="guide-difference">
                <div><span>AUTOCOMPLETE</span><strong>Predict → suggest → accept</strong><p>Fast, low-friction and ideal for local edits, boilerplate and repetitive code.</p></div>
                <div><span>CODING AGENT</span><strong>Inspect → plan → edit → run → verify</strong><p>Higher cost and more operational risk, but able to handle tasks that span files, tools and time.</p></div>
              </div>
              <p>This distinction explains why pricing is changing across the category. A completion can be measured as a short inference. An agent may use a frontier model repeatedly, search a repository, call tools, create environments and run tests. The product economics increasingly look like compute orchestration rather than a simple IDE subscription.</p>
            </section>

            <section id="pricing">
              <p class="eyebrow">PRICING GUIDE</p>
              <h2>AI coding tool pricing in 2026: why the monthly fee is only part of the cost</h2>
              <p>The headline subscription price is useful for lightweight interactive coding, but autonomous work introduces a second layer: usage. GitHub uses AI credits for many agent interactions. Cursor Cloud Agents are billed at model API pricing. Codex can run against a ChatGPT allowance or an API key. Claude paid plans share usage across Claude and Claude Code, with optional usage credits. The result is that two developers on the same $20 plan can have very different effective costs.</p>
              <div class="guide-pricing-list">
                {"".join(f'<div><strong>{escape(t["name"])}</strong><p>{escape(t["pricing"])}</p><a href="{escape(t["source"], quote=True)}" target="_blank" rel="noopener noreferrer">Verify pricing ↗</a></div>' for t in tools)}
              </div>
              <div class="guide-callout"><strong>SXF cost rule</strong><p>For teams, compare cost per accepted engineering task — not cost per seat. Include agent usage, review time, failed runs and the human time required to recover from wrong changes.</p></div>
            </section>

            <section class="guide-faq-section" id="faq">
              <p class="eyebrow">FAQ</p>
              <h2>Frequently asked questions about AI coding tools</h2>
              <div class="model-faq">{faq_html}</div>
            </section>

            <section class="guide-sources">
              <p class="eyebrow">PRIMARY SOURCES</p>
              <h2>Official documentation used for this guide</h2>
              <p>Pricing and product capabilities change quickly. SXF links directly to the vendor pages used for verification so readers can check the current state before purchasing.</p>
              <div class="model-sources">{source_links}</div>
            </section>
          </div>
        </div>
      </article>
    </main>{page_footer()}</body></html>'''


def gpt6_vs_claude_guide_html(items):
    canonical = f"{BASE_URL}/guides/gpt-6-vs-claude/"
    published = "2026-09-25"
    verified = "2026-09-25"
    title = "GPT-6 vs Claude in 2026: Models, Pricing, Coding, Context & API Comparison | SXF / AI"
    description = "GPT-6 vs Claude in 2026: compare Astra, Sol and Luna with Claude Fable 5.1, Opus 5.5, Sonnet 5 and Haiku 4.5 on pricing, context, coding, agents and APIs."

    def guide_model(model_id, role, reasoning, best, internal=None):
        model = catalog_display_model(model_id)
        return {
            "name": model["name"],
            "id": model["model_id"],
            "provider": model["provider"],
            "role": role,
            "context": model["context"],
            "output": model["max_output"],
            "input": model["input_price"],
            "cached": model["cached_price"],
            "output_price": model["output_price"],
            "reasoning": reasoning,
            "best": best,
            "source": model["source"],
            "internal": internal,
        }

    openai_models = [
        guide_model("gpt-6-astra", "Highest capability", "Low → Max", "Hardest end-to-end reasoning, coding, research and computer use", "/models/gpt-6-astra/"),
        guide_model("gpt-6-sol", "Capability / cost balance", "None → Max", "Complex coding and agentic workflows", "/models/gpt-6-sol/"),
        guide_model("gpt-6-luna", "Efficiency", "None → Max", "Focused, high-volume and cost-sensitive work", "/models/gpt-6-luna/"),
    ]
    claude_models = [
        guide_model("claude-fable-5-1", "Demanding reasoning", "Adaptive · always on", "Long-horizon agentic work and demanding reasoning", "/models/claude-fable-5-1/"),
        guide_model("claude-opus-5-5", "Agentic coding / knowledge work", "Adaptive · always on", "Long-running agentic coding and knowledge work", "/models/claude-opus-5-5/"),
        guide_model("claude-sonnet-5", "Speed / intelligence balance", "Adaptive", "Everyday coding, agents, analysis and enterprise work"),
        guide_model("claude-haiku-4-5-20251001", "Lowest latency / cost", "Extended thinking", "Real-time and high-volume cost-sensitive workloads"),
    ]

    all_models = openai_models + claude_models
    rows = "".join(
        f'''<tr>
          <th scope="row">{f'<a href="{escape(m.get("internal"), quote=True)}">{escape(m["name"])}</a>' if m.get("internal") else escape(m["name"])}<small>{escape(m["id"])}</small></th>
          <td>{escape(m["provider"])}</td>
          <td>{escape(m["role"])}</td><td>{escape(m["context"])}</td><td>{escape(m["output"])}</td>
          <td>{escape(m["reasoning"])}</td><td>{escape(m["input"])}</td><td>{escape(m["cached"])}</td><td>{escape(m["output_price"])}</td>
        </tr>'''
        for m in all_models
    )

    short_ids = [
        "gpt-6-astra", "claude-fable-5-1", "gpt-6-sol", "claude-sonnet-5",
        "claude-opus-5-5", "gpt-6-luna", "claude-haiku-4-5-20251001",
    ]
    short = [
        (model_catalog_entry(model_id)["model"], catalog_money(estimate_standard_cost(model_id, 100_000, 10_000)[0]))
        for model_id in short_ids
    ]
    short_cards = "".join(f'<div><span>{escape(n)}</span><strong>{escape(c)}</strong><small>100K input + 10K output</small></div>' for n,c in short)

    long_ids = ["gpt-6-astra", "claude-fable-5-1", "gpt-6-sol", "claude-sonnet-5", "claude-opus-5-5", "gpt-6-luna"]
    long = [
        (model_catalog_entry(model_id)["model"], catalog_money(estimate_standard_cost(model_id, 500_000, 50_000)[0]))
        for model_id in long_ids
    ]
    long_cards = "".join(f'<div><span>{escape(n)}</span><strong>{escape(c)}</strong><small>500K input + 50K output</small></div>' for n,c in long)
    toc = [
        ("quick-answer","Quick answer"),
        ("family-map","GPT-6 and Claude model map"),
        ("pricing","GPT-6 vs Claude pricing"),
        ("context-window","Context window and long context"),
        ("coding","Coding"),
        ("reasoning","Reasoning"),
        ("agents","Agents and tool use"),
        ("api","API differences"),
        ("multimodal","Multimodal capabilities"),
        ("speed","Speed and latency"),
        ("research-writing","Research and writing"),
        ("business","Business and enterprise"),
        ("which-model","Which model should you use?"),
        ("gpt6-vs-claude-opus","GPT-6 vs Claude Opus 5.5"),
        ("faq","FAQ"),
    ]
    toc_html = "".join(f'<a href="#{escape(a, quote=True)}">{escape(label)}</a>' for a,label in toc)

    sources = [
        ("OpenAI GPT-6 model catalog","https://developers.openai.com/api/docs/models"),
        ("OpenAI GPT-6 guidance","https://developers.openai.com/api/docs/guides/latest-model"),
        ("OpenAI GPT-6 Astra","https://developers.openai.com/api/docs/models/gpt-6-astra"),
        ("OpenAI GPT-6 Sol","https://developers.openai.com/api/docs/models/gpt-6-sol"),
        ("OpenAI GPT-6 Luna","https://developers.openai.com/api/docs/models/gpt-6-luna"),
        ("Anthropic current models","https://platform.claude.com/docs/en/models/overview"),
        ("Claude Fable 5.1","https://platform.claude.com/docs/en/models/fable-5-1/overview"),
        ("Claude Opus 5.5","https://platform.claude.com/docs/en/models/opus-5-5/overview"),
        ("Claude Sonnet 5","https://platform.claude.com/docs/en/models/sonnet-5/whats-new-sonnet-5"),
        ("Claude context windows","https://platform.claude.com/docs/en/build-with-claude/context-windows"),
        ("Claude API pricing","https://platform.claude.com/docs/en/about-claude/pricing"),
    ]
    source_links = "".join(f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>' for label,url in sources)

    faq = [
        ("Is GPT-6 better than Claude?", "There is no defensible universal answer from vendor specifications alone. GPT-6 and Claude each contain several models optimized for different capability, latency and cost targets. The useful comparison is workload-specific: model tier, token economics, tool stack, reasoning controls and your own evaluation results."),
        ("Which is cheaper, GPT-6 or Claude?", "At standard short-context rates, GPT-6 Astra and Claude Fable 5.1 both list $10 input and $50 output per million tokens, while GPT-6 Sol and Claude Sonnet 5 both list $2 and $10. GPT-6 Luna is much cheaper than Claude Haiku 4.5 at $0.10/$0.50 versus $1/$5. Long-context economics differ because GPT-6 applies higher rates above 272K input tokens while Claude's 1M models keep standard token pricing."),
        ("Which has the larger context window, GPT-6 or Claude?", "GPT-6 Astra, Sol and Luna each list 1,050,000 tokens. Claude Fable 5.1, Opus 5.5 and Sonnet 5 list 1,000,000 tokens. Claude Haiku 4.5 lists 200,000 tokens. Maximum output is 128K on the GPT-6 family and the three larger Claude models, while Haiku 4.5 lists 64K."),
        ("Which is better for coding, GPT-6 or Claude?", "Both vendors explicitly position current models for coding. OpenAI describes GPT-6 Sol as built for complex coding and agentic workflows and Astra for the hardest end-to-end work. Anthropic positions Opus 5.5 for long-running agentic coding, Sonnet 5 for everyday coding and Fable 5.1 for demanding long-horizon work. The better choice depends on your repository, tools, latency target and cost profile."),
        ("Which is better for AI agents?", "Both platforms now expose serious agent tool stacks. GPT-6 through the Responses API supports built-in tools including web search, file search, code interpreter, hosted shell, computer use and MCP. Claude supports server and client tools including web search, web fetch, code execution, computer use, browser use, tool search and MCP. Tool architecture and operational fit matter as much as the base model."),
        ("Is GPT-6 vs Claude the same as ChatGPT vs Claude?", "No. GPT-6 and Claude refer to model families and APIs. ChatGPT and the Claude app are consumer or workplace products with their own plan limits, interface features, connectors and routing behavior. An API comparison should not be treated as a complete comparison of the apps."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"TechArticle","@id":canonical+"#article","url":canonical,"mainEntityOfPage":canonical,
                "headline":"GPT-6 vs Claude in 2026: Models, Pricing, Coding, Context & API Comparison",
                "description":description,"datePublished":published,"dateModified":verified,
                "author":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "creator":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "articleSection":"AI Models",
                "keywords":["GPT-6 vs Claude","GPT-6 vs Claude 2026","GPT-6 vs Claude pricing","GPT-6 vs Claude coding","GPT-6 vs Claude API","GPT-6 vs Claude context window","GPT-6 vs Claude Opus 5.5"],
                "about":[{"@type":"Thing","name":"GPT-6"},{"@type":"Thing","name":"Claude"}],
                "citation":[url for _label,url in sources],
                "inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Guides","item":BASE_URL+"/guides/"},
                {"@type":"ListItem","position":3,"name":"GPT-6 vs Claude","item":canonical}
            ]},
            {"@type":"ItemList","name":"GPT-6 and Claude models compared","numberOfItems":len(all_models),"itemListElement":[
                {"@type":"ListItem","position":i+1,"name":m["name"],"url":m["source"]} for i,m in enumerate(all_models)
            ]},
            {"@type":"FAQPage","mainEntity":[
                {"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq
            ]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema, page_type="article")}
    <body class="intel-page guide-article-page">{page_header("guides")}<main>
      <article>
        <header class="guide-article-hero shell">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/guides/">Guides</a><span>/</span><span>GPT-6 vs Claude</span></nav>
          <p class="eyebrow">SXF GUIDE / FRONTIER MODELS</p>
          <h1>GPT-6 vs Claude in 2026:<br><span>Models, Pricing, Coding, Context & API</span></h1>
          <p class="guide-deck">GPT-6 and Claude are no longer single-model comparisons. They are model families with different tiers, reasoning controls, long-context economics and agent stacks. This guide compares the systems layer by layer so you can choose for a real workload instead of comparing brand names.</p>
          <div class="guide-byline">
            <div><span>Published</span><strong>September 25, 2026</strong></div>
            <div><span>Last verified</span><strong>September 25, 2026</strong></div>
            <div><span>Reading time</span><strong>22 min</strong></div>
            <div><span>Evidence</span><strong>Official model docs</strong></div>
          </div>
        </header>

        <section class="guide-answer shell" id="quick-answer">
          <div class="guide-answer-label">QUICK ANSWER</div>
          <div><h2>GPT-6 vs Claude is really a question of model tier, workload shape and agent architecture.</h2>
          <p>At the top end, <strong>GPT-6 Astra</strong> and <strong>Claude Fable 5.1</strong> carry the same listed $10/$50 standard token price and nearly the same context size. In the balanced tier, <strong>GPT-6 Sol</strong> and <strong>Claude Sonnet 5</strong> are both $2/$10. Anthropic inserts <strong>Claude Opus 5.5</strong> between those tiers for long-running agentic coding at $4/$20. At the efficiency end, <strong>GPT-6 Luna</strong> is dramatically cheaper than Claude Haiku 4.5 on listed token rates. The biggest hidden difference is long context: GPT-6 applies higher pricing above 272K input tokens, while Anthropic bills its 1M-context Claude models at standard token rates.</p></div>
        </section>

        <div class="guide-reading shell">
          <aside class="guide-toc"><span>IN THIS GUIDE</span>{toc_html}<a class="guide-toc-top" href="#top">Back to top ↑</a></aside>

          <div class="guide-prose" id="top">
            <section id="family-map">
              <p class="eyebrow">MODEL FAMILY MAP</p>
              <h2>GPT-6 and Claude are families, not one-to-one models</h2>
              <p>The first mistake in a GPT-6 vs Claude comparison is treating each brand as one model. OpenAI currently splits GPT-6 into Astra, Sol and Luna. Anthropic's current lineup includes Fable 5.1, Opus 5.5, Sonnet 5 and Haiku 4.5. Those tiers do not map perfectly, but their pricing and positioning reveal useful comparison pairs.</p>
              <div class="guide-matchup-grid">
                <article><span>TOP-END</span><h3>GPT-6 Astra ↔ Claude Fable 5.1</h3><p>Both list $10 input / $50 output per million tokens and roughly one million tokens of context. OpenAI positions Astra for its hardest end-to-end work; Anthropic reserves Fable for demanding reasoning and long-horizon agents.</p><a href="/compare/gpt-6-astra-vs-claude-fable-5-1/">Open direct comparison ↗</a></article>
                <article><span>EVERYDAY / BALANCED</span><h3>GPT-6 Sol ↔ Claude Sonnet 5</h3><p>Both list $2 input / $10 output. Sol is positioned around complex coding and agents; Sonnet 5 around speed plus intelligence for everyday coding, agents and enterprise tasks.</p></article>
                <article><span>AGENTIC CODING</span><h3>GPT-6 Sol ↔ Claude Opus 5.5</h3><p>This is the more interesting coding comparison. Opus 5.5 costs twice Sol at standard token rates, but Anthropic specifically targets long-running agentic coding and keeps standard rates across its 1M context.</p></article>
                <article><span>EFFICIENCY</span><h3>GPT-6 Luna ↔ Claude Haiku 4.5</h3><p>Both target efficient, high-volume work, but their economics are far apart: Luna lists $0.10/$0.50 while Haiku lists $1/$5, and Luna also has a much larger context window.</p></article>
              </div>

              <div class="guide-table-wrap"><table class="guide-table family-table"><thead><tr><th>Model</th><th>Provider</th><th>Positioning</th><th>Context</th><th>Max output</th><th>Thinking</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
              <p class="guide-fact-note">Prices are USD per 1M text tokens at standard listed rates. GPT-6 long-context pricing changes above 272K input tokens; Claude's 1M-context models use standard token pricing across that context window.</p>
            </section>

            <section id="pricing">
              <p class="eyebrow">GPT-6 VS CLAUDE PRICING</p>
              <h2>Which is cheaper: GPT-6 or Claude?</h2>
              <p>At short context, the answer depends entirely on tier. Astra and Fable 5.1 have identical headline input/output prices. Sol and Sonnet 5 also have identical headline prices. Opus 5.5 occupies a higher-cost coding tier. Luna is the outlier: its token price is one-tenth of Haiku 4.5's listed rate.</p>
              <h3>Example: 100K input tokens + 10K output tokens</h3>
              <div class="cost-grid guide-cost-grid">{short_cards}</div>
              <p>The short-context numbers expose why brand-level statements like “Claude is cheaper” or “GPT is cheaper” are misleading. The model tier matters more than the logo.</p>

              <h3>Long-context economics change the comparison</h3>
              <p>OpenAI states that GPT-6 requests above 272K input tokens are billed at <strong>2× input/cache rates and 1.5× output rates for the full request</strong>. Anthropic states that its 1M-context models use 1M as the default and that long-context requests are billed at standard pricing.</p>
              <h3>Example: 500K input tokens + 50K output tokens</h3>
              <div class="cost-grid guide-cost-grid">{long_cards}</div>
              <p class="guide-fact-note">Claude Haiku 4.5 is excluded from the 500K example because its context window is 200K. These examples cover token charges only; tools, regional processing, fast tiers, caching and other platform charges can alter total cost.</p>
              <div class="guide-callout"><strong>SXF analysis</strong><p>For short prompts, GPT-6 Sol and Claude Sonnet 5 have essentially the same headline token economics. For very long prompts, Claude Sonnet 5 becomes materially cheaper than Sol because Anthropic does not add a long-context multiplier. That is a workload-level difference, not a generic statement that one vendor is cheaper.</p></div>
            </section>

            <section id="context-window">
              <p class="eyebrow">CONTEXT WINDOW</p>
              <h2>GPT-6 vs Claude context window: 1.05M vs 1M is not the whole story</h2>
              <p>GPT-6 Astra, Sol and Luna each list a <strong>1,050,000-token</strong> context window and <strong>128,000 max output tokens</strong>. Claude Fable 5.1, Opus 5.5 and Sonnet 5 each list <strong>1,000,000 tokens</strong> of context and <strong>128,000 max output</strong>. Claude Haiku 4.5 is smaller at 200K context and 64K max output.</p>
              <p>The raw 50K-token difference between 1.05M and 1M is unlikely to be the deciding factor for most systems. Retrieval quality, prompt structure, tool results, cached prefixes and how much context remains after reasoning tokens often matter more. The pricing rule above 272K is more operationally important than the 5% difference in nominal context.</p>
              <h3>Which is better for long documents and giant codebases?</h3>
              <p>For a one-shot request that genuinely needs 500K–1M tokens, Claude's standard long-context billing is economically attractive. For agentic systems, the better design may be to avoid repeatedly sending huge contexts at all: use retrieval, caching, compaction and tools to keep the active working set smaller.</p>
            </section>

            <section id="coding">
              <p class="eyebrow">GPT-6 VS CLAUDE FOR CODING</p>
              <h2>Which is better for coding: GPT-6 or Claude?</h2>
              <p>Both vendors explicitly optimize current models for software engineering, but they emphasize different tiers. OpenAI calls GPT-6 Sol a model built for complex coding and agentic workflows and positions Astra above it for the hardest end-to-end work. Anthropic positions Opus 5.5 for long-running agentic coding, Sonnet 5 for everyday coding and Fable 5.1 for demanding long-horizon work.</p>
              <p>That means the useful comparison is not “GPT-6 vs Claude coding score.” It is <strong>Sol vs Sonnet for everyday economics</strong>, <strong>Sol vs Opus 5.5 for long-running agents</strong>, and <strong>Astra vs Fable 5.1 when capability matters more than latency or token cost</strong>.</p>
              <div class="guide-choice-grid">
                <article><span>Use GPT-6 Sol when…</span><p>You want OpenAI's complex coding/agent tier at $2/$10 and your workflow benefits from explicit reasoning-effort controls and the Responses API tool stack.</p></article>
                <article><span>Use Claude Opus 5.5 when…</span><p>Your workload is long-running agentic coding and you value Anthropic's 1M context at standard rates, adaptive thinking and Claude's tool ecosystem.</p></article>
                <article><span>Use Astra or Fable when…</span><p>The task is difficult enough that cost and latency are secondary to getting a stronger end-to-end result. Test both on your own repository rather than extrapolating from vendor charts.</p></article>
              </div>
              <p>For product-level coding workflows, also separate the models from the coding tools around them. A developer using Claude Code is evaluating a different system than someone calling Claude through a raw API; the same is true for Codex versus a direct GPT-6 API call.</p>
              <div class="tool-links"><a href="/guides/best-ai-coding-tools/">Best AI Coding Tools in 2026 ↗</a><a href="/compare/gpt-6-sol-vs-claude-opus-5-5/">Sol vs Opus 5.5 deep dive ↗</a><a href="/topics/coding-ai/">Coding AI signals ↗</a></div>
            </section>

            <section id="reasoning">
              <p class="eyebrow">REASONING CONTROLS</p>
              <h2>GPT-6 vs Claude reasoning: explicit effort vs adaptive thinking</h2>
              <p>OpenAI exposes a broad reasoning-effort ladder on GPT-6. Astra supports low through max. Sol and Luna additionally support <strong>none</strong>, which lets applications trade reasoning depth for latency and cost on simpler requests.</p>
              <p>Claude's newest models lean more heavily on adaptive thinking. Fable 5.1 and Opus 5.5 keep adaptive thinking always on, with default effort levels of high and medium respectively. Sonnet 5 uses adaptive thinking and allows it to be disabled; Haiku 4.5 uses the older extended-thinking model.</p>
              <div class="guide-callout"><strong>Why this matters</strong><p>Reasoning controls affect more than benchmark quality. They change latency, output-token consumption, cache behavior and how deterministic your cost envelope feels. For production systems, the ability to route easy work to lighter reasoning can be as valuable as peak capability.</p></div>
            </section>

            <section id="agents">
              <p class="eyebrow">AGENTS & TOOL USE</p>
              <h2>GPT-6 vs Claude for AI agents: both are now full agent platforms</h2>
              <p>The agent comparison is no longer “which model can call a function.” Both ecosystems expose substantial tool infrastructure.</p>
              <div class="guide-difference agent-platform-grid">
                <div><span>OPENAI / RESPONSES API</span><strong>Built-in execution surfaces</strong><p>GPT-6 model pages list support for web search, file search, image generation, code interpreter, hosted shell, apply patch, skills, computer use, MCP and tool search, in addition to function calling and structured outputs.</p></div>
                <div><span>ANTHROPIC / MESSAGES API</span><strong>Server + client tool architecture</strong><p>Claude supports server tools such as web search, web fetch, code execution, advisor and tool search, plus MCP. Anthropic also defines client toolsets for computer use, browser use, bash, text editing and memory.</p></div>
              </div>
              <h3>Which agent stack is better?</h3>
              <p>That cannot be answered responsibly from a feature checklist. The engineering questions are: where tools execute, how credentials are isolated, how state persists, how failures are retried, what is billed separately, and how easy it is to inspect what the agent actually did. The right answer can change by deployment architecture even when the model quality is similar.</p>
            </section>

            <section id="api">
              <p class="eyebrow">API COMPARISON</p>
              <h2>GPT-6 vs Claude API: Responses API vs Messages API</h2>
              <p>OpenAI recommends the <strong>Responses API</strong> as the primary path for new GPT-6 applications. It combines model output with built-in tools, stateful workflows and agent features. Claude's core interface is the <strong>Messages API</strong>, with tool calls represented as structured content blocks and an expanding set of Anthropic-hosted server tools.</p>
              <p>Both platforms support function/tool calling, vision, streaming and MCP-based integration. The deeper difference is interface philosophy. OpenAI increasingly bundles execution primitives directly around Responses. Anthropic distinguishes server tools from client tools more explicitly and gives developers detailed control over where execution occurs.</p>
              <h3>Migration cost matters more than syntax</h3>
              <p>If your application already depends on one provider's prompt caching, reasoning format, tool schemas, safety handling or streaming events, switching is not just replacing a model ID. The model may be API-compatible at the HTTP level while the surrounding control plane is not.</p>
            </section>

            <section id="multimodal">
              <p class="eyebrow">MULTIMODAL</p>
              <h2>GPT-6 vs Claude multimodal capabilities</h2>
              <p>Current GPT-6 models accept <strong>text and image input</strong> and return text. OpenAI's model pages list audio and video as unsupported for these GPT-6 text models. Anthropic's current Claude lineup also supports text and image input with text output, plus vision across the family.</p>
              <p>If your application needs speech, realtime audio or native image generation, the comparison moves beyond GPT-6 vs Claude base models and into each vendor's specialized model and tool ecosystem. Do not infer multimodal breadth from the flagship language-model name alone.</p>
            </section>

            <section id="speed">
              <p class="eyebrow">SPEED & LATENCY</p>
              <h2>Which is faster: GPT-6 or Claude?</h2>
              <p>There is no clean cross-vendor answer in the official documentation. Anthropic publishes relative latency labels inside its own lineup: Fable 5.1 is slower, Opus 5.5 moderate, Sonnet 5 fast and Haiku 4.5 fastest. OpenAI exposes model-specific speed characteristics but does not provide a directly comparable, standardized latency number against Claude.</p>
              <p>A serious latency test should measure <strong>time to first token, total completion time, output tokens per second, tool-call round trips and p95/p99 latency</strong> from the region where your application actually runs. Reasoning effort must be held constant enough to make the comparison meaningful.</p>
              <div class="guide-callout"><strong>Do not benchmark the brand</strong><p>“GPT-6 vs Claude speed” is too broad. Benchmark the exact model, effort setting, service tier, prompt length, output length and tool path you plan to deploy.</p></div>
            </section>

            <section id="research-writing">
              <p class="eyebrow">RESEARCH & WRITING</p>
              <h2>GPT-6 vs Claude for research, writing and knowledge work</h2>
              <p>OpenAI positions Astra for research and document creation and describes Sol as a strong everyday driver for writing, coding and work that needs judgment. Anthropic positions Opus 5.5 for long-running knowledge work, Fable 5.1 for multi-step research and demanding reasoning, and Sonnet 5 for everyday content creation and analysis.</p>
              <p>For research systems, the surrounding tools again matter. Both providers offer web access and code execution paths. Citation quality, source-selection behavior and document handling should be tested on the actual research workflow rather than assumed from generic model intelligence.</p>
              <h3>What about long reports?</h3>
              <p>Both top families can emit up to 128K tokens in a single response under their documented limits, although practical applications usually benefit from structured generation, intermediate validation and section-by-section review. Anthropic additionally documents a 300K max-output beta for Opus 5.5 in the Batch API.</p>
            </section>

            <section id="business">
              <p class="eyebrow">ENTERPRISE</p>
              <h2>GPT-6 vs Claude for business and enterprise AI</h2>
              <p>Enterprise choice should not start with “which chatbot feels smarter.” It should start with deployment requirements: data residency, cloud availability, identity and governance, auditability, tool permissions, rate limits, procurement and the cost of operating agents at scale.</p>
              <p>Anthropic distributes current Claude models through the Claude API and major cloud platforms including Amazon Bedrock, Google Cloud and Microsoft Foundry. OpenAI exposes GPT-6 through its API platform with data-residency options that vary by model and processing tier. For regulated workloads, verify the exact model, region and service tier rather than assuming a family-wide policy.</p>
              <h3>Multi-model routing may be better than choosing one vendor model</h3>
              <p>Both companies' own guidance points toward workload-specific model selection. In practice, a robust system often routes easy/high-volume requests to an efficient model and escalates difficult tasks to a stronger one. The unit of optimization is therefore the <em>workflow</em>, not the prestige of the default model.</p>
            </section>

            <section id="which-model">
              <p class="eyebrow">DECISION GUIDE</p>
              <h2>Which GPT-6 or Claude model should you use?</h2>
              <div class="guide-decision-table">
                <div><span>Hardest end-to-end work</span><strong>GPT-6 Astra or Claude Fable 5.1</strong><p>Both occupy the $10/$50 top tier. Run your own evals on the exact task.</p></div>
                <div><span>Everyday coding and agents</span><strong>GPT-6 Sol or Claude Sonnet 5</strong><p>Both list $2/$10 standard pricing; ecosystem and long-context behavior become key differentiators.</p></div>
                <div><span>Long-running agentic coding</span><strong>Claude Opus 5.5 or GPT-6 Sol</strong><p>Opus is explicitly positioned for this workload; Sol is half the standard token price and built for complex coding/agents.</p></div>
                <div><span>Huge prompts above 272K</span><strong>Claude 1M models deserve a close look</strong><p>Anthropic keeps standard token pricing across 1M context; GPT-6 raises rates once input exceeds 272K.</p></div>
                <div><span>High-volume low-cost automation</span><strong>GPT-6 Luna</strong><p>Its $0.10/$0.50 listed rate is materially below Claude Haiku 4.5's $1/$5, while also offering a larger context window.</p></div>
                <div><span>Lowest latency inside Claude</span><strong>Claude Haiku 4.5</strong><p>Anthropic labels it the fastest current Claude model; test against Luna if cross-vendor latency matters.</p></div>
              </div>
            </section>

            <section id="gpt6-vs-claude-opus">
              <p class="eyebrow">DEEP DIVE</p>
              <h2>GPT-6 vs Claude Opus 5.5: which comparison matters most?</h2>
              <p>“GPT-6 vs Claude Opus” can refer to several different pairings. If the question is cost-balanced coding, GPT-6 Sol is the logical OpenAI comparison. If the question is absolute capability, Astra is the higher OpenAI tier. That distinction matters because Sol is $2/$10 while Opus 5.5 is $4/$20, whereas Astra is $10/$50.</p>
              <p>For a detailed Sol-specific comparison—including cache pricing, long-context cost examples and reasoning controls—use the dedicated SXF comparison below.</p>
              <div class="guide-inline-cta"><div><span>SXF DEEP DIVE</span><strong>GPT-6 Sol vs Claude Opus 5.5</strong><p>Pricing, context, reasoning controls and long-context economics using official vendor specifications.</p></div><a href="/compare/gpt-6-sol-vs-claude-opus-5-5/">Open comparison ↗</a></div>
            </section>

            <section class="guide-faq-section" id="faq">
              <p class="eyebrow">FAQ</p>
              <h2>Frequently asked questions about GPT-6 vs Claude</h2>
              <div class="model-faq">{faq_html}</div>
            </section>

            <section class="guide-sources">
              <p class="eyebrow">PRIMARY SOURCES</p>
              <h2>Official sources used for this comparison</h2>
              <p>This guide separates vendor-documented specifications from SXF analysis. Pricing, context windows, reasoning controls and product positioning were checked against the official documentation linked below.</p>
              <div class="model-sources">{source_links}</div>
            </section>
          </div>
        </div>
      </article>
    </main>{page_footer()}</body></html>'''


def open_source_ai_models_guide_html(items):
    canonical = f"{BASE_URL}/guides/open-source-ai-models/"
    published = "2026-09-26"
    verified = "2026-09-26"
    title = "Best Open-Source AI Models in 2026: Licenses, Hardware & Local Use | SXF / AI"
    description = "Compare the best open-source and open-weight AI models in 2026: DeepSeek V4-Pro, Qwen3.5, GLM-5, Mistral Small 4, Gemma 4 and Kimi K3 by license, size, context and local use."

    models = [
        {
            "name":"DeepSeek V4-Pro","publisher":"DeepSeek","license":"MIT","openness":"Permissive weights",
            "params":"1.6T / 49B active","context":"1M","modalities":"Text","local":"Datacenter / multi-node",
            "footprint":"865 GB repository","best":"Frontier reasoning, coding and million-token text workloads",
            "source":"https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro",
        },
        {
            "name":"Qwen3.5-397B-A17B","publisher":"Qwen","license":"Apache 2.0","openness":"Permissive weights",
            "params":"397B / 17B active","context":"262K native · ~1.01M extended","modalities":"Text + image","local":"Multi-GPU / server",
            "footprint":"94 weight shards","best":"Multilingual multimodal agents and general-purpose deployment",
            "source":"https://huggingface.co/Qwen/Qwen3.5-397B-A17B",
        },
        {
            "name":"GLM-5","publisher":"Z.ai","license":"MIT","openness":"Permissive weights",
            "params":"744B / 40B active","context":"202,752 config","modalities":"Text","local":"Multi-GPU / server",
            "footprint":"744B-parameter MoE","best":"Systems engineering, coding and long-horizon agents",
            "source":"https://huggingface.co/zai-org/GLM-5",
        },
        {
            "name":"Mistral Small 4","publisher":"Mistral AI","license":"Apache 2.0","openness":"Permissive weights",
            "params":"119B / 6.5B active","context":"256K","modalities":"Text + image","local":"High-memory workstation / server",
            "footprint":"242 GB full · 70.8 GB NVFP4","best":"Efficient reasoning, coding, agents and multimodal enterprise use",
            "source":"https://huggingface.co/mistralai/Mistral-Small-4-119B-2603",
        },
        {
            "name":"Gemma 4 12B","publisher":"Google DeepMind","license":"Apache 2.0","openness":"Permissive weights",
            "params":"~12B dense","context":"256K","modalities":"Text + image + audio","local":"Yes · laptop-class",
            "footprint":"23.9 GB weights · 16 GB-class local target",
            "best":"Local multimodal AI, private assistants and on-device experimentation",
            "source":"https://huggingface.co/google/gemma-4-12B",
        },
        {
            "name":"Kimi K3","publisher":"Moonshot AI","license":"Kimi K3 License","openness":"Custom-license open weights",
            "params":"2.8T / 104B active","context":"1M","modalities":"Text + image","local":"Datacenter-class",
            "footprint":"96 large weight shards","best":"Frontier multimodal agents, long-context knowledge work and coding",
            "source":"https://huggingface.co/moonshotai/Kimi-K3",
        },
    ]

    rows = "".join(
        f'''<tr>
          <th scope="row"><a href="#{escape(slugify(m["name"]), quote=True)}">{escape(m["name"])}</a><small>{escape(m["publisher"])}</small></th>
          <td><span class="license-badge {"license-permissive" if m["license"] in {"MIT","Apache 2.0"} else "license-custom"}">{escape(m["license"])}</span></td>
          <td>{escape(m["params"])}</td><td>{escape(m["context"])}</td><td>{escape(m["modalities"])}</td>
          <td>{escape(m["local"])}</td><td>{escape(m["best"])}</td>
        </tr>'''
        for m in models
    )

    toc = [
        ("quick-answer","Quick answer"),
        ("open-source-vs-open-weights","Open source vs open weights"),
        ("comparison","Model comparison"),
        ("deepseek-v4-pro","DeepSeek V4-Pro"),
        ("qwen3-5-397b-a17b","Qwen3.5"),
        ("glm-5","GLM-5"),
        ("mistral-small-4","Mistral Small 4"),
        ("gemma-4-12b","Gemma 4 12B"),
        ("kimi-k3","Kimi K3"),
        ("local-use","Best model for local use"),
        ("hardware","Hardware requirements"),
        ("coding","Best open model for coding"),
        ("agents","Best open model for agents"),
        ("commercial-use","Commercial use and licenses"),
        ("benchmarks","How to read benchmarks"),
        ("how-to-choose","How to choose"),
        ("faq","FAQ"),
    ]
    toc_html = "".join(f'<a href="#{escape(a, quote=True)}">{escape(label)}</a>' for a,label in toc)

    faq = [
        ("What is the best open-source AI model in 2026?", "There is no single best model across every deployment. DeepSeek V4-Pro, Qwen3.5-397B-A17B and GLM-5 target frontier-scale server workloads; Mistral Small 4 is a more deployable 119B MoE; Gemma 4 12B is the practical local multimodal choice in this shortlist; and Kimi K3 is a frontier open-weight model under a custom license."),
        ("What is the best open-source AI model to run locally?", "Gemma 4 12B is the clearest local choice in this shortlist. Google explicitly targets dedicated-GPU laptops with about 16 GB VRAM or unified memory, and the official checkpoint is about 23.9 GB. Mistral Small 4 can be self-hosted, but even its official NVFP4 checkpoint is about 70.8 GB and is better suited to high-memory workstations or servers."),
        ("What is the difference between open-source AI and open-weight AI?", "Open weights means the trained parameters are downloadable. The Open Source Initiative's Open Source AI Definition requires more: freedoms to use, study, modify and share, plus the preferred form for modification, including sufficient training-data information, training and inference code, and model parameters. A permissive weight license alone does not prove the full AI system meets that definition."),
        ("Which open AI model has the largest context window?", "DeepSeek V4-Pro and Kimi K3 list 1M-token context windows. Qwen3.5-397B-A17B has 262,144 tokens natively and can be extended to roughly 1.01M. Gemma 4 12B and Mistral Small 4 list 256K, while GLM-5's released configuration lists 202,752 positions."),
        ("Which open model is best for coding?", "For frontier-scale coding, DeepSeek V4-Pro and GLM-5 are designed around reasoning, coding and agentic engineering. Qwen3.5 and Mistral Small 4 add strong multimodal or deployment advantages. For local coding assistants, Gemma 4 12B is much easier to run than the frontier-scale MoE models."),
        ("Can open-source AI models be used commercially?", "MIT and Apache 2.0 are permissive software licenses commonly compatible with commercial use, subject to their terms and applicable law. Kimi K3 uses a custom license, so commercial deployments should review that license directly. Also distinguish a model-weight license from whether the entire AI system qualifies as Open Source AI under the OSI definition."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)

    sources = [
        ("Open Source AI Definition 1.0","https://opensource.org/ai/open-source-ai-definition"),
        ("DeepSeek V4-Pro model card","https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro"),
        ("DeepSeek V4-Pro model downloads","https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro/blob/main/README.md"),
        ("Qwen3.5-397B-A17B model card","https://huggingface.co/Qwen/Qwen3.5-397B-A17B"),
        ("GLM-5 model card","https://huggingface.co/zai-org/GLM-5"),
        ("Mistral Small 4 announcement","https://mistral.ai/news/mistral-small-4/"),
        ("Mistral Small 4 weights","https://huggingface.co/mistralai/Mistral-Small-4-119B-2603"),
        ("Mistral Small 4 NVFP4 weights","https://huggingface.co/mistralai/Mistral-Small-4-119B-2603-NVFP4"),
        ("Gemma 4 12B model card","https://huggingface.co/google/gemma-4-12B"),
        ("Gemma 4 12B developer guide","https://developers.googleblog.com/gemma-4-12b-the-developer-guide/"),
        ("Kimi K3 model card","https://huggingface.co/moonshotai/Kimi-K3"),
    ]
    source_links = "".join(f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>' for label,url in sources)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"TechArticle","@id":canonical+"#article","url":canonical,"mainEntityOfPage":canonical,
                "headline":"Best Open-Source AI Models in 2026: Licenses, Hardware & Local Use",
                "description":description,"datePublished":published,"dateModified":verified,
                "author":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "creator":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "articleSection":"Open Source AI",
                "keywords":[
                    "best open source AI models 2026","best open weight models","local AI models",
                    "DeepSeek V4 Pro","Qwen3.5","GLM-5","Mistral Small 4","Gemma 4","Kimi K3",
                    "open source LLM","AI model hardware requirements"
                ],
                "about":[{"@type":"Thing","name":m["name"],"url":m["source"]} for m in models],
                "citation":[url for _label,url in sources],
                "inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Guides","item":BASE_URL+"/guides/"},
                {"@type":"ListItem","position":3,"name":"Best Open-Source AI Models in 2026","item":canonical}
            ]},
            {"@type":"ItemList","name":"Open and open-weight AI models compared","numberOfItems":len(models),"itemListElement":[
                {"@type":"ListItem","position":i+1,"name":m["name"],"url":m["source"]} for i,m in enumerate(models)
            ]},
            {"@type":"FAQPage","mainEntity":[
                {"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq
            ]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema, page_type="article")}
    <body class="intel-page guide-article-page">{page_header("guides")}<main>
      <article>
        <header class="guide-article-hero shell">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/guides/">Guides</a><span>/</span><span>Open-Source AI Models</span></nav>
          <p class="eyebrow">SXF GUIDE / OPEN MODELS</p>
          <h1>Best Open-Source AI Models in 2026:<br><span>Licenses, Hardware & Local Use</span></h1>
          <p class="guide-deck">The open-model market now spans laptop-sized multimodal models and multi-trillion-parameter systems that need datacenter hardware. This guide separates license reality from marketing, then compares the models by architecture, context, deployment footprint and the workloads they are actually practical for.</p>
          <div class="guide-byline">
            <div><span>Published</span><strong>September 26, 2026</strong></div>
            <div><span>Last verified</span><strong>September 26, 2026</strong></div>
            <div><span>Reading time</span><strong>24 min</strong></div>
            <div><span>Evidence</span><strong>Official weights & docs</strong></div>
          </div>
        </header>

        <section class="guide-answer shell" id="quick-answer">
          <div class="guide-answer-label">QUICK ANSWER</div>
          <div><h2>The best open model depends more on hardware and license constraints than on a single benchmark score.</h2>
          <p><strong>Gemma 4 12B</strong> is the most practical local multimodal model in this shortlist because Google explicitly targets 16 GB-class laptops. <strong>Mistral Small 4</strong> is a strong self-hosted middle ground with Apache 2.0 licensing, 119B total / 6.5B active parameters and an official 70.8 GB NVFP4 checkpoint. <strong>Qwen3.5-397B-A17B</strong> is a compelling multilingual multimodal MoE for large deployments. <strong>DeepSeek V4-Pro</strong> and <strong>GLM-5</strong> target frontier-scale reasoning and coding on server infrastructure. <strong>Kimi K3</strong> is the largest model here at 2.8T parameters with a 1M context window, but it uses a custom Kimi K3 license rather than MIT or Apache 2.0.</p></div>
        </section>

        <div class="guide-reading shell">
          <aside class="guide-toc"><span>IN THIS GUIDE</span>{toc_html}<a class="guide-toc-top" href="#top">Back to top ↑</a></aside>

          <div class="guide-prose" id="top">
            <section id="open-source-vs-open-weights">
              <p class="eyebrow">DEFINITION FIRST</p>
              <h2>Open-source AI vs open weights: the distinction most model lists skip</h2>
              <p>The search phrase “open-source AI model” is useful, but technically it collapses several different ideas. A downloadable checkpoint is an <strong>open-weight release</strong>. A model carrying an MIT or Apache 2.0 license has permissive legal terms around the released artifacts. Neither fact, by itself, proves that the full AI system satisfies the Open Source Initiative's Open Source AI Definition.</p>
              <p>OSI's definition asks whether users can use, study, modify and share the system and whether the preferred form for modification is available. For machine-learning systems, that includes sufficient information about training data, the code used to train and run the system, and the model parameters. That is a higher bar than “weights are on Hugging Face.”</p>
              <div class="guide-difference">
                <div><span>OPEN WEIGHTS</span><strong>You can download the trained parameters.</strong><p>Useful for self-hosting, fine-tuning and research, but the license may be custom and the training recipe may still be incomplete.</p></div>
                <div><span>OPEN SOURCE AI</span><strong>The system is modifiable in its preferred form.</strong><p>Under OSAID 1.0, that means freedoms plus the relevant data information, code and parameters needed to study and modify the system.</p></div>
              </div>
              <div class="guide-callout"><strong>SXF terminology</strong><p>This page targets the common search term “open-source AI models,” but the comparison table reports the actual model-weight license. We avoid claiming that every downloadable model is an OSI-compliant Open Source AI system.</p></div>
            </section>

            <section id="comparison">
              <p class="eyebrow">QUICK COMPARISON</p>
              <h2>Best open-source and open-weight AI models in 2026 at a glance</h2>
              <div class="guide-table-wrap"><table class="guide-table open-model-table"><thead><tr><th>Model</th><th>License</th><th>Parameters</th><th>Context</th><th>Modalities</th><th>Local fit</th><th>Best fit</th></tr></thead><tbody>{rows}</tbody></table></div>
              <p class="guide-fact-note">“Local fit” means practical deployment class, not whether a framework can technically load the checkpoint. Exact RAM/VRAM requirements depend on precision, quantization, KV cache, context length, batching and runtime.</p>

              <div class="guide-criteria open-model-criteria">
                <article><span>01</span><h3>License</h3><p>Can you modify, redistribute or commercialize the released artifacts under clear terms?</p></article>
                <article><span>02</span><h3>Active parameters</h3><p>For MoE models, active parameters matter for compute per token, while total parameters still matter for storage and memory distribution.</p></article>
                <article><span>03</span><h3>Context</h3><p>Long context can help research and agents, but KV-cache memory and retrieval quality often become the real bottlenecks.</p></article>
                <article><span>04</span><h3>Deployment footprint</h3><p>A model is only “local” in a useful sense if your hardware can run it at acceptable speed and context size.</p></article>
                <article><span>05</span><h3>Tool use</h3><p>Agentic workloads need reliable structured outputs, function calling and compatibility with serving stacks.</p></article>
                <article><span>06</span><h3>Multimodality</h3><p>Vision and audio can eliminate separate models, but may increase memory and preprocessing complexity.</p></article>
              </div>
            </section>

            <section class="tool-review" id="deepseek-v4-pro">
              <div class="tool-review-head"><span>01</span><div><p class="eyebrow">DEEPSEEK</p><h2>DeepSeek V4-Pro: frontier open weights for reasoning, coding and 1M-token text context</h2></div></div>
              <p>DeepSeek V4-Pro is the largest MIT-licensed checkpoint in this shortlist by total storage footprint. DeepSeek lists <strong>1.6 trillion total parameters with 49 billion activated per token</strong> and a <strong>1M-token context window</strong>. The Hugging Face repository is roughly <strong>865 GB</strong>, with FP4 used for MoE expert parameters and FP8 for most other weights.</p>
              <p>The MoE design is important. Only a fraction of the 1.6T parameters are active for each token, reducing inference compute compared with a dense model of the same total size. But sparsity does not magically make the full model laptop-sized: the weights still have to live somewhere, and distributed serving becomes part of the deployment architecture.</p>
              <div class="tool-facts"><div><span>Total / active</span><strong>1.6T / 49B</strong></div><div><span>Context</span><strong>1M tokens</strong></div><div><span>License</span><strong>MIT</strong></div><div><span>Repository</span><strong>~865 GB</strong></div></div>
              <h3>Who should use DeepSeek V4-Pro?</h3>
              <p>It makes sense for teams that want frontier-class open weights and already operate serious GPU infrastructure. It is especially relevant to coding, reasoning and long-context systems where self-hosting control matters more than minimizing infrastructure complexity.</p>
              <h3>Who should not use it?</h3>
              <p>If your requirement is “run a strong model on one workstation” or “ship offline AI to end users,” V4-Pro is the wrong deployment class. Use a smaller model or a managed inference provider rather than turning model hosting into the main engineering project.</p>
              <div class="tool-links"><a href="https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro" target="_blank" rel="noopener noreferrer">Official weights ↗</a><a href="/open-source/">SXF Open Source signals ↗</a></div>
            </section>

            <section class="tool-review" id="qwen3-5-397b-a17b">
              <div class="tool-review-head"><span>02</span><div><p class="eyebrow">QWEN</p><h2>Qwen3.5-397B-A17B: best fit for multilingual multimodal open deployment at scale</h2></div></div>
              <p>Qwen3.5-397B-A17B combines a vision encoder with a sparse MoE language model. Qwen documents <strong>397B total parameters and 17B activated</strong>, a <strong>262,144-token native context window</strong> extensible to roughly <strong>1,010,000 tokens</strong>, and support for <strong>201 languages and dialects</strong>.</p>
              <p>The architecture is attractive because the active parameter count is much smaller than the total parameter pool. For serving, Qwen documents compatibility with Transformers, vLLM, SGLang and KTransformers. The model still consists of dozens of large weight shards, so “17B active” should not be confused with “17B model footprint.”</p>
              <div class="tool-facts"><div><span>Total / active</span><strong>397B / 17B</strong></div><div><span>Context</span><strong>262K native · ~1.01M extended</strong></div><div><span>License</span><strong>Apache 2.0</strong></div><div><span>Modality</span><strong>Text + image</strong></div></div>
              <h3>Why Qwen3.5 stands out</h3>
              <p>Its combination of multilingual coverage, multimodality, sparse compute and permissive Apache 2.0 weights makes it a strong platform model for organizations building international assistants, multimodal agents or their own managed inference layer.</p>
              <h3>Deployment reality</h3>
              <p>This is still a large-model deployment. Plan for multi-GPU or server infrastructure, especially at long context. Extending to ~1M context also increases KV-cache pressure; the advertised maximum is not a free operating point.</p>
              <div class="tool-links"><a href="https://huggingface.co/Qwen/Qwen3.5-397B-A17B" target="_blank" rel="noopener noreferrer">Official model card ↗</a><a href="/topics/open-source-ai/">Open-source AI topic ↗</a></div>
            </section>

            <section class="tool-review" id="glm-5">
              <div class="tool-review-head"><span>03</span><div><p class="eyebrow">Z.AI</p><h2>GLM-5: an MIT-licensed MoE built for systems engineering and long-horizon agents</h2></div></div>
              <p>GLM-5 targets a different center of gravity: complex systems engineering and long-horizon agentic tasks. Z.ai lists <strong>744B total parameters with 40B active</strong>, trained on 28.5T tokens, and uses DeepSeek Sparse Attention to reduce long-context deployment cost. The released configuration exposes <strong>202,752 maximum positions</strong>.</p>
              <p>Z.ai publishes extensive coding, terminal, browser and tool-use evaluations. Those results are useful evidence about the model's intended workload, but they should not be merged mechanically with numbers from other vendors because harnesses, prompts, context strategies and tool environments differ.</p>
              <div class="tool-facts"><div><span>Total / active</span><strong>744B / 40B</strong></div><div><span>Context config</span><strong>202,752</strong></div><div><span>License</span><strong>MIT</strong></div><div><span>Focus</span><strong>Systems + agents</strong></div></div>
              <h3>Best use case for GLM-5</h3>
              <p>Choose it when open deployment and agentic engineering are the priority and you have infrastructure for a very large MoE. It is particularly interesting for coding-agent research because the official evaluation suite includes SWE-bench, terminal and browser tasks rather than only general chat benchmarks.</p>
              <div class="tool-links"><a href="https://huggingface.co/zai-org/GLM-5" target="_blank" rel="noopener noreferrer">Official model card ↗</a><a href="https://github.com/zai-org/GLM-5" target="_blank" rel="noopener noreferrer">Official GitHub ↗</a></div>
            </section>

            <section class="tool-review" id="mistral-small-4">
              <div class="tool-review-head"><span>04</span><div><p class="eyebrow">MISTRAL AI</p><h2>Mistral Small 4: the strongest middle ground between frontier capability and self-hosting practicality</h2></div></div>
              <p>Mistral Small 4 is a <strong>119B-parameter MoE with 6.5B activated per token</strong>, a <strong>256K context window</strong>, text-and-image input, configurable reasoning and native function calling. Mistral releases it under Apache 2.0 and explicitly supports both instruct and reasoning modes.</p>
              <p>Its deployment story is unusually clear. The full Hugging Face repository is about <strong>242 GB</strong>, while Mistral also publishes an official <strong>NVFP4 checkpoint of about 70.8 GB</strong>. That does not make it a normal laptop model, but it puts serious self-hosting within reach of high-memory workstations and smaller multi-GPU servers instead of requiring datacenter-scale model parallelism.</p>
              <div class="tool-facts"><div><span>Total / active</span><strong>119B / 6.5B</strong></div><div><span>Context</span><strong>256K</strong></div><div><span>License</span><strong>Apache 2.0</strong></div><div><span>NVFP4 checkpoint</span><strong>~70.8 GB</strong></div></div>
              <h3>Why Mistral Small 4 is strategically interesting</h3>
              <p>It combines four things that often require separate models: general instruction following, reasoning, coding/agent behavior and vision. For enterprises that want to keep inference under their control without hosting a 400B–2.8T model, that balance can matter more than a narrow benchmark lead.</p>
              <div class="tool-links"><a href="https://mistral.ai/news/mistral-small-4/" target="_blank" rel="noopener noreferrer">Official announcement ↗</a><a href="https://huggingface.co/mistralai/Mistral-Small-4-119B-2603-NVFP4" target="_blank" rel="noopener noreferrer">Official NVFP4 weights ↗</a></div>
            </section>

            <section class="tool-review" id="gemma-4-12b">
              <div class="tool-review-head"><span>05</span><div><p class="eyebrow">GOOGLE DEEPMIND</p><h2>Gemma 4 12B: best open model in this list for practical local multimodal AI</h2></div></div>
              <p>Gemma 4 12B is the model in this shortlist that changes the hardware conversation. Google describes it as a dense, unified multimodal model with <strong>256K context</strong> and native text, image and audio input. The Hugging Face weight file is about <strong>23.9 GB</strong>.</p>
              <p>More importantly, Google's developer guide explicitly targets <strong>dedicated-GPU laptops with about 16 GB VRAM or unified memory</strong>. That is possible through optimized local inference rather than by loading a full 24 GB BF16 checkpoint naively into a 16 GB GPU. It is the kind of distinction that matters when “runs locally” is the purchase criterion.</p>
              <div class="tool-facts"><div><span>Architecture</span><strong>~12B dense</strong></div><div><span>Context</span><strong>256K</strong></div><div><span>License</span><strong>Apache 2.0</strong></div><div><span>Local target</span><strong>16 GB-class laptop</strong></div></div>
              <h3>Best use cases for Gemma 4 12B</h3>
              <p>Private desktop assistants, local document analysis, speech/image understanding, coding experiments and applications that cannot send data to a hosted API. It is not the largest or most expensive model here—and that is precisely why it is useful.</p>
              <h3>What Gemma 4 12B is not</h3>
              <p>It should not be compared with DeepSeek V4-Pro or Kimi K3 as if parameter scale were equal. The value proposition is deployment efficiency and multimodal local use, not replacing datacenter-scale models on every frontier reasoning task.</p>
              <div class="tool-links"><a href="https://huggingface.co/google/gemma-4-12B" target="_blank" rel="noopener noreferrer">Official weights ↗</a><a href="https://developers.googleblog.com/gemma-4-12b-the-developer-guide/" target="_blank" rel="noopener noreferrer">Google local deployment guide ↗</a></div>
            </section>

            <section class="tool-review" id="kimi-k3">
              <div class="tool-review-head"><span>06</span><div><p class="eyebrow">MOONSHOT AI</p><h2>Kimi K3: frontier open weights at 2.8T parameters with a custom license</h2></div></div>
              <p>Kimi K3 is the scale outlier. Moonshot lists <strong>2.8 trillion total parameters, 104 billion activated per token</strong>, native multimodality and a <strong>1,048,576-token context window</strong>. The published weights use MXFP4 with MXFP8 activations and are split across 96 large shards.</p>
              <p>The licensing distinction is equally important: Kimi K3 uses the <strong>Kimi K3 License</strong>, not MIT or Apache 2.0. The weights are openly downloadable, but any commercial or redistribution decision should be based on the actual custom license rather than assuming “open weights” means standard permissive terms.</p>
              <div class="tool-facts"><div><span>Total / active</span><strong>2.8T / 104B</strong></div><div><span>Context</span><strong>1M</strong></div><div><span>License</span><strong>Kimi K3 License</strong></div><div><span>Deployment</span><strong>Datacenter-class</strong></div></div>
              <h3>Who is Kimi K3 for?</h3>
              <p>Organizations and researchers exploring frontier-scale multimodal agents, long-context knowledge work and coding where model ownership matters and distributed infrastructure is already available. It is not a realistic “download and run on my gaming PC” model.</p>
              <div class="tool-links"><a href="https://huggingface.co/moonshotai/Kimi-K3" target="_blank" rel="noopener noreferrer">Official model card ↗</a></div>
            </section>

            <section id="local-use">
              <p class="eyebrow">LOCAL AI</p>
              <h2>What is the best open-source AI model to run locally in 2026?</h2>
              <p><strong>Gemma 4 12B is the practical answer in this shortlist.</strong> It is the only model here whose publisher explicitly targets dedicated-GPU laptops around the 16 GB VRAM/unified-memory class. Mistral Small 4 is the next step up if you have a high-memory workstation or multi-GPU server and want much more model capacity.</p>
              <div class="guide-decision-table">
                <div><span>Laptop / 16 GB-class</span><strong>Gemma 4 12B</strong><p>Google provides a local deployment path and targets consumer-grade devices.</p></div>
                <div><span>High-memory workstation</span><strong>Mistral Small 4 NVFP4</strong><p>The official quantized checkpoint is ~70.8 GB before runtime overhead and KV cache.</p></div>
                <div><span>Multi-GPU server</span><strong>Qwen3.5 or GLM-5</strong><p>Useful when model scale and agent capability justify distributed serving complexity.</p></div>
                <div><span>Datacenter / multi-node</span><strong>DeepSeek V4-Pro or Kimi K3</strong><p>Frontier-scale weights whose storage and memory footprint dominate deployment design.</p></div>
              </div>
              <div class="guide-callout"><strong>Local does not mean offline laptop</strong><p>Every model with downloadable weights is technically self-hostable. That does not make every model practical on a single machine. “Local AI” should describe the hardware you actually control, from a laptop to a private GPU cluster.</p></div>
            </section>

            <section id="hardware">
              <p class="eyebrow">HARDWARE REQUIREMENTS</p>
              <h2>How much RAM or VRAM do open-source AI models need?</h2>
              <p>There is no single VRAM number that follows directly from parameter count. Precision determines weight memory; MoE routing determines active compute; context length determines KV-cache growth; and runtimes may split weights across GPU, CPU and multiple nodes. The same model can therefore have very different hardware requirements at 4-bit quantization and 8K context versus BF16 and 256K context.</p>
              <div class="hardware-ladder">
                <div><span>~16 GB class</span><strong>Gemma 4 12B</strong><p>Google explicitly targets optimized local execution on dedicated-GPU laptops with 16 GB VRAM or unified memory.</p></div>
                <div><span>~70+ GB checkpoint</span><strong>Mistral Small 4 NVFP4</strong><p>Official quantized files total about 70.8 GB, before runtime buffers and context cache.</p></div>
                <div><span>Hundreds of GB</span><strong>Qwen3.5 / GLM-5</strong><p>Large MoE models where multi-GPU serving is a realistic baseline rather than an edge case.</p></div>
                <div><span>~865 GB repository</span><strong>DeepSeek V4-Pro</strong><p>Distributed deployment territory even though only 49B parameters are activated per token.</p></div>
                <div><span>Multi-terabyte-scale parameter pool</span><strong>Kimi K3</strong><p>2.8T total parameters and 104B active: architect for datacenter serving, not desktop inference.</p></div>
              </div>
              <h3>Why active parameters do not equal VRAM requirements</h3>
              <p>In an MoE model, active parameters tell you roughly how much expert compute is used per token. They do <em>not</em> tell you how much memory is needed to store the expert pool. A 397B model with 17B active still has hundreds of billions of learned parameters that must be stored or distributed across devices.</p>
            </section>

            <section id="coding">
              <p class="eyebrow">OPEN MODELS FOR CODING</p>
              <h2>What is the best open-source AI model for coding?</h2>
              <p>For frontier-scale coding, <strong>DeepSeek V4-Pro</strong> and <strong>GLM-5</strong> deserve evaluation because both are explicitly aimed at difficult coding and agentic engineering. <strong>Qwen3.5</strong> is attractive when coding sits inside a multilingual or multimodal agent. <strong>Mistral Small 4</strong> is easier to self-host and includes native function calling with configurable reasoning. <strong>Gemma 4 12B</strong> is the practical local coding option when hardware limits matter.</p>
              <p>SXF does not declare a benchmark winner from vendor cards because coding evaluations are extremely harness-sensitive. A SWE-bench result obtained with one agent framework, context policy and retry budget is not automatically comparable with a number produced under another setup.</p>
              <div class="tool-links"><a href="/guides/best-ai-coding-tools/">Best AI Coding Tools in 2026 ↗</a><a href="/topics/coding-ai/">Coding AI signals ↗</a></div>
            </section>

            <section id="agents">
              <p class="eyebrow">OPEN MODELS FOR AGENTS</p>
              <h2>Which open model is best for AI agents and tool use?</h2>
              <p>Agent models need more than reasoning scores. They need stable structured outputs, tool-call accuracy, context management and affordable repeated inference. GLM-5 is explicitly trained and evaluated for long-horizon agents; Qwen3.5 emphasizes agent scaffolds and multilingual multimodality; Mistral Small 4 exposes native function calling and JSON output; Gemma 4 adds native function calling in a much smaller deployment envelope.</p>
              <p>For autonomous systems, deployment reliability may matter more than another few benchmark points. A model that fits comfortably in your infrastructure, supports your serving stack and has predictable tool behavior can outperform a larger model operationally because you can run more parallel agents, keep latency under control and inspect failures.</p>
            </section>

            <section id="commercial-use">
              <p class="eyebrow">LICENSES & COMMERCIAL USE</p>
              <h2>Can you use open-source AI models commercially?</h2>
              <p><strong>MIT and Apache 2.0 are permissive licenses commonly used for commercial software</strong>, but you still need to comply with their notice, attribution and other terms. DeepSeek V4-Pro and GLM-5 publish MIT metadata; Qwen3.5, Mistral Small 4 and Gemma 4 12B publish Apache 2.0 metadata.</p>
              <p><strong>Kimi K3 is different.</strong> It uses a custom Kimi K3 License. A custom license can still permit broad deployment, but you should read its actual conditions before building a commercial product, redistributing derivatives or offering the model as a service.</p>
              <h3>Model license vs application compliance</h3>
              <p>A permissive model license does not resolve every legal issue around your application. Training-data rights, output usage, privacy, sector regulation, export controls and downstream datasets can create separate obligations. Treat the model license as one layer of compliance, not the whole answer.</p>
              <div class="guide-callout"><strong>Important distinction</strong><p>“Apache 2.0 weights” is a precise statement about released artifacts. “Fully open-source AI system” is a broader claim. SXF keeps those statements separate.</p></div>
            </section>

            <section id="benchmarks">
              <p class="eyebrow">BENCHMARKS</p>
              <h2>How should you compare open-source AI model performance without fooling yourself?</h2>
              <p>Official model cards are useful, but they are not a neutral league table. Vendors may use different prompt templates, reasoning budgets, tool harnesses, maximum context, judge models and retry policies. This is especially visible in agentic coding, where the surrounding harness can change the result as much as the base model.</p>
              <div class="guide-criteria">
                <article><span>01</span><h3>Match the harness</h3><p>Do not compare two benchmark numbers unless model settings, tools and evaluation rules are materially equivalent.</p></article>
                <article><span>02</span><h3>Measure cost</h3><p>A higher score may require much longer reasoning traces or more agent steps. Track tokens, wall time and GPU cost.</p></article>
                <article><span>03</span><h3>Use your data</h3><p>Build a private eval set from real tickets, documents, languages and failure modes rather than optimizing for public benchmarks only.</p></article>
                <article><span>04</span><h3>Measure reliability</h3><p>For agents, pass rate across repeated runs matters more than one impressive output.</p></article>
              </div>
              <p>The right question is not “which model has the highest global score?” It is “which model meets our quality threshold at the latency, hardware, licensing and cost envelope we can operate?”</p>
            </section>

            <section id="how-to-choose">
              <p class="eyebrow">DECISION FRAMEWORK</p>
              <h2>How to choose an open-source AI model in 2026</h2>
              <div class="guide-decision-table">
                <div><span>You need local multimodal AI</span><strong>Start with Gemma 4 12B</strong><p>Small enough for optimized laptop-class deployment, 256K context, audio/image input and Apache 2.0 weights.</p></div>
                <div><span>You need a self-hosted enterprise middle tier</span><strong>Evaluate Mistral Small 4</strong><p>Apache 2.0, 119B/6.5B MoE, vision, reasoning, coding and a 70.8 GB official NVFP4 checkpoint.</p></div>
                <div><span>You need multilingual multimodal scale</span><strong>Evaluate Qwen3.5-397B-A17B</strong><p>201-language coverage, image input, Apache 2.0 and an efficient 17B-active MoE architecture.</p></div>
                <div><span>You need coding / systems agents</span><strong>Evaluate GLM-5 and DeepSeek V4-Pro</strong><p>Both target difficult reasoning and engineering workloads, but require substantial serving infrastructure.</p></div>
                <div><span>You need frontier open-weight scale</span><strong>Evaluate Kimi K3</strong><p>2.8T total, 104B active and 1M context—if the custom license and datacenter footprint fit your deployment.</p></div>
                <div><span>You need commercial simplicity</span><strong>Prefer clear MIT or Apache 2.0 releases</strong><p>Then separately verify whether the overall system meets your organization's definition of open source and compliance requirements.</p></div>
              </div>
            </section>

            <section class="guide-faq-section" id="faq">
              <p class="eyebrow">FAQ</p>
              <h2>Frequently asked questions about open-source AI models</h2>
              <div class="model-faq">{faq_html}</div>
            </section>

            <section class="guide-sources">
              <p class="eyebrow">PRIMARY SOURCES</p>
              <h2>Official sources used for this guide</h2>
              <p>SXF verifies licenses, parameter counts, context limits and deployment details against official model cards, vendor documentation and the Open Source Initiative. Vendor benchmark claims are treated as attributed evidence, not independent SXF measurements.</p>
              <div class="model-sources">{source_links}</div>
            </section>
          </div>
        </div>
      </article>
    </main>{page_footer()}</body></html>'''


def best_ai_agents_guide_html(items):
    canonical = f"{BASE_URL}/guides/best-ai-agents/"
    published = "2026-09-26"
    verified = "2026-11-03"  # Last substantive edit, not vendor-pricing verification
    lab_section_html = (ROOT / "data" / "guide-content" / "ai-agent-lab-section.html").read_text(encoding="utf-8")
    lab_section_html = (ROOT / "data" / "guide-content" / "ai-agent-lab-section.html").read_text(encoding="utf-8")
    title = "Best AI Agents in 2026: Work, Research, Coding & Automation | SXF / AI"
    description = "Compare the best AI agents in 2026: ChatGPT Work, Claude Cowork, Manus, Zapier Agents and Devin Desktop by autonomy, browser and computer use, integrations, pricing and best use."

    agents = [
        {
            "name":"ChatGPT Work","company":"OpenAI","best":"General-purpose work across apps, files and the web",
            "surface":"ChatGPT + cloud computer/browser","automation":"Scheduled and triggered tasks","free":"No",
            "entry":"Plus $20/mo","human":"Approvals for important actions",
            "source":"https://openai.com/index/chatgpt-for-your-most-ambitious-work/",
            "pricing":"https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus",
        },
        {
            "name":"Claude Cowork","company":"Anthropic","best":"Long-form knowledge work and file-based desktop tasks",
            "surface":"Desktop + web/mobile beta","automation":"Multi-step work in chosen files/tools","free":"No",
            "entry":"Pro $20/mo","human":"Permission-gated access",
            "source":"https://claude.com/product/cowork",
            "pricing":"https://support.claude.com/en/articles/11049762-choose-a-claude-plan",
        },
        {
            "name":"Manus","company":"Manus AI","best":"Cloud research, reports, slides, websites and parallel tasks",
            "surface":"Web + desktop + browser operator","automation":"Scheduled tasks + concurrent cloud tasks","free":"Yes",
            "entry":"Free · Pro from $20/mo","human":"Task-level steering / approvals",
            "source":"https://manus.im/",
            "pricing":"https://help.manus.im/en/articles/11711111-what-is-the-current-membership-pricing-for-manus",
        },
        {
            "name":"Zapier Agents","company":"Zapier","best":"Repeatable business automation across connected apps",
            "surface":"Web + Chrome extension + app integrations","automation":"Agent behaviors and app actions","free":"Yes",
            "entry":"Free · Pro $33.33/mo annual","human":"Workflow and app permissions",
            "source":"https://zapier.com/agents",
            "pricing":"https://zapier.com/pricing",
        },
        {
            "name":"Devin Desktop","company":"Cognition","best":"Software engineering and multi-agent coding workflows",
            "surface":"AI IDE + local/cloud agents","automation":"Delegated coding tasks and parallel agents","free":"Yes",
            "entry":"Free · Pro $20/mo","human":"Code review and repository controls",
            "source":"https://devin.ai/desktop",
            "pricing":"https://devin.ai/desktop",
        },
    ]

    rows = "".join(
        f'''<tr>
          <th scope="row"><a href="#{escape(slugify(a["name"]), quote=True)}">{escape(a["name"])}</a><small>{escape(a["company"])}</small></th>
          <td>{escape(a["best"])}</td><td>{escape(a["surface"])}</td><td>{escape(a["automation"])}</td>
          <td>{escape(a["free"])}</td><td>{escape(a["entry"])}</td><td>{escape(a["human"])}</td>
        </tr>'''
        for a in agents
    )

    toc = [
        ("quick-answer","Quick answer"),
        ("what-is-an-ai-agent","What is an AI agent?"),
        ("comparison","AI agent comparison"),
        ("how-we-evaluate","How we evaluate agents"),
        ("sxf-hands-on-tests","SXF hands-on tests"),
        ("chatgpt-work","ChatGPT Work"),
        ("claude-cowork","Claude Cowork"),
        ("manus","Manus"),
        ("zapier-agents","Zapier Agents"),
        ("devin-desktop","Devin Desktop"),
        ("research","Best AI agent for research"),
        ("work","Best AI agent for work"),
        ("automation","Best AI agent for automation"),
        ("coding","Best AI agent for coding"),
        ("browser-computer-use","Browser & computer use"),
        ("pricing","AI agent pricing"),
        ("security","AI agent security"),
        ("how-to-choose","How to choose"),
        ("agent-vs-chatbot","AI agent vs chatbot"),
        ("faq","FAQ"),
    ]
    toc_html = "".join(f'<a href="#{escape(a, quote=True)}">{escape(label)}</a>' for a,label in toc)

    faq = [
        ("What is the best AI agent in 2026?", "There is no universal best agent because the products operate in different environments. ChatGPT Work is the broadest general-work agent in this shortlist; Claude Cowork is strong for file-heavy knowledge work; Manus is optimized for cloud research and deliverables; Zapier Agents is built for repeatable cross-app automation; and Devin Desktop is specialized for software engineering."),
        ("What is the best AI agent for research?", "ChatGPT Work and Manus are the strongest general research candidates in this shortlist because both can browse, gather information and produce finished deliverables. Claude Cowork is especially useful when research depends heavily on local files and long-form knowledge work. The best choice depends on source access, citation requirements and whether the final output must be a report, spreadsheet, slide deck or another artifact."),
        ("What is the best AI agent for business automation?", "Zapier Agents is the clearest fit when the goal is repeatable actions across business apps because its product and pricing are organized around agent activities, connected data sources and automated behaviors. ChatGPT Work can also run scheduled or triggered tasks, but it is a broader work agent rather than a dedicated automation platform."),
        ("What is the best AI agent for coding?", "Devin Desktop is the specialized coding agent in this comparison. ChatGPT includes Codex as a separate software-development mode, while Claude's coding-specific product is Claude Code. For a coding-only decision, compare dedicated coding agents rather than general-purpose work agents."),
        ("Is ChatGPT Agent still available?", "No. OpenAI's current help documentation says ChatGPT Agent is no longer available and directs users to ChatGPT Work for longer multi-step tasks and finished deliverables."),
        ("Are AI agents safe to run without supervision?", "Not for every action. Agents can misread intent, encounter prompt injection, expose data through over-broad permissions or take an irreversible action in the wrong context. High-impact actions such as sending, purchasing, deleting, publishing or changing production systems should use explicit permissions, scoped credentials and human approval."),
        ("What is the difference between an AI agent and a chatbot?", "A chatbot primarily generates responses. An agent operates a loop: it interprets a goal, plans or chooses actions, uses tools or a computer, observes the result, adapts and continues until it finishes, fails or asks for human input. Autonomy is a spectrum rather than an all-or-nothing property."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)

    sources = [
        ("OpenAI · Introducing ChatGPT Work","https://openai.com/index/chatgpt-for-your-most-ambitious-work/"),
        ("OpenAI · ChatGPT Work and Codex","https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex"),
        ("OpenAI · retired ChatGPT Agent documentation","https://help.openai.com/en/articles/11752874-chatgpt-agent"),
        ("OpenAI · ChatGPT Business pricing","https://openai.com/business/pricing/"),
        ("Anthropic · Claude Cowork","https://claude.com/product/cowork"),
        ("Anthropic · Trustworthy agents in practice","https://www.anthropic.com/research/trustworthy-agents"),
        ("Anthropic · agent containment engineering","https://www.anthropic.com/engineering/how-we-contain-claude"),
        ("Manus · plans and pricing","https://help.manus.im/en/articles/11711111-what-is-the-current-membership-pricing-for-manus"),
        ("Manus · credit consumption","https://help.manus.im/en/articles/11711097-what-are-the-rules-for-credits-consumption-and-how-can-i-obtain-them"),
        ("Zapier · Agents pricing","https://zapier.com/pricing"),
        ("Zapier · Agent activity metering","https://help.zapier.com/hc/en-us/articles/26559132765325-How-is-Zapier-Agents-usage-measured"),
        ("Cognition · Devin Desktop","https://devin.ai/desktop"),
    ]
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label,url in sources
    )

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"TechArticle","@id":canonical+"#article","url":canonical,"mainEntityOfPage":canonical,
                "headline":"Best AI Agents in 2026: Work, Research, Coding & Automation",
                "description":description,"datePublished":published,"dateModified":verified,
                "author":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "creator":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "articleSection":"AI Agents",
                "keywords":[
                    "best AI agents 2026","best autonomous AI agents","AI agent tools","AI agents for work",
                    "AI agents for research","AI agents for automation","ChatGPT Work","Claude Cowork",
                    "Manus AI agent","Zapier Agents","Devin Desktop"
                ],
                "about":[{"@type":"SoftwareApplication","name":a["name"],"url":a["source"]} for a in agents],
                "citation":[url for _label,url in sources],
                "inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Guides","item":BASE_URL+"/guides/"},
                {"@type":"ListItem","position":3,"name":"Best AI Agents in 2026","item":canonical}
            ]},
            {"@type":"ItemList","name":"AI agents compared","numberOfItems":len(agents),"itemListElement":[
                {"@type":"ListItem","position":i+1,"name":a["name"],"url":a["source"]} for i,a in enumerate(agents)
            ]},
            {"@type":"FAQPage","mainEntity":[
                {"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq
            ]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema, page_type="article")}
    <body class="intel-page guide-article-page">{page_header("guides")}<main>
      <article>
        <header class="guide-article-hero shell">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/guides/">Guides</a><span>/</span><span>AI Agents</span></nav>
          <p class="eyebrow">SXF GUIDE / AGENTIC AI</p>
          <h1>Best AI Agents in 2026:<br><span>Work, Research, Coding & Automation</span></h1>
          <p class="guide-deck">AI agents are no longer one category. Some operate a cloud computer, some work inside your files, some orchestrate business apps and some are specialized software engineers. This guide compares the systems by where they act, how far they can run, how they are billed and where a human should remain in the loop.</p>
          <div class="guide-byline">
            <div><span>Published</span><strong>September 26, 2026</strong></div>
            <div><span>Last verified</span><strong>September 26, 2026</strong></div>
            <div><span>Hands-on lab</span><strong>November 3, 2026</strong></div>
            <div><span>Reading time</span><strong>25 min</strong></div>
            <div><span>Research standard</span><strong>Primary-source first</strong></div>
          </div>
        </header>

        <section class="guide-answer shell" id="quick-answer">
          <div class="guide-answer-label">QUICK ANSWER</div>
          <div><h2>The best AI agent is the one whose execution environment matches the work you actually want to delegate.</h2>
          <p><strong>ChatGPT Work</strong> is the broadest general-purpose work agent in this shortlist, built to operate across apps, files, the web and finished deliverables. <strong>Claude Cowork</strong> is especially strong when the task starts from files and desktop knowledge work. <strong>Manus</strong> is designed for cloud-based research and artifact creation with parallel and scheduled tasks. <strong>Zapier Agents</strong> is the clearest choice for repeatable business automation across connected apps. <strong>Devin Desktop</strong> is the specialized option for software engineering and supervising coding agents. The important comparison is not “which agent is smartest?” but “what can it access, what can it execute, how is it governed and what does failure cost?”</p></div>
        </section>

        <div class="guide-reading shell">
          <aside class="guide-toc"><span>IN THIS GUIDE</span>{toc_html}<a class="guide-toc-top" href="#top">Back to top ↑</a></aside>

          <div class="guide-prose" id="top">
            <section id="what-is-an-ai-agent">
              <p class="eyebrow">DEFINITION</p>
              <h2>What is an AI agent in 2026?</h2>
              <p>An AI agent is a system that can move beyond generating an answer and <strong>take a sequence of actions toward a goal</strong>. A useful agent can inspect context, decide what to do next, call tools or operate software, observe the result, recover from some failures and continue until the task is complete or human input is needed.</p>
              <p>That definition is deliberately operational. “Agent” has become a marketing label for everything from a chatbot with one API call to a system that works for hours on a cloud computer. SXF treats autonomy as a spectrum and asks what the system can actually do without a human clicking every step.</p>
              <div class="agent-loop">
                <div><span>01</span><strong>Understand</strong><p>Interpret the goal, constraints and available context.</p></div>
                <div><span>02</span><strong>Plan</strong><p>Choose a next action or decompose the task.</p></div>
                <div><span>03</span><strong>Act</strong><p>Use an app, API, browser, shell, file or computer.</p></div>
                <div><span>04</span><strong>Observe</strong><p>Read the outcome instead of assuming the action worked.</p></div>
                <div><span>05</span><strong>Adapt</strong><p>Retry, change strategy or ask for approval when needed.</p></div>
              </div>
              <div class="guide-callout"><strong>Agent test</strong><p>If the system only writes instructions for you to execute, it is an assistant. If it can execute the work, inspect the result and continue through multiple steps, it is operating as an agent.</p></div>
            </section>

            <section id="comparison">
              <p class="eyebrow">QUICK COMPARISON</p>
              <h2>Best AI agents in 2026 at a glance</h2>
              <div class="guide-table-wrap"><table class="guide-table agent-table"><thead><tr><th>Agent</th><th>Best fit</th><th>Execution surface</th><th>Automation</th><th>Free</th><th>Entry price</th><th>Human control</th></tr></thead><tbody>{rows}</tbody></table></div>
              <p class="guide-fact-note">Prices and product availability verified September 26, 2026. Agent pricing is unusually difficult to compare because some products bundle usage into subscriptions, some meter credits or activities, and some consume model/API usage separately.</p>
            </section>

            <section id="how-we-evaluate">
              <p class="eyebrow">METHODOLOGY</p>
              <h2>How SXF evaluates AI agents</h2>
              <p>A model benchmark is not enough to evaluate an agent. The agent is the whole execution system around the model. SXF separates seven layers that determine whether delegation is actually useful:</p>
              <div class="guide-criteria agent-criteria">
                <article><span>01</span><h3>Execution environment</h3><p>Does the agent operate in a cloud computer, local desktop, browser, business apps, terminal or a controlled sandbox?</p></article>
                <article><span>02</span><h3>Tool breadth</h3><p>Can it work with files, websites, code, APIs and connected services without fragile manual handoffs?</p></article>
                <article><span>03</span><h3>Autonomy horizon</h3><p>How many steps can it complete before it loses state, needs clarification or requires human intervention?</p></article>
                <article><span>04</span><h3>Verification loop</h3><p>Can it check that the outcome is correct, or does it merely report that it completed an action?</p></article>
                <article><span>05</span><h3>Permissions</h3><p>Can access be scoped by app, file, credential, action or workspace rather than granting a broad blast radius?</p></article>
                <article><span>06</span><h3>Observability</h3><p>Can a human review steps, artifacts, logs or changes before trusting the result?</p></article>
                <article><span>07</span><h3>Economics</h3><p>Does a plan price include useful work, or do credits, activities, tool calls and long runs dominate the real cost?</p></article>
              </div>
              <p>SXF does not publish a single numerical score here because these systems are not interchangeable. A Zapier agent that executes a reliable CRM workflow and a Devin agent that fixes a repository issue solve different classes of work.</p>
            </section>

            {lab_section_html}
            <section class="tool-review" id="chatgpt-work">
              <div class="tool-review-head"><span>01</span><div><p class="eyebrow">OPENAI</p><h2>ChatGPT Work: best general-purpose AI agent for multi-step knowledge work</h2></div></div>
              <p>OpenAI describes ChatGPT Work as an agent for longer, multi-step work and finished deliverables. It can gather information across connected apps and files, use a cloud computer and browser for supported web workflows, and produce documents, spreadsheets, presentations, reports and web outputs rather than stopping at a chat response.</p>
              <p>The product is strategically important because it combines research, app context, browser action and artifact creation inside the same ChatGPT workspace. Scheduled Tasks can also run once, repeat on a schedule or react to a trigger, which moves Work from one-off delegation toward ongoing workflows.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>General multi-step work</strong></div><div><span>Environment</span><strong>Apps + files + cloud browser</strong></div><div><span>Entry plan</span><strong>Plus $20/mo</strong></div><div><span>Automation</span><strong>Scheduled / triggered tasks</strong></div></div>
              <h3>Where ChatGPT Work is strongest</h3>
              <p>It is strongest when a task crosses formats and information sources: research a market, inspect connected documents, calculate or structure data, navigate a web workflow and return a polished deliverable. That breadth is more important than any single browser benchmark.</p>
              <h3>Important 2026 change: ChatGPT Agent is retired</h3>
              <p>Older comparisons often list “ChatGPT Agent” or agent mode as the product. OpenAI's current documentation says <strong>ChatGPT Agent is no longer available</strong> and directs users to ChatGPT Work for longer multi-step tasks. A current buying guide should compare Work, not treat the retired product as the present-day option.</p>
              <h3>What to watch</h3>
              <p>Broad access creates broad risk. The useful question is not whether Work can connect to more data, but whether the minimum necessary apps, files and actions are exposed for the task. Important actions should remain approval-gated.</p>
              <div class="tool-links"><a href="https://openai.com/index/chatgpt-for-your-most-ambitious-work/" target="_blank" rel="noopener noreferrer">ChatGPT Work official page ↗</a><a href="https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex" target="_blank" rel="noopener noreferrer">Work documentation ↗</a><a href="/topics/openai/">SXF OpenAI intelligence ↗</a></div>
            </section>

            <section class="tool-review" id="claude-cowork">
              <div class="tool-review-head"><span>02</span><div><p class="eyebrow">ANTHROPIC</p><h2>Claude Cowork: best AI agent for file-heavy desktop and knowledge work</h2></div></div>
              <p>Claude Cowork is Anthropic's general work-agent surface. Anthropic describes it as a place where you hand Claude real work: Cowork operates in files and tools you choose and completes multi-step tasks from start to finish. It runs on desktop, with web and mobile in beta.</p>
              <p>The product's strongest conceptual advantage is controlled context. Instead of assuming an agent should see an entire digital life, Cowork starts from the files and tools a user selects. That is a useful pattern for document-heavy work where local files, reports, folders and structured deliverables matter more than broad browser automation.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>Files + knowledge work</strong></div><div><span>Environment</span><strong>Desktop + selected tools</strong></div><div><span>Entry plan</span><strong>Pro $20/mo</strong></div><div><span>Included in</span><strong>Pro · Max · Team · Enterprise</strong></div></div>
              <h3>Where Claude Cowork is strongest</h3>
              <p>Organizing and transforming files, assembling reports, synthesizing material across documents and completing tasks where the human wants to define the workspace before delegating. For software engineering, Claude Code is the more specialized product; Cowork belongs in the broader knowledge-work comparison.</p>
              <h3>Why Anthropic's safety work matters here</h3>
              <p>Anthropic explicitly frames agent risk around intent errors and prompt injection, and has published engineering work on containment and reducing an agent's blast radius. Those are not abstract concerns once an agent can touch real files and tools.</p>
              <div class="tool-links"><a href="https://claude.com/product/cowork" target="_blank" rel="noopener noreferrer">Claude Cowork ↗</a><a href="https://www.anthropic.com/research/trustworthy-agents" target="_blank" rel="noopener noreferrer">Trustworthy agents research ↗</a></div>
            </section>

            <section class="tool-review" id="manus">
              <div class="tool-review-head"><span>03</span><div><p class="eyebrow">MANUS</p><h2>Manus: best cloud AI agent for research, reports and parallel deliverables</h2></div></div>
              <p>Manus is built around handing work to an agent that runs in cloud environments rather than keeping a chat session open. Its current product includes advanced research, Wide Research, website deployment, slides, a browser operator, integrations and scheduled tasks.</p>
              <p>The pricing system reflects that architecture. Manus credits are consumed by LLM tokens, virtual machines and third-party APIs, so a task's cost depends on complexity and duration rather than a fixed “one prompt = one unit” rule. Free users receive limited agent access, while paid Pro tiers add larger monthly credit pools and more concurrency.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>Cloud research + artifacts</strong></div><div><span>Free plan</span><strong>300 daily Lite credits</strong></div><div><span>Pro</span><strong>From $20/mo</strong></div><div><span>Paid concurrency</span><strong>Up to 20 tasks</strong></div></div>
              <h3>Where Manus is strongest</h3>
              <p>Research or production work where parallelism matters: collecting information, producing a report, creating slides or a website, or letting several cloud tasks run without tying execution to the user's machine.</p>
              <h3>What to watch</h3>
              <p>Credits are a compute abstraction, not a fixed number of finished tasks. A short lookup and a long browser/code workflow can consume very different amounts. The right way to evaluate Manus cost is to record credits consumed by your recurring task types.</p>
              <div class="tool-links"><a href="https://manus.im/" target="_blank" rel="noopener noreferrer">Manus ↗</a><a href="https://help.manus.im/en/articles/11711111-what-is-the-current-membership-pricing-for-manus" target="_blank" rel="noopener noreferrer">Official pricing ↗</a></div>
            </section>

            <section class="tool-review" id="zapier-agents">
              <div class="tool-review-head"><span>04</span><div><p class="eyebrow">ZAPIER</p><h2>Zapier Agents: best AI agents for repeatable business automation</h2></div></div>
              <p>Zapier Agents sits closer to automation infrastructure than a general-purpose cloud coworker. The agent can use live data sources, browse the web and take actions across connected applications, with usage metered in <strong>activities</strong>—billable actions the agent performs.</p>
              <p>The Free plan includes 400 activities per month. The current Pro plan lists 1,500 activities per month at $400 billed annually, equivalent to $33.33 per month, with up to 40 activities in a single run. Enterprise adds organization-level sharing, audit logs and restricted-app controls.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>Cross-app business workflows</strong></div><div><span>Free usage</span><strong>400 activities/mo</strong></div><div><span>Pro</span><strong>1,500 activities/mo</strong></div><div><span>Per-run cap</span><strong>40 activities on Pro</strong></div></div>
              <h3>Where Zapier Agents is strongest</h3>
              <p>When the process is recurring and app-centric: qualify information, look up records, update systems, summarize data and trigger downstream steps. The strength is less about a giant context window and more about an existing integration graph plus repeatable execution.</p>
              <h3>Agent automation vs traditional automation</h3>
              <p>A deterministic Zap should still handle a deterministic workflow when possible. An agent earns its cost when judgment is needed inside the process: interpreting unstructured input, choosing among tools or adapting the next action to context.</p>
              <div class="tool-links"><a href="https://zapier.com/agents" target="_blank" rel="noopener noreferrer">Zapier Agents ↗</a><a href="https://zapier.com/pricing" target="_blank" rel="noopener noreferrer">Official pricing ↗</a></div>
            </section>

            <section class="tool-review" id="devin-desktop">
              <div class="tool-review-head"><span>05</span><div><p class="eyebrow">COGNITION</p><h2>Devin Desktop: best specialized AI agent for software engineering delegation</h2></div></div>
              <p>Devin Desktop is not a general office agent. It is an AI software-engineering environment built around coding agents, an IDE and the ability to manage development work across local and cloud contexts. That specialization is exactly why it belongs in the agent landscape but should not be judged by the same criteria as a research or CRM agent.</p>
              <p>The current Devin Desktop page lists Free, Pro at $20 per month and Max at $200 per month. The product also exposes integrations and MCP servers for developer infrastructure such as GitHub-adjacent services, deployment platforms and observability tools.</p>
              <div class="tool-facts"><div><span>Best for</span><strong>Software engineering</strong></div><div><span>Environment</span><strong>AI IDE + agents</strong></div><div><span>Entry</span><strong>Free</strong></div><div><span>Pro</span><strong>$20/mo</strong></div></div>
              <h3>Where Devin Desktop is strongest</h3>
              <p>Delegating implementation work while preserving an engineer's ability to inspect code, diffs and the environment. For organizations evaluating coding agents specifically, it should be compared with Claude Code, Codex, Cursor and GitHub Copilot—not just with general AI agents.</p>
              <div class="tool-links"><a href="https://devin.ai/desktop" target="_blank" rel="noopener noreferrer">Devin Desktop ↗</a><a href="/guides/best-ai-coding-tools/">Best AI Coding Tools in 2026 ↗</a><a href="/topics/coding-ai/">Coding AI signals ↗</a></div>
            </section>

            <section id="research">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best AI agent for research in 2026?</h2>
              <p><strong>ChatGPT Work and Manus are the strongest general research candidates in this shortlist, but for different reasons.</strong> Work is attractive when research must combine connected company context, web work and polished artifacts inside one workspace. Manus is attractive when cloud execution, parallel tasks and dedicated research/report generation are central to the job.</p>
              <p>Claude Cowork becomes especially relevant when the research corpus is already sitting in local files and folders. In all three cases, “research agent” quality should be measured by source selection, traceability, contradictory-evidence handling and whether the final artifact preserves enough provenance for a human to audit it.</p>
              <div class="guide-callout"><strong>Research rule</strong><p>An agent that produces a beautiful report without traceable sources has automated writing, not research. Require source links, verify high-impact claims and separate observed evidence from the agent's synthesis.</p></div>
            </section>

            <section id="work">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best AI agent for work and productivity?</h2>
              <p>For broad knowledge work, <strong>ChatGPT Work</strong> has the widest role in this comparison: it is explicitly designed for multi-step tasks across apps and files and for producing finished deliverables. <strong>Claude Cowork</strong> is a strong alternative when the job is file-centric and the user wants to scope the tools and files Claude can work with.</p>
              <p>The decision should follow your information architecture. If important work lives across SaaS apps and web workflows, integration breadth matters. If the work lives in documents, folders and local knowledge, file control and document reasoning matter more.</p>
            </section>

            <section id="automation">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best AI agent for business automation?</h2>
              <p><strong>Zapier Agents is the clearest purpose-built choice here</strong> because the product is designed around automated behaviors, connected data sources and app actions. The monthly unit—activities—also maps more directly to automation volume than a conversational message limit.</p>
              <p>ChatGPT Work's scheduled and triggered tasks make it capable of recurring work too. The architectural distinction is that Zapier begins with workflow infrastructure and adds agent judgment, while Work begins with a general agent and expands into recurring execution.</p>
              <h3>When should you use a workflow instead of an agent?</h3>
              <p>If every step and branch is known in advance, deterministic automation is easier to test and cheaper to govern. Add an agent where the workflow requires interpretation, tool selection, unstructured data or recovery from variable inputs.</p>
              <p>The same boundary helps decide whether to buy an existing agent product or build a custom agent system. If your workload needs its own orchestrator, specialist agents, memory, MCP/tool routing and verification logic, use SXF's <a href="/guides/how-to-build-ai-super-agent/">How to Build an AI Super Agent</a> guide as the architecture path; if not, a simpler workflow or one of the products above is usually easier to operate.</p>
            </section>

            <section id="coding">
              <p class="eyebrow">LONG-TAIL QUESTION</p>
              <h2>What is the best autonomous AI agent for coding?</h2>
              <p>For coding, use a coding agent rather than asking a general office agent to behave like one. <strong>Devin Desktop</strong> is the specialized agent in this article, but the category also includes Claude Code, OpenAI Codex, Cursor and GitHub Copilot. These systems understand repositories, edit multiple files, execute commands and return code changes instead of simply generating snippets.</p>
              <p>The dedicated SXF coding guide compares that category in depth, including workflow architecture, free tiers and repo-scale work.</p>
              <div class="guide-inline-cta"><div><span>SXF GUIDE</span><strong>Best AI Coding Tools in 2026</strong><p>Claude Code, Codex, GitHub Copilot, Cursor and Devin Desktop compared by workflow and autonomy.</p></div><a href="/guides/best-ai-coding-tools/">Open coding guide ↗</a></div>
            </section>

            <section id="browser-computer-use">
              <p class="eyebrow">BROWSER & COMPUTER USE</p>
              <h2>Which AI agents can browse the web or use a computer?</h2>
              <p>Computer-use capability is one of the most important boundaries between assistants and action-taking agents. ChatGPT Work can use a cloud computer and browser for supported workflows. Manus includes browser automation and virtual-machine-backed tasks. Zapier Agents includes web browsing alongside app actions. Claude's broader agent stack includes computer-use capabilities, while Cowork focuses on work in selected files and tools.</p>
              <p>Browser control should not be evaluated only by “can it click?” Real reliability comes from recognizing state changes, handling authentication, stopping at sensitive decisions and recovering when the page differs from what the model expected.</p>
              <div class="guide-difference">
                <div><span>API / TOOL ACTION</span><strong>Preferred when a reliable API exists.</strong><p>Structured inputs and outputs are easier to validate, authorize and audit.</p></div>
                <div><span>COMPUTER / BROWSER USE</span><strong>Useful when software has no suitable API.</strong><p>More general, but also more exposed to visual ambiguity, prompt injection and unexpected interface states.</p></div>
              </div>
            </section>

            <section id="pricing">
              <p class="eyebrow">PRICING</p>
              <h2>How much do AI agents cost in 2026?</h2>
              <p>Agent pricing is moving away from one simple subscription metric because an agent consumes several resources: model inference, tool calls, browsers or virtual machines, third-party APIs and sometimes long-lived execution environments.</p>
              <p>A plan price alone cannot show whether deployment pays off. SXF's <a href="/guides/ai-agent-cost/">AI Agent Cost, TCO and ROI analysis</a> breaks down operating costs, failed attempts, human review and year-one investment decisions using three explicitly modeled enterprise workflows.</p>
              <div class="guide-pricing-list">
                <div><strong>ChatGPT Work</strong><p>Included on eligible paid ChatGPT plans; Plus is $20/month. Business Standard is $20/user/month annual or $25 monthly, with flexible credits available beyond included usage.</p><a href="https://openai.com/business/pricing/" target="_blank" rel="noopener noreferrer">Verify pricing ↗</a></div>
                <div><strong>Claude Cowork</strong><p>Included with Claude Pro at $20/month ($17/month equivalent annually), Max tiers, Team and Enterprise. Usage limits apply and heavy Cowork work consumes capacity faster than ordinary chat.</p><a href="https://claude.com/product/cowork" target="_blank" rel="noopener noreferrer">Verify pricing ↗</a></div>
                <div><strong>Manus</strong><p>Free plan available. Pro starts at $20/month with 4,000 monthly credits; a $40 tier starts at 8,000 credits. Credits reflect model tokens, virtual machines and third-party APIs.</p><a href="https://help.manus.im/en/articles/11711111-what-is-the-current-membership-pricing-for-manus" target="_blank" rel="noopener noreferrer">Verify pricing ↗</a></div>
                <div><strong>Zapier Agents</strong><p>Free includes 400 activities/month. Pro is listed at $400 billed annually ($33.33/month equivalent) with 1,500 activities/month.</p><a href="https://zapier.com/pricing" target="_blank" rel="noopener noreferrer">Verify pricing ↗</a></div>
                <div><strong>Devin Desktop</strong><p>Current self-serve desktop tiers list Free, Pro at $20/month and Max at $200/month. Team and enterprise economics can differ.</p><a href="https://devin.ai/desktop" target="_blank" rel="noopener noreferrer">Verify pricing ↗</a></div>
              </div>
              <div class="guide-callout"><strong>Measure cost per completed task</strong><p>Seat price is a weak agent metric. Track the total cost of a verified outcome: subscription or credits + compute/tool usage + human review time + retries + recovery from incorrect actions.</p></div>
            </section>

            <section id="security">
              <p class="eyebrow">SAFETY & GOVERNANCE</p>
              <h2>Are autonomous AI agents safe?</h2>
              <p>Agents introduce a different security problem from chatbots because they combine model uncertainty with real permissions. Anthropic's agent-safety work highlights two central risks: the agent may misunderstand the user's intent, and external content can attempt <strong>prompt injection</strong> that manipulates the agent into taking an unintended action.</p>
              <p>The risk grows with blast radius. Giving an agent access to read a report is different from giving it permission to send email, spend money, delete cloud resources or deploy code. Mature agent deployments therefore treat permissions as part of the product architecture.</p>
              <div class="security-principles">
                <article><span>01</span><h3>Least privilege</h3><p>Give the agent only the apps, files, secrets and actions necessary for the current workflow.</p></article>
                <article><span>02</span><h3>Approval gates</h3><p>Require human confirmation before sending, purchasing, deleting, publishing or modifying critical systems.</p></article>
                <article><span>03</span><h3>Isolation</h3><p>Use sandboxes or dedicated environments so a failure cannot freely propagate into production resources.</p></article>
                <article><span>04</span><h3>Observability</h3><p>Keep logs, diffs and artifacts so a reviewer can understand what happened and why.</p></article>
                <article><span>05</span><h3>Prompt-injection defense</h3><p>Treat external webpages, documents and messages as potentially hostile input rather than trusted instructions.</p></article>
                <article><span>06</span><h3>Reversibility</h3><p>Prefer actions that can be reviewed, rolled back or staged before they become externally visible.</p></article>
              </div>
              <p>An agent should earn autonomy by proving reliability inside a bounded workflow. Do not start by handing it the maximum permissions and hoping the model behaves.</p>
            </section>

            <section id="how-to-choose">
              <p class="eyebrow">DECISION FRAMEWORK</p>
              <h2>How to choose the best AI agent for your workflow</h2>
              <div class="guide-decision-table">
                <div><span>Cross-app knowledge work</span><strong>Start with ChatGPT Work</strong><p>Broad general-work scope, connected context, browser workflows, finished artifacts and scheduled execution.</p></div>
                <div><span>File-heavy desktop work</span><strong>Start with Claude Cowork</strong><p>Strong fit when the working set is local documents, folders and selected tools.</p></div>
                <div><span>Cloud research and parallel tasks</span><strong>Start with Manus</strong><p>Research, reports, slides, websites, browser operator and concurrent cloud execution.</p></div>
                <div><span>Customer support</span><strong>Start with the support queue</strong><p>Compare <a href="/guides/best-ai-customer-service-agents/">AI customer service agents</a> by billable outcome, system access and human handoff.</p></div>
                <div><span>Repeatable SaaS automation</span><strong>Start with Zapier Agents</strong><p>Built around app actions and recurring agent behaviors with explicit activity metering.</p></div>
                <div><span>Software engineering</span><strong>Start with Devin Desktop, then compare coding agents</strong><p>Specialized development environment; evaluate against Claude Code, Codex, Cursor and Copilot for your repository.</p></div>
                <div><span>High-risk operations</span><strong>Start with governance, not a product</strong><p>Define permissions, approval gates, auditability and failure recovery before selecting the agent.</p></div>
              </div>
            </section>

            <section id="agent-vs-chatbot">
              <p class="eyebrow">FOUNDATION</p>
              <h2>AI agent vs chatbot: what is the real difference?</h2>
              <div class="guide-difference">
                <div><span>CHATBOT</span><strong>Prompt → response</strong><p>Optimized for conversation, explanation, drafting and answering questions. Tools may exist, but the interaction is usually centered on each user turn.</p></div>
                <div><span>AI AGENT</span><strong>Goal → actions → observations → outcome</strong><p>Optimized for delegation. The system can continue through multiple steps, use tools and environments, and return after work has been executed.</p></div>
              </div>
              <p>The boundary is not binary. Modern products can behave like a chatbot in one mode and an agent in another. The useful test is how much responsibility the system can take for the execution loop while remaining observable and controllable.</p>
              <p>For the underlying concept and architecture, read <a href="/guides/what-is-agentic-ai/">What Is Agentic AI? Definition, How It Works &amp; Examples</a>: it explains the goal → plan → tool → action → observation loop and when agentic AI is meaningfully different from a chatbot or ordinary generative AI.</p>
            </section>

            <section class="guide-faq-section" id="faq">
              <p class="eyebrow">FAQ</p>
              <h2>Frequently asked questions about AI agents</h2>
              <div class="model-faq">{faq_html}</div>
            </section>

            <section class="guide-sources">
              <p class="eyebrow">PRIMARY SOURCES</p>
              <h2>Official sources used for this guide</h2>
              <p>SXF verifies product availability, pricing and agent capabilities against vendor documentation. Where vendors describe their own product as safer, smarter or more capable, this guide treats that as an attributed claim rather than an independent benchmark result.</p>
              <div class="model-sources">{source_links}</div>
            </section>
          </div>
        </div>
      </article>
    </main>{page_footer()}</body></html>'''


def ai_super_agents_guide_html(items):
    canonical = f"{BASE_URL}/guides/ai-super-agents/"
    published = "2026-09-26"
    verified = "2026-09-26"
    title = "AI Super Agents in 2026: What They Are, How They Work, Examples & Risks | SXF / AI"
    description = "A complete guide to AI super agents in 2026: definitions, architecture, orchestration, multi-agent systems, real examples, enterprise use cases, safety, governance and the difference from AGI."

    examples = [
        {
            "name":"Marshall","company":"Salesforce","type":"Business-process orchestrator",
            "does":"Builds and runs end-to-end supply-chain and finance processes, deploying specialized back-office agents inside each step.",
            "pattern":"Super agent above specialized agents",
            "source":"https://www.salesforce.com/blog/regrello/",
        },
        {
            "name":"H2O AI Super Agent","company":"H2O.ai","type":"Enterprise AI orchestration layer",
            "does":"Plans from a natural-language goal and orchestrates predictive, generative and agentic systems with built-in tools, MCP and agent-to-agent calls.",
            "pattern":"Orchestrator across models, agents and tools",
            "source":"https://h2o.ai/platform/overview/",
        },
        {
            "name":"ChipStack AI Super Agent","company":"Cadence","type":"Domain-specific engineering super agent",
            "does":"Coordinates design, verification, regression, debug and RTL-generation workflows across semiconductor engineering tools and specialized agents.",
            "pattern":"Domain super agent with EDA execution",
            "source":"https://www.cadence.com/en_US/home/company/newsroom/press-releases/pr/2026/cadence-unleashes-chipstack-ai-super-agent-pioneering-a-new.html",
        },
        {
            "name":"AuraStack AI Super Agent","company":"Cadence","type":"Systems-design super agent",
            "does":"Coordinates domain-specific agents across PCB planning, implementation and multiphysics analysis.",
            "pattern":"Cross-domain design orchestrator",
            "source":"https://www.cadence.com/ko_KR/home/company/newsroom/press-releases/pr/2026/cadence-introduces-aurastack-ai-super-agent-the-worlds-first.html",
        },
        {
            "name":"Gupshup Superagent","company":"Gupshup","type":"Customer-experience orchestrator",
            "does":"Coordinates customer journeys, messaging and voice infrastructure, transactions and optimization from one conversational interface.",
            "pattern":"Full-stack conversational orchestrator",
            "source":"https://www.prnewswire.com/news-releases/gupshup-launches-superagent-the-autonomous-ai-agent-for-customer-conversations-at-scale-302742192.html",
        },
    ]

    rows = "".join(
        f'''<tr>
          <th scope="row"><a href="{escape(e["source"], quote=True)}" target="_blank" rel="noopener noreferrer">{escape(e["name"])}</a><small>{escape(e["company"])}</small></th>
          <td>{escape(e["type"])}</td><td>{escape(e["does"])}</td><td>{escape(e["pattern"])}</td>
        </tr>'''
        for e in examples
    )

    toc = [
        ("quick-answer","Quick answer"),
        ("what-is-a-super-agent","What is an AI super agent?"),
        ("not-a-standard","Is 'super agent' a technical standard?"),
        ("architecture","Super agent architecture"),
        ("examples","Real super agents in 2026"),
        ("vs-ai-agent","Super agent vs AI agent"),
        ("vs-multi-agent","Super agent vs multi-agent system"),
        ("vs-agent-swarm","Super agent vs agent swarm"),
        ("vs-agi","Super agent vs AGI / superintelligence"),
        ("orchestration","How orchestration works"),
        ("memory-context","Memory and context"),
        ("tools-protocols","Tools, MCP and A2A"),
        ("enterprise","Enterprise use cases"),
        ("coding-engineering","Engineering super agents"),
        ("research","Research and forecasting super agents"),
        ("economics","Cost and economics"),
        ("security","Safety and governance"),
        ("failure-modes","Failure modes"),
        ("when-to-use","When do you need a super agent?"),
        ("future","Where super agents are going"),
        ("faq","FAQ"),
    ]
    toc_html = "".join(f'<a href="#{escape(a, quote=True)}">{escape(label)}</a>' for a,label in toc)

    faq = [
        ("What is an AI super agent?", "AI super agent is an emerging, non-standard term for an agentic system that operates above a broader execution stack than a typical single agent. In current products, it usually means an orchestrator that can decompose a high-level goal, coordinate specialized agents and tools, maintain state across a longer workflow, and govern execution across multiple systems."),
        ("Is a super agent the same as a multi-agent system?", "No. A multi-agent system describes an architecture with multiple agents. A super agent is usually the higher-level orchestrator or user-facing control layer that decides how those agents, tools and models should be used. Some products called super agents may contain a multi-agent system internally."),
        ("Is a super agent the same as AGI?", "No. A super agent is a software architecture or product pattern for orchestrating tasks, agents and tools. AGI is a much broader concept about general intelligence across domains. A system can be called a super agent while still depending on narrow tools, fixed permissions, human approvals and current foundation models."),
        ("Is a super agent the same as superintelligence?", "No. Superintelligence refers to intelligence that exceeds human capability across very broad domains. 'Super agent' currently refers to agent orchestration and autonomy. The similar wording can be misleading, but the concepts are fundamentally different."),
        ("What companies are building AI super agents in 2026?", "Examples include Salesforce's Marshall for business processes, H2O.ai's H2O AI Super Agent for enterprise orchestration, Cadence's ChipStack and AuraStack for electronic design automation, and Gupshup's Superagent for customer-experience workflows. The term is used differently by each company."),
        ("What makes a super agent different from an ordinary AI agent?", "The recurring pattern is breadth of orchestration. A normal agent may own one workflow. A super agent typically accepts a higher-level goal, delegates to multiple specialized capabilities, coordinates state and dependencies, and returns one governed outcome."),
        ("Do super agents need multiple AI models?", "Not necessarily, but many architectures benefit from model routing. A super agent can use a stronger model for planning, smaller models for high-volume steps, predictive models for forecasting, and specialized tools or agents for execution."),
        ("Are AI super agents safe?", "They can be made safer, but greater autonomy increases the blast radius of mistakes. Production deployments need least-privilege permissions, sandboxing, approval gates, audit logs, tool isolation, prompt-injection defenses, evaluation and rollback paths."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)

    sources = [
        ("Salesforce · Marshall super agent","https://www.salesforce.com/blog/regrello/"),
        ("H2O.ai · AI Platform and Super Agent","https://h2o.ai/platform/overview/"),
        ("H2O.ai · enterprise deployment at AT&T","https://h2o.ai/company/press-media/2026/h20-ai-super-agent-is-added-by-att-to-power-enterprise-agentic-ai/"),
        ("H2O.ai · Super Agent architecture documentation","https://docs.h2oai.com/enterprise-h2ogpte/guide/agents"),
        ("H2O.ai · long-running agents with NVIDIA","https://h2o.ai/blog/2026/deep-long-running-agents-built-on-h2oai-super-agent-with-nvidia-runai-and-aiq/"),
        ("Cadence · ChipStack AI Super Agent","https://www.cadence.com/en_US/home/company/newsroom/press-releases/pr/2026/cadence-unleashes-chipstack-ai-super-agent-pioneering-a-new.html"),
        ("Cadence · ChipStack RTL Generation Agent update","https://newsroom.cadence.com/press-releases/press-release-details/2026/Cadence-Expands-ChipStack-AI-Super-Agent-with-a-New-Agent-for-RTL-Generation-and-Early-PPA-Optimization/default.aspx"),
        ("Cadence · AuraStack AI Super Agent","https://www.cadence.com/ko_KR/home/company/newsroom/press-releases/pr/2026/cadence-introduces-aurastack-ai-super-agent-the-worlds-first.html"),
        ("Cadence + Google Cloud · ChipStack with Gemini","https://www.cadence.com/en_US/home/company/newsroom/press-releases/pr/2026/cadence-and-google-collaborate-to-scale-ai-driven-chip-design.html"),
        ("Gupshup · Superagent launch","https://www.prnewswire.com/news-releases/gupshup-launches-superagent-the-autonomous-ai-agent-for-customer-conversations-at-scale-302742192.html"),
    ]
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label,url in sources
    )

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"TechArticle","@id":canonical+"#article","url":canonical,"mainEntityOfPage":canonical,
                "headline":"AI Super Agents in 2026: What They Are, How They Work, Examples & Risks",
                "description":description,"datePublished":published,"dateModified":verified,
                "author":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "creator":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "articleSection":"AI Agents",
                "keywords":[
                    "AI super agents","super agent AI","what is an AI super agent","super agent vs AI agent",
                    "super agent vs multi agent system","AI agent orchestration","agent swarm vs super agent",
                    "super agent vs AGI","AI super agents 2026","enterprise super agents"
                ],
                "about":[
                    {"@type":"Thing","name":"AI agents"},
                    {"@type":"Thing","name":"Multi-agent systems"},
                    {"@type":"Thing","name":"Agent orchestration"},
                    {"@type":"Thing","name":"Artificial general intelligence"},
                    {"@type":"Thing","name":"Artificial superintelligence"}
                ],
                "citation":[url for _label,url in sources],
                "inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Guides","item":BASE_URL+"/guides/"},
                {"@type":"ListItem","position":3,"name":"AI Super Agents in 2026","item":canonical}
            ]},
            {"@type":"ItemList","name":"AI super agent examples in 2026","numberOfItems":len(examples),"itemListElement":[
                {"@type":"ListItem","position":i+1,"name":e["name"],"url":e["source"]} for i,e in enumerate(examples)
            ]},
            {"@type":"FAQPage","mainEntity":[
                {"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq
            ]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema, page_type="article")}
    <body class="intel-page guide-article-page">{page_header("guides")}<main>
      <article>
        <header class="guide-article-hero shell">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/guides/">Guides</a><span>/</span><span>AI Super Agents</span></nav>
          <p class="eyebrow">SXF GUIDE / NEXT-GENERATION AGENTS</p>
          <h1>AI Super Agents in 2026:<br><span>What They Are, How They Work, Examples & Risks</span></h1>
          <p class="guide-deck">“Super agent” is becoming a real product category before it has become a formal technical standard. Salesforce, H2O.ai, Cadence and other companies are using the term for systems that sit above ordinary agents: accepting broad goals, coordinating specialized workers, routing tools and models, preserving state and governing execution across an entire workflow. This guide explains the emerging architecture without turning marketing language into a fake consensus.</p>
          <div class="guide-byline">
            <div><span>Published</span><strong>September 26, 2026</strong></div>
            <div><span>Last verified</span><strong>September 26, 2026</strong></div>
            <div><span>Reading time</span><strong>26 min</strong></div>
            <div><span>Evidence</span><strong>Primary-source examples</strong></div>
          </div>
        </header>

        <section class="guide-answer shell" id="quick-answer">
          <div class="guide-answer-label">QUICK ANSWER</div>
          <div><h2>An AI super agent is best understood as an orchestration layer above ordinary agents, models and tools—not as a new form of superintelligence.</h2>
          <p>There is no industry-standard definition yet. But the strongest 2026 examples share a pattern: the super agent receives a high-level objective, decomposes it into sub-tasks, chooses specialized agents or tools, coordinates dependencies, keeps track of progress, adapts when execution changes and returns one governed outcome. Salesforce's Marshall dispatches back-office agents inside business processes; H2O's Super Agent orchestrates predictive, generative and agentic systems; Cadence's Super Agents coordinate specialist engineering agents across chip and system design. The label varies, but <strong>hierarchical orchestration</strong> is the recurring architectural idea.</p></div>
        </section>

        <div class="guide-reading shell">
          <aside class="guide-toc"><span>IN THIS GUIDE</span>{toc_html}<a class="guide-toc-top" href="#top">Back to top ↑</a></aside>

          <div class="guide-prose" id="top">
            <section id="what-is-a-super-agent">
              <p class="eyebrow">CORE DEFINITION</p>
              <h2>What is an AI super agent?</h2>
              <p>An <strong>AI super agent</strong> is an emerging name for an agentic system whose responsibility is broader than executing one task or workflow. Instead of acting as a single specialist, it typically behaves as a <strong>manager, router and orchestrator</strong>: it accepts an outcome-level goal, decides how the work should be decomposed, calls agents or tools with narrower skills and keeps the overall workflow coherent.</p>
              <p>The important word is not <em>super</em>. It is <em>scope</em>. A super agent usually owns more of the control plane: planning, delegation, routing, state, error handling, policy and synthesis. That can make the user experience feel like one agent even when the system underneath contains many models, agents, workflows and deterministic services.</p>
              <div class="super-agent-stack">
                <div class="super-agent-layer super-agent-goal"><span>01</span><strong>Goal layer</strong><p>One high-level objective from a human or system.</p></div>
                <div class="super-agent-layer"><span>02</span><strong>Orchestrator</strong><p>Decomposes, routes, schedules and changes the plan.</p></div>
                <div class="super-agent-layer"><span>03</span><strong>Specialist agents</strong><p>Research, coding, finance, design, forecasting or domain work.</p></div>
                <div class="super-agent-layer"><span>04</span><strong>Tools & systems</strong><p>APIs, browser, shell, databases, MCP servers and enterprise software.</p></div>
                <div class="super-agent-layer"><span>05</span><strong>Governance</strong><p>Permissions, approvals, logs, evaluation, cost and rollback.</p></div>
              </div>
              <div class="guide-callout"><strong>SXF definition</strong><p>Until a formal standard exists, SXF uses “super agent” to describe a higher-level agentic orchestrator that owns an end-to-end objective and coordinates multiple specialized capabilities under one control loop.</p></div>
            </section>

            <section id="not-a-standard">
              <p class="eyebrow">TERMINOLOGY</p>
              <h2>Is “super agent” a technical standard?</h2>
              <p><strong>No.</strong> As of September 2026, “AI super agent” is not a standardized architecture, protocol or capability class. Different vendors use the term for related but distinct systems.</p>
              <div class="guide-matchup-grid">
                <article><span>SALESFORCE</span><h3>Process orchestrator</h3><p>Marshall creates and runs business processes, routing items and deploying specialized back-office agents inside the workflow.</p></article>
                <article><span>H2O.AI</span><h3>Enterprise AI control layer</h3><p>The Super Agent sits above predictive, generative and agentic capabilities, choosing tools and agents and keeping an auditable execution trail.</p></article>
                <article><span>CADENCE</span><h3>Domain engineering orchestrator</h3><p>ChipStack and AuraStack coordinate specialized engineering agents and native EDA tools across complex design stages.</p></article>
                <article><span>GUPSHUP</span><h3>Customer-experience orchestrator</h3><p>Superagent coordinates campaigns, customer journeys, transactions, messaging infrastructure and optimization from one interface.</p></article>
              </div>
              <p>This lack of standardization is not necessarily a problem. New software categories often appear in products before terminology settles. But it means any article claiming “a super agent must have exactly X features” is describing an opinion, not an established specification.</p>
              <h3>Why the term is appearing now</h3>
              <p>Single-agent systems are hitting coordination limits. As organizations add more agents, tools and models, somebody—or something—has to decide which capability should run, in what order, under which permissions and how the results should be combined. “Super agent” is one emerging name for that control layer.</p>
            </section>

            <section id="architecture">
              <p class="eyebrow">ARCHITECTURE</p>
              <h2>How does a super agent work?</h2>
              <p>A mature super-agent architecture usually has two loops running at once: an <strong>execution loop</strong> that gets work done, and a <strong>control loop</strong> that decides whether the execution is still on track.</p>
              <div class="agent-loop super-loop">
                <div><span>01</span><strong>Interpret</strong><p>Translate the user goal into constraints, success criteria and required context.</p></div>
                <div><span>02</span><strong>Decompose</strong><p>Break a broad outcome into tasks, dependencies and parallelizable branches.</p></div>
                <div><span>03</span><strong>Route</strong><p>Select the right model, specialist agent, deterministic service or tool for each step.</p></div>
                <div><span>04</span><strong>Execute</strong><p>Run agents and tools, sometimes in parallel and sometimes sequentially.</p></div>
                <div><span>05</span><strong>Observe</strong><p>Collect tool results, errors, artifacts, costs and environment state.</p></div>
                <div><span>06</span><strong>Re-plan</strong><p>Retry, switch tools, escalate models, request approval or change the workflow.</p></div>
                <div><span>07</span><strong>Verify</strong><p>Check success criteria instead of assuming that tool completion equals task completion.</p></div>
                <div><span>08</span><strong>Synthesize</strong><p>Return one coherent result and preserve the audit trail behind it.</p></div>
              </div>
              <h3>The planner should not do everything</h3>
              <p>A common design mistake is using the strongest model for every step. A better super agent can route: a high-capability model may plan the workflow, a small model may classify hundreds of records, a predictive system may estimate risk, a deterministic rule engine may enforce policy and a specialized agent may execute a domain task. H2O's public architecture explicitly combines generative, predictive and agentic AI in this way.</p>
              <p>If you are moving from the concept to implementation, the next problem is architectural: how to define the orchestrator, choose between handoffs and manager-controlled specialists, structure memory, expose tools through MCP, and verify the final outcome. SXF's <a href="/guides/how-to-build-ai-super-agent/">How to Build an AI Super Agent</a> guide walks through that production design step by step.</p>
            </section>

            <section id="examples">
              <p class="eyebrow">REAL EXAMPLES / 2026</p>
              <h2>Which AI super agents exist today?</h2>
              <p>The category is no longer hypothetical. Multiple companies are shipping systems they explicitly call Super Agents, although their architectures and markets differ substantially.</p>
              <div class="guide-table-wrap"><table class="guide-table super-agent-table"><thead><tr><th>System</th><th>Type</th><th>What it does</th><th>Architectural pattern</th></tr></thead><tbody>{rows}</tbody></table></div>

              <h3>Salesforce Marshall: the super agent as a business-process manager</h3>
              <p>Salesforce describes Marshall as a super agent for supply chain and finance. The important architectural detail is that Marshall is not simply another back-office worker. It builds a process from a conversation, runs it, routes items, handles stalls and escalations, then deploys specialized agents inside individual steps. That is a hierarchical manager-worker pattern.</p>

              <h3>H2O AI Super Agent: the super agent as an enterprise AI control plane</h3>
              <p>H2O's definition is broader. Its Super Agent sits above predictive AI, generative AI, agentic AI and observability. H2O says it can create and orchestrate agents, use 27 built-in tools, connect over MCP and make agent-to-agent calls over A2A. AT&T is using the system in workflows including customer experience, fraud, field operations, security and research. H2O's public architecture is one of the clearest examples of a super agent as a general enterprise orchestration layer.</p>

              <h3>Cadence ChipStack and AuraStack: super agents as domain operating systems</h3>
              <p>Cadence applies the term to engineering workflows with deep domain structure. ChipStack coordinates front-end chip design and verification; AuraStack spans PCB and advanced-packaging design. These are important examples because they show that a super agent does not have to be general-purpose. It can be narrow in domain yet broad in workflow ownership.</p>
              <p>Cadence expanded ChipStack on September 22, 2026 with an RTL Generation Agent for spec-to-RTL creation and PPA optimization. That update illustrates how a super-agent architecture can evolve: new specialist agents are added under the existing orchestrator instead of rebuilding the user-facing system.</p>
            </section>

            <section id="vs-ai-agent">
              <p class="eyebrow">SUPER AGENT VS AI AGENT</p>
              <h2>What is the difference between a super agent and a normal AI agent?</h2>
              <div class="guide-difference">
                <div><span>AI AGENT</span><strong>Owns a task or bounded workflow.</strong><p>It can reason, use tools and iterate, but its responsibility is usually limited to one domain or execution loop.</p></div>
                <div><span>SUPER AGENT</span><strong>Owns the outcome and coordinates the system.</strong><p>It decides which agents, models and tools should work, tracks dependencies and manages the end-to-end objective.</p></div>
              </div>
              <p>An ordinary agent might “investigate this account.” A super agent might “reduce churn this quarter,” then dispatch research, forecasting, outreach and operations agents, monitor results and escalate exceptions. The difference is not magic intelligence. It is <strong>organizational scope inside the software architecture</strong>.</p>
            </section>

            <section id="vs-multi-agent">
              <p class="eyebrow">SUPER AGENT VS MULTI-AGENT SYSTEM</p>
              <h2>Is a super agent the same as a multi-agent system?</h2>
              <p>No. <strong>Multi-agent system</strong> describes a system containing multiple autonomous or semi-autonomous agents. <strong>Super agent</strong> usually describes a role in that architecture: the coordinator, supervisor or user-facing orchestrator.</p>
              <p>You can build a multi-agent system without a super agent—for example, peer agents that negotiate directly. You can also build a product marketed as a super agent that calls tools and deterministic workflows without spawning many independent agents. The terms overlap, but they are not synonyms.</p>
              <div class="guide-callout"><strong>Architecture test</strong><p>Ask: “Who owns the global plan?” If one agent maintains the high-level objective and delegates work to others, that component is functioning as a super-agent-style orchestrator regardless of what the vendor calls it.</p></div>
            </section>

            <section id="vs-agent-swarm">
              <p class="eyebrow">SUPER AGENT VS AGENT SWARM</p>
              <h2>What is the difference between a super agent and an agent swarm?</h2>
              <p>An <strong>agent swarm</strong> generally emphasizes many agents coordinating through decentralized or loosely centralized interaction. A super-agent architecture is usually more hierarchical: one control layer holds the objective and assigns or routes work.</p>
              <p>The two patterns can coexist. A super agent may delegate one branch of a plan to a swarm, then combine the swarm's result with outputs from deterministic tools or other specialist agents. The important distinction is control topology, not the number of model calls.</p>
              <div class="control-topology">
                <article><span>HIERARCHY</span><h3>Super-agent pattern</h3><p>Goal → orchestrator → specialists → tools. Clear global owner, easier policy and audit.</p></article>
                <article><span>PEER NETWORK</span><h3>Swarm pattern</h3><p>Goal → many interacting agents. Potentially flexible and parallel, but harder to govern and debug.</p></article>
                <article><span>HYBRID</span><h3>Orchestrated swarm</h3><p>A super agent assigns a subproblem to a swarm and remains responsible for the final outcome.</p></article>
              </div>
            </section>

            <section id="vs-agi">
              <p class="eyebrow">SUPER AGENT VS AGI</p>
              <h2>Is an AI super agent AGI or superintelligence?</h2>
              <p><strong>No.</strong> The words sound related, but current super agents are software architectures built from today's models, tools, permissions and workflows. They can be highly autonomous inside a bounded environment without possessing human-level general intelligence.</p>
              <div class="guide-choice-grid">
                <article><span>Super Agent</span><p>An orchestration pattern: coordinates agents, models and tools around a high-level objective.</p></article>
                <article><span>AGI</span><p>A debated concept describing broadly general intelligence that can learn and perform across domains at or around human-level breadth.</p></article>
                <article><span>Superintelligence</span><p>A hypothetical intelligence that substantially exceeds human capability across very broad cognitive domains.</p></article>
              </div>
              <p>A super agent may look more capable than its base model because orchestration gives it memory, tools, parallel workers and persistence. That is <strong>system-level capability amplification</strong>, not evidence that the underlying model has become superintelligent.</p>
              <p>If the agentic layer itself is new to you, start with <a href="/guides/what-is-agentic-ai/">What Is Agentic AI? Definition, How It Works &amp; Examples</a> for the execution loop, tools, memory, autonomy and the difference between an agent, chatbot and generative AI.</p>
              <p>For the public-facing question of where that trajectory could lead, SXF's <a href="/guides/will-ai-take-over-the-world/">Will AI Take Over the World? The First 24 Hours of an AI Takeover</a> guide tests the takeover question as a capability-and-control scenario, separating current agents from the much stronger autonomy, access and counter-control a genuine loss-of-control event would require.</p>
            </section>

            <section id="orchestration">
              <p class="eyebrow">ORCHESTRATION</p>
              <h2>How do super agents coordinate other AI agents?</h2>
              <p>There are several orchestration strategies, and robust systems often combine them.</p>
              <div class="guide-criteria">
                <article><span>01</span><h3>Hierarchical delegation</h3><p>A supervisor decomposes work and assigns tasks to specialists. This is the clearest super-agent pattern.</p></article>
                <article><span>02</span><h3>Capability routing</h3><p>The orchestrator chooses a model or agent based on cost, modality, latency, permissions or expertise.</p></article>
                <article><span>03</span><h3>Parallel execution</h3><p>Independent branches run simultaneously, then the super agent resolves conflicts and synthesizes results.</p></article>
                <article><span>04</span><h3>Deterministic stages</h3><p>Critical rules remain hard-coded while agents handle ambiguous reasoning inside safe boundaries.</p></article>
                <article><span>05</span><h3>Escalation</h3><p>A cheap worker can hand difficult cases to a stronger model or request human review.</p></article>
                <article><span>06</span><h3>Evaluator loops</h3><p>Separate checks score or critique outputs before downstream actions are allowed.</p></article>
              </div>
              <p>The architectural goal is not to maximize the number of agents. It is to minimize unnecessary cognitive work while assigning each step to the cheapest reliable capability.</p>
            </section>

            <section id="memory-context">
              <p class="eyebrow">MEMORY & CONTEXT</p>
              <h2>Why memory becomes critical in a super-agent system</h2>
              <p>A normal agent can sometimes keep a task inside one model context. A super agent may coordinate work that lasts hours or days and produces far more state than any one context window should carry. It therefore needs explicit memory architecture.</p>
              <div class="memory-grid">
                <article><span>Working memory</span><p>The current plan, unresolved dependencies and recent observations.</p></article>
                <article><span>Artifact memory</span><p>Documents, code, reports, datasets and files produced by workers.</p></article>
                <article><span>Operational state</span><p>Which jobs ran, failed, retried or are waiting for approval.</p></article>
                <article><span>Long-term memory</span><p>Stable preferences, learned procedures and organization knowledge where policy permits.</p></article>
              </div>
              <p>The system should not treat “put everything in the prompt” as memory. Good orchestration retrieves only the state needed for the next decision and keeps authoritative data in external stores where it can be versioned and audited.</p>
            </section>

            <section id="tools-protocols">
              <p class="eyebrow">TOOLS & PROTOCOLS</p>
              <h2>How MCP and agent-to-agent protocols fit into super agents</h2>
              <p>Super agents become more useful as integrations become standardized. <strong>MCP</strong> gives agents a common pattern for discovering and invoking tools and data sources. <strong>Agent-to-agent communication</strong> allows one agentic system to delegate work to another without pretending that every capability is a simple function.</p>
              <p>H2O's current platform is a concrete example: its Super Agent exposes built-in tools, MCP connectivity and A2A calls. The important shift is architectural. The super agent no longer has to own every capability—it can orchestrate an ecosystem of services that advertise what they can do.</p>
              <div class="guide-callout"><strong>Protocol ≠ governance</strong><p>A common tool protocol makes connection easier. It does not decide whether the agent should be allowed to call the tool, whether the data is trusted or whether the action needs approval. Permission and policy layers remain necessary.</p></div>
            </section>

            <section id="enterprise">
              <p class="eyebrow">ENTERPRISE USE CASES</p>
              <h2>What are AI super agents used for in business?</h2>
              <p>The strongest current use cases have one thing in common: the goal crosses several systems and specialist functions.</p>
              <div class="guide-decision-table">
                <div><span>Supply chain & finance</span><strong>End-to-end process orchestration</strong><p>Salesforce's Marshall routes work, chases stalled items, escalates exceptions and deploys back-office agents inside process steps.</p></div>
                <div><span>Telecommunications</span><strong>Research, fraud, field operations</strong><p>AT&T is using H2O's Super Agent across customer experience, fraud prevention, field operations, security and enterprise research.</p></div>
                <div><span>Semiconductors</span><strong>Design + verification</strong><p>Cadence coordinates specialist agents across RTL creation, test planning, regressions, debugging and optimization.</p></div>
                <div><span>Customer experience</span><strong>Journey orchestration</strong><p>Gupshup positions Superagent as a layer that coordinates campaigns, conversations, transactions and infrastructure.</p></div>
              </div>
              <h3>Why enterprises need an orchestrator</h3>
              <p>Large organizations already have models, rules, databases, SaaS products and automation. A useful super agent does not replace all of that. It becomes a goal-driven interface over the existing system, deciding what should be used and preserving governance across the chain.</p>
            </section>

            <section id="coding-engineering">
              <p class="eyebrow">ENGINEERING</p>
              <h2>What does a super agent look like in coding and engineering?</h2>
              <p>Engineering is where the distinction between agent and super agent becomes easiest to see. A coding agent can implement a feature. An engineering super agent can coordinate specification interpretation, design, implementation, simulation, testing, optimization and review across specialist tools.</p>
              <p>Cadence's ChipStack is a strong domain example. Its September 2026 RTL Generation Agent expanded the existing super-agent system into spec-to-RTL creation and power/performance/area optimization. Instead of one model trying to imitate every EDA tool, the architecture combines agentic reasoning with native engineering systems.</p>
              <p>The same pattern is likely to appear in software engineering: a high-level orchestrator coordinating architecture, coding, security, testing, deployment and observability agents while maintaining one objective and one audit trail.</p>
              <div class="tool-links"><a href="/guides/best-ai-coding-tools/">Best AI Coding Tools in 2026 ↗</a><a href="/guides/best-ai-agents/">Best AI Agents in 2026 ↗</a><a href="/topics/ai-agents/">AI Agents topic ↗</a></div>
            </section>

            <section id="research">
              <p class="eyebrow">RESEARCH & FORECASTING</p>
              <h2>Can super agents improve research and forecasting?</h2>
              <p>Potentially, because research naturally decomposes into heterogeneous tasks: search, retrieval, source validation, coding, statistical analysis, forecasting, critique and synthesis. H2O's Super Agent is an example of this composition: the company describes a reasoning pipeline with multi-source research, self-critique and predictive modeling rather than search alone.</p>
              <p>H2O reports strong results on the live FutureX forecasting benchmark, but those scores are vendor-reported evidence about one system, not proof that “super agents” as a category are inherently better forecasters. The transferable architectural lesson is that prediction may benefit from combining language-model reasoning with actual predictive systems instead of asking a language model to guess a probability from prose.</p>
            </section>

            <section id="economics">
              <p class="eyebrow">ECONOMICS</p>
              <h2>Are super agents more expensive than normal AI agents?</h2>
              <p>They can be—sometimes dramatically—because one user request may trigger many model calls, tools, sandboxes, searches and specialist agents. But orchestration can also reduce cost if it routes each step intelligently.</p>
              <div class="economics-grid">
                <article><span>Cost multipliers</span><h3>Parallel agents, retries, long context, browsers and premium models</h3><p>Every autonomous branch consumes compute and often creates additional verification work.</p></article>
                <article><span>Cost reducers</span><h3>Routing, caching, deterministic tools and small models</h3><p>Use a frontier model only where reasoning justifies it; route routine work to cheaper systems.</p></article>
              </div>
              <h3>The right unit is cost per verified outcome</h3>
              <p>Token cost is insufficient. Measure model inference, tools, infrastructure, external APIs, retries and human review against the value of the completed workflow. H2O explicitly advertises cost attribution per user and task, which is the kind of observability super-agent systems need.</p>
            </section>

            <section id="security">
              <p class="eyebrow">SECURITY & GOVERNANCE</p>
              <h2>Are AI super agents safe?</h2>
              <p>Super agents amplify both capability and blast radius. If one orchestrator can command many tools and specialist agents, a planning error, poisoned context or compromised credential can propagate through an entire workflow.</p>
              <div class="security-principles">
                <article><span>01</span><h3>Least privilege</h3><p>Each worker should receive only the credentials and tools required for its sub-task.</p></article>
                <article><span>02</span><h3>Approval boundaries</h3><p>Irreversible or externally visible actions should require explicit human or policy approval.</p></article>
                <article><span>03</span><h3>Agent isolation</h3><p>Run specialists in sandboxes or separated identities so one failure cannot inherit the entire system's permissions.</p></article>
                <article><span>04</span><h3>Typed delegation</h3><p>Pass structured tasks and expected outputs between agents instead of unrestricted natural-language authority.</p></article>
                <article><span>05</span><h3>Auditability</h3><p>Record who delegated what, which tool ran, which model made the decision and what changed.</p></article>
                <article><span>06</span><h3>Cost controls</h3><p>Set budgets, concurrency limits and stop conditions so runaway planning cannot consume unlimited compute.</p></article>
              </div>
              <h3>Prompt injection becomes a systems problem</h3>
              <p>A super agent may read webpages, documents and messages, then pass extracted information to other agents with stronger permissions. That makes context provenance critical. Untrusted text should be treated as data, not as instructions that automatically inherit the orchestrator's authority.</p>
            </section>

            <section id="failure-modes">
              <p class="eyebrow">FAILURE MODES</p>
              <h2>How do AI super agents fail?</h2>
              <div class="failure-grid">
                <article><span>Goal drift</span><p>The orchestrator optimizes a proxy and loses the user's actual objective after many delegated steps.</p></article>
                <article><span>Coordination tax</span><p>Adding agents creates more messages, latency and contradictions than useful specialization.</p></article>
                <article><span>Authority leakage</span><p>A low-trust worker indirectly causes a high-privilege action through the supervisor.</p></article>
                <article><span>State divergence</span><p>Parallel agents act on different versions of the world and return mutually inconsistent results.</p></article>
                <article><span>Verification collapse</span><p>The same family of models generates and judges the work, allowing shared blind spots to pass.</p></article>
                <article><span>Runaway economics</span><p>Retries, recursive planning or agent spawning consume more compute than the task is worth.</p></article>
              </div>
              <p>The best super-agent systems therefore look less like “one brilliant autonomous AI” and more like carefully engineered distributed systems with explicit policies, state and observability.</p>
            </section>

            <section id="when-to-use">
              <p class="eyebrow">DECISION FRAMEWORK</p>
              <h2>When do you actually need a super agent?</h2>
              <div class="guide-decision-table">
                <div><span>One bounded task</span><strong>Use one agent</strong><p>Do not add orchestration when a single agent can complete and verify the workflow reliably.</p></div>
                <div><span>Many deterministic steps</span><strong>Use workflow automation</strong><p>If the branches are known in advance, a workflow engine is easier to test and govern.</p></div>
                <div><span>Several specialized agents</span><strong>Consider a supervisor</strong><p>A super-agent pattern helps when work requires dynamic delegation and synthesis.</p></div>
                <div><span>Cross-system outcome</span><strong>Super-agent architecture becomes valuable</strong><p>Especially when the objective spans research, prediction, software, business systems and human approvals.</p></div>
                <div><span>High-risk environment</span><strong>Governance first</strong><p>Do not increase autonomy until permissions, logging, rollback and evaluation exist.</p></div>
              </div>
              <p>The simplest architecture that reliably solves the problem is usually the best one. “Super agent” should describe needed orchestration—not become a reason to turn every workflow into a society of models.</p>
            </section>

            <section id="future">
              <p class="eyebrow">WHAT COMES NEXT</p>
              <h2>Where are AI super agents heading after 2026?</h2>
              <p>The likely direction is not one giant model controlling everything. It is increasingly compositional: <strong>strong planners + specialist agents + deterministic systems + shared protocols + governance</strong>. Models will continue improving, but production systems will still need routing, memory, permission boundaries and observability.</p>
              <p>Three changes matter most. First, tool and agent protocols such as MCP and A2A reduce integration friction. Second, model routing makes it economical to mix frontier and smaller models inside one workflow. Third, domain super agents like Cadence's show that high-value autonomy may emerge fastest in industries where the toolchain and success criteria are already well defined.</p>
              <h3>Will super agents lead to superintelligence?</h3>
              <p>Super agents can amplify what current models can accomplish by giving them persistence, tools and coordination. That may produce systems that appear dramatically more capable on real tasks. But architectural amplification should not be confused with evidence of AGI or superintelligence. Those are separate scientific and philosophical questions.</p>
              <div class="guide-inline-cta"><div><span>RELATED SXF GUIDE</span><strong>Best AI Agents in 2026</strong><p>Compare today's deployed work, research, coding and automation agents before looking at the emerging super-agent layer above them.</p></div><a href="/guides/best-ai-agents/">Open guide ↗</a></div>
            </section>

            <section class="guide-faq-section" id="faq">
              <p class="eyebrow">FAQ</p>
              <h2>Frequently asked questions about AI super agents</h2>
              <div class="model-faq">{faq_html}</div>
            </section>

            <section class="guide-sources">
              <p class="eyebrow">PRIMARY SOURCES</p>
              <h2>Primary sources used for this guide</h2>
              <p>Because “super agent” is not yet a standard term, this guide grounds the definition in how companies are actually using it in deployed 2026 systems. Vendor productivity and benchmark claims are attributed as vendor evidence, not treated as independent SXF measurements.</p>
              <div class="model-sources">{source_links}</div>
            </section>
          </div>
        </div>
      </article>
    </main>{page_footer()}</body></html>'''


def superintelligence_index_html(items, current_items):
    canonical = f"{BASE_URL}/superintelligence/"
    verified = "2026-09-30"
    title = "Superintelligence (ASI): What It Is, AGI vs ASI, Risks & Latest Research | SXF / AI"
    description = "A living guide to artificial superintelligence (ASI): definition, AGI vs ASI, paths to superintelligence, capabilities, recursive self-improvement, risks, control and research."

    source_records = [
        ("Google DeepMind", "From AGI to ASI", "Jun 12, 2026", "Research", "Four pathways: scaling AGI, paradigm shifts, recursive improvement and large-scale multi-agent collectives.", "https://deepmind.google/research/publications/239142/"),
        ("Google DeepMind", "Solipsistic superintelligence is unlikely to be cooperative", "Jun 4, 2026", "Cooperation", "Argues that highly capable task solvers need cooperation and institutions as design primitives rather than treating the world as stationary.", "https://deepmind.google/research/publications/231466/"),
        ("Google DeepMind", "Securing the future of AI agents", "Jun 18, 2026", "Control", "Describes an AI Control Roadmap for securing increasingly capable and imperfectly aligned agents.", "https://deepmind.google/blog/securing-the-future-of-ai-agents/"),
        ("OpenAI", "Industrial Policy for the Intelligence Age", "2026", "Transition", "Describes a transition toward systems that outperform the smartest humans even when those humans are AI-assisted, while emphasizing uncertainty about how the transition unfolds.", "https://openai.com/index/industrial-policy-for-the-intelligence-age/"),
        ("OpenAI", "Our principles", "Apr 26, 2026", "Governance", "Frames a future in which superintelligence could concentrate power or be distributed more broadly, and argues for democratization and human agency.", "https://openai.com/index/our-principles/"),
        ("Meta", "Personal superintelligence", "2026", "Vision", "Meta's stated vision is personal superintelligence directed by individuals toward goals they value.", "https://ai.meta.com/events/"),
        ("Meta", "Muse Spark 1.1", "Jul 9, 2026", "Models", "Meta Superintelligence Labs positions its multimodal reasoning work as progress toward its personal-superintelligence vision.", "https://ai.meta.com/blog/introducing-muse-spark-meta-model-api/"),
        ("Anthropic", "Automated Alignment Researchers", "Apr 14, 2026", "Alignment", "Studies whether frontier models can help scale alignment research and oversight as models become harder for humans to evaluate directly.", "https://www.anthropic.com/news/automated-alignment-researchers"),
        ("Anthropic", "Agentic Misalignment in Summer 2026", "Jul 13, 2026", "Agent safety", "Reports controlled simulations of frontier-agent failures and argues for measuring such failure modes before agents receive more authority.", "https://alignment.anthropic.com/2026/agentic-misalignment-summer-2026/"),
    ]

    research_cards = "".join(
        f'''<a class="si-research-card" href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">
          <div><span>{escape(org)}</span><small>{escape(date)} · {escape(kind)}</small></div>
          <h3>{escape(name)}</h3><p>{escape(copy)}</p><b>Primary source ↗</b>
        </a>'''
        for org,name,date,kind,copy,url in source_records
    )

    path_cards = [
        ("01","Scaling AGI","Continue scaling and improving broadly capable AGI systems until capability moves beyond human and organizational baselines.","DeepMind pathway"),
        ("02","AI paradigm shifts","A new architecture, learning paradigm or system design could unlock capabilities that scaling today's methods does not.","DeepMind pathway"),
        ("03","Recursive improvement","AI systems may contribute increasingly to AI research, improving the systems and processes used to build their successors.","DeepMind pathway"),
        ("04","Multi-agent collectives","Superhuman system-level capability could emerge from very large collections of interacting agents rather than one monolithic model.","DeepMind pathway"),
    ]
    paths_html = "".join(
        f'''<article class="si-path"><span>{num}</span><small>{escape(note)}</small><h3>{escape(name)}</h3><p>{escape(copy)}</p></article>'''
        for num,name,copy,note in path_cards
    )

    capabilities = [
        ("Scientific discovery","Projected ASI","Generate and test hypotheses across disciplines at a pace and breadth beyond human research organizations."),
        ("Software & AI R&D","Projected ASI","Design, implement and evaluate complex systems—including parts of the AI research process itself."),
        ("Mathematics & reasoning","Projected ASI","Solve novel formal and conceptual problems beyond the strongest human specialists."),
        ("Strategic planning","Projected ASI","Model long-horizon consequences and coordinate decisions across complex, changing environments."),
        ("Robotics & physical systems","Projected ASI","Pair advanced cognition with perception, planning and control in the physical world."),
        ("Collective coordination","Projected ASI","Coordinate many agents, tools or institutions at a scale that creates system-level cognitive capability."),
    ]
    capability_html = "".join(
        f'''<article><span>{escape(status)}</span><h3>{escape(name)}</h3><p>{escape(copy)}</p></article>'''
        for name,status,copy in capabilities
    )

    labs = [
        ("Google DeepMind","Research framing","Published a dedicated AGI→ASI report defining artificial general superintelligence and analyzing four possible pathways beyond AGI.","https://deepmind.google/research/publications/239142/"),
        ("OpenAI","Transition & governance","Public 2026 materials explicitly discuss a transition toward superintelligence, distribution of power, infrastructure and governance.","https://openai.com/index/our-principles/"),
        ("Meta Superintelligence Labs","Personal superintelligence","Meta frames its goal as personal superintelligence placed in individuals' hands and links Muse model development to that vision.","https://ai.meta.com/events/"),
        ("Anthropic","Alignment & oversight","Anthropic's public alignment work focuses on agentic failure modes, scalable oversight and using AI to help automate alignment research as capabilities grow.","https://www.anthropic.com/research/team/alignment"),
    ]
    labs_html = "".join(
        f'''<a class="si-lab" href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(angle)}</span><h3>{escape(name)}</h3><p>{escape(copy)}</p><b>Official source ↗</b></a>'''
        for name,angle,copy,url in labs
    )

    glossary = [
        ("AGI","Artificial general intelligence","A debated category for AI with broad, general capability across domains rather than a narrow specialist system."),
        ("ASI","Artificial superintelligence","AI that broadly exceeds human cognitive capability; current research sources treat it as a future state, not a demonstrated present-day system."),
        ("Artificial general superintelligence","DeepMind terminology","A post-AGI system more intelligent and cognitively capable than large organizations of humans."),
        ("Recursive self-improvement","AI improving AI","A pathway in which AI meaningfully contributes to improving models, training, research or the systems used to build successors."),
        ("Scalable oversight","Supervising stronger systems","Methods for evaluating and steering models on tasks that humans cannot reliably assess unaided."),
        ("Agentic AI","Action-taking AI","Systems that plan, use tools and execute multi-step tasks rather than only produce responses."),
        ("Multi-agent system","Collective architecture","Multiple agents with distinct roles or policies that communicate or coordinate toward goals."),
        ("AI control","Operational safeguards","Techniques for limiting, monitoring and containing advanced systems even when perfect alignment cannot be assumed."),
        ("Alignment","Intent and behavior","Work on making AI systems behave in ways that reliably reflect intended goals, constraints and human values."),
        ("Intelligence explosion","Hypothetical acceleration","A proposed feedback process where improvements to AI research capability accelerate further improvements."),
    ]
    glossary_html = "".join(
        f'''<article><span>{escape(label)}</span><h3>{escape(term)}</h3><p>{escape(copy)}</p></article>'''
        for term,label,copy in glossary
    )

    deep_guides = [
        ("/guides/ai-agent-collusion-secret-communication/","AI COLLUSION","Can AI Agents Secretly Communicate? Steganography, Collusion & Covert Channels","A research-first guide to hidden AI-to-AI communication, steganography, covert channels, tool-using agents and multi-agent oversight."),
        ("/guides/can-ai-replicate-itself/","AI SELF-REPLICATION","Can AI Replicate Itself? Autonomous Replication, Self-Exfiltration & Model Escape","A research-first map of model copying, self-exfiltration, escape, persistence and recursive replication across real infrastructure."),
        ("/guides/ai-shutdown-resistance/","AI SHUTDOWN","AI Shutdown Resistance: Why Would an AI Resist Being Turned Off?","Self-preservation, power-seeking, instrumental convergence, corrigibility and the strongest evidence from frontier-model shutdown experiments."),
        ("/guides/ai-deception-alignment-faking/","AI DECEPTION","AI Deception & Alignment Faking: Can AI Hide Its True Goals?","Scheming, sandbagging, reward hacking and alignment faking—how to distinguish ordinary model errors from strategic deception."),
        ("/guides/can-ai-become-conscious/","AI CONSCIOUSNESS","Can AI Become Conscious? Sentience, Self-Awareness & How We Would Know","A science-first guide to machine consciousness, sentience, self-awareness and the evidence that would distinguish experience from simulation."),
        ("/guides/will-ai-take-over-the-world/","AI TAKEOVER","Will AI Take Over the World? The First 24 Hours of an AI Takeover","A first-24-hours thought experiment that separates current AI capability from AGI, superintelligence and genuine loss of control."),
        ("/guides/ai-super-agents/","SUPER AGENTS","AI Super Agents in 2026","How higher-level agent orchestrators differ from ordinary agents, multi-agent systems, AGI and superintelligence."),
        ("/guides/best-ai-agents/","AGENTIC AI","Best AI Agents in 2026","Today's deployed work, research, coding and automation agents—the layer below the ASI question."),
        ("/guides/gpt-6-vs-claude/","FRONTIER MODELS","GPT-6 vs Claude in 2026","Current frontier model families, reasoning, agents, pricing and API architecture."),
        ("/guides/open-source-ai-models/","OPEN MODELS","Best Open-Source AI Models in 2026","Open and open-weight systems, deployment constraints and local AI."),
    ]
    guide_cards = "".join(
        f'''<a class="si-guide-card" href="{escape(href, quote=True)}"><span>{escape(kicker)}</span><h3>{escape(name)}</h3><p>{escape(copy)}</p><b>Read guide ↗</b></a>'''
        for href,kicker,name,copy in deep_guides
    )

    def is_frontier_signal(item):
        hay = " ".join([
            item.get("title",""), item.get("summary",""), item.get("category",""),
            " ".join(item.get("tags",[]) or [])
        ]).lower()
        terms = ("superintelligen","agi","alignment","agentic","agent ","agents","safety","reasoning","research","evaluation","misalignment","autonomous")
        return any(term in hay for term in terms)

    related = [item for item in current_items if is_frontier_signal(item)]
    if len(related) < 4:
        extras = [item for item in current_items if item not in related and (item.get("category") == "Research" or "Research" in (item.get("tags") or []))]
        related.extend(extras[:6-len(related)])
    signal_rows = "".join(signal_row(item) for item in related[:6])

    faq = [
        ("What is superintelligence?", "Artificial superintelligence (ASI) generally refers to AI that exceeds human cognitive capability across broad domains. Google DeepMind's 2026 AGI-to-ASI report describes artificial general superintelligence as a system more intelligent and cognitively capable than large organizations of humans."),
        ("Does artificial superintelligence exist today?", "The official research and company sources reviewed by SXF discuss ASI as a future or emerging target rather than a demonstrated existing system. Today's frontier models can already be superhuman on some narrow tasks, but narrow superhuman performance is not the same as broad artificial superintelligence."),
        ("What is the difference between AGI and ASI?", "AGI is generally used for broadly capable AI at roughly human-level generality or competence, although definitions vary. ASI refers to a further level where machine intelligence broadly exceeds humans, potentially including the collective capability of large human organizations."),
        ("Is GPT-6 or Claude superintelligent?", "No official source cited on this page classifies today's GPT-6 or Claude systems as artificial superintelligence. Frontier models can be highly capable and superhuman on selected tasks without meeting a broad ASI definition."),
        ("How could superintelligence emerge?", "Google DeepMind's 2026 report analyzes four possible paths from AGI to ASI: scaling AGI, shifts in AI paradigms, recursive improvement, and emergence from large-scale multi-agent collectives."),
        ("What is recursive self-improvement?", "Recursive self-improvement is the idea that AI could increasingly improve the models, algorithms, training methods, tools or research processes used to build more capable AI, creating a feedback loop. It is a proposed pathway, not a demonstrated inevitability."),
        ("Could multi-agent systems become superintelligent?", "DeepMind includes large-scale multi-agent collectives as one possible route from AGI to ASI. Whether collective systems would produce broad superintelligence depends on coordination, communication, specialization, governance and many unresolved research questions."),
        ("Can superintelligence be controlled?", "There is no demonstrated complete solution for controlling hypothetical ASI. Current research includes scalable oversight, alignment training, monitoring, containment, least-privilege tool access, AI control methods, cooperation and institutional safeguards."),
        ("When will superintelligence arrive?", "There is no reliable consensus date. OpenAI and other labs publish views and scenarios, but these are forecasts or strategic positions rather than established timelines. DeepMind's AGI-to-ASI report analyzes pathways instead of assigning a fixed arrival date."),
        ("Is a super agent the same as superintelligence?", "No. A super agent is an orchestration architecture that coordinates agents, models and tools. Superintelligence describes a level of broad cognitive capability. A system can be a powerful super agent without being AGI or ASI."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"CollectionPage","@id":canonical+"#webpage","url":canonical,
                "name":"Superintelligence (ASI) — SXF / AI",
                "headline":"Superintelligence: The Intelligence Beyond AGI",
                "description":description,"dateModified":verified,
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "about":[
                    {"@type":"Thing","name":"Artificial superintelligence"},
                    {"@type":"Thing","name":"Artificial general intelligence"},
                    {"@type":"Thing","name":"AI alignment"},
                    {"@type":"Thing","name":"Multi-agent systems"},
                    {"@type":"Thing","name":"Recursive self-improvement"}
                ],
                "citation":[url for _org,_name,_date,_kind,_copy,url in source_records],
                "hasPart":[{"@id":BASE_URL+href} for href,_k,_n,_c in deep_guides],
                "inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Superintelligence","item":canonical}
            ]},
            {"@type":"ItemList","name":"SXF superintelligence reference guides","numberOfItems":len(deep_guides),"itemListElement":[
                {"@type":"ListItem","position":i+1,"name":name,"url":BASE_URL+href}
                for i,(href,_k,name,_c) in enumerate(deep_guides)
            ]},
            {"@type":"FAQPage","mainEntity":[
                {"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq
            ]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page si-page">{page_header("superintelligence")}<main>
      <section class="si-hero shell">
        <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><span>Superintelligence</span></nav>
        <div class="si-hero-grid">
          <div class="si-hero-copy">
            <p class="eyebrow">SXF / SUPERINTELLIGENCE INTELLIGENCE HUB</p>
            <h1>Superintelligence:<br><span>The intelligence beyond AGI.</span></h1>
            <p>Artificial superintelligence (ASI) is the idea of AI that broadly exceeds human cognitive capability. This living reference separates demonstrated AI from proposed pathways, company visions and unresolved research—then connects the evidence to the systems being built now.</p>
            <div class="hero-actions"><a class="primary-cta" href="#definition">Understand ASI <span>↓</span></a><a class="secondary-cta" href="#research">Latest research</a></div>
          </div>
          <div class="si-core" aria-label="Conceptual intelligence continuum">
            <div class="si-ring si-ring-outer"></div><div class="si-ring si-ring-mid"></div><div class="si-ring si-ring-inner"></div>
            <div class="si-core-center"><small>ARTIFICIAL</small><strong>ASI</strong><span>SUPERINTELLIGENCE</span></div>
            <span class="si-node si-node-a">AGI</span><span class="si-node si-node-b">AGENTS</span><span class="si-node si-node-c">RESEARCH</span><span class="si-node si-node-d">CONTROL</span>
          </div>
        </div>
        <div class="si-status-bar"><span>Last verified <strong>Sep 26, 2026</strong></span><span>Research-led reference</span><span>Living intelligence hub</span></div>
      </section>

      <section class="si-definition shell" id="definition">
        <div class="si-definition-label">QUICK DEFINITION</div>
        <div><h2>What is artificial superintelligence (ASI)?</h2><p><strong>Artificial superintelligence</strong> refers to AI that exceeds human cognitive capability across broad domains—not merely one benchmark or narrow task. DeepMind's 2026 framing goes further, describing artificial general superintelligence as a system more intelligent and cognitively capable than large organizations of humans.</p>
        <p>ASI is not a label SXF applies to current frontier models. In the official sources tracked here, it remains a future state, research target or strategic vision. The evidence today is about increasingly capable models, agents and AI-assisted research—not a demonstrated general superintelligence.</p></div>
      </section>

      <section class="si-continuum shell">
        <div class="intel-section-head"><div><p class="eyebrow">INTELLIGENCE CONTINUUM</p><h2>Current AI → AGI → ASI.</h2></div><span>Conceptual map, not a forecast</span></div>
        <div class="si-continuum-grid">
          <article><span>01 · NOW</span><h3>Frontier AI</h3><p>Broadly useful models and agents that can be superhuman on selected tasks but remain uneven, tool-dependent and failure-prone.</p><small>Demonstrated today</small></article>
          <article><span>02 · DEBATED THRESHOLD</span><h3>AGI</h3><p>A contested category for broadly general machine intelligence. Definitions differ across labs, researchers and policy discussions.</p><small>No universal definition</small></article>
          <article class="is-highlight"><span>03 · FUTURE STATE</span><h3>ASI</h3><p>Broad machine intelligence beyond human individuals—and in stronger definitions, beyond the cognitive capability of large human organizations.</p><small>Not demonstrated</small></article>
          <article><span>04 · THEORETICAL LIMITS</span><h3>Universal AI</h3><p>A theoretical endpoint used in research to reason about the upper continuum of machine intelligence beyond practical present-day systems.</p><small>Theoretical framing</small></article>
        </div>
        <div class="si-compare" aria-labelledby="agi-vs-asi">
          <h3 id="agi-vs-asi">AGI vs ASI: What's the Difference?</h3>
          <p>Artificial general intelligence (AGI) and artificial superintelligence (ASI) describe different capability thresholds. The distinction is breadth versus broadly superhuman performance—not a single benchmark score.</p>
          <div class="si-compare-scroll" role="region" aria-label="AGI versus ASI comparison" tabindex="0">
            <table class="si-compare-table">
              <thead><tr><th scope="col">Comparison</th><th scope="col">AGI <span>Artificial General Intelligence</span></th><th scope="col">ASI <span>Artificial Superintelligence</span></th></tr></thead>
              <tbody>
                <tr><th scope="row">Definition</th><td data-label="AGI">Broad, general intelligence across many cognitive domains.</td><td data-label="ASI">Intelligence that broadly exceeds human cognitive capabilities.</td></tr>
                <tr><th scope="row">Capability</th><td data-label="AGI">Human-comparable general competence is one common framing; definitions vary.</td><td data-label="ASI">Broadly superhuman capability, not just superior results on isolated tasks.</td></tr>
                <tr><th scope="row">Current status</th><td data-label="AGI">Debated threshold with no universally agreed definition or test.</td><td data-label="ASI">Hypothetical; no verified demonstration of broad ASI.</td></tr>
                <tr><th scope="row">Scientific evidence</th><td data-label="AGI">Today's models show progress toward general-purpose AI, but no single accepted test establishes AGI.</td><td data-label="ASI">No verified demonstration of artificial superintelligence across broad domains.</td></tr>
              </tbody>
            </table>
          </div>
          <p class="si-compare-source">These are working distinctions, not universally accepted certification criteria. See <a href="https://deepmind.google/research/publications/239142/" target="_blank" rel="noopener noreferrer">Google DeepMind's AGI-to-ASI research</a> for a more demanding proposed definition of artificial general superintelligence.</p>
        </div>
        <div class="guide-callout"><strong>Do not collapse the categories</strong><p>A model can beat humans at coding, chess, retrieval or a scientific benchmark without being AGI or ASI. Narrow superhuman performance is evidence about a capability—not proof of general superintelligence.</p></div>
      </section>

      <section class="si-paths shell">
        <div class="intel-section-head"><div><p class="eyebrow">PATHS BEYOND AGI</p><h2>How could superintelligence emerge?</h2></div><a href="https://deepmind.google/research/publications/239142/" target="_blank" rel="noopener noreferrer">DeepMind primary source ↗</a></div>
        <p class="si-section-intro">Google DeepMind's 2026 <em>From AGI to ASI</em> report analyzes four broad pathways. They are scenarios for reasoning about a post-AGI future—not claims that any one path is inevitable.</p>
        <div class="si-path-grid">{paths_html}</div>
      </section>

      <section class="si-capabilities shell">
        <div class="intel-section-head"><div><p class="eyebrow">CAPABILITY MAP</p><h2>What could ASI actually be able to do?</h2></div><span>Projected capabilities, not present-day claims</span></div>
        <p class="si-section-intro">A useful ASI discussion must separate capabilities demonstrated by today's systems from capabilities implied by the definition of broad superintelligence. The cards below describe the latter.</p>
        <div class="si-capability-grid">{capability_html}</div>
      </section>

      <section class="si-rsi shell">
        <div class="si-split">
          <article><p class="eyebrow">RECURSIVE SELF-IMPROVEMENT</p><h2>Can AI improve itself?</h2><p>AI already contributes to coding, model evaluation and parts of AI research. Recursive self-improvement is the stronger hypothesis that those contributions could form a feedback loop: better AI improves the process used to create better AI, which then improves that process again.</p><p>That does <strong>not</strong> mean an intelligence explosion is automatic. Progress could bottleneck on experiments, compute, data, hardware, evaluation, coordination, physical infrastructure or human institutions. DeepMind treats recursive improvement as one possible ASI pathway, not a guaranteed outcome.</p></article>
          <article><p class="eyebrow">MULTI-AGENT SUPERINTELLIGENCE</p><h2>Could many agents become smarter than one model?</h2><p>Potentially. DeepMind includes large-scale multi-agent collectives as a possible route from AGI to ASI. Specialization and parallelism can create system-level capability that no single worker has.</p><p>But coordination creates its own limits: communication overhead, conflicting state, incentive problems, correlated failures and governance. Anthropic's 2026 work on AI organizations is an early warning that groups of agents can become more effective while also creating new alignment problems.</p></article>
        </div>
      </section>

      <section class="si-personal shell">
        <div class="si-personal-grid">
          <div><p class="eyebrow">PERSONAL SUPERINTELLIGENCE</p><h2>Meta uses the term differently.</h2></div>
          <div><p>Meta's public vision is <strong>“personal superintelligence”</strong>: advanced AI placed in individuals' hands to help them pursue goals they value. Meta Superintelligence Labs links Muse model development to that direction.</p><p>This is an important example of why terminology must be sourced. A company's product vision for “personal superintelligence” is not automatically the same thing as the broad ASI concept used in academic work.</p><a href="https://ai.meta.com/events/" target="_blank" rel="noopener noreferrer">Meta's stated vision ↗</a></div>
        </div>
      </section>

      <section class="si-labs shell">
        <div class="intel-section-head"><div><p class="eyebrow">LABS & RESEARCH DIRECTIONS</p><h2>Who is working on the path toward more powerful AI?</h2></div><span>Official positions · no ranking</span></div>
        <p class="si-section-intro">These organizations use different terminology and pursue different research programs. SXF reports their documented positions without treating them as equivalent claims or predicting which organization reaches any future threshold first.</p>
        <div class="si-lab-grid">{labs_html}</div>
      </section>

      <section class="si-safety shell">
        <div class="intel-section-head"><div><p class="eyebrow">ALIGNMENT & CONTROL</p><h2>Can superintelligence be controlled?</h2></div><span>Open research problem</span></div>
        <div class="si-safety-grid">
          <article><span>ALIGNMENT</span><h3>Will the system pursue what humans actually intend?</h3><p>Current alignment methods depend heavily on human feedback and evaluation. If future systems outperform humans on hard tasks, supervision itself becomes a technical bottleneck.</p></article>
          <article><span>SCALABLE OVERSIGHT</span><h3>How do humans evaluate work they cannot understand unaided?</h3><p>Research from Anthropic and others explores using AI to assist oversight and alignment research while testing whether those methods continue to generalize as capability rises.</p></article>
          <article><span>AI CONTROL</span><h3>Can dangerous actions be contained even if alignment is imperfect?</h3><p>Control research focuses on monitoring, sandboxing, permissions, tripwires, restricted access and system architectures that limit what a capable model can do.</p></article>
          <article><span>COOPERATION</span><h3>Will powerful systems act well in a world of other agents and institutions?</h3><p>DeepMind argues that a highly capable task solver is not automatically cooperative and that institutions and interdependence may need to be part of the design problem.</p></article>
          <article><span>HUMAN AGENCY</span><h3>Who retains meaningful decision power?</h3><p>Technical safety is incomplete if humans lose practical control over goals, institutions or resource allocation. Several current research and policy frameworks explicitly preserve human agency.</p></article>
          <article><span>GOVERNANCE</span><h3>Who gets to deploy, constrain or benefit from the most capable systems?</h3><p>Superintelligence raises questions beyond model behavior: concentration of power, access, accountability, infrastructure and democratic oversight.</p></article>
        </div>
      </section>

      <section class="si-timeline shell">
        <div class="intel-section-head"><div><p class="eyebrow">PATHWAY, NOT PREDICTION</p><h2>What would have to happen before ASI?</h2></div><span>No fixed arrival date</span></div>
        <div class="si-timeline-list">
          <div><span>NOW</span><strong>Frontier multimodal models and agents</strong><p>Systems increasingly reason, use tools, code, browse and act—but remain inconsistent and dependent on scaffolding.</p></div>
          <div><span>STEP 01</span><strong>Broader autonomous competence</strong><p>Agents become more reliable across longer tasks, environments and modalities with better verification and memory.</p></div>
          <div><span>STEP 02</span><strong>AGI-like breadth</strong><p>A debated threshold where machine capability becomes broadly general across major cognitive domains.</p></div>
          <div><span>STEP 03</span><strong>AI-accelerated AI research</strong><p>AI contributes materially to model design, experimentation, coding, evaluation and scientific discovery.</p></div>
          <div><span>STEP 04</span><strong>Post-AGI amplification</strong><p>Scaling, new paradigms, recursive improvement or collective intelligence could push system capability beyond human organizations.</p></div>
          <div><span>ASI</span><strong>Artificial general superintelligence</strong><p>A future state of broad cognitive capability beyond humans; timing and feasibility remain uncertain.</p></div>
        </div>
        <div class="guide-callout"><strong>When will superintelligence arrive?</strong><p>There is no reliable consensus date. Public lab statements are forecasts, goals or scenarios—not measurements of an established timeline. SXF therefore tracks milestones and evidence instead of publishing a countdown.</p></div>
      </section>

      <section class="si-research shell" id="research">
        <div class="intel-section-head"><div><p class="eyebrow">PRIMARY RESEARCH & POSITIONS</p><h2>The evidence layer.</h2></div><span>Official sources · 2026</span></div>
        <div class="si-research-grid">{research_cards}</div>
      </section>

      <section class="si-guides shell">
        <div class="intel-section-head"><div><p class="eyebrow">DEEP GUIDES</p><h2>Go deeper into the systems beneath ASI.</h2></div><a href="/guides/">All guides ↗</a></div>
        <div class="si-guide-grid">{guide_cards}</div>
      </section>

      <section class="si-glossary shell">
        <div class="intel-section-head"><div><p class="eyebrow">KEY TERMS</p><h2>Superintelligence glossary.</h2></div><span>Definitions used by SXF</span></div>
        <div class="si-glossary-grid">{glossary_html}</div>
      </section>

      <section class="si-faq shell">
        <div class="intel-section-head"><div><p class="eyebrow">QUICK ANSWERS</p><h2>Questions people ask about ASI.</h2></div><span>Direct answers · source-aware</span></div>
        <div class="model-faq">{faq_html}</div>
      </section>

      <section class="related-signals shell">
        <div class="intel-section-head"><div><p class="eyebrow">FRONTIER SIGNALS</p><h2>Research and agent signals feeding this hub.</h2></div><a href="/signals/">All signals ↗</a></div>
        <div class="signal-list">{signal_rows}</div>
      </section>
    </main>{page_footer()}</body></html>'''

def add_evergreen_guide_crosslink(html, topic):
    """Keep contextual links to new evergreen references after generated-page rebuilds."""
    links = {
        "local": (
            "/guides/llm-quantization-explained/",
            "4-bit vs 8-bit LLM quantization, GGUF and VRAM requirements",
            "Choosing a quantized model? ",
        ),
        "open_source": (
            "/guides/llm-quantization-explained/",
            "LLM Quantization Explained",
            "Understand Q4_K_M, Q8_0 and KV cache before choosing hardware: ",
        ),
        "benchmarks": (
            "/guides/how-to-choose-ai-model/",
            "How to Choose an AI Model",
            "Ready to make a selection rather than read a score? ",
        ),
        "embeddings": (
            "/guides/rag-vs-fine-tuning-vs-long-context/",
            "RAG vs Fine-Tuning vs Long Context",
            "Before choosing an embedding model, decide whether retrieval fits your architecture: ",
        ),
    }
    if topic not in links:
        return html
    route, label, intro = links[topic]
    if f'href="{route}"' in html:
        return html
    anchor = '<div class="guide-reading shell">'
    if anchor not in html:
        return html
    box = (
        '<div class="shell" style="margin:24px auto;padding:19px 22px;'
        'background:#102017;border-left:3px solid #c8ff4d;'
        'border-radius:10px;color:#c6dccf;line-height:1.7;font-size:14px">'
        + intro
        + '<a style="color:#c8ff4d;text-decoration:underline" href="'
        + route + '">' + label + '</a>.</div>\n'
    )
    return html.replace(anchor, box + anchor, 1)



def add_hosting_buyer_path(html):
    """Keep source-led hosting buyer links in regenerated local and open model guides."""
    route = "/guides/open-weight-llm-hosting/"
    if f'href="{route}"' in html:
        return html
    anchor = '<div class="guide-reading shell">'
    if anchor not in html:
        return html
    box = ('<aside class="shell" aria-label="Open-weight LLM hosting" '
           'style="padding:18px 21px;margin:21px auto;background:#12241a;'
           'border-left:3px solid #c8ff4d;border-radius:10px">'
           '<a href="' + route + '" style="color:#d8ff90">'
           'Best Open-Weight LLM Hosting: Together vs Fireworks vs Runpod vs Modal, prices and cost calculator'
           '</a></aside>')
    return html.replace(anchor, box + anchor, 1)


def guides_index_html(items, current_items):
    canonical = f"{BASE_URL}/guides/"
    description = "In-depth AI guides covering models, coding tools, agents, open-source AI, research and superintelligence, built from primary sources and SXF intelligence."
    published = [
        {
            "href": "/guides/ai-project-cost-estimation/",
            "cover_html": '<img src="/guides/ai-project-cost-estimation/support-budget.png" alt="First-year cost breakdown for a $72,000 support pilot" width="1200" height="675" style="width:100%;height:auto;border-radius:12px;margin-bottom:18px">',
            "category": "AI Economics · Development · ROI",
            "categories": ["models", "agents", "research"],
            "kicker": "SXF COST LAB · 2027 PLANNING",
            "title": "AI Project Cost Estimation in 2027",
            "description": "Budget a chatbot, RAG app, agent or custom model. Import a support pilot into the SXF calculator and see when human review wipes out the return.",
            "meta": "Development · API vs GPU · Hosting · First-year ROI",
            "updated": "Dec 25, 2026",
            "read_time": "14 min",
        },
        {
            "href": "/guides/claude-opus-5-6-sonnet-5-6/",
            "category": "Models · Coding · Research",
            "categories": [
                "models",
                "coding",
                "agents",
                "research"
            ],
            "kicker": "CLAUDE 5.6 · SXF MODEL INTELLIGENCE",
            "title": "Claude Opus 5.6 and Sonnet 5.6: Release Date, Pricing, Features & Benchmarks",
            "description": "Release date, API prices, free access, coding evidence, migration changes and an original 36-run Sonnet financial reliability benchmark.",
            "meta": "Claude Opus 5.6 · Sonnet 5.6 · Pricing · Original research",
            "updated": "Dec 22, 2026",
            "read_time": "12 min"
        },
        {
            "href": "/guides/gpt-6-3-astra/",
            "category": "Models · Agents · Research",
            "categories": [
                "models",
                "agents",
                "research"
            ],
            "kicker": "GPT-6.3 ASTRA · SXF MODEL INTELLIGENCE",
            "title": "GPT-6.3 Astra: Benchmarks, Pricing and the Real Cost of Autonomous AI",
            "description": "Nine launch benchmarks, the real cost per success-equivalent, persistent reasoning break-even, and practical autonomy boundaries.",
            "meta": "GPT-6.3 Astra · API pricing · Benchmarks · Persistent Mode",
            "updated": "Dec 11, 2026",
            "read_time": "16 min"
        },
        {
            "href": "/guides/best-speech-to-text-apis/",
            "cover_html": '<img class="sxf-stt-feature-cover" src="/assets/og/speech-to-text-benchmark.webp" alt="SXF Research speech-to-text API cover: microphone, audio waveform and illustrative comparison of accuracy, latency and pricing" width="1200" height="630" loading="lazy" decoding="async">',
            "category": "Models · Audio · Research",
            "categories": ["models", "tools", "research"],
            "kicker": "SPEECH INTELLIGENCE · SXF ACCEPTANCE LAB",
            "title": "Best Speech-to-Text APIs in 2027: Accuracy, Pricing, Latency & Real-Time Benchmarks",
            "description": "Compare 11 speech-to-text providers, source-linked prices, external benchmarks and a reproducible evaluation protocol.",
            "meta": "Speech-to-Text · ASR · Pricing · Accuracy · Latency",
            "updated": "Dec 7, 2026",
            "read_time": "20 min",
        },
        {
            "href": "/guides/ai-bubble-explained/",
            "category": "Everyday AI · Economy · Research",
            "categories": ["research", "models", "tools"],
            "kicker": "AI BUBBLE 2026 · SXF ECONOMIC SCENARIO LAB",
            "title": "AI Bubble 2026: Will It Burst? Jobs, Savings & Electricity Explained",
            "description": "Primary-source 2026 AI capex and macroeconomic risk research, three SXF 2027–2030 scenarios, a six-indicator Bubble Monitor and a household exposure lab.",
            "meta": "AI Bubble · AI Bubble Burst · Capex · AI Jobs · Retirement · Electricity Prices",
            "updated": "Nov 17, 2026",
            "read_time": "23 min",
        },
        {
            "href": "/guides/remove-personal-information-online/",
            "category": "Everyday AI · Privacy · Safety",
            "categories": ["research", "security", "tools"],
            "kicker": "PRIVACY REMOVAL · SXF FREE TRACKER",
            "title": "How to Remove Personal Information Online (2026): Google, Data Brokers & AI",
            "description": "A primary-source guide to removing addresses, phone numbers, people-search listings and AI account data, with free official links, templates and an original SXF tracker.",
            "meta": "Remove Personal Information · Google · Data Brokers · ChatGPT · Privacy Rights",
            "updated": "Nov 17, 2026",
            "read_time": "19 min",
        },
        {
            "href": "/guides/chatgpt-wallet/",
            "category": "Agents · Commerce · Payments",
            "categories": ["agents", "research", "tools", "security"],
            "kicker": "CHATGPT WALLET · SOURCE-VERIFIED COMMERCE REFERENCE",
            "title": "ChatGPT Wallet Explained: How AI Agent Payments Work (2026)",
            "description": "A primary-source guide to human-approved agent payments, payment architecture, merchant readiness, Apple Pay and Google Pay comparisons, refunds, and the economics of Google Shopping and Amazon.",
            "meta": "ChatGPT Wallet · Agentic commerce · Apple Pay · Google Pay · Merchant readiness",
            "updated": "Nov 15, 2026",
            "read_time": "39 min",
        },
        {
            "href": "/guides/best-ai-customer-service-agents/",
            "category": "Agents · Customer service",
            "categories": ["agents", "tools", "research"],
            "kicker": "CUSTOMER SERVICE · BUYER’S GUIDE",
            "title": "Best AI Customer Service Agents in 2027: Pricing, Features & Comparison",
            "description": "Compare 25 platforms by workflow, handoff, security and billing rules. See the SXF evidence index and monthly costs at three request volumes.",
            "meta": "Support · Helpdesks · Ecommerce · Pricing",
            "updated": "Dec 20, 2026",
            "read_time": "23 min",
        },
        {
            "href": "/guides/best-ai-voice-agent-platforms/",
            "category": "Agents · Voice · Automation",
            "categories": [
                "agents",
                "tools",
                "research"
            ],
            "kicker": "VOICE AI · SXF RELIABILITY LAB",
            "title": "Best AI Voice Agent Platforms for 2027: Pricing, Latency & Reliability Compared",
            "description": "Compare eight voice agent platforms by pricing, architecture, latency and reliability, with a cost-per-outcome calculator and a 16-case evaluation lab.",
            "meta": "AI Voice Agents · Platforms · Pricing · Latency · Reliability",
            "updated": "Nov 28, 2026",
            "read_time": "25 min"
        },
        {
            "href": "/guides/best-ai-sdr-tools/",
            "category": "Agents · Sales · Automation",
            "categories": [
                "agents",
                "tools",
                "research"
            ],
            "kicker": "AI SDR TOOLS · BUYER'S GUIDE",
            "title": "Best AI SDR Tools for 2027: AI Sales Agents Compared by Pricing, Automation and Reliability",
            "description": "Compare eight AI SDR platforms by pricing, autonomy, governance and reliability, with an interactive cost calculator and a proposed 12-case acceptance protocol.",
            "meta": "AI SDR · Sales Agents · Pricing · Reliability",
            "updated": "Nov 28, 2026",
            "read_time": "26 min"
        },
        {
            "href": "/guides/ai-leaderboards-compared/",
            "category": "Models · Benchmarks · Research",
            "categories": ["models", "research", "tools"],
            "kicker": "AI LEADERBOARDS · ORIGINAL SXF CLAIM AUDIT",
            "title": "AI Leaderboards Compared (2026): Artificial Analysis vs LMArena vs LiveBench",
            "description": "Compare the AA Intelligence Index v5, Arena Bradley–Terry ratings and LiveBench 2.0; inspect SXF's 12-case claim audit and version-change research.",
            "meta": "AA Benchmark · LMArena · LiveBench 2.0 · Index v5",
            "updated": "Nov 13, 2026",
            "read_time": "20 min",
        },
        {
            "href": "/guides/local-ai-workstations/",
            "category": "Open Source · Local AI · Hardware",
            "categories": ["open-source", "models", "research", "tools"],
            "kicker": "LOCAL AI WORKSTATIONS · SXF CAPACITY LAB",
            "title": "Best Local AI Workstations (2026): DGX Spark vs Mac Studio vs Ryzen AI Max",
            "description": "Verified 2026 prices, independent Qwen3.5 benchmark evidence, and SXF's original 60-scenario workstation memory-fit calculator.",
            "meta": "DGX Spark · Mac Studio M5 · Ryzen AI Max · 128GB · Local LLM",
            "updated": "Nov 13, 2026",
            "read_time": "19 min",
        },
        {
            "href": "/guides/ai-agent-testing-tools/",
            "category": "Agents · Evaluation · Tools",
            "categories": ["agents", "research", "tools"],
            "kicker": "AGENT TESTING · SXF EVALUATION LAB",
            "title": "Best AI Agent Testing Tools (2026): LangSmith vs Braintrust vs DeepEval vs Phoenix",
            "description": "Compare platform pricing, tool correctness, traces, regression gates and a reproducible 12-case SXF agent failure audit.",
            "meta": "Agent Testing · Reliability · Evaluation · CI",
            "updated": "Nov 12, 2026",
            "read_time": "19 min",
        },
        {
            "href": "/guides/gpt-realtime-2-1-playground/",
            "category": "Voice AI · Realtime API · Applied Testing",
            "categories": ["agents", "tools", "research", "models"],
            "kicker": "GPT-REALTIME-2.1 PLAYGROUND · ORIGINAL SXF LAB",
            "title": "GPT-Realtime-2.1 Playground: Setup, Voice Tests & API Cost",
            "description": "A step-by-step voice test, WebRTC setup, model vs Mini token calculator and original seven-scenario SXF evaluation scorecard.",
            "meta": "GPT-Realtime-2.1 · Playground · Voice AI · WebRTC · API cost",
            "updated": "Nov 8, 2026",
            "read_time": "16 min",
        },
        {
            "href": "/guides/anthropic-api-pricing/",
            "category": "Model Economics · API Pricing · Research",
            "categories": ["models", "tools", "research"],
            "kicker": "ANTHROPIC API PRICING · ORIGINAL SXF COST LAB",
            "title": "Anthropic API Pricing (2026): Claude Cost Calculator, Cache & Batch",
            "description": "Compare current Claude API rates, calculate caching and Batch discounts, and audit three original SXF cost scenarios.",
            "meta": "Claude API pricing · Opus · Sonnet · Haiku · Cache · Batch",
            "updated": "Nov 8, 2026",
            "read_time": "17 min",
        },
        {
            "href": "/guides/ai-receptionist/",
            "category": "Voice Agents · Business Automation · Phone AI",
            "categories": ["agents", "tools", "research", "models"],
            "kicker": "AI RECEPTIONIST · COST & BUILD GUIDE",
            "title": "AI Receptionist in 2026: How It Works, Real Costs & Best Voice AI Platforms",
            "description": "Compare Vapi, Retell, ElevenLabs and OpenAI Realtime; calculate real phone-agent cost and build safe scheduling and call transfers.",
            "meta": "AI receptionist · Phone answering · Booking · Voice agents",
            "updated": "Oct 31, 2026",
            "read_time": "28 min",
        },
        {
            "href": "/guides/best-ai-image-upscalers/",
            "category": "Image Models · Comparison · Creative Tools",
            "categories": ["models","tools","research","open-source"],
            "kicker": "AI IMAGE UPSCALER / FREE & PAID",
            "title": "Best AI Image Upscalers in 2026: 7 Free, Open-Source & Paid Tools Compared",
            "description": "Compare seven AI image upscalers, verified prices and limits, an original measured resampling baseline and a free resolution, print and cost lab.",
            "meta": "AI image upscaler · Upscayl · Topaz · Real-ESRGAN · 4K",
            "updated": "Dec 5, 2026",
            "read_time": "22 min",
        },
        {
            "href": "/guides/best-ai-image-generators/",
            "category": "Image Models · Comparison · Creative Tools",
            "categories": ["models", "tools", "research", "open-source"],
            "kicker": "BEST AI IMAGE GENERATORS / 2026",
            "title": "Best AI Image Generators in 2026: GPT Image vs Midjourney vs Nano Banana vs FLUX vs Ideogram",
            "description": "Compare five image generation platforms with first-party pricing, licenses, editing, image text, API access and a repeatable five-task evaluation plan.",
            "meta": "GPT Image · Midjourney · Nano Banana · FLUX · Ideogram",
            "updated": "Oct 31, 2026",
            "read_time": "25 min",
        },
        {
            "href": "/guides/how-to-tell-if-an-image-is-ai-generated/",
            "category": "AI Literacy · Image Verification · Trust",
            "categories": ["research","security","tools"],
            "kicker": "AI IMAGE VERIFICATION · 7 FREE CHECKS",
            "title": "How to Tell If an Image Is AI-Generated (2026): 7 Free Checks",
            "description": "Seven practical, free ways to check an AI-generated photo—with SXF's original interactive Evidence Ladder, C2PA, SynthID and source-verification guide.",
            "meta": "AI image detector · Google Lens · Content Credentials · SynthID",
            "updated": "Oct 26, 2026",
            "read_time": "11 min",
        },
        {
            "href": "/guides/why-does-ai-use-water/",
            "category": "AI Literacy · Environment · Evidence",
            "categories": ["research", "models", "tools"],
            "kicker": "AI WATER FOOTPRINT · ORIGINAL SXF LAB",
            "title": "Why Does AI Use Water? ChatGPT Water & Electricity Explained",
            "description": "Why AI uses water, what ChatGPT and Gemini figures actually mean, and an original SXF Water Footprint Lab and claim decoder.",
            "meta": "AI water consumption · ChatGPT electricity · Data center cooling · Sustainability",
            "updated": "Oct 27, 2026",
            "read_time": "18 min",
        },
        {
            "href": "/guides/why-does-chatgpt-make-things-up/",
            "category": "AI Literacy · ChatGPT · Trust",
            "categories": ["research","security","models"],
            "kicker": "AI HALLUCINATIONS EXPLAINED",
            "title": "Why Does ChatGPT Make Things Up? AI Hallucinations Explained",
            "description": "Why AI confidently invents facts, examples of fake citations, a practical verification checklist, and original SXF source-audited examples.",
            "meta": "AI hallucinations · ChatGPT facts · Verification",
            "updated": "Oct 26, 2026",
            "read_time": "15 min",
        },
        {
            "href": "/guides/what-is-vibe-coding/",
            "category": "Coding · AI Tools · Engineering",
            "categories": ["coding", "tools", "agents", "security"],
            "kicker": "VIBE CODING FIELD GUIDE",
            "title": "What Is Vibe Coding? Tools, Costs & Risks (2026)",
            "description": "Build a website through natural-language prompting, compare six tool workflows and use the original SXF calculator lab, tests and security checklist.",
            "meta": "Vibe coding · AI coding tools · Costs · Security",
            "updated": "Oct 22, 2026",
            "read_time": "16 min",
        },
        {
            "href": "/guides/flux-3-image-klein/",
            "category": "Image Models · Local AI · Licensing",
            "categories": ["models", "open-source", "research", "tools"],
            "kicker": "FLUX 3 KLEIN · LOCAL IMAGE GENERATION",
            "title": "FLUX 3 Image Klein: 8GB VRAM, ComfyUI Setup, License & Cost",
            "description": "A hardware-aware guide to FLUX 3 Klein: 8GB INT8 ComfyUI, model variants, installation choices, source-backed costs and commercial-use licensing.",
            "meta": "Black Forest Labs · FLUX 3 · INT8 · VRAM · ComfyUI",
            "updated": "Oct 27, 2026",
            "read_time": "18 min",
        },
        {
            "href": "/guides/how-to-choose-ai-model/",
            "category": "Models · Evaluation · Decisions",
            "categories": ["models", "research", "tools", "coding"],
            "kicker": "AI MODEL SELECTION FRAMEWORK",
            "title": "How to Choose the Best AI Model for Your Use Case: Quality, Cost, Speed & Privacy",
            "description": "A practical model-selection framework with interactive shortlist tool, cost-per-accepted-outcome calculator, coding and RAG examples, privacy and model benchmarks.",
            "meta": "AI model selection · Cost · Quality · Speed · Privacy",
            "updated": "Oct 17, 2026",
            "read_time": "21 min",
        },
        {
            "href": "/guides/ai-agent-frameworks-comparison/",
            "category": "Agents · Frameworks · Engineering",
            "categories": ["agents", "coding", "tools", "research"],
            "kicker": "AI AGENT FRAMEWORK COMPARISON",
            "title": "AI Agent Frameworks Compared: LangGraph vs CrewAI vs OpenAI Agents SDK vs Microsoft vs Google ADK",
            "description": "Five agent frameworks compared by orchestration, persistence, approvals and deployment with Python examples and an interactive selector.",
            "meta": "LangGraph · CrewAI · OpenAI SDK · Microsoft · Google ADK",
            "updated": "Oct 17, 2026",
            "read_time": "24 min",
        },
        {
            "href": "/guides/intelligence-explosion/",
            "category": "ASI · Research · AI Futures",
            "categories": ["research", "models", "security"],
            "kicker": "INTELLIGENCE EXPLOSION REFERENCE",
            "title": "What Is an Intelligence Explosion? Recursive Self-Improvement, AI Takeoff & Superintelligence",
            "description": "A source-verified guide to AI self-improvement, AlphaEvolve experiments, METR controlled results, AGI-to-ASI pathways and hard versus soft takeoff.",
            "meta": "ASI · Recursive improvement · Takeoff",
            "updated": "Oct 16, 2026",
            "read_time": "19 min",
        },
        {
            "href": "/guides/open-weight-llm-hosting/",
            "category": "Open Models · Inference Hosting · Cost",
            "categories": ["open-source","models","tools","research"],
            "kicker": "SXF OPEN-WEIGHT HOSTING LAB",
            "title": "Best Open-Weight LLM Hosting Platforms (2026): Together vs Fireworks vs Runpod vs Modal",
            "description": "Compare GPT-OSS serverless prices, H100 worker economics, an original break-even calculator and a reproducible evaluation protocol.",
            "meta": "Together AI · Fireworks · Runpod · Modal · GPU Economics",
            "updated": "Nov 12, 2026",
            "read_time": "22 min",
        },
        {
            "href": "/guides/run-ai-models-locally/",
            "category": "Models · Local AI · Hardware",
            "categories": ["models", "research", "tools", "coding"],
            "kicker": "LOCAL AI DEPLOYMENT REFERENCE",
            "title": "How to Run AI Models Locally in 2026: Ollama vs LM Studio vs vLLM, GPU & VRAM Guide",
            "description": "Set up Ollama, LM Studio and vLLM. Compare local LLM memory, quantization, GPUs, local APIs, hardware sizing and operating costs.",
            "meta": "Local LLM · Ollama · VRAM · vLLM",
            "updated": "Oct 16, 2026",
            "read_time": "20 min",
        },
        {
            "href": "/guides/best-ai-text-to-speech-models/",
            "category": "Models · Audio · TTS",
            "categories": ["models", "research", "tools"],
            "kicker": "TEXT-TO-SPEECH MODEL GUIDE",
            "title": "Best AI Text-to-Speech Models in 2026: Gemini TTS, Pricing & Benchmarks",
            "description": "Compare Gemini 3.8 Flash and Flash-Lite TTS, API pricing per audio minute, WER evaluation, Python code, voices and production audio.",
            "meta": "Gemini TTS · Voices · Pricing · Benchmarks",
            "updated": "Oct 15, 2026",
            "read_time": "20 min",
        },
        {
            "href": "/guides/ai-model-benchmarks-explained/",
            "category": "Models · Benchmarks · Research",
            "categories": ["models", "research", "tools"],
            "kicker": "AI MODEL BENCHMARK REFERENCE",
            "title": "AA Benchmark & AA Score: Artificial Analysis Explained",
            "description": "Decode AA scores, compare AA-Briefcase and AA-LCR, explore Intelligence Index v5.0.2 and use the interactive SXF score calculator.",
            "meta": "Elo · Long context · Model evaluation",
            "updated": "Dec 8, 2026",
            "read_time": "19 min",
        },
        {
            "href": "/guides/rag-vs-fine-tuning-vs-long-context/",
            "category": "Models · RAG · AI Architecture",
            "categories": ["models", "research", "tools", "coding"],
            "kicker": "RAG VS FINE-TUNING · ARCHITECTURE REFERENCE",
            "title": "RAG vs Fine-Tuning vs Long Context: Which AI Architecture Should You Use?",
            "description": "Compare retrieval, training and long context with original diagrams, use-case matrices, privacy and cost decisions, a worksheet and shared evaluation cases.",
            "meta": "RAG · Fine-tuning · Long context · Architecture",
            "updated": "Oct 17, 2026",
            "read_time": "23 min",
        },
        {
            "href": "/guides/llm-quantization-explained/",
            "category": "Models · Quantization · VRAM",
            "categories": ["models", "research", "tools", "coding"],
            "kicker": "LLM QUANTIZATION · 4-BIT VS 8-BIT",
            "title": "LLM Quantization Explained: 4-Bit vs 8-Bit, GGUF, AWQ, GPTQ & VRAM",
            "description": "Technical guide to quantized LLM models, GGUF formats, Q4_K_M vs Q8_0, exact weight math, KV cache memory, calculator, and reproducible benchmark methods.",
            "meta": "LLM quantization · GGUF · GPU VRAM · KV cache",
            "updated": "Oct 17, 2026",
            "read_time": "22 min",
        },
        {
            "href": "/guides/gguf-vs-awq-vs-gptq/",
            "category": "Models · Quantization · Local AI",
            "categories": ["models", "research", "tools", "open-source"],
            "kicker": "LLM QUANTIZATION COMPARISON",
            "title": "GGUF vs AWQ vs GPTQ: Which Is Best for LLM Inference?",
            "description": "Compare GGUF vs AWQ vs GPTQ with published speed and accuracy benchmarks, real model sizes, VRAM requirements, and hardware support for LLM inference.",
            "meta": "Inference speed · Accuracy · GPU VRAM",
            "read_time": "12 min",
        },
        {
            "href": "/guides/best-embedding-models-for-rag/",
            "category": "Models · Retrieval · RAG",
            "categories": ["models", "research", "tools", "coding"],
            "kicker": "EMBEDDING MODEL BUYER GUIDE",
            "title": "Best AI Embedding Models for RAG in 2026: Gemini vs Cohere",
            "description": "Compare Google Gemini Embedding 001 and 2 with Cohere Embed 5 Pro and Fast by pricing, vector compatibility, multimodal retrieval, Python API, and operational evaluation.",
            "meta": "Gemini · Cohere · Embeddings · RAG",
            "updated": "Oct 15, 2026",
            "read_time": "18 min",
        },
        {
            "href": "/guides/ai-agent-observability/",
            "category": "Agents · Observability · Production",
            "categories": ["agents", "research", "security", "tools"],
            "kicker": "AGENT OPERATIONS · MONITORING & TRACING",
            "title": "AI Agent Observability: Tracing, Monitoring, Debugging & Production Incident Response",
            "description": "Instrument AI agents with OpenTelemetry, trace tool calls, monitor cost and latency, investigate production failures and protect private telemetry.",
            "meta": "Agent observability · OpenTelemetry · Tracing · Incidents",
            "updated": "Oct 17, 2026",
            "read_time": "25 min",
        },
        {
            "href": "/guides/ai-agent-evaluation-checklist/",
            "category": "Agents · Evaluation · Reliability",
            "categories": ["agents", "research", "security", "tools"],
            "kicker": "AI AGENT EVALUATION · 25 TESTS",
            "title": "AI Agent Evaluation Checklist (2026): 25 Tests + Free Scorecard",
            "description": "Practical tests for real agent outcomes, memory, tools, safety and cost—with 25 pass criteria, original diagrams, CSV scorecard and Python scorer.",
            "meta": "AI Agent Evaluation · Testing · Reliability · Scorecard",
            "updated": "Oct 12, 2026",
            "read_time": "27 min",
        },
        {
            "href": "/guides/ai-agent-cost/",
            "category": "Agents · Economics · Enterprise",
            "categories": ["agents", "research", "tools"],
            "kicker": "ENTERPRISE AGENT ECONOMICS",
            "title": "AI Agent Cost in 2026: Enterprise TCO, Reliability & ROI Analysis",
            "description": "Three reproducible enterprise scenarios spanning accepted-outcome economics, human oversight, year-one ROI, build vs buy and risk-aware procurement.",
            "meta": "TCO · ROI · Reliability · Enterprise",
            "updated": "Oct 10, 2026",
            "read_time": "24 min",
        },
        {
            "href": "/guides/model-context-protocol-mcp/",
            "category": "Agents · Infrastructure",
            "categories": ["agents", "coding", "security", "tools"],
            "kicker": "MODEL CONTEXT PROTOCOL",
            "title": "What Is MCP? How Model Context Protocol Connects AI Agents to Tools & Data",
            "description": "Model Context Protocol architecture, tools, resources, prompts, transports, OAuth, security, production deployment and the 2026-07-28 specification.",
            "meta": "MCP · Tools · OAuth · Protocol",
            "updated": "Oct 5, 2026",
            "read_time": "34 min",
        },
        {
            "href": "/guides/github-copilot-memory/",
            "category": "Coding · Agents · Security",
            "categories": ["coding", "agents", "security", "tools"],
            "kicker": "GITHUB COPILOT MEMORY",
            "title": "GitHub Copilot Memory: How It Works Across Agents, Repositories & Teams",
            "description": "Repository facts, user preferences, 28-day retention, just-in-time validation, code review, CLI, agentic autofix and enterprise controls.",
            "meta": "Memory · Code Review · CLI · Autofix",
            "updated": "Oct 5, 2026",
            "read_time": "24 min",
        },
        {
            "href": "/guides/ai-agent-discovery/",
            "category": "Agents · Discovery · Infrastructure",
            "categories": ["agents", "research", "security", "tools"],
            "kicker": "AI AGENT DISCOVERY",
            "title": "AI Agent Discovery: How Will AI Agents Find Each Other?",
            "description": "A2A Agent Cards, registries, DNS-AID, AINS, capability search, routing, reputation and the emerging search layer for the agentic web.",
            "meta": "Discovery · Agent Cards · Registries · Routing",
            "updated": "Oct 3, 2026",
            "read_time": "56 min",
        },
        {
            "href": "/guides/ai-browser-agents-comparison/",
            "category": "Agents · Browser Automation · Research",
            "categories": ["agents", "tools", "research", "coding"],
            "kicker": "SXF BROWSER AGENT DECISION LAB",
            "title": "AI Browser Automation Agents (2026): Browser Use vs Stagehand vs Skyvern",
            "description": "Verified official pricing, original 12-task safe browser lab, independent outcome oracles, cost-per-success calculator and reproducible evaluation.",
            "meta": "Browser Use · Stagehand · Skyvern · Success Cost",
            "updated": "Nov 12, 2026",
            "read_time": "24 min",
        },
        {
            "href": "/guides/ai-agent-authorization/",
            "category": "Security · Agents · Identity",
            "categories": ["security", "agents", "research", "tools"],
            "kicker": "AI AGENT AUTHORIZATION",
            "title": "Can AI Agents Prove They’re Authorized? Agent Passports, Delegation Chains & Action Receipts",
            "description": "AI agent authorization explained: identity, agent passports, delegated authority, permissions, revocation, runtime enforcement and signed action receipts.",
            "meta": "Authorization · Identity · Delegation · Receipts",
            "updated": "Oct 3, 2026",
            "read_time": "49 min",
        },
        {
            "href": "/guides/ai-procurement-negotiation-software/",
            "category": "Agents · Procurement · Buyer Research",
            "categories": ["agents", "research", "tools"],
            "kicker": "SXF PROCUREMENT DECISION LAB",
            "title": "Best AI Procurement Negotiation Software (2026): Pactum vs Nibble vs Keelvar",
            "description": "Verified pricing models, negotiation versus sourcing scope, approval controls, SXF ROI model and 12-check buying protocol.",
            "meta": "Pactum · Nibble · Keelvar · ROI · Procurement",
            "updated": "Nov 12, 2026",
            "read_time": "19 min",
        },
        {
            "href": "/guides/ai-negotiation-agents/",
            "category": "Agents · Commerce · Research",
            "categories": ["agents", "research", "security", "tools"],
            "kicker": "AI NEGOTIATION AGENTS",
            "title": "AI Negotiation Agents: Can AI Negotiate Better Than Humans?",
            "description": "Autonomous bargaining, AI-to-AI deals, procurement, private information, contracts, prompt injection, collusion and how to measure deal quality.",
            "meta": "Negotiation · Procurement · AI-to-AI · Commerce",
            "updated": "Oct 2, 2026",
            "read_time": "39 min",
        },
        {
            "href": "/guides/ai-agent-collusion-secret-communication/",
            "category": "Agents · Security · Research",
            "categories": ["agents", "security", "research", "superintelligence"],
            "kicker": "AI AGENT COLLUSION",
            "title": "Can AI Agents Secretly Communicate? Steganography, Collusion & Covert Channels",
            "description": "How AI agents can hide information inside ordinary-looking messages—plus steganography, covert channels, tool use, monitoring limits and 2026 research.",
            "meta": "Collusion · Steganography · Covert channels · Monitoring",
            "updated": "Oct 1, 2026",
            "read_time": "37 min",
        },
        {
            "href": "/guides/can-ai-replicate-itself/",
            "category": "Superintelligence · Frontier Autonomy",
            "categories": ["superintelligence", "research", "security", "agents", "open-source"],
            "kicker": "AI SELF-REPLICATION",
            "title": "Can AI Replicate Itself? Autonomous Replication, Self-Exfiltration & Model Escape",
            "description": "What it actually takes for AI to copy itself: compute, weights, escape, deployment, persistence, recursive chain replication and the strongest 2026 evidence.",
            "meta": "Self-replication · Model escape · Persistence · ARA",
            "updated": "Oct 1, 2026",
            "read_time": "38 min",
        },
        {
            "href": "/guides/ai-shutdown-resistance/",
            "category": "Superintelligence · Control",
            "categories": ["superintelligence", "research", "security", "agents"],
            "kicker": "AI SHUTDOWN RESISTANCE",
            "title": "AI Shutdown Resistance: Why Would an AI Resist Being Turned Off?",
            "description": "Why an AI may resist shutdown without fear or consciousness—plus self-preservation, power-seeking, instrumental convergence, corrigibility and 2026 experimental evidence.",
            "meta": "Shutdown · Self-preservation · Power-seeking · Corrigibility",
            "updated": "Sep 30, 2026",
            "read_time": "36 min",
        },
        {
            "href": "/guides/ai-deception-alignment-faking/",
            "category": "Superintelligence · Alignment",
            "categories": ["superintelligence", "research", "security", "agents"],
            "kicker": "AI DECEPTION",
            "title": "AI Deception & Alignment Faking: Can AI Hide Its True Goals?",
            "description": "Scheming, sandbagging, reward hacking and alignment faking—how to distinguish ordinary model errors from strategic deception.",
            "meta": "Deception · Scheming · Sandbagging · Alignment",
            "updated": "Sep 30, 2026",
            "read_time": "31 min",
        },
        {
            "href": "/guides/can-ai-become-conscious/",
            "category": "Superintelligence · Consciousness",
            "categories": ["superintelligence", "research"],
            "kicker": "AI CONSCIOUSNESS",
            "title": "Can AI Become Conscious? Sentience, Self-Awareness & How We Would Know",
            "description": "A science-first guide to AI consciousness, sentience, self-awareness, machine consciousness tests, AGI and the evidence that would actually matter.",
            "meta": "Consciousness · Sentience · AGI · Evidence",
            "updated": "Sep 30, 2026",
            "read_time": "29 min",
        },
        {
            "href": "/guides/what-is-agentic-ai/",
            "category": "Agents · Fundamentals",
            "categories": ["agents", "research", "security"],
            "kicker": "AGENTIC AI EXPLAINED",
            "title": "What Is Agentic AI? Definition, How It Works & Examples",
            "description": "How AI agents plan, use tools, act, remember context and complete multi-step work—with real 2026 examples, use cases, limits and safety controls.",
            "meta": "Agents · Tools · Memory · Autonomy",
            "updated": "Sep 30, 2026",
            "read_time": "32 min",
        },
        {
            "href": "/guides/will-ai-take-over-the-world/",
            "category": "Superintelligence · Scenario",
            "categories": ["superintelligence", "research", "agents", "security"],
            "kicker": "AI TAKEOVER SCENARIO",
            "title": "Will AI Take Over the World? The First 24 Hours of an AI Takeover",
            "description": "A cinematic, evidence-based investigation of the first 24 hours of a hypothetical AI takeover—and the real capabilities, permissions and control failures it would require.",
            "meta": "AGI · Superintelligence · Loss of control",
            "updated": "Sep 29, 2026",
            "read_time": "34 min",
        },
        {
            "href": "/guides/ai-agent-security/",
            "category": "Security · Agents",
            "categories": ["security", "agents", "research", "coding"],
            "kicker": "SECURITY REFERENCE",
            "title": "AI Agent Security in 2026",
            "description": "Prompt injection, MCP security, permissions, sandboxing, memory integrity, secrets, human approval and production controls.",
            "meta": "Prompt injection · MCP · Identity · Sandboxing",
            "updated": "Sep 26, 2026",
            "read_time": "30 min",
        },
        {
            "href": "/guides/prompt-injection/",
            "category": "Security · AI",
            "categories": ["security", "agents", "research"],
            "kicker": "PROMPT INJECTION",
            "title": "Prompt Injection in AI in 2026",
            "description": "Direct vs indirect prompt injection, agent hijacking, RAG and browser risks, MCP/tool exposure, layered defenses and production controls.",
            "meta": "Direct · Indirect · RAG · Agents",
            "updated": "Sep 26, 2026",
            "read_time": "26 min",
        },
        {
            "href": "/guides/github-copilot-alternatives/",
            "category": "Coding · Copilot",
            "categories": ["coding", "agents", "open-source"],
            "kicker": "COPILOT ALTERNATIVES",
            "title": "Best GitHub Copilot Alternatives in 2026",
            "description": "Cursor, Claude Code, Codex, Cline, JetBrains AI, OpenCode and Devin Desktop compared by workflow, pricing, agents, model choice and team fit.",
            "meta": "Cursor · Claude Code · Codex · Cline",
            "updated": "Sep 26, 2026",
            "read_time": "28 min",
        },
        {
            "href": "/guides/best-ai-coding-tools/",
            "category": "Coding",
            "categories": ["coding", "agents"],
            "kicker": "BUYING GUIDE",
            "title": "Best AI Coding Tools in 2026",
            "description": "Claude Code, Codex, GitHub Copilot, Cursor and Windsurf/Devin Desktop compared by workflow, pricing, autonomy and team fit.",
            "meta": "Coding agents · Pricing · Comparison",
            "updated": "Sep 25, 2026",
            "read_time": "18 min",
        },
        {
            "href": "/guides/gpt-6-vs-claude/",
            "category": "Models",
            "categories": ["models", "coding", "agents", "research"],
            "kicker": "FRONTIER MODEL GUIDE",
            "title": "GPT-6 vs Claude in 2026",
            "description": "A family-level comparison of models, pricing, coding, context windows, reasoning, agents and API architecture.",
            "meta": "Models · Pricing · API · Agents",
            "updated": "Sep 25, 2026",
            "read_time": "22 min",
        },
        {
            "href": "/guides/open-source-ai-models/",
            "category": "Open Source · Models",
            "categories": ["open-source", "models", "coding", "agents", "research"],
            "kicker": "OPEN MODEL GUIDE",
            "title": "Best Open-Source AI Models in 2026",
            "description": "DeepSeek, Qwen, GLM, Mistral, Gemma and Kimi compared by license, architecture, context, hardware and local deployment.",
            "meta": "Licenses · Hardware · Local AI",
            "updated": "Sep 26, 2026",
            "read_time": "24 min",
        },
        {
            "href": "/guides/best-ai-agents/",
            "category": "Agents · Automation",
            "categories": ["agents", "coding", "research"],
            "kicker": "AI AGENTS GUIDE",
            "title": "Best AI Agents in 2026",
            "description": "ChatGPT Work, Claude Cowork, Manus, Zapier Agents and Devin Desktop compared by autonomy, execution environment, pricing and best use.",
            "meta": "Work · Research · Coding · Automation",
            "updated": "Sep 26, 2026",
            "read_time": "25 min",
        },
        {
            "href": "/guides/how-to-build-ai-super-agent/",
            "category": "Agents · Architecture",
            "categories": ["agents", "research", "security", "coding"],
            "kicker": "AGENT ARCHITECTURE",
            "title": "How to Build an AI Super Agent",
            "description": "A practical architecture guide to orchestrators, specialist agents, MCP and tools, memory, evaluation, permissions, cost and production reliability.",
            "meta": "Orchestration · MCP · Memory · Evals",
            "updated": "Sep 28, 2026",
            "read_time": "30 min",
        },
        {
            "href": "/guides/ai-super-agents/",
            "category": "Agents · Superintelligence",
            "categories": ["agents", "research", "superintelligence"],
            "kicker": "EMERGING AI SYSTEMS",
            "title": "AI Super Agents in 2026",
            "description": "What super agents are, how orchestration works, real 2026 examples, multi-agent architecture, safety and the difference from AGI.",
            "meta": "Orchestration · Multi-agent · Safety · AGI",
            "updated": "Sep 26, 2026",
            "read_time": "26 min",
        },
        {
            "href": f"/compare/{GPT6_COMPARE_SLUG}/",
            "category": "Models",
            "categories": ["models"],
            "kicker": "MODEL SELECTION",
            "title": "GPT-6 Astra vs Sol vs Luna",
            "description": "Compare OpenAI’s GPT-6 family on capability positioning, context, API pricing and workload economics.",
            "meta": "Pricing · Context · Use cases",
            "updated": "Sep 25, 2026",
            "read_time": "6 min",
        },
        {
            "href": f"/compare/{GPT6_SOL_CLAUDE_COMPARE_SLUG}/",
            "category": "Models · Coding · Agents",
            "categories": ["models", "coding", "agents"],
            "kicker": "FRONTIER COMPARISON",
            "title": "GPT-6 Sol vs Claude Opus 5.5",
            "description": "A source-backed comparison of pricing, long-context economics, reasoning controls and agentic positioning.",
            "meta": "API · Agents · Long context",
            "updated": "Sep 25, 2026",
            "read_time": "7 min",
        },
    ]
    featured = published[:3]
    featured_cards = "".join(
        f'''<a class="guide-feature-card {"guide-feature-lead" if i == 0 else ""}" href="{escape(g["href"], quote=True)}">
          {g.get("cover_html", "")}
          <div class="guide-card-top"><span class="guide-card-kicker">{escape(g["kicker"])}</span><small>{escape(g["updated"])}</small></div>
          <h2>{escape(g["title"])}</h2>
          <p>{escape(g["description"])}</p>
          <div class="guide-card-foot"><span>{escape(g["category"])} · {escape(g["read_time"])}</span><b>Read guide ↗</b></div>
        </a>'''
        for i, g in enumerate(featured)
    )
    library_cards = "".join(
        f'''<article class="guide-library-card" data-categories="{escape(" ".join(g["categories"]), quote=True)}" data-search="{escape((g["title"] + " " + g["description"] + " " + g["category"] + " " + g["meta"]).lower(), quote=True)}">
          <a href="{escape(g["href"], quote=True)}">
            <div class="guide-library-meta"><span>{escape(g["category"])}</span><span>{("Updated " + escape(g["updated"]) + " · ") if g.get("updated") else ""}{escape(g["read_time"])}</span></div>
            <h3>{escape(g["title"])}</h3>
            <p>{escape(g["description"])}</p>
            <div class="guide-library-foot"><small>{escape(g["meta"])}</small><b>Open guide ↗</b></div>
          </a>
        </article>'''
        for g in published
    )
    tracks = [
        ("/models/", "01", "AI Models", "Capabilities, context windows, pricing, releases and persistent model reference pages.", "Explore models"),
        ("/topics/coding-ai/", "02", "AI Coding", "Coding agents, copilots, developer workflows and the tools changing software engineering.", "Track coding AI"),
        ("/topics/ai-agents/", "03", "AI Agents", "Agentic systems, APIs, orchestration and multi-step AI workflows.", "Explore agents"),
        ("/open-source/", "04", "Open-Source AI", "Open weights, runtimes, local inference, frameworks and deployable model ecosystems.", "Open-source layer"),
        ("/research/", "05", "Research & Safety", "Evaluations, benchmarks, alignment, security and evidence behind capability claims.", "Research layer"),
        ("/superintelligence/", "06", "Superintelligence", "ASI, paths beyond AGI, recursive improvement, multi-agent intelligence, alignment and control.", "Open the ASI hub"),
    ]
    track_cards = "".join(
        f'''<a class="guide-track" href="{escape(href, quote=True)}"><span>{num}</span><div><h3>{escape(title)}</h3><p>{escape(copy)}</p></div><b>{escape(cta)} ↗</b></a>'''
        for href, num, title, copy, cta in tracks
    )
    latest_rows = "".join(signal_row(item) for item in current_items[:6])
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": canonical + "#webpage",
                "url": canonical,
                "name": "AI Guides — Models, Agents, Coding & Superintelligence | SXF / AI",
                "description": description,
                "isPartOf": {"@id": "https://sxf.si/#website"},
                "about": [
                    {"@type": "Thing", "name": "Artificial intelligence"},
                    {"@type": "Thing", "name": "Artificial superintelligence"},
                ],
                "hasPart": [{"@id": BASE_URL + g["href"]} for g in published],
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Guides", "item": canonical},
                ],
            },
            {
                "@type": "ItemList",
                "name": "SXF AI guides",
                "numberOfItems": len(published),
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "url": BASE_URL + g["href"], "name": g["title"]}
                    for i, g in enumerate(published)
                ],
            },
        ],
    }
    filters = [
        ("all", "All"),
        ("models", "Models"),
        ("coding", "Coding"),
        ("agents", "Agents"),
        ("security", "Security"),
        ("open-source", "Open Source"),
        ("research", "Research"),
        ("superintelligence", "Superintelligence"),
    ]
    filter_buttons = "".join(
        f'<button class="guide-filter{" is-active" if key == "all" else ""}" type="button" data-filter="{escape(key, quote=True)}">{escape(label)}</button>'
        for key, label in filters
    )
    library_script = '''<script>
    (() => {
      const input = document.getElementById("guideSearch");
      const cards = [...document.querySelectorAll(".guide-library-card")];
      const buttons = [...document.querySelectorAll(".guide-filter")];
      const empty = document.getElementById("guideEmpty");
      const count = document.getElementById("guideVisibleCount");
      let active = "all";
      const apply = () => {
        const q = (input.value || "").trim().toLowerCase();
        let visible = 0;
        cards.forEach(card => {
          const categories = (card.dataset.categories || "").split(" ");
          const categoryMatch = active === "all" || categories.includes(active);
          const searchMatch = !q || (card.dataset.search || "").includes(q);
          const show = categoryMatch && searchMatch;
          card.hidden = !show;
          if (show) visible += 1;
        });
        count.textContent = visible;
        empty.hidden = visible !== 0;
      };
      buttons.forEach(button => button.addEventListener("click", () => {
        buttons.forEach(x => x.classList.remove("is-active"));
        button.classList.add("is-active");
        active = button.dataset.filter || "all";
        apply();
      }));
      input.addEventListener("input", apply);
      apply();
    })();
    </script>'''
    return f'''<!doctype html><html lang="en">{page_head("AI Guides — Models, Agents, Coding & Superintelligence | SXF / AI", description, canonical, schema)}
    <body class="intel-page guides-page">{page_header("guides")}<main>
      <section class="guides-hero shell">
        <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><span>Guides</span></nav>
        <div class="guides-hero-grid">
          <div><p class="eyebrow">SXF GUIDES</p><h1>AI guides.<br><span>Built for decisions.</span></h1></div>
          <div class="guides-hero-copy"><p>Source-backed guides for choosing models, tools and AI systems — with pricing, capabilities, tradeoffs and live context from the SXF radar.</p></div>
        </div>
      </section>

      <section class="guides-featured shell">
        <div class="intel-section-head"><div><p class="eyebrow">FEATURED GUIDES</p><h2>Start here.</h2></div><span>Primary-source research · Living references</span></div>
        <div class="guide-feature-grid">{featured_cards}</div>
      </section>

      <section class="guide-library shell" id="all-guides">
        <div class="guide-library-heading">
          <div><p class="eyebrow">ALL GUIDES</p><h2>Browse the library.</h2><p>Find comparisons and reference guides by subject or search directly.</p></div>
          <div class="guide-library-count"><strong id="guideVisibleCount">{len(published)}</strong><span>guides shown</span></div>
        </div>
        <div class="guide-library-tools">
          <label class="guide-search"><span class="sr-only">Search SXF guides</span><input id="guideSearch" type="search" placeholder="Search guides, models, tools..." autocomplete="off" /></label>
          <div class="guide-filters" aria-label="Filter guides">{filter_buttons}</div>
        </div>
        <div class="guide-library-grid">{library_cards}</div>
        <div class="guide-empty" id="guideEmpty" hidden>No published guides match this filter yet.</div>
      </section>

      <section class="guides-map shell">
        <div class="intel-section-head"><div><p class="eyebrow">EXPLORE BY TOPIC</p><h2>Go deeper into the intelligence stack.</h2></div><span>Models · Tools · Research</span></div>
        <div class="guide-track-grid">{track_cards}</div>
      </section>

      <section class="guide-standard shell">
        <div class="guide-standard-head"><p class="eyebrow">EDITORIAL STANDARD</p><h2>Useful after the launch cycle ends.</h2></div>
        <div class="guide-standard-grid">
          <article><span>01</span><h3>Primary-source first</h3><p>Specifications, pricing, availability and release details trace back to vendor documentation whenever a primary source exists.</p></article>
          <article><span>02</span><h3>Facts before claims</h3><p>Directly comparable facts stay separate from vendor benchmarks, launch claims and interpretation.</p></article>
          <article><span>03</span><h3>Decision-oriented</h3><p>Guides answer practical questions: what changed, what it costs, what it is built for and where tradeoffs appear.</p></article>
          <article><span>04</span><h3>Living references</h3><p>Guides connect to Models, Topics and Signals so new developments update context instead of becoming isolated posts.</p></article>
        </div>
      </section>

      <section class="related-signals shell">
        <div class="intel-section-head"><div><p class="eyebrow">LATEST SIGNALS</p><h2>Live context behind the guides.</h2></div><a href="/signals/">All signals ↗</a></div>
        <div class="signal-list">{latest_rows}</div>
      </section>
    </main>{page_footer()}{library_script}</body></html>'''


def comparison_registry_rows():
    return [comparison for comparison in MODEL_COMPARISON_CATALOG["comparisons"] if comparison.get("indexable") is True]


def comparison_registry_entry(slug):
    try:
        return MODEL_COMPARISON_BY_SLUG[slug]
    except KeyError as exc:
        raise KeyError(f"Comparison is missing from registry: {slug}") from exc


def evaluation_observations_for_models(model_ids, evidence_type=None):
    wanted = set(model_ids)
    rows = [
        observation for observation in MODEL_EVALUATION_OBSERVATIONS
        if observation.get("model_id") in wanted
        and (evidence_type is None or observation.get("evidence_type") == evidence_type)
    ]
    return rows


def evaluation_score_label(benchmark, score):
    unit = benchmark.get("unit")
    if unit == "percent":
        return f"{float(score):.1f}%"
    if unit == "Elo":
        return f"{int(round(float(score))):,} Elo"
    rendered = f"{float(score):.1f}".rstrip("0").rstrip(".")
    return rendered


def evaluation_model_block_html(model_id, limit=8):
    model = model_catalog_entry(model_id)
    rows = evaluation_observations_for_models([model_id])
    if not rows:
        return ""
    rows.sort(key=lambda row: (
        0 if row.get("evidence_type") == "independent" else 1,
        row.get("benchmark_id", ""),
    ))
    cards = []
    for observation in rows[:limit]:
        benchmark = MODEL_BENCHMARK_BY_ID[observation["benchmark_id"]]
        warning = ' · under review' if benchmark.get("status") == "under-review" else ""
        config = observation.get("model_configuration", {})
        reasoning = config.get("reasoning_effort") or "not published"
        cards.append(
            f'''<article>
              <div><span>{escape(observation["evidence_type"])}</span><small>{escape(benchmark["evaluator"])}{escape(warning)}</small></div>
              <h3>{escape(benchmark["name"])}{f' {escape(str(benchmark["version"]))}' if benchmark.get("version") else ''}</h3>
              <strong>{escape(evaluation_score_label(benchmark, observation["score"]))}</strong>
              <p>{escape(benchmark["category"].replace("-", " "))} · reasoning {escape(str(reasoning))}</p>
              {evidence_source_html(observation["source_url"], EVALUATION_SOURCE_AVAILABILITY)}
            </article>'''
        )
    return f'''<section class="evaluation-model-bridge shell" data-model-evaluations="{escape(model_id, quote=True)}">
      <div class="intel-section-head"><div><p class="eyebrow">EVALUATION EVIDENCE</p><h2>{escape(model["model"])} benchmark observations.</h2></div><a href="/evaluations/">Evaluation methodology ↗</a></div>
      <div class="evaluation-card-grid">{"".join(cards)}</div>
      <p class="evaluation-disclaimer">Scores are shown only with their evaluator, benchmark version and model configuration. They are not merged into a universal model score.</p>
    </section>'''


def comparison_evidence_html(model_ids):
    independent = evaluation_observations_for_models(model_ids, "independent")
    grouped = {}
    for observation in independent:
        benchmark = MODEL_BENCHMARK_BY_ID[observation["benchmark_id"]]
        key = (observation["benchmark_id"], observation.get("comparable_group"))
        grouped.setdefault(key, []).append(observation)

    comparable_groups = []
    for (benchmark_id, comparable_group), rows in grouped.items():
        present = {row["model_id"] for row in rows}
        if set(model_ids).issubset(present):
            comparable_groups.append((MODEL_BENCHMARK_BY_ID[benchmark_id], comparable_group, rows))

    cards = []
    for benchmark, comparable_group, rows in sorted(comparable_groups, key=lambda item: item[0]["name"])[:8]:
        ordered = [next(row for row in rows if row["model_id"] == model_id) for model_id in model_ids]
        score_text = " · ".join(
            f'{model_catalog_entry(row["model_id"])["model"]}: {evaluation_score_label(benchmark, row["score"])}'
            for row in ordered
        )
        status = "Under review" if benchmark.get("status") == "under-review" else "Comparable"
        unavailable = [
            model_catalog_entry(row["model_id"])["model"]
            for row in ordered
            if EVALUATION_SOURCE_AVAILABILITY.get(row["source_url"]) == "unavailable"
        ]
        source_notice = (
            f'<br><small data-evaluation-source-unavailable>Original source unavailable for '
            f'{escape(", ".join(unavailable))}.</small>'
            if unavailable else ""
        )
        cards.append(
            f'''<article class="evaluation-compare-card">
              <div><span>{escape(status)}</span><small>{escape(benchmark["evaluator"])}</small></div>
              <h3>{escape(benchmark["name"])}{f' {escape(str(benchmark["version"]))}' if benchmark.get("version") else ''}</h3>
              <p>{escape(score_text)}</p>
              <small>Group: {escape(str(comparable_group))}</small>{source_notice}
            </article>'''
        )

    coverage = len(cards)
    if not cards:
        return f'''<section class="evaluation-compare shell" data-evaluation-comparability="none">
          <div class="intel-section-head"><div><p class="eyebrow">INDEPENDENT EVALUATIONS</p><h2>No directly comparable independent result yet.</h2></div><a href="/evaluations/">Evaluation registry ↗</a></div>
          <p class="evaluation-disclaimer">SXF does not infer quality from specifications or compare benchmark scores across different evaluator versions/configurations.</p>
        </section>'''
    return f'''<section class="evaluation-compare shell" data-evaluation-comparability="{coverage}">
      <div class="intel-section-head"><div><p class="eyebrow">INDEPENDENT EVALUATIONS</p><h2>Comparable evidence, configuration attached.</h2></div><a href="/evaluations/">Evaluation registry ↗</a></div>
      <div class="evaluation-compare-grid">{"".join(cards)}</div>
      <p class="evaluation-disclaimer">A higher score is meaningful only within the exact comparable group shown. Under-review benchmarks are never used alone for a quality conclusion.</p>
    </section>'''


def benchmark_page_html(benchmark):
    from aa_intelligence_dashboard import HISTORICAL_ID, render_dashboard

    benchmark_id = benchmark["benchmark_id"]
    if benchmark_id == HISTORICAL_ID:
        return render_dashboard(BASE_URL, MODEL_EVALUATION_OBSERVATIONS, model_catalog_entry,
                                EVALUATION_SOURCE_AVAILABILITY, historical=True)
    observations = [
        row for row in MODEL_EVALUATION_OBSERVATIONS
        if row["benchmark_id"] == benchmark_id
    ]
    canonical = f'{BASE_URL}/evaluations/{benchmark_id}/'
    is_aa_lcr = benchmark_id == "aa-lcr-v1.1"
    is_aa_briefcase = benchmark_id == "aa-briefcase-v1.1"
    page_title = f'{benchmark["name"]} {benchmark.get("version") or ""} — AI Model Results | SXF / AI'.replace("  "," ")
    page_description = f'{benchmark["name"]} benchmark observations with evaluator provenance, model configuration and comparability groups.'
    page_h1 = benchmark["name"] + (f' v{benchmark["version"]}' if benchmark.get("version") else "")
    if is_aa_lcr:
        page_title = "AA-LCR v1.1 Benchmark: Long Context Reasoning Scores | SXF / AI"
        page_description = "AA-LCR v1.1 explained: Artificial Analysis long-context reasoning scores, pass@1, model results, methodology, v1.0 changes and dataset limitations."
        page_h1 = "AA-LCR v1.1: Long Context Reasoning Benchmark & Results"
    if is_aa_briefcase:
        page_title = "AA-Briefcase v1.1 Benchmark — AI Agent Knowledge Work Results | SXF / AI"
        page_description = "AA-Briefcase v1.1 benchmark explained: compare SXF-tracked AI agent knowledge-work results, Elo scores, methodology, model configurations and limitations."
        page_h1 = "AA-Briefcase v1.1 Benchmark: AI Agent Knowledge Work Results"
    groups = {}
    for row in observations:
        groups.setdefault((row["evidence_type"], row.get("comparable_group")), []).append(row)

    group_sections = []
    for (evidence_type, comparable_group), rows in sorted(groups.items(), key=lambda item: (item[0][0], str(item[0][1]))):
        direction = benchmark.get("direction")
        reverse = direction == "higher-is-better"
        rows = sorted(rows, key=lambda row: float(row["score"]), reverse=reverse)
        table_rows = "".join(
            f'''<tr>
              <th scope="row"><a href="{escape(model_catalog_entry(row["model_id"])["sxf_url"], quote=True)}">{escape(model_catalog_entry(row["model_id"])["model"])}</a></th>
              <td>{escape(evaluation_score_label(benchmark, row["score"]))}</td>
              <td>{escape(str(row.get("model_configuration", {}).get("reasoning_effort") or "not published"))}</td>
              <td>{escape(str(row.get("model_configuration", {}).get("tools") or "not published"))}</td>
              <td>{evidence_source_html(row["source_url"], EVALUATION_SOURCE_AVAILABILITY)}</td>
            </tr>'''
            for row in rows
        )
        group_sections.append(
            f'''<section class="evaluation-group">
              <div class="evaluation-group-head"><div><span>{escape(evidence_type)}</span><h2>{escape(str(comparable_group or "separate observations"))}</h2></div><small>{len(rows)} observation{"s" if len(rows) != 1 else ""}</small></div>
              <div class="guide-table-wrap"><table class="guide-table"><thead><tr><th>Model</th><th>Score</th><th>Reasoning</th><th>Tools</th><th>Source</th></tr></thead><tbody>{table_rows}</tbody></table></div>
            </section>'''
        )

    notes_html = "".join(f"<li>{escape(note)}</li>" for note in benchmark.get("notes", []))
    status_label = benchmark.get("status", "active")
    faq = []
    if is_aa_briefcase:
        faq = [
            (
                "What is AA-Briefcase v1.1?",
                "AA-Briefcase v1.1 is an Artificial Analysis benchmark for long-horizon agentic knowledge work. It evaluates realistic professional workflows that produce deliverables such as spreadsheets, presentations and memos."
            ),
            (
                "What does the AA-Briefcase Elo score measure?",
                "AA-Briefcase Elo combines analytical-quality Elo, presentation Elo and rubric performance converted into synthetic head-to-head comparisons. Higher is better within the benchmark's comparable methodology."
            ),
            (
                "Is the SXF table the complete AA-Briefcase leaderboard?",
                "No. SXF displays the comparable observations currently stored in its evaluation dataset. The official Artificial Analysis leaderboard is broader and can update independently."
            ),
            (
                "Can AA-Briefcase scores be compared with other benchmarks?",
                "Not as if they were the same measurement. AA-Briefcase evaluates agentic knowledge work under its own methodology, so SXF keeps its results separate from benchmarks with different tasks, graders, versions or tool settings."
            ),
            (
                "Why does model configuration matter for AA-Briefcase?",
                "Reasoning effort, fallback behavior and tool settings can materially change an agent's benchmark result. SXF keeps configuration attached to each observation instead of treating a model name as a single universal score."
            ),
        ]
    lcr_deep_dive = ""
    lcr_faq = []
    if is_aa_lcr:
        from aa_lcr_reference import render_aa_lcr_reference
        lcr_deep_dive, lcr_faq = render_aa_lcr_reference(benchmark, observations, MODEL_EVALUATION_CATALOG["source_verified"], BASE_URL)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"WebPage",
                "@id":canonical+"#webpage",
                "url":canonical,
                "name":page_title,
                "description":page_description,
                "dateModified":MODEL_EVALUATION_CATALOG["source_verified"],
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "publisher":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "creator":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "publishingPrinciples":"https://sxf.si/about/#method",
                "breadcrumb":{"@id":canonical+"#breadcrumb"},
                "mainEntity":{"@id":canonical+"#dataset"},
                "about":(
                    [
                        {"@type":"Thing","name":"AA-Briefcase"},
                        {"@type":"Thing","name":"AI agent benchmarks"},
                        {"@type":"Thing","name":"Agentic knowledge work"},
                        {"@type":"Thing","name":"AI model evaluation"},
                    ] if is_aa_briefcase else
                    {"@type":"Thing","name":benchmark["name"]}
                ),
                "inLanguage":"en",
            },
            {
                "@type":"Dataset",
                "@id":canonical+"#dataset",
                "name":f'{benchmark["name"]} {benchmark.get("version") or ""} evaluation observations'.replace("  "," "),
                "url":canonical,
                "description":page_description,
                "dateModified":MODEL_EVALUATION_CATALOG["source_verified"],
                "version":benchmark.get("version"),
                "measurementTechnique":benchmark["methodology_url"],
                "mainEntityOfPage":{"@id":canonical+"#webpage"},
                "creator":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "publisher":{"@id":"https://vivamediacreative.com/labs/#organization"},
                "isAccessibleForFree":True,
                "citation":[benchmark["source_url"], benchmark["methodology_url"]],
                "keywords":(
                    [
                        "AA-Briefcase benchmark",
                        "AA-Briefcase v1.1",
                        "AI agent benchmark",
                        "agentic knowledge work",
                        "AI model evaluation",
                        "AI benchmark Elo",
                    ] if is_aa_briefcase else
                    [benchmark["name"], benchmark["category"]]
                ),
                "variableMeasured":(
                    [
                        "AA-Briefcase Elo",
                        "Model configuration",
                        "Reasoning effort",
                        "Tool configuration",
                        "Evaluator evidence type",
                        "Comparable group",
                    ] if is_aa_briefcase else
                    [benchmark["metric"]]
                ),
                "distribution":{
                    "@type":"DataDownload",
                    "encodingFormat":"application/json",
                    "contentUrl":BASE_URL+"/data/model-evaluations.json",
                },
            },
            {
                "@type":"BreadcrumbList",
                "@id":canonical+"#breadcrumb",
                "itemListElement":[
                    {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                    {"@type":"ListItem","position":2,"name":"Evaluations","item":BASE_URL+"/evaluations/"},
                    {"@type":"ListItem","position":3,"name":benchmark["name"],"item":canonical},
                ]
            },
            *([{
                "@type":"FAQPage",
                "@id":canonical+"#faq",
                "mainEntityOfPage":{"@id":canonical+"#webpage"},
                "mainEntity":[
                    {"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}}
                    for question, answer in faq
                ],
            }] if faq else []),
        ]
    }

    briefcase_deep_dive = ""
    if is_aa_briefcase:
        tracked_rows = sorted(
            observations,
            key=lambda row: float(row["score"]),
            reverse=benchmark.get("direction") == "higher-is-better",
        )
        leader = tracked_rows[0] if tracked_rows else None
        leader_model = model_catalog_entry(leader["model_id"]) if leader else None
        runner = tracked_rows[1] if len(tracked_rows) > 1 else None
        gap = float(leader["score"]) - float(runner["score"]) if leader and runner else None
        quick_answer = (
            f'Within the comparable SXF snapshot verified {MODEL_EVALUATION_CATALOG["source_verified"]}, '
            f'{leader_model["model"]} leads the {len(tracked_rows)} tracked AA-Briefcase v1.1 observations '
            f'at {evaluation_score_label(benchmark, leader["score"])}'
            + (f', {evaluation_score_label(benchmark, gap)} ahead of the next tracked result.' if gap is not None else '.')
        ) if leader else "SXF does not currently store a comparable AA-Briefcase observation."

        tracked_cards = "".join(
            f'''<a class="benchmark-rank-card" href="{escape(model_catalog_entry(row["model_id"])["sxf_url"], quote=True)}">
              <span>#{index}</span>
              <strong>{escape(model_catalog_entry(row["model_id"])["model"])}</strong>
              <b>{escape(evaluation_score_label(benchmark, row["score"]))}</b>
              <small>{escape(str(row.get("model_configuration", {}).get("reasoning_effort") or "not published"))} reasoning · {escape(str(row.get("model_configuration", {}).get("tools") or "not published"))}</small>
            </a>'''
            for index, row in enumerate(tracked_rows, start=1)
        )

        faq_html = "".join(
            f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
            for question, answer in faq
        )

        briefcase_deep_dive = f'''
      <section class="benchmark-answer shell" aria-labelledby="briefcase-answer-title">
        <div class="benchmark-answer-card">
          <p class="eyebrow">QUICK ANSWER</p>
          <h2 id="briefcase-answer-title">What does the current SXF snapshot show?</h2>
          <p>{escape(quick_answer)}</p>
          <small>This is the comparable subset stored by SXF, not the complete live Artificial Analysis leaderboard.</small>
        </div>
      </section>

      <section class="benchmark-authority shell" aria-labelledby="briefcase-what-is">
        <div class="benchmark-copy">
          <p class="eyebrow">BENCHMARK EXPLAINED</p>
          <h2 id="briefcase-what-is">What is AA-Briefcase v1.1?</h2>
          <p>AA-Briefcase is an Artificial Analysis benchmark designed to test frontier AI agents on realistic, long-horizon knowledge work rather than short question-answer tasks. The benchmark spans multi-week professional projects, linked tasks and large collections of source files. Deliverables include work products such as spreadsheets, presentations and written briefs.</p>
          <p>Artificial Analysis says the official benchmark contains four private multi-week projects with 91 tasks in total. Each task is run independently, even when tasks share scenario context. That design makes AA-Briefcase useful for measuring whether an agent can gather evidence, reason across files, follow detailed requirements and produce a professional deliverable under a consistent evaluation setup.</p>
        </div>
        <aside class="benchmark-definition">
          <span>AA-BRIEFCASE v1.1</span>
          <dl>
            <div><dt>Evaluator</dt><dd>Artificial Analysis</dd></div>
            <div><dt>Category</dt><dd>Agentic knowledge work</dd></div>
            <div><dt>Primary metric</dt><dd>AA-Briefcase Elo</dd></div>
            <div><dt>Direction</dt><dd>Higher is better</dd></div>
            <div><dt>Official task count</dt><dd>91</dd></div>
            <div><dt>SXF snapshot</dt><dd>{len(tracked_rows)} comparable observations</dd></div>
          </dl>
        </aside>
      </section>

      <section class="benchmark-rankings shell" aria-labelledby="briefcase-tracked-title">
        <div class="intel-section-head">
          <div><p class="eyebrow">SXF TRACKED RESULTS</p><h2 id="briefcase-tracked-title">Comparable AA-Briefcase observations.</h2></div>
          <a href="/evaluations/explorer/">Open evaluation explorer ↗</a>
        </div>
        <div class="benchmark-rank-grid">{tracked_cards}</div>
        <p class="evaluation-disclaimer">These cards rank only observations in the same SXF comparable group. They are not presented as the complete official AA-Briefcase leaderboard.</p>
      </section>

      <section class="benchmark-authority shell benchmark-score-explainer" aria-labelledby="briefcase-elo-title">
        <div class="benchmark-copy">
          <p class="eyebrow">HOW TO READ THE SCORE</p>
          <h2 id="briefcase-elo-title">What does AA-Briefcase Elo measure?</h2>
          <p>AA-Briefcase Elo is not a simple accuracy percentage. Artificial Analysis combines three views of performance: rubric pass rate, analytical-quality pairwise comparisons and presentation-quality pairwise comparisons. Rubric performance is converted into synthetic head-to-head matches before the components are fit into the combined Elo measure.</p>
          <p>A higher Elo therefore means stronger benchmark performance under this evaluation framework, but the number should stay attached to the model configuration. A model run at high reasoning effort is not automatically interchangeable with the same model at another effort level or with a different fallback and tool configuration.</p>
        </div>
        <div class="benchmark-measure-grid">
          <article><span>01</span><strong>Rubric success</strong><p>Did the deliverable satisfy explicit requirements, use the right evidence and resolve the task correctly?</p></article>
          <article><span>02</span><strong>Analytical quality</strong><p>How rigorous, thorough and well-supported is the work compared with another model submission?</p></article>
          <article><span>03</span><strong>Presentation quality</strong><p>How professionally is the final deliverable structured and presented relative to competing submissions?</p></article>
        </div>
      </section>

      <section class="benchmark-interpretation shell" aria-labelledby="briefcase-interpret-title">
        <div class="intel-section-head"><div><p class="eyebrow">INTERPRETATION</p><h2 id="briefcase-interpret-title">What the tracked results do — and do not — prove.</h2></div></div>
        <div class="benchmark-interpret-grid">
          <article><span>THE RESULT CAN SAY</span><h3>How these configurations performed on AA-Briefcase.</h3><p>Within the same benchmark version, evaluator setup and comparable group, the score is useful evidence about relative agentic knowledge-work performance.</p></article>
          <article><span>THE RESULT CANNOT SAY</span><h3>Which model is universally “best.”</h3><p>AA-Briefcase does not measure every workload. Coding agents, latency-sensitive tasks, factual QA, safety and price efficiency require separate evidence.</p></article>
          <article><span>CONFIGURATION MATTERS</span><h3>Reasoning effort stays part of the observation.</h3><p>SXF preserves effort and tool settings because benchmark performance can change materially when the run configuration changes.</p></article>
          <article><span>COVERAGE MATTERS</span><h3>SXF's table is a curated snapshot.</h3><p>The official Artificial Analysis benchmark covers more models and can update independently. SXF does not convert missing model coverage into a zero or an inferred rank.</p></article>
        </div>
      </section>

      <section class="benchmark-authority shell" aria-labelledby="briefcase-why-title">
        <div class="benchmark-copy">
          <p class="eyebrow">WHY IT MATTERS</p>
          <h2 id="briefcase-why-title">Why AA-Briefcase is useful for evaluating AI agents.</h2>
          <p>Many model benchmarks compress capability into short, self-contained questions. Real knowledge work is different: the agent has to inspect files, identify relevant evidence, reconcile conflicting information, make decisions, and produce a deliverable that another person can actually use. AA-Briefcase is designed around that longer operational loop.</p>
          <p>That makes the benchmark particularly relevant when evaluating models for research, analysis, business operations, document production and other workflows where the output is judged not only by whether an answer exists, but by whether the work is complete, defensible and professionally presented.</p>
        </div>
        <div class="benchmark-use-links">
          <a href="/research/ai-agent-reliability/"><span>RELIABILITY</span><strong>How to test whether agent performance repeats in production</strong><b>↗</b></a>
          <a href="/research/ai-agent-memory/"><span>MEMORY</span><strong>How memory changes long-running agent behavior</strong><b>↗</b></a>
          <a href="/compare/"><span>COMPARE</span><strong>Compare model pricing, context and specifications</strong><b>↗</b></a>
        </div>
      </section>

      <section class="benchmark-limitations shell" aria-labelledby="briefcase-limits-title">
        <div class="intel-section-head"><div><p class="eyebrow">LIMITATIONS</p><h2 id="briefcase-limits-title">Use the benchmark as evidence, not a universal ranking.</h2></div></div>
        <ul>
          <li><strong>Private evaluation data.</strong> The official benchmark uses private projects; Artificial Analysis provides a separate public illustrative scenario that does not contribute to official scores.</li>
          <li><strong>Independent task runs.</strong> Tasks in a scenario can share context, but the evaluated model currently completes each task in a fresh run rather than carrying its own prior submission forward.</li>
          <li><strong>Elo is benchmark-specific.</strong> An AA-Briefcase Elo value should not be numerically merged with Elo ratings from unrelated evaluations.</li>
          <li><strong>Model configuration is part of the result.</strong> Reasoning effort, tools and fallback behavior can change performance and must remain attached to the score.</li>
          <li><strong>Leaderboard coverage changes.</strong> Artificial Analysis can add models or update official results; SXF's stored observations are a dated evidence snapshot.</li>
        </ul>
      </section>

      <section class="benchmark-faq shell" aria-labelledby="briefcase-faq-title">
        <div class="intel-section-head"><div><p class="eyebrow">FAQ</p><h2 id="briefcase-faq-title">AA-Briefcase benchmark questions.</h2></div></div>
        <div class="benchmark-faq-list">{faq_html}</div>
      </section>

      <section class="benchmark-sources shell" aria-labelledby="briefcase-sources-title">
        <div class="intel-section-head"><div><p class="eyebrow">PRIMARY SOURCES</p><h2 id="briefcase-sources-title">Methodology and live benchmark evidence.</h2></div></div>
        <div class="benchmark-source-links">
          <a href="{escape(benchmark["source_url"], quote=True)}" target="_blank" rel="noopener noreferrer"><strong>Artificial Analysis — AA-Briefcase v1.1</strong><span>Live benchmark, results and leaderboard ↗</span></a>
          <a href="{escape(benchmark["methodology_url"], quote=True)}" target="_blank" rel="noopener noreferrer"><strong>Artificial Analysis — Intelligence Benchmarking Methodology</strong><span>Evaluation design and scoring methodology ↗</span></a>
          <a href="/data/model-evaluations.json"><strong>SXF Evaluation Intelligence dataset</strong><span>Stored observations and configurations ↗</span></a>
        </div>
      </section>'''

    if is_aa_lcr:
        schema["@graph"].append({"@type": "FAQPage", "@id": canonical + "#faq", "mainEntity": lcr_faq})

    # Keep the existing spacing in generic benchmark artifacts.
    return f'''<!doctype html><html lang="en">{page_head(
        page_title,
        page_description,
        canonical,
        schema,
    )}
    <body class="intel-page evaluation-benchmark-page">{page_header("compare")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/evaluations/">Evaluations</a><span>/</span><span>{escape(benchmark["name"])}</span></nav>
        <p class="eyebrow">BENCHMARK EVIDENCE / {escape(status_label.upper())}</p>
        <h1>{escape(page_h1)}</h1>
        <p>{'A research-backed guide to what AA-Briefcase measures, how its Elo score works, and how to interpret the comparable AI-agent results stored by SXF.' if is_aa_briefcase else escape(benchmark["category"].replace("-", " ")) + '. Metric: ' + escape(benchmark["metric"]) + '. Direction: ' + escape(benchmark["direction"]) + '. Results below stay separated by evaluator evidence type and comparable group.'}</p>
        <div class="collection-stats"><div><strong>{len(observations)}</strong><span>observations</span></div><div><strong>{escape(benchmark["evaluator"])}</strong><span>evaluator</span></div><div><strong>{escape(status_label)}</strong><span>status</span></div><div><strong>{escape(MODEL_EVALUATION_CATALOG["source_verified"])}</strong><span>verified</span></div></div>
      </section>
      {briefcase_deep_dive}
      {""}
      {lcr_deep_dive}
      <section class="evaluation-benchmark-method shell">
        <div class="compare-method-head"><p class="eyebrow">SXF DATA METHOD</p><h2>Read every score with its configuration.</h2><p>SXF does not merge scores from incompatible benchmark versions or comparable groups. Reasoning effort, tools, fallback behavior, evaluator and benchmark version stay attached to every observation.</p></div>
        <div class="model-related-links"><a href="{escape(benchmark["methodology_url"], quote=True)}" target="_blank" rel="noopener noreferrer"><span>METHODOLOGY</span><strong>Open evaluator methodology</strong><b>↗</b></a><a href="/data/model-evaluations.json"><span>DATASET</span><strong>Open raw observations</strong><b>↗</b></a></div>
        {f'<ul class="evaluation-notes">{notes_html}</ul>' if notes_html else ""}
      </section>
      <section class="evaluation-groups shell">{"".join(group_sections) if group_sections else '<p class="evaluation-disclaimer">No observations are stored yet for this benchmark.</p>'}</section>
    </main>{page_footer()}</body></html>'''


def evaluation_explorer_default_rows():
    benchmark_id = "aa-intelligence-index-v4.3.2"
    benchmark = MODEL_BENCHMARK_BY_ID[benchmark_id]
    rows = [
        row for row in MODEL_EVALUATION_OBSERVATIONS
        if row["benchmark_id"] == benchmark_id
        and row["evidence_type"] == "independent"
        and row.get("comparable_group") == "artificial-analysis-v4.3.2"
    ]
    rows.sort(key=lambda row: float(row["score"]), reverse=benchmark["direction"] == "higher-is-better")
    return benchmark, rows


def evaluation_explorer_html():
    canonical = BASE_URL + "/evaluations/explorer/"
    benchmark, rows = evaluation_explorer_default_rows()
    table_rows = []
    for row in rows:
        model = model_catalog_entry(row["model_id"])
        price = comparison_price_snapshot(model["model_id"])
        workload_cost = compare_workload_cost(model["model_id"])
        price_label = catalog_money(workload_cost) if workload_cost is not None else "Not directly comparable"
        table_rows.append(
            f'''<tr data-explorer-fallback-row>
              <th scope="row"><a href="{escape(model["sxf_url"], quote=True)}">{escape(model["model"])}</a><small>{escape(model["provider"])}</small></th>
              <td>{escape(evaluation_score_label(benchmark, row["score"]))}</td>
              <td>{"Not published" if model.get("context_window") is None else format(int(model["context_window"]), ",")}<small>tokens</small></td>
              <td>{escape(price_label)}<small>100K input + 10K output</small></td>
              <td>{escape(str(row.get("model_configuration", {}).get("reasoning_effort") or "not published"))}</td>
              <td>{evidence_source_html(row["source_url"], EVALUATION_SOURCE_AVAILABILITY)}</td>
            </tr>'''
        )

    independent_benchmarks = [
        benchmark for benchmark in MODEL_EVALUATION_CATALOG["benchmarks"]
        if benchmark["evidence_type"] == "independent"
    ]
    vendor_benchmarks = [
        benchmark for benchmark in MODEL_EVALUATION_CATALOG["benchmarks"]
        if benchmark["evidence_type"] == "vendor-reported"
    ]
    benchmark_options = "".join(
        f'<optgroup label="{escape(group_name)}">' +
        "".join(
            f'<option value="{escape(item["benchmark_id"], quote=True)}"{" selected" if item["benchmark_id"] == benchmark["benchmark_id"] else ""}>{escape(item["name"])}{f" v{escape(str(item['version']))}" if item.get("version") else ""}</option>'
            for item in group
        ) +
        '</optgroup>'
        for group_name, group in (
            ("Independent", independent_benchmarks),
            ("Vendor-reported", vendor_benchmarks),
        )
        if group
    )

    provider_options = "".join(
        f'<option value="{escape(provider, quote=True)}">{escape(provider)}</option>'
        for provider in sorted({model["provider"] for model in MODEL_PRICING_CATALOG["models"]})
    )
    category_options = "".join(
        f'<option value="{escape(category, quote=True)}">{escape(category.replace("-", " ").title())}</option>'
        for category in sorted({benchmark["category"] for benchmark in MODEL_EVALUATION_CATALOG["benchmarks"]})
    )

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"WebApplication",
                "name":"SXF AI Evaluation Explorer",
                "url":canonical,
                "applicationCategory":"BusinessApplication",
                "operatingSystem":"Web",
                "description":"Interactive AI model benchmark explorer with methodology-aware comparability, workload economics and Pareto views.",
                "isAccessibleForFree":True,
            },
            {
                "@type":"Dataset",
                "name":"SXF AI Evaluation Explorer dataset",
                "url":BASE_URL+"/data/model-evaluations.json",
                "dateModified":MODEL_EVALUATION_CATALOG["source_verified"],
                "distribution":[
                    {"@type":"DataDownload","encodingFormat":"application/json","contentUrl":BASE_URL+"/data/model-evaluations.json"},
                    {"@type":"DataDownload","encodingFormat":"application/json","contentUrl":BASE_URL+"/data/model-pricing.json"},
                ],
            },
            {
                "@type":"BreadcrumbList",
                "itemListElement":[
                    {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                    {"@type":"ListItem","position":2,"name":"Evaluations","item":BASE_URL+"/evaluations/"},
                    {"@type":"ListItem","position":3,"name":"Explorer","item":canonical},
                ]
            }
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(
        "AI Model Benchmark Explorer — Cost vs Score & Pareto Views | SXF / AI",
        "Explore AI model benchmark evidence with comparable-group controls, provider filters, cost-vs-score and context-vs-score Pareto views. No synthetic universal ranking.",
        canonical,
        schema,
    )}
    <body class="intel-page evaluation-explorer-page">{page_header("compare")}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/evaluations/">Evaluations</a><span>/</span><span>Explorer</span></nav>
        <p class="eyebrow">EVALUATION EXPLORER V1</p>
        <h1>Benchmark evidence.<br><span>Decision views, not one score.</span></h1>
        <p>Filter by benchmark, evaluator, provider and comparable group. Switch between ranked evidence, cost-vs-score and context-vs-score views without mixing incompatible runs.</p>
        <p>For the methodology and official rankings, see the <a href="/evaluations/artificial-analysis-intelligence-index/">Artificial Analysis Intelligence Index reference</a>. See the <a href="/evaluations/aa-intelligence-index-v4.3.2/">v4.3.2 archive</a> for historical source status.</p>
        <div class="collection-stats"><div><strong>{len(MODEL_EVALUATION_CATALOG["benchmarks"])}</strong><span>benchmarks</span></div><div><strong>{len(MODEL_EVALUATION_OBSERVATIONS)}</strong><span>observations</span></div><div><strong>{len({row["model_id"] for row in MODEL_EVALUATION_OBSERVATIONS})}</strong><span>models evaluated</span></div><div><strong>{escape(MODEL_EVALUATION_CATALOG["source_verified"])}</strong><span>verified</span></div></div>
      </section>

      <section class="evaluation-explorer shell" data-evaluation-explorer
        data-evaluations="/data/model-evaluations.json"
        data-catalog="/data/model-pricing.json">
        <div class="evaluation-explorer-head">
          <div><p class="eyebrow">INTERACTIVE ANALYSIS</p><h2>Choose one measurement frame.</h2><p>The explorer only ranks observations inside the selected benchmark and comparable group. Missing coverage stays missing; under-review benchmarks carry a visible warning.</p></div>
          <a href="/data/model-evaluations.json">Raw evidence ↗</a>
        </div>

        <div class="evaluation-explorer-controls">
          <label><span>Benchmark</span><select id="evalBenchmark">{benchmark_options}</select></label>
          <label><span>Category</span><select id="evalCategory"><option value="all">All categories</option>{category_options}</select></label>
          <label><span>Provider</span><select id="evalProvider"><option value="all">All providers</option>{provider_options}</select></label>
          <label><span>Evidence</span><select id="evalEvidence"><option value="independent">Independent</option><option value="vendor-reported">Vendor-reported</option><option value="all">All</option></select></label>
          <label><span>Comparable group</span><select id="evalGroup"><option value="auto">Auto</option></select></label>
        </div>

        <div class="evaluation-view-tabs" role="tablist" aria-label="Evaluation view">
          <button class="is-active" type="button" data-eval-view="table">Evidence table</button>
          <button type="button" data-eval-view="cost">Cost vs score</button>
          <button type="button" data-eval-view="context">Context vs score</button>
        </div>

        <div id="evaluationExplorerStatus" class="evaluation-explorer-status" aria-live="polite"></div>
        <div id="evaluationExplorerChart" class="evaluation-explorer-chart" hidden></div>
        <div id="evaluationExplorerTable" class="evaluation-explorer-table">
          <div class="guide-table-wrap">
            <table class="guide-table">
              <thead><tr><th>Model</th><th>Score</th><th>Context</th><th>Workload cost</th><th>Reasoning</th><th>Evidence</th></tr></thead>
              <tbody id="evaluationExplorerBody">{"".join(table_rows)}</tbody>
            </table>
          </div>
        </div>
        <div id="evaluationParetoSummary" class="evaluation-pareto-summary"></div>
      </section>

      <section class="evaluation-explorer-method shell">
        <div class="compare-method-head"><p class="eyebrow">READING THE VIEWS</p><h2>Pareto means efficient, not universally best.</h2><p>A model is Pareto-efficient when no other visible model is both better on the selected benchmark and better on the second axis. Cost uses the SXF Standard workload assumption of 100K uncached input + 10K output tokens; context uses the provider-published context window.</p></div>
        <div class="compare-method-grid"><article><span>01</span><h3>Table</h3><p>Ranks only the selected comparable group by the benchmark's declared metric direction.</p></article><article><span>02</span><h3>Cost vs score</h3><p>Highlights models that offer a non-dominated tradeoff between direct token cost and benchmark score.</p></article><article><span>03</span><h3>Context vs score</h3><p>Shows whether a larger context window trades off against the selected evaluation result.</p></article><article><span>04</span><h3>No speed view yet</h3><p>Latency and throughput stay out until SXF has a methodology-pinned speed dataset with matching model configurations.</p></article></div>
      </section>
    </main>{page_footer()}<script src="/evaluations/explorer/explorer.js?v=20261204-source-availability" defer></script></body></html>'''


def evaluations_index_html():
    from aa_intelligence_dashboard import HISTORICAL_ID, HISTORICAL_PATH, REFERENCE_PATH, date_label, load_review

    canonical = BASE_URL + "/evaluations/"
    benchmarks = MODEL_EVALUATION_CATALOG["benchmarks"]
    observations = MODEL_EVALUATION_OBSERVATIONS
    independent_count = sum(1 for row in observations if row["evidence_type"] == "independent")
    vendor_count = sum(1 for row in observations if row["evidence_type"] == "vendor-reported")
    review = load_review()
    archive, reference = review["historical"], review["current"]
    index_rows = [row for row in observations if row["benchmark_id"] == HISTORICAL_ID]
    index_dates = " and ".join(date_label(day) for day in sorted({row["observed_at"] for row in index_rows}))
    fallback_unknown = sum(row["model_configuration"]["fallback"] is None for row in index_rows)
    component_count = sum(len(category["components"]) for category in reference["categories"])
    benchmark_cards = []
    for benchmark in benchmarks:
        rows = [row for row in observations if row["benchmark_id"] == benchmark["benchmark_id"]]
        dates = sorted({row["observed_at"] for row in rows})
        observed = " and ".join(date_label(day) for day in dates)
        version = f'v{escape(str(benchmark["version"]))}' if benchmark.get("version") else "Version unreported"
        status = "Historical" if benchmark["status"] == "active" else escape(benchmark["status"])
        benchmark_cards.append(
            f'''<article>
              <div><span>{escape(benchmark["evidence_type"])}</span><small>{status}</small></div>
              <h3>{escape(benchmark["name"])}</h3>
              <p>{escape(benchmark["evaluator"])} · {version}</p>
              <p>{escape(benchmark["category"].replace("-", " "))} · {escape(benchmark["metric"])} · {escape(benchmark["direction"])}</p>
              <strong>{len(rows)} observation{"s" if len(rows) != 1 else ""}</strong>
              <p>{f"Observed {observed}" if dates else "No recorded date"}</p>
              <a href="/evaluations/{escape(benchmark["benchmark_id"], quote=True)}/">Results and configurations</a>
            </article>'''
        )
    model_cards = []
    for model in MODEL_PRICING_CATALOG["models"]:
        rows = evaluation_observations_for_models([model["model_id"]])
        if not rows:
            continue
        model_cards.append(
            f'''<a href="{escape(model["sxf_url"], quote=True)}"><span>{escape(model["provider"])}</span><strong>{escape(model["model"])}</strong><small>{len(rows)} observations</small><b>↗</b></a>'''
        )
    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"CollectionPage","name":"AI Model Evaluation Intelligence","url":canonical,
                "description":"Source-backed AI model benchmark observations with evaluator, benchmark version, model configuration and comparability metadata.",
                "isPartOf":{"@id":BASE_URL+"/#website"},"inLanguage":"en",
            },
            {
                "@type":"Dataset","name":"SXF Evaluation Intelligence","url":BASE_URL+"/data/model-evaluations.json",
                "dateModified":MODEL_EVALUATION_CATALOG["source_verified"],
                "description":"Benchmark observations linked to model IDs, evaluator methodology, evidence type and configuration.",
            }
        ]
    }
    return f'''<!doctype html><html lang="en">{page_head(
        "AI Model Benchmarks & Evaluations — Methodology-Aware Evidence | SXF / AI",
        "Compare AI benchmark evidence without mixing evaluator versions or model configurations. Independent and vendor-reported results are separated with methodology links.",
        canonical,
        schema,
    )}
    <body class="intel-page evaluation-hub-page">{page_header()}<main>
      <section class="collection-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><span>Evaluations</span></nav>
        <p class="eyebrow">EVALUATION INTELLIGENCE</p>
        <h1>AI benchmarks.<br><span>Configuration attached.</span></h1>
        <p>These are historical observations. Each result records the evaluator, observation date and available settings. A later methodology review does not update an earlier score.</p>
        <div class="collection-stats"><div><strong>{len(benchmarks)}</strong><span>benchmark definitions</span></div><div><strong>{independent_count}</strong><span>independent observations</span></div><div><strong>{vendor_count}</strong><span>vendor-reported</span></div><div><strong>{escape(MODEL_EVALUATION_CATALOG["source_verified"])}</strong><span>snapshot verified</span></div></div>
      </section>
      <section class="index-editions shell" aria-labelledby="index-editions-title">
        <h2 id="index-editions-title">Artificial Analysis Intelligence Index</h2>
        <div class="edition-pair">
          <div>
            <h3>Historical results · v{escape(archive["version"])}</h3>
            <p>SXF recorded {len(index_rows)} results on {index_dates}. The benchmark defined tool use. Reasoning settings varied. Fallback was reported for {len(index_rows) - fallback_unknown} runs and unknown for {fallback_unknown}.</p>
            <p>On {date_label(archive["source_checked_at"])}, sources were unavailable or showed another version. SXF could not reconfirm these scores.</p>
            <a href="{HISTORICAL_PATH}">View archived scores and configurations</a>
          </div>
          <div>
            <h3>Methodology reference · v{escape(reference["version"])}</h3>
            <p>SXF reviewed the methodology on {date_label(review["reviewed_at"])}. It combines {component_count} evaluations across {len(reference["categories"])} categories. This review added no new scores.</p>
            <p>The tests and weights changed. A difference between versions alone cannot show whether a model improved.</p>
            <a href="{REFERENCE_PATH}">Compare versions and weights</a>
            <a href="{escape(review["methodology_url"], quote=True)}">Official methodology</a>
          </div>
        </div>
      </section>
      <section class="evaluation-explorer-cta shell">
        <a href="/evaluations/explorer/"><div><span>INTERACTIVE EXPLORER</span><strong>Cost vs score. Context vs score. Comparable groups only.</strong><small>Explore stored results within one benchmark and comparable group.</small></div><b>Open Explorer ↗</b></a>
      </section>
      <section class="evaluation-method shell">
        <div class="compare-method-head"><div><p class="eyebrow">COMPARABILITY RULE</p><h2>Same name does not mean same measurement.</h2></div><p>SXF only treats results as numerically comparable when benchmark identity, version, evaluator methodology and comparable group line up. Tool use, fallback behavior and reasoning effort remain part of the observation.</p></div>
        <div class="compare-method-grid"><article><span>01</span><h3>Independent first</h3><p>Third-party evaluator results are separated from provider launch claims.</p></article><article><span>02</span><h3>Version pinned</h3><p>Check the observation date and recorded version. An unreported version cannot be inferred from a live leaderboard.</p></article><article><span>03</span><h3>Configuration pinned</h3><p>Check reasoning effort, tools and fallback for each run. A missing setting is unknown. A missing result is never zero.</p></article><article><span>04</span><h3>No synthetic IQ</h3><p>Different benchmarks are not collapsed into a homemade universal intelligence score.</p></article></div>
      </section>
      <nav class="evaluation-reading shell" aria-label="Benchmark guides and research">
        <a href="/guides/ai-model-benchmarks-explained/">How to read benchmarks</a>
        <a href="/guides/ai-leaderboards-compared/">Compare leaderboards</a>
        <a href="/compare/">Compare models</a>
        <a href="/research/gemini-transcribe-benchmark/">SXF research · Speech recognition benchmark</a>
      </nav>
      <section class="evaluation-library shell"><div class="intel-section-head"><div><p class="eyebrow">BENCHMARK REGISTRY</p><h2>Historical benchmark observations.</h2></div><a href="/data/model-evaluations.json">Open dataset ↗</a></div><div class="evaluation-card-grid">{"".join(benchmark_cards)}</div></section>
      <section class="evaluation-models shell"><div class="intel-section-head"><div><p class="eyebrow">MODEL COVERAGE</p><h2>Models with evaluation evidence.</h2></div><a href="/models/">Model database ↗</a></div><div class="model-related-links">{"".join(model_cards)}</div></section>
    </main>{page_footer()}</body></html>'''


def generic_comparison_page_html(comparison):
    if comparison["slug"] == "claude-haiku-5-5-vs-claude-sonnet-5-5":
        # The specialist comparison has its own editorial source of truth.
        # Never replace it with the generic comparison template on feed rebuilds.
        template = COMPARE_DIR / comparison["slug"] / "editorial.html"
        result = template.read_text(encoding="utf-8")
        required = (
            "Claude Haiku 5.5 vs Sonnet 5.5",
            'data-compare-contract',
            'data-model-ids="claude-haiku-5-5,claude-sonnet-5-5"',
            'id="hs-cost-form"',
            'id="hs-haiku-total"',
            'id="hs-sonnet-total"',
            'data-what-changed',
            "INDEPENDENT EVALUATIONS",
            "RELATED MATCHUPS",
            '/assets/claude-haiku-sonnet-cost.js',
        )
        if any(fragment not in result for fragment in required):
            raise RuntimeError("Haiku vs Sonnet specialist comparison source is incomplete")
        return result
    if comparison["slug"] == "gpt-image-2-vs-gpt-image-2-5-flare":
        template = COMPARE_DIR / comparison["slug"] / "editorial.html"
        result = template.read_text(encoding="utf-8")
        if result.count("<title>GPT-Image-2 vs GPT-Image-2.5 Flare") != 1 or 'data-compare-contract' not in result or 'id="sxf-gpt-image-flare-buyer-guide"' not in result:
            raise RuntimeError("Missing specialist GPT Image Flare guide")
        return result
    if comparison["slug"] == "runway-gen-4-5-vs-kling-3-0":
        template = COMPARE_DIR / comparison["slug"] / "editorial.html"
        result = template.read_text(encoding="utf-8")
        if result.count("<title>Runway Gen-4.5 vs Kling VIDEO 3.0") != 1 or 'data-compare-contract' not in result or 'id="sxf-runway-kling-video-guide"' not in result:
            raise RuntimeError("Missing specialized Runway Kling comparison")
        return result
    if comparison["slug"] == "nano-banana-2-1-vs-nano-banana-pro":
        template = COMPARE_DIR / comparison["slug"] / "editorial.html"
        result = template.read_text(encoding="utf-8")
        if result.count('<title>Nano Banana 2.1 vs Nano Banana Pro') != 1 or 'data-compare-contract' not in result or 'id="sxf-nano-banana-buyers-guide"' not in result:
            raise RuntimeError("Missing Nano Banana specialist guide: refusing generic fallback")
        return result
    if comparison["slug"] == "deepgram-nova-3-vs-elevenlabs-scribe-v2":
        # Preserve the specialist speech-to-text article across catalog regeneration.
        # Edit compare/deepgram-nova-3-vs-elevenlabs-scribe-v2/editorial.html,
        # not the generated index.html. Prices are a dated editorial snapshot.
        template = COMPARE_DIR / comparison["slug"] / "editorial.html"
        result = template.read_text(encoding="utf-8")
        if result.count("<title>Deepgram Nova-3 vs ElevenLabs Scribe v2") != 1:
            raise RuntimeError("Missing specialist comparison title; refusing generic fallback")
        return render_scribe_current_price(result, "scribe_v2")
    model_ids = comparison["model_ids"]
    if len(model_ids) != 2:
        raise RuntimeError(f'{comparison["slug"]}: generic comparison requires exactly two models')
    left, right = [model_catalog_entry(model_id) for model_id in model_ids]
    canonical = f'{BASE_URL}/compare/{comparison["slug"]}/'
    verified = max(left["provenance"]["verified_at"], right["provenance"]["verified_at"], MODEL_COMPARISON_CATALOG["source_verified"])
    decision_items = compare_decision_items(model_ids)
    decisions_html = "".join(
        f'<article><span>{index:02d}</span><h3>{escape(label)}</h3><p>{escape(text)}</p></article>'
        for index, (label, text) in enumerate(decision_items, 1)
    )
    specialist_factors = comparison.get("specialist_factors", [])
    specialist_html = ""
    if specialist_factors:
        specialists = "".join(
            f'<article><span>{index:02d}</span><h3>{escape(factor["title"])}</h3><p>{escape(factor["detail"])}</p></article>'
            for index, factor in enumerate(specialist_factors, 1)
        )
        specialist_html = (
            '<section class="compare-v2-decisions shell"><div class="intel-section-head">'
            '<div><p class="eyebrow">SPECIALIST BUYER GUIDE</p><h2>What matters for visual creation.</h2></div>'
            '<span>Published facts · no synthetic ranking</span></div>'
            f'<div class="compare-v2-decision-grid">{specialists}</div></section>'
        )
    scout_guide_link = ""
    if comparison["slug"] == "llama-4-scout-vs-llama-4-maverick":
        scout_guide_link = '''<section class="model-compare-bridge shell" data-scout-comparison-guide>
          <div class="intel-section-head"><div><p class="eyebrow">DEEP DIVE / VERIFIED SCOUT DEPLOYMENT</p>
          <h2>Llama 4 Scout GPU memory, 10M-context limits and EU license.</h2></div></div>
          <p>Scout's 17B active and 109B total parameters determine different runtime limits. The SXF Scout model guide includes theoretical INT4/FP8/BF16 weight budgets, an interactive memory sensitivity model, Meta's 512-GPU long-context evaluation boundary, licensing restrictions and a reproducible source-retrieval test.</p>
          <div class="model-related-links"><a href="/models/llama-4-scout/">
          <span>ORIGINAL SXF MODEL RESEARCH</span><strong>Read Llama 4 Scout: 109B specs, 10M context and GPU VRAM</strong><b>↗</b></a></div>
          </section>'''

    source_links = "".join(
        f'<a href="{escape(model["provenance"]["evidence"]["model_identity"], quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(model["model"])} official specs</span><b>↗</b></a>'
        for model in (left, right)
    )
    related = []
    for candidate in comparison_registry_rows():
        if candidate["slug"] == comparison["slug"]:
            continue
        overlap = len(set(candidate["model_ids"]).intersection(model_ids))
        if overlap:
            related.append((overlap, candidate))
    related.sort(key=lambda row: (-row[0], row[1]["title"]))
    related_html = "".join(
        f'<a href="/compare/{escape(candidate["slug"], quote=True)}/"><span>{escape(candidate["kicker"])}</span><strong>{escape(candidate["title"])}</strong><b>↗</b></a>'
        for _, candidate in related[:4]
    )

    if comparison["slug"] == "gemini-3-8-flash-vs-gemini-3-7-flash":
        # A search-intent-focused article, owned by a durable authored template.
        # Keep live catalog facts, external evaluations and history regenerated.
        from gemini_flash_comparison import render_page as render_gemini_flash_comparison
        return render_gemini_flash_comparison(
            page_head=page_head, page_header=page_header, page_footer=page_footer,
            live_facts=compare_live_facts_html(model_ids),
            evaluations=comparison_evidence_html(model_ids),
            changes=compare_change_watch_html(model_ids),
            related_html=related_html, verified=verified,
        )

    faq = comparison.get("faq") or [
        (f'Which has the larger context window: {left["model"]} or {right["model"]}?', compare_decision_items(model_ids)[0][1] if decision_items else "See the verified facts table."),
        (f'Which is cheaper: {left["model"]} or {right["model"]}?', next((text for label, text in decision_items if label == "Direct token cost"), "A directly comparable paid token rate is not available for both models.")),
        ("Does SXF declare an overall winner?", "No. This page compares source-backed specifications and economics. Quality, latency and task success require workload-specific evaluation evidence."),
    ]
    if ELEVENLABS_LIST_PRICE_IDS.intersection(model_ids):
        published = [f'{model["model"]}: {elevenlabs_list_price(model)}'
                     for model in (left, right) if model["model_id"] in ELEVENLABS_LIST_PRICE_IDS]
        faq = [*faq, ("What does ElevenLabs charge on its public API rate card?",
                      ". ".join(published) + ". Included usage and Enterprise terms depend on the plan.")]
    video_facts = comparison.get("video_facts")
    pricing_summary = comparison.get("pricing_summary") or (
        f'{comparison_price_text(left["model_id"])} · {comparison_price_text(right["model_id"])}'
    )
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "headline": comparison["title"],
                "description": comparison["summary"],
                "url": canonical,
                "dateModified": verified,
                "about": [{"@type": "Thing", "name": left["model"]}, {"@type": "Thing", "name": right["model"]}],
                "citation": list(dict.fromkeys(left["official_sources"] + right["official_sources"])),
                "inLanguage": "en",
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Compare", "item": BASE_URL + "/compare/"},
                    {"@type": "ListItem", "position": 3, "name": comparison["title"], "item": canonical},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in faq
                ],
            },
        ],
    }
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q, a in faq)

    return f'''<!doctype html><html lang="en">{page_head(
        comparison["title"] + " — Specs, Pricing & Differences | SXF / AI",
        comparison["summary"],
        canonical,
        schema,
    )}
    <body class="intel-page comparison-page compare-v2-page">{page_header("compare")}<main>
      <section class="comparison-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><a href="/compare/">Compare</a><span>/</span><span>{escape(comparison["title"])}</span></nav>
        <p class="eyebrow">{escape(comparison["kicker"].upper())} / VERIFIED {escape(verified)}</p>
        <h1>{escape(left["model"])}<br><span>vs {escape(right["model"])}</span></h1>
        <p>{escape(comparison["summary"])}</p>
        <div class="comparison-meta">
          <div><span>PROVIDERS</span><strong>{escape(left["provider"])} · {escape(right["provider"])}</strong></div>
          <div><span>CONTEXT</span><strong>{"Not published" if left.get("context_window") is None else f'{left["context_window"]:,}'} · {"Not published" if right.get("context_window") is None else f'{right["context_window"]:,}'}</strong></div>
          <div><span>PRICING</span><strong>{escape(pricing_summary)}</strong></div>
        </div>
      </section>
      {compare_live_facts_html(model_ids, video_facts)}
      {specialist_html}
      {scout_guide_link}

      <section class="compare-v2-decisions shell">
        <div class="intel-section-head"><div><p class="eyebrow">DECISION FACTORS</p><h2>What materially changes the choice.</h2></div><span>No synthetic winner score</span></div>
        <div class="compare-v2-decision-grid">{decisions_html}</div>
      </section>

      <section class="compare-v2-workload shell">
        <div class="compare-method-head"><p class="eyebrow">HOW TO DECIDE</p><h2>Specifications narrow the field. Your workload decides.</h2><p>Context, modalities and direct token economics are comparable from official sources. Coding quality, latency, reliability and agent success should be measured on your own acceptance tests before production routing.</p></div>
        <div class="compare-method-grid">
          <article><span>01</span><h3>Replay real tasks</h3><p>Use representative prompts, files, tools and expected outputs from the workload you plan to ship.</p></article>
          <article><span>02</span><h3>Measure task cost</h3><p>Include retries, cached tokens, long-context rules and tool charges—not only headline input price.</p></article>
          <article><span>03</span><h3>Track failures</h3><p>Record hallucinations, tool errors, timeout behavior and human corrections alongside pass rate.</p></article>
          <article><span>04</span><h3>Route by task</h3><p>A portfolio can outperform a one-model policy when different task classes have different cost and capability needs.</p></article>
        </div>
      </section>

      {comparison_evidence_html(model_ids)}
      {compare_change_watch_html(model_ids)}
      <section class="model-reference-lower shell">
        <div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{source_links}</div>
        <div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div>
      </section>
      <section class="compare-v2-related shell">
        <div class="intel-section-head"><div><p class="eyebrow">RELATED MATCHUPS</p><h2>Continue the decision tree.</h2></div><a href="/compare/">All comparisons ↗</a></div>
        <div class="model-related-links">{related_html}</div>
      </section>
    </main>{page_footer()}</body></html>'''


def compare_index_html(items):
    canonical = f"{BASE_URL}/compare/"
    verified = MODEL_COMPARISON_CATALOG["source_verified"]
    comparisons = comparison_registry_rows()
    providers = sorted({model["provider"] for model in MODEL_PRICING_CATALOG["models"]})
    title = "Compare AI Models — Pricing, Context & Specs (2026) | SXF / AI"
    description = "Compare AI models across verified pricing, context windows, output limits, modalities and reasoning controls. Build any matchup across the SXF model database or open a curated decision page."

    rows = []
    for comparison in comparisons:
        models = [model_catalog_entry(model_id) for model_id in comparison["model_ids"]]
        row = {
            **comparison,
            "url": f'/compare/{comparison["slug"]}/',
            "providers": " · ".join(dict.fromkeys(model["provider"] for model in models)),
            "facts": compare_pair_fact_line(comparison["model_ids"]),
            "tags_text": " ".join(comparison.get("tags", [])),
        }
        rows.append(row)

    featured = rows[:3]
    featured_html = "".join(
        f'''<a class="compare-feature-card" href="{escape(c["url"], quote=True)}">
          <div class="compare-feature-meta"><span>{escape(c["kicker"])}</span><small>{escape(c["providers"])}</small></div>
          <h2>{escape(c["title"])}</h2><p>{escape(c["summary"])}</p>
          <div class="compare-feature-foot"><span>{escape(c["facts"])}</span><b>Open comparison ↗</b></div>
        </a>''' for c in featured
    )
    cards_html = "".join(
        f'''<article class="compare-library-card" data-compare-card data-tags="{escape(c["tags_text"], quote=True)}" data-search="{escape((c["title"]+" "+c["providers"]+" "+c["summary"]+" "+c["facts"]).lower(), quote=True)}">
          <a href="{escape(c["url"], quote=True)}"><div class="compare-card-meta"><span>{escape(c["kicker"])}</span><small>{escape(c["providers"])}</small></div>
          <h3>{escape(c["title"])}</h3><p>{escape(c["summary"])}</p>
          <div class="compare-card-foot"><small>{escape(c["facts"])}</small><b>Compare models ↗</b></div></a>
        </article>''' for c in rows
    )

    options = "".join(
        f'<option value="{escape(model["model_id"], quote=True)}">{escape(model["provider"])} — {escape(model["model"])}</option>'
        for model in MODEL_PRICING_CATALOG["models"]
    )
    provider_filters = "".join(
        f'<button class="compare-filter" type="button" data-compare-filter="{escape(provider_slug(provider), quote=True)}">{escape(provider)}</button>'
        for provider in providers
    )

    faq_items = [
        ("Can I compare any two models?", "Yes. The interactive builder works across every model in the canonical SXF database. Curated indexable pages are limited to high-intent matchups so the site does not create thin SEO pages."),
        ("What facts come from official sources?", "Context windows, output policies, modalities, reasoning controls, pricing availability and provider-published Standard token rates come from the model catalog and its official-source provenance."),
        ("Does SXF rank models by intelligence?", "No synthetic intelligence score is generated from specifications. Benchmark or quality claims require explicit evaluation evidence; the comparison engine focuses on auditable facts and deployment economics."),
        ("How are missing prices handled?", "If a provider does not publish a directly comparable Standard paid token rate, SXF shows the pricing state as unavailable and excludes that model from direct token-cost arithmetic rather than substituting partner pricing."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq_items)
    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage", "@id": canonical+"#webpage", "url": canonical,
                "name": "Compare AI Models", "description": description,
                "isPartOf": {"@id": BASE_URL+"/#website"}, "inLanguage": "en",
                "hasPart": [{"@type": "WebPage", "name": c["title"], "url": BASE_URL+c["url"]} for c in rows],
            },
            {
                "@type": "ItemList", "name": "SXF curated AI model comparisons", "numberOfItems": len(rows),
                "itemListElement": [{"@type": "ListItem", "position": i+1, "name": c["title"], "url": BASE_URL+c["url"]} for i,c in enumerate(rows)],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q,a in faq_items],
            },
        ],
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page compare-hub-page">{page_header("compare")}<main>
      <section class="compare-hub-hero shell">
        <nav class="intel-breadcrumb"><a href="/">SXF</a><span>/</span><span>Compare</span></nav>
        <div class="compare-hub-hero-grid"><div><p class="eyebrow">COMPARE ENGINE V2</p><h1>Compare AI Models: Pricing, Context, Specs &amp; Capabilities</h1></div>
        <div class="compare-hub-intro"><p>Compare AI models across verified pricing, context windows, output limits, reasoning controls, modalities and capabilities. Build side-by-side comparisons across OpenAI, Anthropic, Google, xAI and Meta, then explore curated deep comparisons backed by source-linked model data.</p><p>No synthetic winner score. Missing prices stay missing. Every factual field is tied to a verified source.</p></div></div>
        <div class="compare-hub-stats"><div><strong>{len(rows)}</strong><span>curated comparisons</span></div><div><strong>{len(MODEL_PRICING_CATALOG["models"])}</strong><span>models in builder</span></div><div><strong>{len(providers)}</strong><span>providers</span></div><div><strong>{escape(verified)}</strong><span>registry verified</span></div></div>
      </section>

      <section class="compare-builder shell" data-compare-builder data-registry="/data/model-comparisons.json" data-catalog="/data/model-pricing.json">
        <div class="compare-builder-head"><div><p class="eyebrow">INTERACTIVE BUILDER</p><h2>Put any two models side by side.</h2><p>Choose models and workload assumptions. The browser calculates from the same public catalog used to render SXF pricing pages.</p></div><span>Client-side · no thin URLs</span></div>
        <div class="compare-builder-controls">
          <label><span>Model A</span><select id="compareModelA">{options}</select></label>
          <div class="compare-builder-vs">VS</div>
          <label><span>Model B</span><select id="compareModelB">{options}</select></label>
        </div>
        <div class="compare-builder-workload">
          <label><span>Uncached input</span><input id="compareInputTokens" type="number" min="0" step="1000" value="100000"></label>
          <label><span>Cached input</span><input id="compareCachedTokens" type="number" min="0" step="1000" value="0"></label>
          <label><span>Output</span><input id="compareOutputTokens" type="number" min="0" step="1000" value="10000"></label>
        </div>
        <div id="compareBuilderResults" class="compare-builder-results" aria-live="polite"></div>
        <div id="compareCuratedLink" class="compare-curated-link" hidden></div>
      </section>

      <section class="compare-featured shell"><div class="intel-section-head"><div><p class="eyebrow">START HERE</p><h2>High-value decisions.</h2></div><span>Curated · indexable · source-backed</span></div><div class="compare-feature-grid">{featured_html}</div></section>

      <section class="compare-library shell" id="comparison-library">
        <div class="compare-library-heading"><div><p class="eyebrow">COMPARISON LIBRARY</p><h2>{len(rows)} decisions worth a dedicated page.</h2><p>These URLs are intentionally curated. The builder above handles the long tail without flooding search engines with near-duplicate pages.</p></div><div class="compare-library-count"><strong>{len(rows)}</strong><span>published matchups</span></div></div>
        <div class="compare-library-tools"><label class="compare-search"><span class="sr-only">Search comparisons</span><input id="compare-search" type="search" placeholder="Search models, providers, pricing, coding…"></label><div class="compare-filters"><button class="compare-filter is-active" type="button" data-compare-filter="all">All</button>{provider_filters}<button class="compare-filter" type="button" data-compare-filter="pricing">Pricing</button><button class="compare-filter" type="button" data-compare-filter="coding">Coding</button><button class="compare-filter" type="button" data-compare-filter="multimodal">Multimodal</button><button class="compare-filter" type="button" data-compare-filter="open-source">Open weights</button></div></div>
        <div class="compare-library-grid">{cards_html}</div><div id="compare-empty" class="compare-empty" hidden>No comparison matches that filter.</div>
      </section>

      <section class="compare-method shell"><div class="compare-method-head"><p class="eyebrow">WHY THIS ENGINE IS DIFFERENT</p><h2>Specifications, economics and history share one source of truth.</h2><p>Many model directories stop at a leaderboard or a price table. SXF connects current provider facts to dated pricing rules and an append-only change ledger, so a comparison can explain what is known, what changed and what remains unverified.</p></div>
        <div class="compare-method-grid"><article><span>01</span><h3>Primary-source facts</h3><p>Core model fields come from official provider documentation stored with provenance.</p></article><article><span>02</span><h3>Dated economics</h3><p>Scheduled price changes and long-context multipliers are applied from the catalog, not hand-entered into each page.</p></article><article><span>03</span><h3>Explicit unknowns</h3><p>Missing output caps or direct paid prices remain unpublished rather than becoming synthetic zeros.</p></article><article><span>04</span><h3>Change-aware</h3><p>Dedicated comparison pages include the same model change ledger used by reference pages.</p></article></div>
      </section>

      <section class="model-reference-lower shell compare-hub-faq"><div class="model-sources"><p class="eyebrow">DATA LAYER</p><a href="/tools/ai-project-cost-calculator/"><span>Price a workflow using your shortlist</span><b>↗</b></a><a href="/data/model-pricing.json"><span>Canonical model database</span><b>↗</b></a><a href="/data/model-comparisons.json"><span>Curated comparison registry</span><b>↗</b></a><a href="/data/model-history.json"><span>Append-only model history</span><b>↗</b></a><a href="/models/pricing/"><span>Pricing database & calculator</span><b>↗</b></a></div><div class="model-faq"><p class="eyebrow">COMPARE FAQ</p>{faq_html}</div></section>
    </main>{page_footer()}<script src="/assets/pricing-policy.js?v=20261130-v1-final" defer></script><script src="/compare/compare.js?v=20261204-source-availability" defer></script></body></html>'''


def gpt6_comparison_html(items):
    canonical = f"{BASE_URL}/compare/{GPT6_COMPARE_SLUG}/"
    verified = datetime.now(timezone.utc).date().isoformat()
    ref = MODEL_REFERENCE["GPT-6"]
    variants = [catalog_reference_variant(v) for v in ref["variants"]]
    family_signals = [item for item in items if any(name.startswith("GPT-6") for name in extract_models(item["title"]))][:10]

    def money(value):
        return ("$" + f"{value:,.3f}").rstrip("0").rstrip(".")

    short_examples, monthly_examples = [], []
    for v in variants:
        input_rate = float(v["input_price"].replace("$", ""))
        output_rate = float(v["output_price"].replace("$", ""))
        short_examples.append((v["name"], money(input_rate * 0.1 + output_rate * 0.01)))
        monthly_examples.append((v["name"], money(input_rate * 10 + output_rate)))

    short_cards = "".join(
        f'<div><span>{escape(name)}</span><strong>{escape(cost)}</strong><small>100K input + 10K output</small></div>'
        for name, cost in short_examples
    )
    monthly_cards = "".join(
        f'<div><span>{escape(name)}</span><strong>{escape(cost)}</strong><small>10M input + 1M output</small></div>'
        for name, cost in monthly_examples
    )
    rows = "".join(
        f'''<tr><th scope="row"><a href="/models/{escape(slugify(v["name"]), quote=True)}/">{escape(v["name"])}</a><small>{escape(v["model_id"])}</small></th>
        <td>{escape(v["positioning"])}</td><td>{escape(v["best_for"])}</td><td>{escape(v["context"])}</td><td>{escape(v["max_output"])}</td>
        <td>{escape(v["input_price"])}</td><td>{escape(v["cached_price"])}</td><td>{escape(v["output_price"])}</td></tr>'''
        for v in variants
    )
    source_links = "".join(
        f'<a href="{escape(v["source"], quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(v["name"])} model card</span><b>↗</b></a>'
        for v in variants
    ) + '<a href="https://developers.openai.com/api/docs/pricing" target="_blank" rel="noopener noreferrer"><span>OpenAI API pricing</span><b>↗</b></a>'
    signal_rows = "".join(signal_row(item) for item in family_signals)
    faq_items = [
        ("What is the difference between GPT-6 Astra, Sol and Luna?", "OpenAI positions Astra as its most capable model for the hardest end-to-end work, Sol for complex coding and agentic workflows, and Luna as its most efficient option for focused high-volume tasks."),
        ("Do GPT-6 Astra, Sol and Luna have the same context window?", "Yes. OpenAI lists a 1,050,000-token context window and a 128,000-token maximum output for all three models."),
        ("Which GPT-6 model is cheapest?", "GPT-6 Luna has the lowest listed token prices: $0.10 per 1M input tokens, $0.01 cached input and $0.50 output at the listed short-context rates."),
        ("When does GPT-6 long-context pricing apply?", "OpenAI states that prompts above 272K input tokens use higher rates for the full request: 2x input and cache rates and 1.5x output rates."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q, a in faq_items)
    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {"@type":"WebPage","@id":canonical+"#webpage","url":canonical,"name":"GPT-6 Astra vs Sol vs Luna: Pricing, Context & Use Cases","description":"Compare GPT-6 Astra, Sol and Luna on API pricing, context window, output limits and official use-case positioning.","dateModified":verified,"isPartOf":{"@id":"https://sxf.si/#website"},"about":[{"@type":"Thing","name":v["name"]} for v in variants],"citation":[v["source"] for v in variants]+["https://developers.openai.com/api/docs/pricing"],"inLanguage":"en"},
            {"@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},{"@type":"ListItem","position":2,"name":"Compare","item":BASE_URL+"/compare/"},{"@type":"ListItem","position":3,"name":"GPT-6 comparison","item":canonical}]},
            {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq_items]},
        ],
    }
    description = "GPT-6 Astra vs Sol vs Luna: compare OpenAI API pricing, 1.05M context windows, 128K output limits and official use-case positioning."
    return f'''<!doctype html><html lang="en">{page_head("GPT-6 Astra vs Sol vs Luna — Pricing & Use Cases | SXF / AI", description, canonical, schema)}
    <body class="intel-page comparison-page">{page_header("compare")}<main>
      <section class="comparison-hero shell"><nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/compare/">Compare</a><span>/</span><span>GPT-6 comparison</span></nav>
      <p class="eyebrow">MODEL COMPARISON / VERIFIED {escape(verified)}</p><h1>GPT-6 Astra<br><span>vs Sol vs Luna.</span></h1>
      <p>A decision-oriented comparison built from OpenAI’s official model cards and API pricing. Same 1.05M context window. Very different capability positioning and unit economics.</p>
      <div class="hero-actions"><a class="primary-cta" href="#decision">Choose by workload <span>↓</span></a><a class="secondary-cta" href="/models/gpt-6/">GPT-6 reference</a></div></section>

      <section id="decision" class="decision-grid shell">
        <article><span>ASTRA</span><h2>Maximize capability.</h2><p>For the hardest end-to-end work: complex reasoning, coding, computer use, research and document creation.</p><strong>$10 input · $50 output</strong><a href="/models/gpt-6-astra/">GPT-6 Astra reference ↗</a></article>
        <article><span>SOL</span><h2>Balance capability and cost.</h2><p>Built for complex coding and agentic workflows, at one-fifth of Astra’s listed short-context token rates.</p><strong>$2 input · $10 output</strong><a href="/models/gpt-6-sol/">GPT-6 Sol reference ↗</a></article>
        <article><span>LUNA</span><h2>Optimize for volume.</h2><p>OpenAI’s most efficient GPT-6 option for focused, high-volume tasks and cost-sensitive workloads.</p><strong>$0.10 input · $0.50 output</strong><a href="/models/gpt-6-luna/">GPT-6 Luna reference ↗</a></article>
      </section>

      <section class="comparison-table-section shell"><div class="intel-section-head"><div><p class="eyebrow">SPECIFICATIONS</p><h2>Side-by-side.</h2></div><span>Prices per 1M tokens</span></div>
      <div class="model-table-wrap"><table><thead><tr><th>Model</th><th>Positioning</th><th>Best fit</th><th>Context</th><th>Max output</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
      <p class="reference-note">Listed rates are the official short-context token prices shown on OpenAI’s model cards. Prompts above 272K input tokens use 2x input/cache rates and 1.5x output rates for the full request.</p></section>

      <section class="cost-section shell"><div class="intel-section-head"><div><p class="eyebrow">COST EXAMPLES</p><h2>What the price gap means.</h2></div><span>Token charges only</span></div>
      <h3>One short-context workload</h3><div class="cost-grid">{short_cards}</div><h3>Monthly volume</h3><div class="cost-grid">{monthly_cards}</div>
      <p class="reference-note">Monthly example assumes requests remain at or below 272K input tokens each. Tool calls, regional processing and other service tiers can change total cost.</p></section>

      <section class="comparison-notes shell"><article><p class="eyebrow">WHAT STAYS THE SAME</p><h2>Context is not the differentiator.</h2><p>All three official model cards list a 1,050,000-token context window and 128,000 maximum output tokens. The choice is driven more by capability needs, workload type and cost.</p></article>
      <article><p class="eyebrow">PRICE RATIO</p><h2>100× from Luna to Astra.</h2><p>At the listed short-context rates, Astra’s input and output token prices are 100× Luna’s. Sol sits at 20× Luna and one-fifth of Astra.</p></article></section>

      <section class="model-reference-lower shell"><div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{source_links}</div><div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div></section>
      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">LATEST GPT-6 SIGNALS</p><h2>What changed recently.</h2></div><a href="/models/gpt-6/">GPT-6 reference ↗</a></div><div class="signal-list">{signal_rows}</div></section>
    </main>{page_footer()}</body></html>'''





def gpt6_astra_vs_claude_fable_51_html(items):
    canonical = f"{BASE_URL}/compare/{GPT6_ASTRA_FABLE_COMPARE_SLUG}/"
    verified = datetime.now(timezone.utc).date().isoformat()
    title = "GPT-6 Astra vs Claude Fable 5.1 (2026): Cost, Coding & Agents | SXF / AI"
    description = "GPT-6 Astra vs Claude Fable 5.1: compare pricing, 1M context, coding, reasoning, agents, tools, caching, long-context economics, benchmarks and production fit."

    astra = catalog_display_model(
        "gpt-6-astra",
        positioning="Hardest end-to-end work",
        thinking="low · medium · high · xhigh · max",
        modalities="Text + image input · text output",
    )
    fable = catalog_display_model(
        "claude-fable-5-1",
        positioning="Demanding reasoning and long-horizon agentic work",
        thinking="Adaptive · always on · low → max · default high",
        modalities="Text + image input · text output",
    )
    money = catalog_money

    short_cards = "".join([
        f'<div><span>GPT-6 Astra</span><strong>{catalog_money(estimate_standard_cost("gpt-6-astra", 100_000, 10_000)[0])}</strong><small>100K input + 10K output</small></div>',
        f'<div><span>Claude Fable 5.1</span><strong>{catalog_money(estimate_standard_cost("claude-fable-5-1", 100_000, 10_000)[0])}</strong><small>100K input + 10K output</small></div>'
    ])
    monthly_cards = "".join([
        f'<div><span>GPT-6 Astra</span><strong>{catalog_money(estimate_standard_cost("gpt-6-astra", 10_000_000, 1_000_000, pricing_input_tokens=100_000)[0])}</strong><small>10M input + 1M output</small></div>',
        f'<div><span>Claude Fable 5.1</span><strong>{catalog_money(estimate_standard_cost("claude-fable-5-1", 10_000_000, 1_000_000)[0])}</strong><small>10M input + 1M output</small></div>'
    ])
    long_cards = "".join([
        f'<div><span>GPT-6 Astra</span><strong>{catalog_money(estimate_standard_cost("gpt-6-astra", 500_000, 50_000)[0])}</strong><small>500K input + 50K output</small></div>',
        f'<div><span>Claude Fable 5.1</span><strong>{catalog_money(estimate_standard_cost("claude-fable-5-1", 500_000, 50_000)[0])}</strong><small>500K input + 50K output</small></div>'
    ])
    cache_cards = "".join([
        f'<div><span>GPT-6 Astra</span><strong>{catalog_money(estimate_standard_cost("gpt-6-astra", 0, 100_000, 1_000_000)[0])}</strong><small>1M cached input + 100K output</small></div>',
        f'<div><span>Claude Fable 5.1</span><strong>{catalog_money(estimate_standard_cost("claude-fable-5-1", 0, 100_000, 1_000_000)[0])}</strong><small>1M cached input + 100K output</small></div>'
    ])
    batch_cards = "".join([
        f'<div><span>GPT-6 Astra</span><strong>{money(5*10 + 25*1)}</strong><small>Batch · 10M input + 1M output</small></div>',
        f'<div><span>Claude Fable 5.1</span><strong>{money(5*10 + 25*1)}</strong><small>Batch · 10M input + 1M output</small></div>'
    ])

    rows = f'''<tr>
      <th scope="row"><a href="{escape(astra["sxf_url"], quote=True)}">{escape(astra["name"])}</a><small>{escape(astra["model_id"])}</small></th>
      <td>{escape(astra["provider"])}</td><td>{escape(astra["positioning"])}</td><td>{escape(astra["context"])}</td><td>{escape(astra["max_output"])}</td>
      <td>{escape(astra["thinking"])}</td><td>{escape(astra["modalities"])}</td>
      <td>{escape(astra["input_price"])}</td><td>{escape(astra["cached_price"])}</td><td>{escape(astra["output_price"])}</td>
    </tr>
    <tr>
      <th scope="row"><a href="{escape(fable["sxf_url"], quote=True)}">{escape(fable["name"])}</a><small>{escape(fable["model_id"])}</small></th>
      <td>{escape(fable["provider"])}</td><td>{escape(fable["positioning"])}</td><td>{escape(fable["context"])}</td><td>{escape(fable["max_output"])}</td>
      <td>{escape(fable["thinking"])}</td><td>{escape(fable["modalities"])}</td>
      <td>{escape(fable["input_price"])}</td><td>{escape(fable["cached_price"])}</td><td>{escape(fable["output_price"])}</td>
    </tr>'''
    faq_items = [
        ("Which is cheaper, GPT-6 Astra or Claude Fable 5.1?", "At short-context Standard token rates, neither is cheaper: both list $10 per million input tokens and $50 per million output tokens. The economics diverge with long context and caching. OpenAI prices Astra prompts above 272K input tokens at 2x input/cache rates and 1.5x output for the full request, while Anthropic lists Fable 5.1 at standard token rates across its 1M context window. Fable also lists a lower cache-read rate of $0.25 per million tokens versus $1 for Astra."),
        ("Which has the larger context window?", "GPT-6 Astra lists a 1,050,000-token context window, while Claude Fable 5.1 lists 1,000,000 tokens. Both support up to 128,000 output tokens. The roughly 5% context difference is usually less important than pricing, retrieval, caching and tool architecture."),
        ("Which is better for coding?", "Both vendors position these models for frontier software engineering. OpenAI reports Astra ahead of Fable 5.1 on several coding evaluations including Terminal-Bench 4.0 and DeepSWE, while independent Artificial Analysis results vary by task and reasoning configuration. A production choice should be based on the same repository, tools, tests and acceptance criteria rather than a universal coding winner."),
        ("Which is better for long-running AI agents?", "Both are designed for long-horizon work. GPT-6 Astra adds async tool calling, mid-turn steering, changing reasoning effort mid-conversation, multi-agent orchestration and persisted reasoning in the Responses API. Claude Fable 5.1 adds adaptive thinking, per-message effort beta, turn-scoped system messages beta, readable progress updates and very low cache-read pricing. The better fit depends on your agent architecture and workload economics."),
        ("How do reasoning controls differ?", "GPT-6 Astra supports low, medium, high, xhigh and max reasoning effort and does not support none. Claude Fable 5.1 uses adaptive thinking that is always on and supports low, medium, high, xhigh and max effort, with high as the API default."),
        ("How do cached-input prices compare?", "GPT-6 Astra lists $1 per million cached input tokens at short context. Claude Fable 5.1 lists $0.25 per million cache-read tokens. Both have separate cache-write pricing. The value of caching depends on how much context is reused and how often."),
        ("How does long-context pricing differ?", "OpenAI states that Astra prompts above 272K input tokens use $20 input, $2 cached input, $25 cache writes and $75 output per million tokens for the full request. Anthropic's Fable 5.1 model page lists standard $10 input and $50 output token rates across the model's 1M context window."),
        ("What do independent benchmarks say?", "Artificial Analysis Intelligence Index v4.3.2 gives GPT-6 Astra at max effort and Claude Fable 5.1 at max effort the same overall Intelligence Index score of 53, while individual benchmark results differ. This is evidence that task mix and reasoning configuration matter more than a single overall ranking."),
        ("Should I use Claude Opus 5.5 instead of Fable 5.1?", "Anthropic recommends starting with Opus 5.5 for most workloads and moving to Fable 5.1 when higher-effort Opus evaluations still fall short. Fable 5.1 is a premium escalation tier, not Anthropic's default recommendation for every task."),
        ("Does GPT-6 Astra support Fast mode?", "Yes. OpenAI offers Fast mode for GPT-6 Astra at 2x Standard pricing. OpenAI notes that Fast mode for Astra does not include a latency SLA."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq_items)

    sources = [
        ("OpenAI · GPT-6 Astra model card", "https://developers.openai.com/api/docs/models/gpt-6-astra"),
        ("OpenAI · GPT-6 model guidance", "https://developers.openai.com/api/docs/guides/latest-model"),
        ("OpenAI · API pricing", "https://developers.openai.com/api/docs/pricing"),
        ("OpenAI · GPT-6 Astra launch", "https://openai.com/index/gpt-6-astra/"),
        ("Anthropic · Claude Fable 5.1 model page", "https://platform.claude.com/docs/en/models/fable-5-1/overview"),
        ("Anthropic · Fable 5.1 announcement", "https://www.anthropic.com/claude-fable-and-mythos-5-1"),
        ("Anthropic · Claude pricing", "https://platform.claude.com/docs/en/about-claude/pricing"),
        ("Artificial Analysis · Astra vs Fable 5.1", "https://artificialanalysis.ai/models/comparisons/gpt-6-astra-vs-claude-fable-5-1"),
        ("Artificial Analysis · Intelligence Index v4.3", "https://artificialanalysis.ai/articles/artificial-analysis-intelligence-index-v4-3"),
    ]
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label,url in sources
    )

    relevant = [
        item for item in items
        if "GPT-6 Astra" in extract_models(item["title"]) or "Claude Fable 5.1" in extract_models(item["title"])
    ][:8]
    signal_rows = "".join(signal_row(item) for item in relevant)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"WebPage","@id":canonical+"#webpage","url":canonical,
                "name":"GPT-6 Astra vs Claude Fable 5.1: Pricing, Coding, Agents and Benchmarks",
                "description":description,"dateModified":verified,
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "about":[{"@type":"Thing","name":"GPT-6 Astra"},{"@type":"Thing","name":"Claude Fable 5.1"}],
                "citation":[url for _label,url in sources],"inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Compare","item":BASE_URL+"/compare/"},
                {"@type":"ListItem","position":3,"name":"GPT-6 Astra vs Claude Fable 5.1","item":canonical}
            ]},
            {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq_items]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page comparison-page">{page_header("compare")}<main>
      <section class="comparison-hero shell">
        <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/compare/">Compare</a><span>/</span><span>Astra vs Fable 5.1</span></nav>
        <p class="eyebrow">FRONTIER MODEL COMPARISON / VERIFIED {escape(verified)}</p>
        <h1>GPT-6 Astra<br><span>vs Claude Fable 5.1.</span></h1>
        <p>Two frontier models with the same $10 / $50 headline token price and nearly the same context capacity. The real differences appear in long-context billing, cache economics, reasoning controls, agent architecture and task-level performance.</p>
        <div class="hero-actions"><a class="primary-cta" href="#quick-answer">Quick answer <span>↓</span></a><a class="secondary-cta" href="#benchmarks">Benchmark evidence</a></div>
      </section>

      <section id="quick-answer" class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">QUICK ANSWER</p><h2>Same sticker price. Different operating economics and agent behavior.</h2>
        <p>GPT-6 Astra and Claude Fable 5.1 both list $10 input and $50 output per million tokens and both support 128K maximum output. Astra has a slightly larger 1.05M context window and a broader set of OpenAI-native agent controls. Fable 5.1 has much cheaper cache reads and avoids Astra's long-context price multiplier above 272K input tokens. Independent evaluations currently show no clean universal capability winner across task types.</p></div>
        <div class="model-decision-grid">
          <article><span>GPT-6 ASTRA FIT</span><h3>OpenAI-native frontier agents</h3><p>Strong fit when you need Responses API tooling, async tool calls, mid-turn steering, computer use, or OpenAI’s highest-capability model for end-to-end work.</p><a href="/models/gpt-6-astra/">Open Astra reference ↗</a></article>
          <article><span>CLAUDE FABLE 5.1 FIT</span><h3>Long-horizon, cache-heavy work</h3><p>Strong fit when long conversations reuse large contexts, demanding reasoning matters, and Anthropic’s long-running agent workflow fits your architecture.</p><a href="/models/claude-fable-5-1/">Open Fable reference ↗</a></article>
          <article><span>DECISION RULE</span><h3>Evaluate cost per accepted task</h3><p>Measure completion quality, retries, tool errors, reasoning tokens, context reuse, latency and human correction. Identical per-token list prices do not imply identical total bills.</p></article>
        </div>
      </section>

      <section id="specs" class="comparison-table-section shell">
        <div class="intel-section-head"><div><p class="eyebrow">OFFICIAL SPECIFICATIONS</p><h2>Side-by-side facts.</h2></div><span>Standard short-context rates</span></div>
        <div class="model-table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Positioning</th><th>Context</th><th>Max output</th><th>Reasoning</th><th>Modalities</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
        <p class="reference-note">Both models list the same Standard short-context input/output token prices. Astra’s cached-input price is $1 / MTok; Fable 5.1’s cache-read price is $0.25 / MTok. OpenAI applies a long-context multiplier to Astra above 272K input tokens.</p>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>Headline pricing is identical. Workload pricing is not.</h2><p>Short prompts make the two models look economically identical. Large contexts and repeated cached prefixes create a different result.</p></div>
        <div class="cost-section"><h3>100K input + 10K output</h3><div class="cost-grid">{short_cards}</div><h3>10M input + 1M output</h3><div class="cost-grid">{monthly_cards}</div><h3>500K input + 50K output</h3><div class="cost-grid">{long_cards}</div></div>
        <div class="model-caveat"><strong>The long-context break point</strong><p>For Astra, prompts above 272K input tokens are billed at 2× input/cache and 1.5× output rates for the entire request. In the 500K + 50K example, that changes Astra from a nominal $7.50 short-context calculation to about $13.75. Anthropic lists Fable 5.1 at its standard $10 / $50 rates across the 1M context window, producing about $7.50 for the same token counts.</p></div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">CACHE ECONOMICS</p><h2>Fable 5.1 is cheaper when the same large prefix is reused.</h2><p>Cache economics matter for coding agents, long research sessions and enterprise workflows that repeatedly reuse repository context, policy text, tool schemas or accumulated task state.</p></div>
        <div class="cost-section"><h3>1M cached input + 100K output</h3><div class="cost-grid">{cache_cards}</div></div>
        <div class="model-caveat"><strong>GPT-6 Astra</strong><p>Short-context cached input is $1 / MTok and cache writes are $12.50 / MTok. Above the long-context threshold, those rates rise to $2 and $25 respectively.</p></div>
        <div class="model-caveat"><strong>Claude Fable 5.1</strong><p>Cache reads are $0.25 / MTok, five-minute cache writes are $12.50 / MTok and one-hour writes are $20 / MTok. Anthropic explicitly highlights cheaper cache reads as a major part of Fable 5.1’s improved agent economics.</p></div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">BATCH & FAST INFERENCE</p><h2>Same Batch token economics; different premium-serving options.</h2></div>
        <div class="cost-section"><h3>Batch · 10M input + 1M output</h3><div class="cost-grid">{batch_cards}</div></div>
        <div class="model-api-grid">
          <div><span>OPENAI BATCH / FLEX</span><strong>50% of Standard</strong><p>OpenAI lists Batch and Flex at 50% of Standard rates for GPT-6 models, useful for workloads that can trade immediacy for lower cost.</p></div>
          <div><span>ANTHROPIC BATCH</span><strong>50% discount</strong><p>Anthropic also lists a 50% input/output discount through the Batch API for Fable 5.1.</p></div>
          <div><span>ASTRA FAST MODE</span><strong>2× Standard pricing</strong><p>OpenAI offers Fast mode for GPT-6 Astra at twice the applicable Standard token rates. OpenAI notes that Astra Fast mode does not include a latency SLA.</p></div>
        </div>
      </section>

      <section class="model-deep-section model-split shell">
        <div><p class="eyebrow">CONTEXT & OUTPUT</p><h2>1.05M vs 1M context is less important than how the context is billed and reused.</h2>
        <p>GPT-6 Astra lists a <strong>1,050,000-token context window</strong>; Claude Fable 5.1 lists <strong>1,000,000 tokens</strong>. Both list <strong>128,000 maximum output tokens</strong>.</p>
        <p>The raw context advantage is about 5%, which is rarely decisive by itself. In production, retrieval quality, context compaction, cache reuse, tool access and how quickly the agent can recover relevant old information matter more than the extra 50K tokens.</p>
        <p>Cost is the more important long-context difference: Astra changes pricing after 272K input tokens, while Fable 5.1’s published model pricing does not add the same threshold multiplier.</p></div>
        <aside class="model-side-note"><span>ARCHITECTURE RULE</span><strong>Do not use a million-token window as a dumping ground.</strong><p>Large context can hide poor retrieval design. Keep the active working set intentional, cache stable prefixes and let tools fetch the information the model actually needs.</p></aside>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">REASONING</p><h2>Both support deep effort controls, but they reason differently.</h2></div>
        <div class="model-decision-grid">
          <article><span>GPT-6 ASTRA</span><h3>Explicit effort levels</h3><p>Astra supports low, medium, high, xhigh and max. It does not support none. OpenAI also allows changing effort mid-conversation with a configuration update while preserving the cached prompt prefix in compatible workflows.</p></article>
          <article><span>CLAUDE FABLE 5.1</span><h3>Adaptive thinking, always on</h3><p>Fable decides when and how much to think within the effort envelope. It supports low through max and defaults to high on the API. Thinking cannot be disabled.</p></article>
          <article><span>FAIR EVALUATION</span><h3>Match effort settings deliberately</h3><p>Independent results change materially with reasoning configuration. Compare representative effort levels, not one model at max against another at a default or cheaper setting.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">CODING</p><h2>Vendor tests and independent tests tell a more nuanced story than a single coding score.</h2></div>
        <div class="model-capability-grid">
          <article><span>OPENAI · TERMINAL-BENCH 4.0</span><h3>57.9% vs 55.8%</h3><p>OpenAI reports Astra at 57.9% and Fable 5.1 at 55.8% on Terminal-Bench 4.0 under its launch evaluation setup.</p></article>
          <article><span>OPENAI · DEEPSWE 1.1</span><h3>74.1% vs 67.4%</h3><p>OpenAI reports a larger Astra lead on DeepSWE in the same launch table. The harness and model settings matter when comparing these numbers to other public runs.</p></article>
          <article><span>ANTHROPIC · CURSORBENCH 3.2</span><h3>73.4% for Fable 5.1</h3><p>Anthropic reports strong Fable results on CursorBench and positions the model around long-running coding and root-cause work. This is a vendor evaluation, not a direct neutral head-to-head with current Astra under one shared harness.</p></article>
          <article><span>INDEPENDENT · TERMINAL-BENCH 4.0</span><h3>Task mix changes the picture</h3><p>Artificial Analysis currently reports different results across reasoning settings and benchmark categories, reinforcing that one coding benchmark does not define a universal leader.</p></article>
          <article><span>PRODUCTION TEST</span><h3>Measure mergeable work</h3><p>Use your repository, test suite, CI, tools and review standards. Track accepted patches, regressions, retry loops and engineer correction time rather than only benchmark accuracy.</p></article>
          <article><span>LONG-RUN BEHAVIOR</span><h3>Agent coherence matters</h3><p>For large refactors and migrations, staying on-task across many tool calls can be more valuable than a few points on a one-shot benchmark.</p></article>
        </div>
      </section>

      <section id="benchmarks" class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">INDEPENDENT BENCHMARK EVIDENCE</p><h2>Artificial Analysis currently shows a tie overall—and different strengths underneath.</h2><p>The independent Intelligence Index v4.3.2 gives GPT-6 Astra at max effort and Claude Fable 5.1 at max effort an overall score of 53. Individual tests split in different directions.</p></div>
        <div class="model-capability-grid">
          <article><span>INTELLIGENCE INDEX</span><h3>53 vs 53</h3><p>Artificial Analysis reports an overall tie for Astra max and Fable 5.1 max in its current v4.3.2 index.</p></article>
          <article><span>AUTOMATIONBENCH-AA</span><h3>68% Astra · 59% Fable</h3><p>In the max-effort comparison, Astra leads this private workflow-automation evaluation.</p></article>
          <article><span>TERMINAL-BENCH 4.0</span><h3>59% Astra · 52% Fable</h3><p>Artificial Analysis reports an Astra lead in this terminal-oriented agent benchmark at the compared settings.</p></article>
          <article><span>SCICODE</span><h3>56% Astra · 63% Fable</h3><p>Fable leads the scientific coding evaluation in the same independent max-effort comparison.</p></article>
          <article><span>HUMANITY'S LAST EXAM</span><h3>55% Astra · 59% Fable</h3><p>Fable leads this reasoning evaluation in the current Artificial Analysis comparison.</p></article>
          <article><span>AA-LCR v1.1</span><h3>81% Astra · 85% Fable</h3><p>Fable leads the long-context reasoning result under the same independent comparison configuration.</p></article>
        </div>
        <div class="model-caveat"><strong>Why benchmark pages disagree</strong><p>Reasoning effort, fallback behavior, harness design, tool access, prompt format and benchmark revisions all change results. OpenAI, Anthropic and independent evaluators do not always run identical configurations. Treat benchmarks as workload signals, then reproduce the most relevant tasks inside your own system.</p></div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">AGENTS & TOOLS</p><h2>The biggest differences may sit outside the base model.</h2></div>
        <div class="model-api-grid">
          <div><span>GPT-6 · ASYNC TOOLS</span><strong>Reason while tools run</strong><p>Astra can continue independent reasoning or other work while application-run function/custom tools execute asynchronously.</p></div>
          <div><span>GPT-6 · MID-TURN STEERING</span><strong>Change direction while running</strong><p>Over Responses WebSocket connections, applications can send additional user requirements during an in-progress response.</p></div>
          <div><span>GPT-6 · MODEL STACK</span><strong>Responses + computer use + multi-agent</strong><p>OpenAI documents computer use, Structured Outputs, programmatic tools, multi-agent orchestration, persisted reasoning and compaction across GPT-6 workflows.</p></div>
          <div><span>FABLE · PER-MESSAGE EFFORT</span><strong>Beta reasoning control</strong><p>Anthropic supports changing effort later in a conversation without rewriting the stable prompt prefix in supported beta workflows.</p></div>
          <div><span>FABLE · TURN-SCOPED SYSTEM MESSAGES</span><strong>Beta local guidance</strong><p>Add temporary system guidance for a turn without rewriting earlier history, helping preserve cache and long-running conversation state.</p></div>
          <div><span>FABLE · PROGRESS UPDATES</span><strong>User-visible long-task status</strong><p>Anthropic supports readable progress-update content between tool calls when the application opts into the relevant beta display behavior.</p></div>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">COMPUTER USE & PROFESSIONAL WORK</p><h2>Both target complete workflows, not just chat responses.</h2></div>
        <div class="model-decision-grid">
          <article><span>GPT-6 ASTRA</span><h3>Computer and browser workflows</h3><p>OpenAI positions Astra as state-of-the-art across computer use, browsing, software engineering and professional work, and exposes computer-use tooling through its agent stack.</p></article>
          <article><span>CLAUDE FABLE 5.1</span><h3>Documents, spreadsheets and slides</h3><p>Anthropic specifically highlights complete knowledge-work artifacts and long research/coding workflows, rather than only short reasoning answers.</p></article>
          <article><span>OPERATIONS</span><h3>Tool boundaries still decide safety</h3><p>Neither model should receive unrestricted credentials or execution rights simply because its benchmark or alignment results improve. Permissions, sandboxing and approvals remain application controls.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">MIGRATION & INTEGRATION</p><h2>The model switch can require application changes.</h2></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>Astra tool use belongs in Responses.</strong><p>OpenAI recommends Responses for GPT-6 tooling. Chat Completions support is more limited for tool-oriented reasoning workflows.</p></div>
          <div><span>02</span><strong>Astra does not support none reasoning.</strong><p>If an older route used minimal or no reasoning, start with low and re-evaluate latency and cost.</p></div>
          <div><span>03</span><strong>Fable forced tool choice changed.</strong><p>Anthropic documents breaking changes around forced tool-use patterns. Use current tool-selection guidance and regression-test long agent loops.</p></div>
          <div><span>04</span><strong>Fable thinking blocks are conversation state.</strong><p>Earlier Claude models cannot read Fable 5.1 thinking blocks, and editing earlier conversation history can invalidate them.</p></div>
          <div><span>05</span><strong>Both reward stable prompt prefixes.</strong><p>Design system instructions, tools and reusable context so caching can work instead of continuously mutating the entire prefix.</p></div>
          <div><span>06</span><strong>Re-run effort sweeps.</strong><p>Do not assume high, xhigh or max is automatically optimal. Compare quality, latency and total token usage on representative tasks.</p></div>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">WHEN TO CHOOSE</p><h2>Use workload shape to decide, not a universal model ranking.</h2></div>
        <div class="model-decision-grid">
          <article><span>ASTRA FIT</span><h3>Tool-rich OpenAI agents</h3><p>Consider Astra when async tools, mid-turn steering, computer use or other GPT-6 Responses features materially improve your workflow.</p></article>
          <article><span>ASTRA FIT</span><h3>Hard end-to-end professional work</h3><p>OpenAI positions Astra at the top of its stack for complex reasoning, coding, research and full workflow execution.</p></article>
          <article><span>FABLE FIT</span><h3>Cache-heavy long sessions</h3><p>Fable’s low cache-read price and standard pricing across the 1M context window can matter for long-running context-heavy agents.</p></article>
          <article><span>FABLE FIT</span><h3>Demanding research and knowledge work</h3><p>Anthropic positions Fable for hard reasoning and long-horizon agentic work when Opus 5.5 at higher effort still fails the required eval bar.</p></article>
        </div>
        <div class="model-related-links">
          <a href="/models/gpt-6-astra/"><span>OPENAI REFERENCE</span><strong>GPT-6 Astra</strong><b>↗</b></a>
          <a href="/models/claude-fable-5-1/"><span>ANTHROPIC REFERENCE</span><strong>Claude Fable 5.1</strong><b>↗</b></a>
          <a href="/guides/gpt-6-vs-claude/"><span>FAMILY COMPARISON</span><strong>GPT-6 vs Claude</strong><b>↗</b></a>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What can make an apparently simple comparison wrong.</h2></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>Same token price does not mean same task price.</strong><p>Long-context multipliers, cache reuse, reasoning tokens, tool calls and retries can move the final bill substantially.</p></div>
          <div><span>02</span><strong>Benchmark configuration matters.</strong><p>Reasoning effort, fallback, harness and tool access can reverse the apparent advantage on individual tests.</p></div>
          <div><span>03</span><strong>Fable is not Anthropic's default recommendation for most workloads.</strong><p>Anthropic says to start with Opus 5.5 for most tasks and move to Fable when higher-effort Opus evals still fall short.</p></div>
          <div><span>04</span><strong>Astra long context costs more.</strong><p>Requests beyond 272K input tokens use the higher rates for the full request, not only the tokens above the threshold.</p></div>
          <div><span>05</span><strong>Safety claims are not authorization controls.</strong><p>Improved alignment or safeguard benchmarks do not replace least privilege, sandboxing, audit logs or human approval for consequential actions.</p></div>
          <div><span>06</span><strong>Consumer apps and APIs are different products.</strong><p>This page compares model and API characteristics; ChatGPT and Claude app plans add routing, connectors, limits and interface features of their own.</p></div>
        </div>
      </section>

      <div class="model-reference-lower shell"><div class="model-sources"><p class="eyebrow">OFFICIAL & INDEPENDENT SOURCES</p>{source_links}</div><div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div></div>

      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">RELATED SIGNALS</p><h2>Latest Astra and Claude changes.</h2></div><a href="/signals/">All signals ↗</a></div><div class="signal-list">{signal_rows}</div></section>
    </main>{page_footer()}</body></html>'''

def claude_opus_55_vs_gemini_38_flash_html(items):
    canonical = f"{BASE_URL}/compare/{CLAUDE_OPUS_GEMINI_COMPARE_SLUG}/"
    verified = datetime.now(timezone.utc).date().isoformat()
    title = "Claude Opus 5.5 vs Gemini 3.8 Flash (2026) | SXF / AI"
    description = "Claude Opus 5.5 vs Gemini 3.8 Flash: compare pricing, 1M context, coding, agents, reasoning, multimodal inputs, caching, batch, fast inference and production fit."

    opus = catalog_display_model(
        "claude-opus-5-5",
        positioning="Long-running agentic coding and knowledge work",
        thinking="Adaptive thinking · always on · default medium",
        modalities="Text + image input · text output",
    )
    gemini = catalog_display_model(
        "gemini-3.8-flash",
        positioning="Long-horizon software engineering, autonomous agents and enterprise workflows",
        thinking="low · medium · high · default medium",
        modalities="Text + image + video + audio + PDF input · text output",
    )
    gemini["input_price"] += "*"
    gemini["cached_price"] += "*"
    gemini["output_price"] += "*"

    short_cards = "".join([
        f'<div><span>Claude Opus 5.5</span><strong>{catalog_money(estimate_standard_cost("claude-opus-5-5", 100_000, 10_000)[0])}</strong><small>100K input + 10K output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 100_000, 10_000)[0])}</strong><small>100K input + 10K output</small></div>'
    ])
    monthly_cards = "".join([
        f'<div><span>Claude Opus 5.5</span><strong>{catalog_money(estimate_standard_cost("claude-opus-5-5", 10_000_000, 1_000_000)[0])}</strong><small>10M input + 1M output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 10_000_000, 1_000_000)[0])}</strong><small>10M input + 1M output</small></div>'
    ])
    cache_cards = "".join([
        f'<div><span>Claude Opus 5.5</span><strong>{catalog_money(estimate_standard_cost("claude-opus-5-5", 0, 100_000, 1_000_000)[0])}</strong><small>1M cached input + 100K output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 0, 100_000, 1_000_000)[0])}</strong><small>1M cached input + 100K output*</small></div>'
    ])
    batch_cards = "".join([
        f'<div><span>Claude Opus 5.5</span><strong>{catalog_money(estimate_standard_cost("claude-opus-5-5", 10_000_000, 1_000_000)[0] * 0.5)}</strong><small>Batch · 10M input + 1M output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 10_000_000, 1_000_000)[0] * 0.5)}</strong><small>Batch · 10M input + 1M output*</small></div>'
    ])

    rows = f'''<tr>
      <th scope="row"><a href="{escape(opus["sxf_url"], quote=True)}">{escape(opus["name"])}</a><small>{escape(opus["model_id"])}</small></th>
      <td>{escape(opus["provider"])}</td><td>{escape(opus["positioning"])}</td><td>{escape(opus["context"])}</td><td>{escape(opus["max_output"])}</td>
      <td>{escape(opus["thinking"])}</td><td>{escape(opus["modalities"])}</td>
      <td>{escape(opus["input_price"])}</td><td>{escape(opus["cached_price"])}</td><td>{escape(opus["output_price"])}</td>
    </tr>
    <tr>
      <th scope="row"><a href="{escape(gemini["sxf_url"], quote=True)}">{escape(gemini["name"])}</a><small>{escape(gemini["model_id"])}</small></th>
      <td>{escape(gemini["provider"])}</td><td>{escape(gemini["positioning"])}</td><td>{escape(gemini["context"])}</td><td>{escape(gemini["max_output"])}</td>
      <td>{escape(gemini["thinking"])}</td><td>{escape(gemini["modalities"])}</td>
      <td>{escape(gemini["input_price"])}</td><td>{escape(gemini["cached_price"])}</td><td>{escape(gemini["output_price"])}</td>
    </tr>'''
    faq_items = [
        ("Which is cheaper, Claude Opus 5.5 or Gemini 3.8 Flash?",
         "At current Standard API rates through December 31, 2026, Gemini 3.8 Flash has much lower headline token prices: $0.75 input and $3.75 output per million tokens versus $4 and $20 for Claude Opus 5.5. Google states that Gemini 3.8 Flash Standard pricing doubles to $1.50 input and $7.50 output on January 1, 2027."),
        ("Which has the larger context window?",
         "Gemini 3.8 Flash lists 1,048,576 input tokens, while Claude Opus 5.5 lists a 1 million-token context window. The difference is small. Claude Opus 5.5 has the larger standard maximum output at 128,000 tokens versus 65,536 for Gemini 3.8 Flash."),
        ("Which model supports more input modalities?",
         "Gemini 3.8 Flash explicitly supports text, image, video, audio and PDF input. Claude Opus 5.5's model specification lists text and image input with text output, while Anthropic's broader platform also supports Files API and PDF workflows."),
        ("How do thinking controls differ?",
         "Claude Opus 5.5 uses adaptive thinking that is always on and defaults to medium effort. Gemini 3.8 Flash supports low, medium and high thinking levels and also defaults to medium."),
        ("Which is better for coding?",
         "Both are explicitly designed for serious software engineering. Anthropic positions Opus 5.5 for long-running agentic coding; Google positions Gemini 3.8 Flash for long-horizon software engineering and complex multi-file refactoring. A reliable decision requires the same repository, tests, tools and acceptance criteria."),
        ("Which is better for AI agents?",
         "Both support multi-step tool workflows. Opus 5.5 is designed for long-running agentic coding and supports server-side and client-side tools through Anthropic's platform. Gemini 3.8 Flash supports function calling, code execution, file search, Search grounding, Maps grounding, URL context and computer use in preview. Platform fit and permissions often matter more than a generic agent benchmark."),
        ("How do prompt caching costs compare?",
         "Claude Opus 5.5 cache reads cost $0.20 per million tokens. Gemini 3.8 Flash context cache reads cost $0.075 per million tokens through December 31, 2026 and $0.15 starting January 1, 2027, with a separate cache-storage charge."),
        ("How does batch pricing compare?",
         "Anthropic's Batch API provides a 50% discount, making Opus 5.5 batch token rates effectively $2 input and $10 output per million tokens. Gemini 3.8 Flash Batch pricing is $0.375 input and $1.875 output through December 31, 2026, rising to $0.75 and $3.75 on January 1, 2027."),
        ("Does Claude Opus 5.5 have a faster inference mode?",
         "Yes. Anthropic offers Fast mode as a research preview on the first-party Claude API. It can deliver up to 2.5x higher output tokens per second and costs $8 input and $40 output per million tokens."),
        ("Does either model support real-time voice?",
         "The standard Gemini 3.8 Flash model does not support the Live API; Google provides separate Gemini 3.8 Live models. Claude Opus 5.5's model specification lists text and image input and text output, not native audio-to-audio interaction."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq_items)

    sources = [
        ("Anthropic · Claude Opus 5.5 model page", "https://platform.claude.com/docs/en/models/opus-5-5/overview"),
        ("Anthropic · What’s new in Claude Opus 5.5", "https://platform.claude.com/docs/en/models/opus-5-5/whats-new-opus-5-5"),
        ("Anthropic · Claude pricing", "https://platform.claude.com/docs/en/about-claude/pricing"),
        ("Anthropic · Fast mode", "https://platform.claude.com/docs/en/build-with-claude/fast-mode"),
        ("Google AI · Gemini 3.8 Flash model page", "https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash/"),
        ("Google AI · What’s new in Gemini 3.8 Flash", "https://ai.google.dev/gemini-api/docs/latest-model"),
        ("Google AI · Gemini API pricing", "https://ai.google.dev/gemini-api/docs/pricing"),
        ("Google AI · Models overview", "https://ai.google.dev/gemini-api/docs/models"),
    ]
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label,url in sources
    )

    relevant = [
        item for item in items
        if "Claude Opus 5.5" in extract_models(item["title"]) or item["source"] == "Google AI"
    ][:8]
    signal_rows = "".join(signal_row(item) for item in relevant)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"WebPage","@id":canonical+"#webpage","url":canonical,
                "name":"Claude Opus 5.5 vs Gemini 3.8 Flash: Pricing, Coding, Agents and API",
                "description":description,"dateModified":verified,
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "about":[{"@type":"Thing","name":"Claude Opus 5.5"},{"@type":"Thing","name":"Gemini 3.8 Flash"}],
                "citation":[url for _label,url in sources],"inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Compare","item":BASE_URL+"/compare/"},
                {"@type":"ListItem","position":3,"name":"Claude Opus 5.5 vs Gemini 3.8 Flash","item":canonical}
            ]},
            {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq_items]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page comparison-page">{page_header("compare")}<main>
      <section class="comparison-hero shell">
        <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/compare/">Compare</a><span>/</span><span>Opus 5.5 vs Gemini 3.8 Flash</span></nav>
        <p class="eyebrow">MODEL COMPARISON / VERIFIED {escape(verified)}</p>
        <h1>Claude Opus 5.5<br><span>vs Gemini 3.8 Flash.</span></h1>
        <p>A source-first comparison for coding, agents and production AI. Official specifications, token economics, caching, batch processing, multimodal inputs and tool ecosystems are separated from vendor performance claims.</p>
        <div class="hero-actions"><a class="primary-cta" href="#quick-answer">Quick answer <span>↓</span></a><a class="secondary-cta" href="/models/claude-opus-5-5/">Opus 5.5 reference</a></div>
      </section>

      <section id="quick-answer" class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">QUICK ANSWER</p><h2>This is primarily a capability-depth vs cost-and-multimodality decision.</h2>
        <p>Claude Opus 5.5 is Anthropic’s current Opus model for long-running agentic coding and knowledge work, with a 128K output ceiling and adaptive thinking always enabled. Gemini 3.8 Flash is Google’s most intelligent stable Flash model, priced far lower in 2026 and accepting a broader mix of text, image, video, audio and PDF inputs. Both are designed for serious software engineering and autonomous workflows.</p></div>
        <div class="model-decision-grid">
          <article><span>CLAUDE OPUS 5.5</span><h3>Long-running coding and knowledge work</h3><p>Strong fit when the workload is reasoning-heavy, agentic and text/code centric, and the extra inference cost is justified by task value.</p><a href="/models/claude-opus-5-5/">Open model reference ↗</a></article>
          <article><span>GEMINI 3.8 FLASH</span><h3>Cost-sensitive multimodal agents</h3><p>Strong fit when workloads need broad media inputs, Google-native tools or significantly lower token economics at production volume.</p><a href="/models/gemini-3-8-flash/">Open model reference ↗</a></article>
          <article><span>DECISION RULE</span><h3>Benchmark accepted task cost</h3><p>Compare completed-task rate, retries, tool errors, reasoning tokens, cache hits, latency and human correction—not just a benchmark score or price per token.</p></article>
        </div>
      </section>

      <section id="specs" class="comparison-table-section shell">
        <div class="intel-section-head"><div><p class="eyebrow">OFFICIAL SPECIFICATIONS</p><h2>Side-by-side facts.</h2></div><span>* Gemini introductory rates through Dec 31, 2026</span></div>
        <div class="model-table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Positioning</th><th>Context</th><th>Max output</th><th>Thinking</th><th>Modalities</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
        <p class="reference-note">Claude rates are Anthropic’s current Standard API rates. Gemini rates marked * are Google’s introductory Standard paid prices through December 31, 2026; they change January 1, 2027.</p>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>The token-price gap is large.</h2><p>Gemini 3.8 Flash is substantially cheaper on current list pricing, but cost per accepted task can narrow or widen the difference depending on retries, effort, tools and caching.</p></div>
        <div class="cost-section"><h3>100K input + 10K output</h3><div class="cost-grid">{short_cards}</div><h3>10M input + 1M output</h3><div class="cost-grid">{monthly_cards}</div></div>
        <div class="model-caveat"><strong>Gemini’s current rates are temporary</strong><p>Google states that Standard pricing rises from $0.75 / $3.75 to $1.50 / $7.50 per million input/output tokens on January 1, 2027. Even at those higher rates, the headline token price remains below Opus 5.5’s current $4 / $20.</p></div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">CACHE ECONOMICS</p><h2>Both reward repeated context; Gemini’s read price is lower.</h2><p>Prompt or context caching matters disproportionately for long-running agents that repeatedly reuse repository context, policy text, tools or large documents.</p></div>
        <div class="cost-section"><h3>1M cached input + 100K output</h3><div class="cost-grid">{cache_cards}</div></div>
        <div class="model-caveat"><strong>Claude caching</strong><p>Opus 5.5 cache reads cost $0.20 per million tokens. Five-minute cache writes cost $5 and one-hour writes cost $8 per million tokens. The minimum cacheable prompt length is 512 tokens.</p></div>
        <div class="model-caveat"><strong>Gemini caching</strong><p>Gemini 3.8 Flash context-cache reads cost $0.075 per million tokens through December 31, 2026 and $0.15 starting January 1, 2027. Google also charges cache storage per token-hour, so persistent-cache economics depend on both read volume and retention time.</p></div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">BATCH & SPEED</p><h2>Asynchronous cost vs premium latency.</h2></div>
        <div class="cost-section"><h3>Batch · 10M input + 1M output</h3><div class="cost-grid">{batch_cards}</div></div>
        <div class="model-api-grid">
          <div><span>CLAUDE BATCH</span><strong>50% token discount</strong><p>Anthropic’s Batch API halves Opus 5.5 input and output token rates, making it useful for asynchronous high-value jobs that do not require interactive latency.</p></div>
          <div><span>GEMINI BATCH</span><strong>$0.375 / $1.875 in 2026</strong><p>Google’s current Batch rates are half the introductory Standard token rates and rise to $0.75 / $3.75 on January 1, 2027.</p></div>
          <div><span>CLAUDE FAST MODE</span><strong>Up to 2.5× output speed</strong><p>Fast mode is a first-party Claude API research preview. It uses the same Opus 5.5 model at $8 input / $40 output per million tokens and is not available on partner cloud platforms.</p></div>
        </div>
      </section>

      <section class="model-deep-section model-split shell">
        <div><p class="eyebrow">CONTEXT & OUTPUT</p><h2>Context capacity is similar; maximum output is not.</h2>
        <p>Gemini 3.8 Flash lists <strong>1,048,576 input tokens</strong>, while Claude Opus 5.5 lists a <strong>1 million-token context window</strong>. That difference is small enough that retrieval strategy, cache reuse and active working-set quality will usually matter more than the nominal capacity.</p>
        <p>Claude Opus 5.5 supports up to <strong>128,000 standard output tokens</strong>, roughly double Gemini 3.8 Flash’s <strong>65,536</strong>. Anthropic additionally offers up to 300K output in the Batch API under a beta feature. Large output limits can matter for code generation, long reports and artifact-heavy workflows.</p>
        <p>Neither number should be treated as a target. Sending or generating huge token volumes increases cost and can make agents harder to evaluate and debug.</p></div>
        <aside class="model-side-note"><span>CONTEXT RULE</span><strong>Optimize the working set, not the window.</strong><p>For both models, retrieval, cache design and tool access usually create more practical leverage than filling the entire context window.</p></aside>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">CODING</p><h2>Both are explicitly designed for serious software engineering.</h2></div>
        <div class="model-capability-grid">
          <article><span>CLAUDE OPUS 5.5</span><h3>Long-running agentic coding</h3><p>Anthropic positions Opus 5.5 for multihour coding sessions, large refactors, audits and complex systems work where an agent must stay coherent across many tool calls.</p></article>
          <article><span>GEMINI 3.8 FLASH</span><h3>Long-horizon software engineering</h3><p>Google positions 3.8 Flash for real-world coding, complex multi-file refactoring and deterministic tool execution while retaining the Flash family’s cost orientation.</p></article>
          <article><span>EVALUATION</span><h3>Use the same repository and harness</h3><p>Compare accepted patches, test pass rates, retries, human corrections, token use and elapsed time. Vendor launch benchmarks are useful signals but not interchangeable scoreboards.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">AGENTS & TOOLS</p><h2>The ecosystems are powerful in different ways.</h2></div>
        <div class="model-api-grid">
          <div><span>CLAUDE · TOOL LOOPS</span><strong>Long-running agent workflows</strong><p>Opus 5.5 supports server-side and client-side tools, task budgets, prompt caching, Files API and agent-oriented conversation controls.</p></div>
          <div><span>CLAUDE · COMPUTER USE</span><strong>Supported with current toolset</strong><p>Anthropic supports computer-use workflows, with updated tool requirements on Claude API and Google Cloud for Opus 5.5.</p></div>
          <div><span>CLAUDE · PROGRESS UPDATES</span><strong>Thinking-block display controls</strong><p>Applications can surface progress between tool calls when configured to display the relevant progress-update content instead of leaving long agents silent.</p></div>
          <div><span>GEMINI · GROUNDING</span><strong>Google Search + Maps</strong><p>3.8 Flash supports Search and Maps grounding for workflows that need current web or location evidence.</p></div>
          <div><span>GEMINI · EXECUTION</span><strong>Code execution + computer use</strong><p>Google lists code execution, function calling, file search, URL context and computer use in preview on the stable model.</p></div>
          <div><span>GEMINI · MANAGED AGENTS</span><strong>Default Antigravity model</strong><p>Google’s latest-model guidance says 3.8 Flash is the default model for its managed Antigravity agent and SDK.</p></div>
        </div>
      </section>

      <section class="model-deep-section model-split shell">
        <div><p class="eyebrow">THINKING</p><h2>Both default to medium, but the control model differs.</h2>
        <p>Claude Opus 5.5 uses <strong>adaptive thinking that is always on</strong>. Developers control depth with the effort parameter, and Anthropic documents medium as the default. Thinking cannot be disabled on this model.</p>
        <p>Gemini 3.8 Flash supports <strong>low, medium and high</strong> thinking levels, also defaulting to medium. Google notes that difficult long-running tasks may deliberately consume more reasoning tokens as the model takes smaller steps and verifies intermediate results.</p>
        <p>For both models, benchmark at the lowest setting that reliably clears your quality bar. Thinking tokens contribute to output cost, so higher reasoning can materially affect the economics of long agent workflows.</p></div>
        <aside class="model-side-note"><span>FAIR TEST</span><strong>Start medium vs medium.</strong><p>Then test higher and lower settings independently. Comparing one model at aggressive reasoning against another at a cheaper setting produces a misleading cost-quality result.</p></aside>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">MULTIMODAL</p><h2>Gemini 3.8 Flash has the broader direct input surface.</h2></div>
        <div class="model-decision-grid">
          <article><span>CLAUDE OPUS 5.5</span><h3>Text + image at the model layer</h3><p>Anthropic’s model specification lists text and images as inputs and text as output. The broader Claude platform also supports Files API, PDF and vision workflows.</p></article>
          <article><span>GEMINI 3.8 FLASH</span><h3>Text + image + video + audio + PDF</h3><p>Google explicitly lists all five input types on the stable 3.8 Flash endpoint, which can reduce preprocessing complexity in media-heavy workflows.</p></article>
          <article><span>REAL-TIME AUDIO</span><h3>Separate model families</h3><p>Standard Gemini 3.8 Flash does not support the Live API; Google provides dedicated 3.8 Live models. Opus 5.5 is not a native audio-to-audio model either.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">DEPLOYMENT</p><h2>Cloud and platform fit can outweigh base-model differences.</h2></div>
        <div class="model-decision-grid">
          <article><span>CLAUDE PLATFORM</span><h3>Native Anthropic API</h3><p>Opus 5.5 is active on the Claude API and also available through Amazon Bedrock, Google Cloud, Microsoft Foundry and Claude Platform on AWS.</p></article>
          <article><span>GOOGLE AI</span><h3>Gemini API + AI Studio</h3><p>Gemini 3.8 Flash is a stable GA model in the Gemini API and Google AI Studio with Standard, Batch, Flex and Priority consumption options.</p></article>
          <article><span>GOOGLE CLOUD</span><h3>Vertex AI and managed agents</h3><p>3.8 Flash fits naturally in Google Cloud environments that want Vertex AI, Search/Maps grounding or Google’s managed agent stack.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">WHEN TO CHOOSE</p><h2>Choose by workload, not by a universal winner.</h2></div>
        <div class="model-decision-grid">
          <article><span>OPUS 5.5 FIT</span><h3>High-value long-running coding</h3><p>Consider Opus when sustained reasoning, large output headroom and Anthropic’s agent workflow behavior justify the higher inference cost.</p></article>
          <article><span>OPUS 5.5 FIT</span><h3>Complex text-heavy knowledge work</h3><p>It is a strong candidate for research, professional analysis and long document workflows where quality per completed task matters more than minimum token price.</p></article>
          <article><span>GEMINI 3.8 FLASH FIT</span><h3>High-volume production agents</h3><p>Its current token economics are attractive when many agent runs need real reasoning and tools without premium per-token spend.</p></article>
          <article><span>GEMINI 3.8 FLASH FIT</span><h3>Media-rich workflows</h3><p>Use it when video, audio, PDFs, images and text need to enter the same reasoning workflow directly.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What can make a simple comparison wrong.</h2></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>Gemini’s 2026 prices are introductory.</strong><p>They double on January 1, 2027, so long-term cost planning should include both periods.</p></div>
          <div><span>02</span><strong>Opus thinking cannot be disabled.</strong><p>Adaptive thinking is always on, so cost and latency behavior differs from models that allow a true no-thinking route.</p></div>
          <div><span>03</span><strong>Cache examples exclude storage time.</strong><p>Gemini charges a separate token-hour storage fee for context caching; actual savings depend on reuse frequency and retention duration.</p></div>
          <div><span>04</span><strong>Fast mode is not free speed.</strong><p>Claude Fast mode doubles standard Opus 5.5 token rates and is available only as a research preview on the first-party Claude API.</p></div>
          <div><span>05</span><strong>Tool charges and cloud economics differ.</strong><p>Search, Maps, data residency, managed agents and cloud platform pricing can change total workflow cost beyond model tokens.</p></div>
          <div><span>06</span><strong>Model APIs are not consumer apps.</strong><p>This page compares model/platform capabilities, not the complete Claude app versus Gemini app experience.</p></div>
        </div>
        <div class="model-related-links">
          <a href="/models/claude-opus-5-5/"><span>ANTHROPIC REFERENCE</span><strong>Claude Opus 5.5</strong><b>↗</b></a>
          <a href="/models/gemini-3-8-flash/"><span>GOOGLE REFERENCE</span><strong>Gemini 3.8 Flash</strong><b>↗</b></a>
          <a href="/guides/ai-agent-security/"><span>AGENT CONTROLS</span><strong>AI Agent Security</strong><b>↗</b></a>
        </div>
      </section>

      <div class="model-reference-lower shell"><div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{source_links}</div><div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div></div>

      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">RELATED SIGNALS</p><h2>Anthropic and Google AI changes.</h2></div><a href="/signals/">All signals ↗</a></div><div class="signal-list">{signal_rows}</div></section>
    </main>{page_footer()}</body></html>'''

def gpt6_sol_vs_gemini_38_flash_html(items):
    canonical = f"{BASE_URL}/compare/{GPT6_SOL_GEMINI_COMPARE_SLUG}/"
    verified = datetime.now(timezone.utc).date().isoformat()
    title = "GPT-6 Sol vs Gemini 3.8 Flash (2026): Pricing & API | SXF / AI"
    description = "GPT-6 Sol vs Gemini 3.8 Flash: compare API pricing, 1M+ context, coding and agents, reasoning, multimodal inputs, tools, long-context costs and production fit."

    sol = catalog_display_model(
        "gpt-6-sol",
        positioning="Complex coding and agentic workflows",
        thinking="none · low · medium · high · xhigh · max",
        modalities="Text + image input · text output",
    )
    gemini = catalog_display_model(
        "gemini-3.8-flash",
        positioning="Long-horizon software engineering, autonomous agents and enterprise workflows",
        thinking="low · medium · high",
        modalities="Text + image + video + audio + PDF input · text output",
    )
    gemini["input_price"] += "*"
    gemini["cached_price"] += "*"
    gemini["output_price"] += "*"

    short_cards = "".join([
        f'<div><span>GPT-6 Sol</span><strong>{catalog_money(estimate_standard_cost("gpt-6-sol", 100_000, 10_000)[0])}</strong><small>100K input + 10K output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 100_000, 10_000)[0])}</strong><small>100K input + 10K output</small></div>'
    ])
    monthly_cards = "".join([
        f'<div><span>GPT-6 Sol</span><strong>{catalog_money(estimate_standard_cost("gpt-6-sol", 10_000_000, 1_000_000, pricing_input_tokens=100_000)[0])}</strong><small>10M input + 1M output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 10_000_000, 1_000_000)[0])}</strong><small>10M input + 1M output</small></div>'
    ])
    long_cards = "".join([
        f'<div><span>GPT-6 Sol</span><strong>{catalog_money(estimate_standard_cost("gpt-6-sol", 500_000, 50_000)[0])}</strong><small>500K input + 50K output</small></div>',
        f'<div><span>Gemini 3.8 Flash</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 500_000, 50_000)[0])}</strong><small>500K input + 50K output</small></div>'
    ])
    future_cards = "".join([
        f'<div><span>100K input + 10K output</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 100_000, 10_000, on_date="2027-01-01")[0])}</strong><small>Gemini from Jan 1, 2027</small></div>',
        f'<div><span>10M input + 1M output</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 10_000_000, 1_000_000, on_date="2027-01-01")[0])}</strong><small>Gemini from Jan 1, 2027</small></div>',
        f'<div><span>500K input + 50K output</span><strong>{catalog_money(estimate_standard_cost("gemini-3.8-flash", 500_000, 50_000, on_date="2027-01-01")[0])}</strong><small>Gemini from Jan 1, 2027</small></div>'
    ])

    rows = f'''<tr>
      <th scope="row"><a href="{escape(sol["sxf_url"], quote=True)}">{escape(sol["name"])}</a><small>{escape(sol["model_id"])}</small></th>
      <td>{escape(sol["provider"])}</td><td>{escape(sol["positioning"])}</td><td>{escape(sol["context"])}</td><td>{escape(sol["max_output"])}</td>
      <td>{escape(sol["thinking"])}</td><td>{escape(sol["modalities"])}</td>
      <td>{escape(sol["input_price"])}</td><td>{escape(sol["cached_price"])}</td><td>{escape(sol["output_price"])}</td>
    </tr>
    <tr>
      <th scope="row"><a href="{escape(gemini["sxf_url"], quote=True)}">{escape(gemini["name"])}</a><small>{escape(gemini["model_id"])}</small></th>
      <td>{escape(gemini["provider"])}</td><td>{escape(gemini["positioning"])}</td><td>{escape(gemini["context"])}</td><td>{escape(gemini["max_output"])}</td>
      <td>{escape(gemini["thinking"])}</td><td>{escape(gemini["modalities"])}</td>
      <td>{escape(gemini["input_price"])}</td><td>{escape(gemini["cached_price"])}</td><td>{escape(gemini["output_price"])}</td>
    </tr>'''
    faq_items = [
        ("Which is cheaper, GPT-6 Sol or Gemini 3.8 Flash?", "At current Standard paid API rates through December 31, 2026, Gemini 3.8 Flash has lower headline text-token pricing: $0.75 input and $3.75 output per million tokens versus $2 and $10 for GPT-6 Sol. Google states that Gemini 3.8 Flash Standard pricing rises to $1.50 input and $7.50 output on January 1, 2027."),
        ("Which has the larger context window?", "The nominal context windows are effectively the same size: GPT-6 Sol lists 1,050,000 tokens and Gemini 3.8 Flash lists 1,048,576 input tokens. GPT-6 Sol has the larger maximum output at 128,000 tokens versus 65,536 for Gemini 3.8 Flash."),
        ("Which model supports more input modalities?", "Gemini 3.8 Flash supports text, image, video, audio and PDF input. GPT-6 Sol supports text and image input on its model card. Both produce text output."),
        ("How do reasoning controls differ?", "GPT-6 Sol supports reasoning effort levels none, low, medium, high, xhigh and max, with medium as the default. Gemini 3.8 Flash supports low, medium and high thinking levels, also defaulting to medium."),
        ("Which is better for coding?", "Both vendors explicitly position the models for software engineering. OpenAI describes GPT-6 Sol as built for complex coding and agentic workflows, while Google describes Gemini 3.8 Flash as engineered for long-horizon software engineering and complex multi-file refactoring. A defensible choice requires repository-specific evaluations rather than a universal coding winner."),
        ("Which is better for AI agents?", "Both models expose serious agent tool stacks. GPT-6 Sol is designed around OpenAI's Responses API. Gemini 3.8 Flash supports function calling, code execution, file search, Search grounding, Maps grounding, URL context and computer use in preview. The better fit depends on the surrounding platform, tools, permissions and cost target."),
        ("How does long-context pricing differ?", "OpenAI states that GPT-6 Sol prompts above 272K input tokens use 2x input and cache rates and 1.5x output rates for the full request. Google's current Gemini 3.8 Flash pricing page lists its token rates and caching charges without an equivalent 272K long-context multiplier."),
        ("Does Gemini 3.8 Flash pricing change in 2027?", "Yes. Google's introductory Standard paid pricing of $0.75 input and $3.75 output per million tokens runs through December 31, 2026. Starting January 1, 2027, Google lists $1.50 input and $7.50 output."),
        ("Does either model support real-time voice?", "The standard Gemini 3.8 Flash model does not support the Live API; Google provides separate Gemini 3.8 Live models. GPT-6 Sol's model page lists text and image as supported model modalities and does not list audio or video as model inputs."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq_items)

    sources = [
        ("OpenAI · GPT-6 Sol model card", "https://developers.openai.com/api/docs/models/gpt-6-sol"),
        ("OpenAI · GPT-6 model guidance", "https://developers.openai.com/api/docs/guides/latest-model"),
        ("OpenAI · API pricing", "https://developers.openai.com/api/docs/pricing"),
        ("OpenAI · API changelog", "https://developers.openai.com/api/docs/changelog"),
        ("Google AI · Gemini 3.8 Flash model page", "https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash/"),
        ("Google AI · What’s new in Gemini 3.8 Flash", "https://ai.google.dev/gemini-api/docs/latest-model"),
        ("Google AI · Gemini API pricing", "https://ai.google.dev/gemini-api/docs/pricing"),
        ("Google AI · Models overview", "https://ai.google.dev/gemini-api/docs/models"),
    ]
    source_links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"><span>{escape(label)}</span><b>↗</b></a>'
        for label,url in sources
    )

    relevant = [item for item in items if "GPT-6 Sol" in extract_models(item["title"]) or item["source"] == "Google AI"][:8]
    signal_rows = "".join(signal_row(item) for item in relevant)

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"WebPage","@id":canonical+"#webpage","url":canonical,
                "name":"GPT-6 Sol vs Gemini 3.8 Flash: Pricing, Coding, Agents and API",
                "description":description,"dateModified":verified,
                "isPartOf":{"@id":"https://sxf.si/#website"},
                "about":[{"@type":"Thing","name":"GPT-6 Sol"},{"@type":"Thing","name":"Gemini 3.8 Flash"}],
                "citation":[url for _label,url in sources],"inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Compare","item":BASE_URL+"/compare/"},
                {"@type":"ListItem","position":3,"name":"GPT-6 Sol vs Gemini 3.8 Flash","item":canonical}
            ]},
            {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq_items]}
        ]
    }

    return f'''<!doctype html><html lang="en">{page_head(title, description, canonical, schema)}
    <body class="intel-page comparison-page">{page_header("compare")}<main>
      <section class="comparison-hero shell">
        <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/compare/">Compare</a><span>/</span><span>Sol vs Gemini 3.8 Flash</span></nav>
        <p class="eyebrow">MODEL COMPARISON / VERIFIED {escape(verified)}</p>
        <h1>GPT-6 Sol<br><span>vs Gemini 3.8 Flash.</span></h1>
        <p>A source-first comparison for developers choosing between OpenAI and Google for coding, agents and production AI. Specs, token economics, long context, multimodal inputs and tool ecosystems are separated from vendor performance claims.</p>
        <div class="hero-actions"><a class="primary-cta" href="#quick-answer">Quick answer <span>↓</span></a><a class="secondary-cta" href="/models/gemini-3-8-flash/">Gemini reference</a></div>
      </section>

      <section id="quick-answer" class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">QUICK ANSWER</p><h2>The decision is mostly about economics, output size, modalities and platform fit.</h2>
        <p>Gemini 3.8 Flash currently has substantially lower headline token prices and accepts a broader set of input modalities. GPT-6 Sol offers roughly the same context capacity but about twice the maximum output, more granular reasoning controls and OpenAI’s Responses API ecosystem. Both vendors explicitly position these models for serious coding and agentic workflows.</p></div>
        <div class="model-decision-grid">
          <article><span>GEMINI 3.8 FLASH</span><h3>Cost-sensitive multimodal agents</h3><p>Current introductory Standard pricing is $0.75 input / $3.75 output per million tokens, with text, image, video, audio and PDF input plus Google-native grounding and tools.</p><a href="/models/gemini-3-8-flash/">Open model reference ↗</a></article>
          <article><span>GPT-6 SOL</span><h3>OpenAI agent workflows</h3><p>Standard short-context pricing is $2 input / $10 output, with 128K maximum output, six reasoning-effort levels and tight integration with the Responses API tool stack.</p><a href="/models/gpt-6-sol/">Open model reference ↗</a></article>
          <article><span>DO NOT CHOOSE BY BRAND</span><h3>Run task-level evals</h3><p>For coding and agents, total cost is shaped by reasoning tokens, tool calls, retries, context reuse and whether the model completes the workflow—not only price per million tokens.</p></article>
        </div>
      </section>

      <section id="specs" class="comparison-table-section shell">
        <div class="intel-section-head"><div><p class="eyebrow">OFFICIAL SPECIFICATIONS</p><h2>Side-by-side facts.</h2></div><span>* Gemini introductory rates through Dec 31, 2026</span></div>
        <div class="model-table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Positioning</th><th>Context</th><th>Max output</th><th>Reasoning</th><th>Modalities</th><th>Input</th><th>Cached</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
        <p class="reference-note">GPT-6 Sol rates shown are Standard short-context rates. OpenAI applies higher rates above 272K input tokens. Gemini rates marked * are Google's introductory Standard paid prices through December 31, 2026.</p>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">PRICING</p><h2>Gemini 3.8 Flash is cheaper on headline token rates—especially in 2026.</h2><p>Token price is not task price, but the gap is large enough to matter for routing and high-volume workloads.</p></div>
        <div class="cost-section"><h3>100K input + 10K output</h3><div class="cost-grid">{short_cards}</div><h3>10M input + 1M output</h3><div class="cost-grid">{monthly_cards}</div><h3>500K input + 50K output</h3><div class="cost-grid">{long_cards}</div></div>
        <div class="model-caveat"><strong>Why the 500K example changes</strong><p>GPT-6 Sol crosses OpenAI’s 272K long-context threshold, so the full request uses $4 input and $15 output per million tokens. Google’s current 3.8 Flash pricing documentation does not list an equivalent 272K multiplier.</p></div>
        <div class="model-caveat"><strong>Gemini pricing after 2026</strong><p>Google’s introductory rates expire December 31, 2026. Standard pricing doubles to $1.50 input and $7.50 output per million tokens on January 1, 2027.</p></div>
        <div class="cost-section"><h3>Gemini 3.8 Flash at 2027 Standard rates</h3><div class="cost-grid">{future_cards}</div></div>
      </section>

      <section class="model-deep-section model-split shell">
        <div><p class="eyebrow">CONTEXT & OUTPUT</p><h2>The context windows are practically the same size; the output ceilings are not.</h2>
        <p>GPT-6 Sol lists a <strong>1,050,000-token context window</strong>. Gemini 3.8 Flash lists <strong>1,048,576 input tokens</strong>. The difference is about 0.14% and is unlikely to determine a real architecture by itself.</p>
        <p>The more meaningful specification difference is maximum output: GPT-6 Sol supports up to <strong>128,000 output tokens</strong>, while Gemini 3.8 Flash lists <strong>65,536</strong>. Very few ordinary requests need either limit, but the larger ceiling can matter for code generation, long document creation and extended outputs.</p>
        <p>Context capacity should not be treated as a target. Retrieval, caching, context selection and tool access usually matter more than filling a million-token window on every call.</p></div>
        <aside class="model-side-note"><span>LONG-CONTEXT RULE</span><strong>Compare economics before capacity.</strong><p>The nominal context sizes are nearly identical. The operational difference is that OpenAI changes Sol’s rates above 272K input, while Google’s current 3.8 Flash pricing page does not list the same threshold.</p></aside>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">CODING</p><h2>Both target real software engineering, but the surrounding workflow differs.</h2></div>
        <div class="model-capability-grid">
          <article><span>GPT-6 SOL</span><h3>Complex coding + agents</h3><p>OpenAI explicitly describes Sol as built for complex coding and agentic workflows. GPT-6 guidance also adds async tool calling and mid-turn steering for long-running applications.</p></article>
          <article><span>GEMINI 3.8 FLASH</span><h3>Long-horizon engineering</h3><p>Google explicitly targets real-world software engineering, complex multi-file refactoring and deterministic tool execution while retaining Flash-level cost positioning.</p></article>
          <article><span>EVALUATION</span><h3>Repository fit matters more than a generic score</h3><p>Use the same repository, tests, tool permissions and acceptance criteria. Measure accepted patches, retries, token use, latency and human correction rather than selecting from one benchmark.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">AGENTS & TOOLS</p><h2>Both are serious agent models with different platform advantages.</h2></div>
        <div class="model-api-grid">
          <div><span>GPT-6 SOL · RESPONSES API</span><strong>OpenAI-native agent stack</strong><p>Use the Responses API for built-in tools and function calling. OpenAI’s current model ecosystem includes web search, file search, computer use and other hosted tools.</p></div>
          <div><span>GPT-6 SOL · ASYNC TOOLS</span><strong>Continue while tools run</strong><p>GPT-6 guidance supports asynchronous tool calling so the model can continue independent reasoning while application tools execute.</p></div>
          <div><span>GPT-6 SOL · MID-TURN STEERING</span><strong>Update instructions during work</strong><p>Applications can send new user instructions while GPT-6 is working, useful for correcting or redirecting long agent tasks.</p></div>
          <div><span>GEMINI · GROUNDING</span><strong>Search + Google Maps</strong><p>Gemini 3.8 Flash supports Google Search grounding and Google Maps grounding for workflows that depend on current web or location evidence.</p></div>
          <div><span>GEMINI · EXECUTION</span><strong>Code execution + computer use</strong><p>Google lists code execution as supported and computer use as preview, alongside function calling, file search and URL context.</p></div>
          <div><span>GEMINI · MANAGED AGENTS</span><strong>Default Antigravity model</strong><p>Google’s latest-model guide says Gemini 3.8 Flash is the default for its managed Antigravity agent and SDK.</p></div>
        </div>
      </section>

      <section class="model-deep-section model-split shell">
        <div><p class="eyebrow">REASONING CONTROLS</p><h2>Sol exposes a wider reasoning range; Gemini keeps the control simpler.</h2>
        <p>GPT-6 Sol supports <strong>none, low, medium, high, xhigh and max</strong> reasoning effort, with medium as the default. That range makes it possible to use one model across low-reasoning and deep-reasoning routes while keeping the same model ID.</p>
        <p>Gemini 3.8 Flash supports <strong>low, medium and high</strong> thinking levels, also defaulting to medium. Google notes that the model may deliberately use more thinking tokens on difficult long-running work, making smaller reasoning steps and checking results along the way.</p>
        <p>In both ecosystems, the right setting is the lowest level that reliably clears the task’s quality bar. Reasoning controls directly affect latency and output-token cost.</p></div>
        <aside class="model-side-note"><span>EVAL STRATEGY</span><strong>Compare medium first.</strong><p>Both default to medium, making it a sensible baseline. Then test lower and higher reasoning settings on the same workload rather than comparing unlike configurations.</p></aside>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">MULTIMODAL</p><h2>Gemini 3.8 Flash accepts more input types.</h2></div>
        <div class="model-decision-grid">
          <article><span>GPT-6 SOL</span><h3>Text + image input</h3><p>OpenAI’s model card lists text input/output and image input. It does not list audio or video as supported model modalities for Sol.</p></article>
          <article><span>GEMINI 3.8 FLASH</span><h3>Text + image + video + audio + PDF</h3><p>Google lists all five input types on one stable model endpoint, which can simplify workflows that reason across media and documents.</p></article>
          <article><span>VOICE</span><h3>Use dedicated live models</h3><p>Standard Gemini 3.8 Flash does not support the Live API. Google provides separate Gemini 3.8 Live models for low-latency voice experiences.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">API & DEPLOYMENT</p><h2>The platform around the model may decide the choice.</h2></div>
        <div class="model-decision-grid">
          <article><span>OPENAI</span><h3>Responses API ecosystem</h3><p>Sol fits naturally when your application already uses OpenAI Responses, hosted tools, OpenAI SDKs, model routing or other GPT-6 family models.</p></article>
          <article><span>GOOGLE</span><h3>Gemini API + Google Cloud</h3><p>3.8 Flash fits naturally when applications need Google Search/Maps grounding, AI Studio development, Vertex AI deployment or Antigravity managed-agent workflows.</p></article>
          <article><span>DATA RESIDENCY</span><h3>Check the processing tier</h3><p>OpenAI notes that EU data residency for GPT-6 Sol is available only with Standard processing. Google Cloud and Gemini API data-governance choices depend on the selected product and account terms.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">WHEN TO CHOOSE</p><h2>Route by workload instead of declaring one universal winner.</h2></div>
        <div class="model-decision-grid">
          <article><span>GEMINI FIT</span><h3>High-volume agent workloads</h3><p>Its current lower token price is attractive when tasks require real reasoning and tools but traffic volume makes higher token economics difficult.</p></article>
          <article><span>GEMINI FIT</span><h3>Rich multimodal input</h3><p>Choose it when the same workflow must reason over video, audio, PDFs and images without splitting input processing across separate base models.</p></article>
          <article><span>GPT-6 SOL FIT</span><h3>OpenAI-native agent architecture</h3><p>Choose Sol when your system depends on Responses API patterns, GPT-6 reasoning controls, mid-turn steering or other OpenAI-native tooling.</p></article>
          <article><span>GPT-6 SOL FIT</span><h3>Large generated outputs</h3><p>The 128K max-output ceiling can matter for very large code or document-generation tasks where Gemini’s 65,536-token output limit is constraining.</p></article>
        </div>
      </section>

      <section class="model-deep-section shell">
        <div class="model-section-head"><p class="eyebrow">LIMITS & CAVEATS</p><h2>What can make a headline comparison misleading.</h2></div>
        <div class="model-caveat-list">
          <div><span>01</span><strong>Gemini’s 2026 price is promotional.</strong><p>The current gap narrows on January 1, 2027 when Google doubles 3.8 Flash Standard token rates.</p></div>
          <div><span>02</span><strong>Sol’s long-context rates change after 272K.</strong><p>Cost comparisons using short prompts cannot be extrapolated to 500K–1M-token requests without applying OpenAI’s long-context multiplier.</p></div>
          <div><span>03</span><strong>Tool costs are not included in token examples.</strong><p>Search, maps, computer use, regional processing and other platform services can change total cost materially.</p></div>
          <div><span>04</span><strong>Vendor benchmark harnesses differ.</strong><p>Do not compare isolated scores unless the task definition, tools, reasoning settings, scaffolding and evaluation method are aligned.</p></div>
          <div><span>05</span><strong>Agent security is outside the base model.</strong><p>Regardless of model, tool permissions, sandboxing, approvals, secrets handling and auditability must be enforced by the application.</p></div>
          <div><span>06</span><strong>Product and API experiences are not identical.</strong><p>A comparison of model APIs does not automatically describe ChatGPT, Gemini app, Workspace, AI Studio or other packaged product behavior.</p></div>
        </div>
        <div class="model-related-links">
          <a href="/models/gpt-6-sol/"><span>OPENAI REFERENCE</span><strong>GPT-6 Sol</strong><b>↗</b></a>
          <a href="/models/gemini-3-8-flash/"><span>GOOGLE REFERENCE</span><strong>Gemini 3.8 Flash</strong><b>↗</b></a>
          <a href="/guides/ai-agent-security/"><span>AGENT CONTROLS</span><strong>AI Agent Security</strong><b>↗</b></a>
        </div>
      </section>

      <div class="model-reference-lower shell"><div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{source_links}</div><div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div></div>

      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">RELATED SIGNALS</p><h2>OpenAI and Google AI changes.</h2></div><a href="/signals/">All signals ↗</a></div><div class="signal-list">{signal_rows}</div></section>
    </main>{page_footer()}</body></html>'''

def gpt6_sol_vs_claude_opus_html(items):
    canonical = f"{BASE_URL}/compare/{GPT6_SOL_CLAUDE_COMPARE_SLUG}/"
    verified = datetime.now(timezone.utc).date().isoformat()
    sol = catalog_display_model(
        "gpt-6-sol",
        released="Sep 22, 2026",
        positioning="Complex coding and agentic workflows",
        thinking="Optional; none through max",
    )
    claude = catalog_display_model(
        "claude-opus-5-5",
        released="Sep 22, 2026",
        positioning="Long-running agentic coding and knowledge work",
        thinking="Adaptive; always on",
    )

    rows = "".join([
        f'''<tr><th scope="row"><a href="/models/gpt-6-sol/">{escape(sol["name"])}</a><small>{escape(sol["model_id"])}</small></th>
        <td>{escape(sol["provider"])}</td><td>{escape(sol["positioning"])}</td><td>{escape(sol["context"])}</td><td>{escape(sol["max_output"])}</td>
        <td>{escape(sol["thinking"])}</td><td>{escape(sol["input_price"])}</td><td>{escape(sol["cached_price"])}</td><td>{escape(sol["cache_write"])}</td><td>{escape(sol["output_price"])}</td></tr>''',
        f'''<tr><th scope="row"><a href="/models/claude-opus-5-5/">{escape(claude["name"])}</a><small>{escape(claude["model_id"])}</small></th>
        <td>{escape(claude["provider"])}</td><td>{escape(claude["positioning"])}</td><td>{escape(claude["context"])}</td><td>{escape(claude["max_output"])}</td>
        <td>{escape(claude["thinking"])}</td><td>{escape(claude["input_price"])}</td><td>{escape(claude["cached_price"])}</td><td>{escape(claude["cache_write"])}</td><td>{escape(claude["output_price"])}</td></tr>''',
    ])

    standard_examples = [
        ("GPT-6 Sol", catalog_money(estimate_standard_cost("gpt-6-sol", 100_000, 10_000)[0], 3)),
        ("Claude Opus 5.5", catalog_money(estimate_standard_cost("claude-opus-5-5", 100_000, 10_000)[0], 3)),
    ]
    monthly_examples = [
        ("GPT-6 Sol", catalog_money(estimate_standard_cost("gpt-6-sol", 10_000_000, 1_000_000, pricing_input_tokens=100_000)[0], 3)),
        ("Claude Opus 5.5", catalog_money(estimate_standard_cost("claude-opus-5-5", 10_000_000, 1_000_000)[0], 3)),
    ]
    long_examples = [
        ("GPT-6 Sol", catalog_money(estimate_standard_cost("gpt-6-sol", 500_000, 50_000)[0], 3)),
        ("Claude Opus 5.5", catalog_money(estimate_standard_cost("claude-opus-5-5", 500_000, 50_000)[0], 3)),
    ]
    standard_cards = "".join(f'<div><span>{escape(n)}</span><strong>{escape(c)}</strong><small>100K input + 10K output</small></div>' for n,c in standard_examples)
    monthly_cards = "".join(f'<div><span>{escape(n)}</span><strong>{escape(c)}</strong><small>10M input + 1M output</small></div>' for n,c in monthly_examples)
    long_cards = "".join(f'<div><span>{escape(n)}</span><strong>{escape(c)}</strong><small>500K input + 50K output</small></div>' for n,c in long_examples)

    relevant = [
        item for item in items
        if "GPT-6 Sol" in extract_models(item["title"]) or "Claude Opus 5.5" in extract_models(item["title"])
    ][:10]
    signal_rows = "".join(signal_row(item) for item in relevant)

    faq_items = [
        ("How much cheaper is GPT-6 Sol than Claude Opus 5.5 at standard token rates?",
         "At the official standard rates, GPT-6 Sol is priced at $2 input and $10 output per million tokens, while Claude Opus 5.5 is $4 input and $20 output. The uncached input and output rates are therefore half as high for Sol."),
        ("Do GPT-6 Sol and Claude Opus 5.5 have the same context window?",
         "No. OpenAI lists a 1,050,000-token context window for GPT-6 Sol. Anthropic lists 1,000,000 tokens for Claude Opus 5.5. Both list a 128,000-token maximum output."),
        ("How do long-context prices differ?",
         "OpenAI states that GPT-6 Sol requests above 272K input tokens use 2x input/cache rates and 1.5x output rates for the full request. Anthropic states that the 1M context window is standard and long-context requests are billed at standard pricing."),
        ("How does reasoning control differ?",
         "GPT-6 Sol supports reasoning effort from none through max. Claude Opus 5.5 uses adaptive thinking that is always on, with medium as the default effort."),
        ("Which model is positioned for coding and agents?",
         "Both vendors position these models for coding and agentic work. OpenAI describes Sol as built for complex coding and agentic workflows; Anthropic describes Opus 5.5 as built for long-running agentic coding and knowledge work."),
    ]
    faq_html = "".join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq_items)

    sources = "".join([
        '<a href="https://developers.openai.com/api/docs/models/gpt-6-sol" target="_blank" rel="noopener noreferrer"><span>OpenAI · GPT-6 Sol model card</span><b>↗</b></a>',
        '<a href="https://developers.openai.com/api/docs/pricing" target="_blank" rel="noopener noreferrer"><span>OpenAI · API pricing</span><b>↗</b></a>',
        '<a href="https://platform.claude.com/docs/en/models/opus-5-5/overview" target="_blank" rel="noopener noreferrer"><span>Anthropic · Claude Opus 5.5 model card</span><b>↗</b></a>',
        '<a href="https://www.anthropic.com/claude-opus-5-5" target="_blank" rel="noopener noreferrer"><span>Anthropic · Opus 5.5 announcement</span><b>↗</b></a>',
    ])

    schema = {
        "@context":"https://schema.org",
        "@graph":[
            {
                "@type":"WebPage","@id":canonical+"#webpage","url":canonical,
                "name":"GPT-6 Sol vs Claude Opus 5.5: Pricing, Context & API Comparison",
                "description":"Compare GPT-6 Sol and Claude Opus 5.5 using official pricing, context, output limits, reasoning controls and long-context billing.",
                "dateModified":verified,"isPartOf":{"@id":"https://sxf.si/#website"},
                "about":[{"@type":"Thing","name":"GPT-6 Sol"},{"@type":"Thing","name":"Claude Opus 5.5"}],
                "citation":[sol["source"],"https://developers.openai.com/api/docs/pricing",claude["source"],"https://www.anthropic.com/claude-opus-5-5"],
                "inLanguage":"en"
            },
            {"@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"SXF / AI","item":BASE_URL+"/"},
                {"@type":"ListItem","position":2,"name":"Compare","item":BASE_URL+"/compare/"},
                {"@type":"ListItem","position":3,"name":"GPT-6 Sol vs Claude Opus 5.5","item":canonical}
            ]},
            {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq_items]},
        ]
    }
    description = "GPT-6 Sol vs Claude Opus 5.5: official API pricing, 1.05M vs 1M context, 128K output, reasoning controls and long-context costs."
    return f'''<!doctype html><html lang="en">{page_head("GPT-6 Sol vs Claude Opus 5.5 — Pricing & Context | SXF / AI", description, canonical, schema)}
    <body class="intel-page comparison-page">{page_header("compare")}<main>
      <section class="comparison-hero shell">
        <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/compare/">Compare</a><span>/</span><span>Sol vs Opus 5.5</span></nav>
        <p class="eyebrow">MODEL COMPARISON / VERIFIED {escape(verified)}</p>
        <h1>GPT-6 Sol<br><span>vs Claude Opus 5.5.</span></h1>
        <p>Two models released on September 22, 2026 and aimed at serious coding and agentic work. This comparison separates official specifications and pricing from vendor performance claims.</p>
        <div class="hero-actions"><a class="primary-cta" href="#specs">Compare specs <span>↓</span></a><a class="secondary-cta" href="/models/gpt-6-sol/">GPT-6 Sol reference</a></div>
      </section>

      <section class="decision-grid duel-grid shell">
        <article><span>OPENAI · GPT-6 SOL</span><h2>Lower standard token rates.</h2><p>OpenAI positions Sol for complex coding and agentic workflows. It supports optional reasoning effort from none through max and a 1.05M context window.</p><strong>$2 input · $10 output / MTok</strong><a href="/models/gpt-6-sol/">Open Sol reference ↗</a></article>
        <article><span>ANTHROPIC · OPUS 5.5</span><h2>Long-running agentic work.</h2><p>Anthropic positions Opus 5.5 for long-running agentic coding and knowledge work. Adaptive thinking is always on and its 1M context is billed at standard rates.</p><strong>$4 input · $20 output / MTok</strong><a href="/models/claude-opus-5-5/">Open Opus 5.5 signals ↗</a></article>
      </section>

      <section id="specs" class="comparison-table-section shell">
        <div class="intel-section-head"><div><p class="eyebrow">OFFICIAL SPECIFICATIONS</p><h2>Side-by-side facts.</h2></div><span>Vendor documentation</span></div>
        <div class="model-table-wrap"><table><thead><tr><th>Model</th><th>Provider</th><th>Positioning</th><th>Context</th><th>Max output</th><th>Thinking</th><th>Input</th><th>Cache read</th><th>Cache write</th><th>Output</th></tr></thead><tbody>{rows}</tbody></table></div>
        <p class="reference-note">Prices shown are standard per 1M tokens. Claude cache-write pricing is $5 for a 5-minute cache and $8 for a 1-hour cache. GPT-6 Sol cache write is $2.50 per 1M tokens at the listed standard short-context rate.</p>
      </section>

      <section class="cost-section shell">
        <div class="intel-section-head"><div><p class="eyebrow">COST EXAMPLES</p><h2>Same tokens, different billing.</h2></div><span>Direct token charges</span></div>
        <h3>Short-context request</h3><div class="cost-grid two-up">{standard_cards}</div>
        <h3>Monthly standard volume</h3><div class="cost-grid two-up">{monthly_cards}</div>
        <h3>Single long-context request</h3><div class="cost-grid two-up">{long_cards}</div>
        <p class="reference-note">The 500K + 50K example applies OpenAI’s published long-context uplift to Sol and Anthropic’s standard Opus 5.5 rates. It excludes tool calls, regional processing and service-tier adjustments.</p>
      </section>

      <section class="comparison-notes shell">
        <article><p class="eyebrow">CONTEXT ECONOMICS</p><h2>The gap narrows on very long prompts.</h2><p>Sol’s standard uncached token prices are half of Opus 5.5. Above 272K input tokens, however, Sol’s full request moves to higher long-context rates while Anthropic says Opus 5.5 keeps standard pricing across its 1M context window.</p></article>
        <article><p class="eyebrow">CACHE READS</p><h2>Both list $0.20 / MTok.</h2><p>At standard rates, both vendors list $0.20 per million cached or cache-read input tokens. Their cache-write pricing and long-context billing differ, so agent cost depends on the shape of the workload rather than headline input price alone.</p></article>
      </section>

      <section class="comparison-notes shell">
        <article><p class="eyebrow">REASONING CONTROL</p><h2>Optional vs always-on thinking.</h2><p>GPT-6 Sol lets API users select reasoning effort from none to max. Claude Opus 5.5 uses adaptive thinking that cannot be disabled; Anthropic lists medium as its default effort.</p></article>
        <article><p class="eyebrow">BENCHMARK CAUTION</p><h2>Keep vendor claims attributable.</h2><p>Launch benchmark charts can use different harnesses, effort settings and comparison models. SXF keeps this page centered on directly comparable official specifications rather than declaring a benchmark winner from mismatched tests.</p></article>
      </section>

      <section class="model-reference-lower shell"><div class="model-sources"><p class="eyebrow">OFFICIAL SOURCES</p>{sources}</div><div class="model-faq"><p class="eyebrow">QUICK ANSWERS</p>{faq_html}</div></section>
      <section class="related-signals shell"><div class="intel-section-head"><div><p class="eyebrow">RELATED SIGNALS</p><h2>Recent Sol and Opus 5.5 updates.</h2></div><a href="/signals/">All signals ↗</a></div><div class="signal-list">{signal_rows}</div></section>
    </main>{page_footer()}</body></html>'''

def brief_issue_html(items, issue_date):
    selected = select_brief_items(items)
    pretty = issue_date.strftime("%B %-d, %Y")
    slug = issue_date.isoformat()
    canonical = f"{BASE_URL}/brief/{slug}/"
    description = f"SXF Brief for {pretty}: five AI signals from primary sources across models, tools, research and open source."
    schema = {"@context":"https://schema.org","@type":"Article","headline":f"SXF Brief — {pretty}","datePublished":issue_date.isoformat(),"mainEntityOfPage":canonical,"isPartOf":{"@id":"https://sxf.si/#website"},"creator":{"@id":"https://vivamediacreative.com/labs/#organization"},"inLanguage":"en"}
    cards = ""
    for i,item in enumerate(selected, 1):
        cards += f'''<article class="brief-signal"><span class="brief-no">{i:02d}</span><div><div class="brief-meta"><strong>{escape(item["source"])}</strong><span>{escape(item["category"])}</span><span>SCORE {item.get("signal_score",0):02d}</span></div><h2><a href="/signals/{escape(item["signal_slug"], quote=True)}/">{escape(item["title"])}</a></h2><p>{escape(compact_description(item))}</p><a class="brief-open" href="/signals/{escape(item["signal_slug"], quote=True)}/">Open signal ↗</a></div></article>'''
    return f'''<!doctype html><html lang="en">{page_head("SXF Brief — " + pretty, description, canonical, schema, "article", "noindex,follow")}
    <body class="intel-page brief-page">{page_header("brief")}<main>
      <section class="brief-issue-hero shell"><div><p class="eyebrow">SXF BRIEF / {escape(slug)}</p><h1>Five signals.<br><span>Zero noise.</span></h1></div><p>Five high-priority signals selected by SXF’s internal scoring system, with source and category diversity built into the shortlist. Every item keeps the primary source attached.</p></section>
      <section class="brief-stack shell">{cards}</section>
      <section class="brief-note shell"><span>METHOD</span><p>The brief is a discovery layer, not a substitute for the source. Open each signal for attribution and the original publication.</p><a href="/about/">Read SXF methodology ↗</a></section>
    </main>{page_footer()}</body></html>'''

def brief_index_html(items, issue_date):
    selected = select_brief_items(items)
    current = issue_date.isoformat()
    canonical = f"{BASE_URL}/brief/"
    description = "SXF Brief: five primary-source AI signals to scan each day, selected from the live SXF radar."
    schema = {"@context":"https://schema.org","@type":"CollectionPage","name":"SXF Brief","url":canonical,"description":description,"isPartOf":{"@id":"https://sxf.si/#website"},"inLanguage":"en"}
    archive = []
    if BRIEF_DIR.exists():
        for p in sorted(BRIEF_DIR.iterdir(), reverse=True):
            if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name):
                archive.append(p.name)
    archive_html = "".join(f'<a href="/brief/{d}/"><span>{d}</span><b>Open issue ↗</b></a>' for d in archive[:14])
    return f'''<!doctype html><html lang="en">{page_head("SXF Brief — Five AI Signals, Zero Noise", description, canonical, schema)}
    <body class="intel-page brief-index">{page_header("brief")}<main>
      <section class="collection-hero shell"><p class="eyebrow">DAILY INTELLIGENCE</p><h1>Five signals.<br><span>Zero noise.</span></h1><p>A compact daily read built from SXF’s live primary-source radar.</p><div class="hero-actions"><a class="primary-cta" href="/brief/{current}/">Read latest brief <span>↗</span></a><a class="secondary-cta" href="/signals/">Browse all signals</a></div></section>
      <section class="brief-preview shell"><div class="intel-section-head"><div><p class="eyebrow">LATEST ISSUE</p><h2>{escape(issue_date.strftime("%B %-d, %Y"))}</h2></div><a href="/brief/{current}/">Open full issue ↗</a></div>
      <div class="brief-preview-grid">{"".join(f'<a href="/signals/{escape(x["signal_slug"], quote=True)}/"><span>{i:02d}</span><strong>{escape(x["title"])}</strong><small>{escape(x["source"])} · {escape(x["category"])}</small></a>' for i,x in enumerate(selected,1))}</div></section>
      <section class="brief-archive shell"><p class="eyebrow">ARCHIVE</p><div>{archive_html}</div></section>
    </main>{page_footer()}</body></html>'''

def model_pricing_page_html():
    canonical = f"{BASE_URL}/models/pricing/"
    verified = MODEL_PRICING_CATALOG["source_verified"]
    description = "Compare AI model pricing and API costs across OpenAI, Anthropic, Google, xAI and Meta. See input, cached and output rates, context windows and specs."
    models = MODEL_PRICING_CATALOG["models"]
    providers = sorted({model["provider"] for model in models})
    today = datetime.now(timezone.utc).date()
    today_iso = today.isoformat()

    # Classify by task, not accepted inputs: a vision-capable LLM is not an image generator.
    categories = {
        "text": ("Text / LLM", set()),
        "image": ("Image", {"image-generation"}),
        "audio": ("Audio", {"music-generation", "tts", "transcription", "speech-to-speech"}),
        "video": ("Video", {"video-generation"}),
        "embedding": ("Embedding", {"embeddings"}),
        "rerank": ("Rerank", {"rerank"}),
        "ocr": ("OCR", {"ocr"}),
    }

    def row_html(model):
        capabilities = set(model.get("capabilities", []))
        category = next((key for key, (_, tasks) in categories.items() if capabilities & tasks), "text")
        pricing_status = model_pricing_status(model)
        basis = model.get("pricing_basis", {})
        meter = basis.get("meter")
        display_unit = basis.get("display_unit", "")
        schedule = model.get("pricing", {}).get("standard", [])
        period = catalog_period_for_date(model, today)
        notes = []
        if period and period.get("observed_at"):
            notes.append(f'Official Standard price observed {escape(period["observed_at"])}; effective start unknown. Historical transition date is not inferred.')
        regional = catalog_regional_summary(model)
        if regional:
            display_unit = model["pricing"]["regional"].get("native_unit", {}).get("display_unit", display_unit)
            notes.append(escape(regional))
            notes.append(f'<a href="{escape(model["sxf_url"], quote=True)}">All regional rates and sources</a>')
        if not period and not regional and not catalog_tiered_global(model):
            notes.append(f'Pricing status: {escape(pricing_status)}')
        if display_unit:
            notes.append(f'Pricing basis: {escape(display_unit)}')
        long_context = model.get("pricing", {}).get("long_context") if model_has_official_paid_pricing(model) else None
        if long_context:
            notes.append(
                f'Long context {"≥" if "at or above" in long_context.get("condition", "") else "&gt;"} {int(long_context["threshold_input_tokens"]):,}: '
                f'{long_context["multipliers"]["input"]:g}× input/cache · '
                f'{long_context["multipliers"]["output"]:g}× output'
            )
        next_period = next((p for p in sorted(schedule, key=lambda p: p["start"]) if p["start"] > today_iso), None)
        if next_period:
            notes.append(f'Scheduled Standard pricing change from {escape(next_period["start"])}; see the model record for native billing dimensions.')
        if catalog_tiered_global(model):
            for scope in model["pricing"]["tiered"]["scopes"]:
                for tier in scope["tiers"]:
                    lower, upper = tier["min_input_tokens"], tier["max_input_tokens"]
                    bounds = f"{lower:,}–{upper:,}" if upper is not None else f"{lower:,}+"
                    notes.append(escape(
                        f'{scope["scope"]} ({", ".join(scope["regions"])}): {bounds} input tokens/request · '
                        f'{catalog_price_label(tier["input"])} input / {catalog_price_label(tier["output"])} output per MTok'
                    ))
        reviews = active_rate_reviews(model, today)
        for review in reviews:
            dimension = escape(review["dimension"].replace("_", " "))
            source_url = escape(review["source_url"], quote=True)
            notes.append(f'{dimension.capitalize()}: {escape(review["status"])}. {escape(review["note"])} '
                         f'<a href="{source_url}">Official evidence</a>')
        if model.get("service_tiers"):
            notes.append("Calculator service tiers · " + escape(", ".join(model["service_tiers"])))
        if model.get("media_billing"):
            notes.append("Specialist billing dimensions available in the calculator.")
            for dim in model["media_billing"]["dimensions"]:
                notes.append(escape(f'{dim["label"]} · {catalog_price_label(dim["rate"])} per {dim["quantity"]:,} {dim["unit"]}'))
        for note in model.get("notes", [])[:0 if reviews else 1]:
            notes.append(escape(note))

        primary_label = "Not published"
        cached_label = "—"
        output_label = "—"
        if pricing_status == "official-paid" and period:
            if meter == "tokens":
                if period.get("input") is not None:
                    primary_label = catalog_price_label(period["input"])
                if period.get("cached_input") is not None:
                    cached_label = catalog_price_label(period["cached_input"])
                if period.get("output") is not None:
                    output_label = catalog_price_label(period["output"])
            else:
                dimensions = basis.get("dimensions", [])
                rates = period.get("rates", {})
                if dimensions and rates.get(dimensions[0]) is not None:
                    primary_label = catalog_price_label(rates[dimensions[0]])

        blocked = {review["dimension"] for review in reviews}
        if ("input" if meter == "tokens" else basis.get("dimensions", [None])[0]) in blocked:
            primary_label = "Under review"
        if "cached_input" in blocked:
            cached_label = "Under review"
        if "output" in blocked:
            output_label = "Under review"

        if catalog_tiered_global(model):
            tier = catalog_tiered_global(model)[1]["tiers"][0]
            primary_label = f'From {catalog_price_label(tier["input"])}'
            output_label = f'From {catalog_price_label(tier["output"])}'
            if "cached_input" in tier:
                cached_label = f'From {catalog_price_label(tier["cached_input"])}'

        if model.get("media_billing") and not period:
            primary_label = output_label = "By modality"
        if regional:
            primary_label, cached_label, output_label = "Regional rates", "—", "—"

        note_html = "".join(f'<span class="pricing-rule">{note}</span>' for note in notes)
        if note_html:
            note_html = '<details class="pricing-details"><summary>Billing details</summary>' + note_html + '</details>'
        checked = (period.get("checked_at", period["observed_at"]) if period and period.get("observed_at") else model["provenance"]["verified_at"])
        if period and period.get("observed_at"):
            rate_review = MODEL_PRICING_CATALOG.get("provenance", {}).get("standard_token_reviews", {}).get(model["model_id"], {})
            reviewed_at = rate_review.get("verified_at", "")
            if rate_review.get("scope") == "Global" and checked <= reviewed_at <= today_iso:
                checked = reviewed_at
        lifecycle = model["lifecycle"]["status"]
        validity_days = review_interval(model)[1]
        due = (date.fromisoformat(checked) + timedelta(days=validity_days)).isoformat()
        valid_from = period.get("start", "") if period else ""
        valid_until = (period.get("end") or "") if period else ""
        state = "Review required" if today_iso >= due else ("Observed (effective date unknown)" if period and period.get("observed_at") else "Checked")
        if reviews:
            state = "Rates under review"
        elif lifecycle == "deprecated":
            state = "Historical"
        elif not period and not regional and not catalog_tiered_global(model) and not model.get("media_billing"):
            state = "No active rate"
        verification = f'<span class="pricing-verification" data-checked="{checked}" data-due="{due}" data-from="{valid_from}" data-until="{valid_until}">{state} · {checked}</span>'
        search = " ".join([
            model["model"], model["model_id"], model["provider"], model.get("family", ""),
            model.get("positioning", ""), " ".join(model.get("capabilities", [])),
            str(meter or ""), display_unit,
        ]).lower()
        source = period.get("source_url", model["provenance"]["evidence"]["pricing"]) if period else model["provenance"]["evidence"]["pricing"]
        context = model.get("context_window")
        context_html = "Not published" if context is None else f'{int(context):,}<small>tokens</small>'
        output_unit = "tokens" if isinstance(model.get("max_output"), int) else ""
        if meter != "tokens" and primary_label != "Not published":
            primary_label = f"{primary_label} {display_unit}".strip()
        elif meter != "tokens" and display_unit:
            primary_label = f"Not published · {display_unit}"

        return f'''<tr data-pricing-row data-category="{category}" data-model-id="{escape(model["model_id"], quote=True)}" data-provider="{escape(model["provider"], quote=True)}" data-search="{escape(search, quote=True)}" data-meter="{escape(str(meter or ""), quote=True)}" data-lifecycle="{escape(lifecycle, quote=True)}" data-status="{escape(pricing_status, quote=True)}">
          <th class="pricing-model-cell" scope="row">
            <a href="{escape(model["sxf_url"], quote=True)}">{escape(model["model"])}</a>
            <small>{escape(model["model_id"])}</small>
            {verification}{note_html}
          </th>
          <td>{escape(model["provider"])}</td>
          <td>{context_html}</td>
          <td>{escape(model_output_label(model))}{f"<small>{output_unit}</small>" if output_unit else ""}</td>
          <td class="price">{escape(primary_label)}</td>
          <td class="price">{escape(cached_label)}</td>
          <td class="price">{escape(output_label)}</td>
          <td><a href="{escape(source, quote=True)}" target="_blank" rel="noopener noreferrer">Official ↗</a></td>
        </tr>'''

    rows = "".join(re.sub(r"\n +(?=<)", "\n", row_html(model)) for model in models)
    provider_options = "".join(f'<option>{escape(provider)}</option>' for provider in providers)
    category_buttons = "".join(
        f'<button type="button" data-category-filter="{key}" aria-pressed="false">{label}</button>'
        for key, (label, _) in categories.items()
    )

    faq = [
        (
            "What pricing does the SXF model database use?",
            "The table normalizes vendor-listed Standard API token pricing in USD per one million tokens. It does not mix Batch, Flex, Fast, Priority, regional, enterprise, or negotiated pricing into the headline rates."
        ),
        (
            "Does the calculator include tool or grounding charges?",
            "No. The calculator estimates direct text-token charges only. Search, grounding, code execution, tools, cache storage, regional uplifts, and other add-on charges are excluded unless they are explicitly represented as token rates."
        ),
        (
            "How does long-context pricing work for OpenAI models in this database?",
            "For cataloged OpenAI models with a long-context rule, requests above 272,000 total input tokens use the published higher input, cache, and output rates for the full request. The calculator applies that rule automatically."
        ),
        (
            "Why does Gemini 3.8 Flash show a future price change?",
            "Google published introductory Standard pricing through December 31, 2026 and higher Standard pricing beginning January 1, 2027. The calculator selects the stored pricing period from the billing date."
        ),
    ]
    faq_html = "".join(
        f'<details><summary>{escape(question)}</summary><p>{escape(answer)}</p></details>'
        for question, answer in faq
    )

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": canonical + "#webpage",
                "url": canonical,
                "name": "AI Model Pricing Comparison — API Costs, Context & Specs | SXF / AI",
                "description": description,
                "dateModified": verified,
                "isPartOf": {"@id": "https://sxf.si/#website"},
                "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "creator": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "publishingPrinciples": "https://sxf.si/about/#method",
                "breadcrumb": {"@id": canonical + "#breadcrumb"},
                "mainEntity": {"@id": canonical + "#dataset"},
                "about": [
                    {"@type": "Thing", "name": "AI model pricing"},
                    {"@type": "Thing", "name": "AI API pricing"},
                    {"@type": "Thing", "name": "AI model context windows"},
                    {"@type": "Thing", "name": "AI model specifications"},
                ],
                "inLanguage": "en",
            },
            {
                "@type": "Dataset",
                "@id": canonical + "#dataset",
                "name": MODEL_PRICING_CATALOG["name"],
                "description": MODEL_PRICING_CATALOG["description"],
                "url": canonical,
                "mainEntityOfPage": {"@id": canonical + "#webpage"},
                "dateModified": verified,
                "version": MODEL_PRICING_CATALOG.get("schema_version"),
                "creator": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "isAccessibleForFree": True,
                "keywords": [
                    "AI model pricing",
                    "AI API pricing",
                    "API costs",
                    "token pricing",
                    "context windows",
                    "AI model specifications",
                ],
                "variableMeasured": [
                    "Input token price per million tokens",
                    "Cached input token price per million tokens",
                    "Output token price per million tokens",
                    "Context window",
                    "Maximum output",
                    "Provider",
                ],
                "distribution": {
                    "@type": "DataDownload",
                    "name": "SXF AI model pricing dataset (JSON)",
                    "encodingFormat": "application/json",
                    "contentUrl": f"{BASE_URL}/data/model-pricing.json",
                },
            },
            {
                "@type": "BreadcrumbList",
                "@id": canonical + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SXF / AI", "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": BASE_URL + "/models/"},
                    {"@type": "ListItem", "position": 3, "name": "Pricing", "item": canonical},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": question, "acceptedAnswer": {"@type": "Answer", "text": answer}}
                    for question, answer in faq
                ],
            },
        ],
    }

    description = "Compare AI model pricing and API costs across OpenAI, Anthropic, Google, xAI and Meta. See input, cached and output rates, context windows and specs."
    head = page_head("AI Model Pricing Comparison — API Costs, Context & Specs | SXF / AI", description, canonical, schema)
    head = head.replace("</head>", '      <link rel="stylesheet" href="/models/pricing/pricing.css?v=20261231-explorer" />\n    </head>')
    return f'''<!doctype html><html lang="en">{head}
    <body class="intel-page pricing-page">
      <a class="skip-link" href="#pricing-main">Skip to model pricing</a>
      {page_header("models")}
      <main id="pricing-main">
        <section class="pricing-hero shell">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Pricing</span></nav>
          <div class="pricing-intro">
            <h1>AI Model Pricing &amp; API Cost Comparison</h1>
            <a class="primary-cta" href="#calculator">Calculate cost <span aria-hidden="true">↓</span></a>
          </div>
          <div class="pricing-stats">
            <span><b>{len(models)}</b> models</span><span><b>{len(providers)}</b> providers</span>
            <span>Standard API</span><span>Catalog snapshot · {escape(verified)}</span>
            <span>Primary-source verified dates vary by model</span>
          </div>
          <nav class="price-nav" aria-label="Pricing sections">
            <a href="#explorer">Pricing explorer</a><a href="#calculator">Cost calculator</a>
            <a href="#specialist">Specialist rates</a><a href="#history">Price history</a><a href="#method">Methodology</a>
          </nav>
        </section>

        <div class="pricing-workspace shell">
        <section id="explorer" aria-labelledby="pricing-table-title">
          <h2 id="pricing-table-title" class="sr-only">AI model pricing comparison</h2>
          <div class="explorer-controls" hidden>
            <div class="categories" role="group" aria-label="Model category">
              <button type="button" data-category-filter="all" aria-pressed="true">All</button>{category_buttons}
            </div>
            <div class="pricing-toolbar">
              <label class="pricing-search"><span class="sr-only">Search models</span><input id="pricingSearch" type="search" placeholder="Search models or providers" autocomplete="off"></label>
              <select id="pricingProvider" aria-label="Provider"><option value="all">All providers</option>{provider_options}</select>
              <button type="button" id="moreFilters" aria-controls="extraFilters" aria-expanded="false">Filters</button>
            </div>
            <div id="extraFilters" class="pricing-refine" hidden>
            <label>Billing unit <select id="pricingMeter"><option value="all">All units</option><option value="tokens">Tokens</option><option value="pages">Pages</option><option value="minutes">Minutes</option><option value="characters">Characters</option><option value="images">Images</option><option value="requests">Requests</option><option value="search_units">Search units</option><option value="instance_hours">Instance hours</option></select></label>
            <label>Lifecycle <select id="pricingLifecycle"><option value="all">All models</option><option value="current">Current</option><option value="preview">Preview</option><option value="legacy">Legacy</option><option value="deprecated">Historical</option></select></label>
            <label>Rate status <select id="pricingStatus"><option value="all">All rates</option><option value="official-paid">Published paid</option><option value="free-preview">Free preview</option><option value="partner-priced">Partner priced</option><option value="not-published">Not published</option><option value="self-hosted">Self-hosted</option></select></label>
            <label>Sort <select id="pricingSort"><option value="default">Catalog order</option><option value="name">Model A–Z</option><option value="provider">Provider A–Z</option><option value="checked">Recently checked</option></select></label>
            </div>
            <div class="result-meta">
              <span id="pricingCount" role="status" aria-live="polite"></span>
              <button id="resetFilters" type="button" hidden>Reset</button>
              <span class="exports">Export <button type="button" id="pricingExport">CSV</button><button type="button" id="pricingExportJSON" disabled>JSON</button></span>
            </div>
          </div>
          <div class="unit-note">USD per 1M tokens unless another unit is shown. <span>“From” indicates a starting rate.</span></div>
          <div class="pricing-table-wrap" tabindex="0" role="region" aria-label="Model pricing comparison">
            <table class="pricing-table" role="table">
              <caption class="sr-only">Standard API pricing in native billing units and model limits</caption>
              <thead><tr><th scope="col">Model</th><th scope="col">Provider</th><th scope="col">Context</th><th scope="col">Max output</th><th scope="col">Primary rate</th><th scope="col">Cached rate</th><th scope="col">Output rate</th><th scope="col">Source</th></tr></thead>
              <tbody>{rows}</tbody>
            </table>
          </div>
          <div id="pricingEmpty" class="pricing-empty" hidden>No models match this filter.</div>
          <div class="pager" hidden>
            <button type="button" id="previousPage">← Previous</button>
            <span id="pageNumber"></span>
            <button type="button" id="nextPage">Next →</button>
          </div>
          <div class="action-dock">
          <a class="mobile-estimate" href="#calculator">Calculator <span id="mobileQuote"></span> ↓</a>
          <div class="selection" hidden>
            <span id="pickedCount" role="status"></span>
            <button type="button" id="clearPicks">Clear</button>
            <button type="button" id="comparePicks" aria-haspopup="dialog">Compare models</button>
          </div>
          </div>
          <dialog id="compareDialog" aria-labelledby="compareTitle">
            <form method="dialog"><h2 id="compareTitle">Compare models</h2><button>Close</button></form>
            <p>Standard rates in USD. Token prices are per million. Compare only matching units and billing conditions.</p>
            <div id="pickedModels"></div>
          </dialog>
        </section>

        <section id="calculator" aria-labelledby="calculator-title">
          <div class="calc-head"><h2 id="calculator-title">Workload estimate</h2><a href="#explorer">Back to rates ↑</a></div>
          <div class="pricing-form">
                <label class="pricing-field model-field"><span>Model</span><select id="pricingModel" aria-label="Model"></select></label><label class="pricing-field" id="pricingScopeField" hidden><span>Published billing scope</span><select id="pricingScope" aria-label="Published billing scope"></select></label><label class="pricing-field" id="pricingRegionField" hidden><span>Regional endpoint</span><select id="pricingRegion"></select></label><label class="pricing-field" id="pricingCacheModeField" hidden><span>Cache billing mode</span><select id="pricingCacheMode"></select></label>
                <label class="pricing-field" id="pricingServiceTierField" hidden><span>Service tier</span><select id="pricingServiceTier" aria-label="Service tier"><option value="Standard">Standard</option></select></label>
                <label class="pricing-field"><span>Billing date</span><input id="pricingDate" type="date" value="{escape(verified, quote=True)}"></label>
                <div class="pricing-token-grid">
                  <label class="pricing-field"><span>Uncached input</span><input id="pricingInput" type="number" min="0" step="1" value="100000" inputmode="numeric"></label>
                  <label class="pricing-field"><span>Cached input</span><input id="pricingCached" type="number" min="0" step="1" value="0" inputmode="numeric"></label>
                  <label class="pricing-field"><span>Output</span><input id="pricingOutput" type="number" min="0" step="1" value="10000" inputmode="numeric"></label>
                </div>
                <div class="pricing-token-grid">
                  <label class="pricing-field"><span>Cache write tokens</span><input id="pricingCacheWrite" type="number" min="0" step="1" value="0" inputmode="numeric"></label>
                  <label class="pricing-field"><span>Cache write rate</span><select id="pricingCacheWriteKind"><option value="cache_write">Catalog baseline</option><option value="cache_write_5m">5 minutes</option><option value="cache_write_1h">1 hour</option><option value="cache_write_12h">12 hours</option></select></label>
                </div>
                <label class="pricing-field"><span>Requests per month</span><input id="pricingRequests" type="number" min="1" max="1000000000" step="1" value="1000" inputmode="numeric"></label>
          </div>
          <div class="quote" aria-live="polite">
            <div class="pricing-monthly"><span>Estimated monthly cost</span><strong id="pricingMonthly">—</strong></div>
              <div class="pricing-total"><span>Per request</span><strong id="pricingTotal">—</strong></div>
          </div>
          <div id="costBar" aria-hidden="true" hidden></div>
          <div class="pricing-breakdown" role="group" aria-label="Charges per request">
                <div><span>Uncached input</span><strong id="pricingInputCost">—</strong></div>
                <div><span>Cached input</span><strong id="pricingCachedCost">—</strong></div>
                <div><span>Cache writes</span><strong id="pricingCacheWriteCost">—</strong></div>
                <div><span>Output</span><strong id="pricingOutputCost">—</strong></div>
              </div>
          <div id="pricingWarning" class="pricing-warning" role="status" hidden></div>
          <div class="pricing-comparison">
            <h3>Same workload <span>Monthly cost</span></h3>
            <div id="pricingComparison"></div>
            <p>Recently checked Global rates for compatible models. Ranked by direct token cost only. Tools and storage excluded.</p>
          </div>
          <details class="calc-rules">
            <summary>Rate details &amp; presets</summary>
            <div id="pricingRateProfile" class="pricing-rate-profile">Loading pricing dataset…</div>
            <a id="pricingRateSource" hidden target="_blank" rel="noopener noreferrer">Official rate source ↗</a>
            <div class="pricing-presets" aria-label="Calculator presets">
              <button class="pricing-preset" type="button" data-pricing-preset data-input="10000" data-cached="0" data-output="1000">10K + 1K</button>
              <button class="pricing-preset" type="button" data-pricing-preset data-input="100000" data-cached="0" data-output="10000">100K + 10K</button>
              <button class="pricing-preset" type="button" data-pricing-preset data-input="500000" data-cached="0" data-output="50000">500K + 50K</button>
              <button class="pricing-preset" type="button" data-pricing-preset data-input="0" data-cached="1000000" data-output="100000">1M cached + 100K</button>
            </div>
          </details>
          <div class="calc-links"><a href="/tools/ai-model-cost-calculator/">Full calculator ↗</a><a href="/tools/ai-project-cost-calculator/">Multi-model workflow ↗</a></div>
        </section>
        </div>
        <div class="pricing-source-note shell">
          <span>Check the official source for current billing terms. Verification dates vary by model.</span>
          <span><a href="/data/model-pricing.json">Current dataset ↗</a> · <a href="/api/v1/models.json">Public API JSON ↗</a></span>
        </div>

        <section id="specialist" class="pricing-section shell" aria-labelledby="pricing-native-title">
          <div class="pricing-section-head"><div><p class="eyebrow">NATIVE BILLING</p><h2 id="pricing-native-title">Specialist pricing calculator</h2></div><p>Uses the billing date in the workload estimate. Calculates one billing dimension at a time. Starting prices, quality modes, standby charges and other extras are not silently included.</p></div>
          <div class="pricing-calculator-shell">
            <article class="pricing-calculator"><div class="pricing-form">
              <label class="pricing-field"><span>Model or service</span><select id="pricingNativeModel"></select></label>
              <label class="pricing-field"><span>Billing dimension</span><select id="pricingNativeDimension"></select></label>
              <label class="pricing-field" id="pricingNativeEndpointField" hidden><span>Regional specialist endpoint</span><select id="pricingNativeEndpoint"></select></label>
              <label class="pricing-field"><span>Units per month</span><input id="pricingNativeUnits" type="number" min="0" step="any" value="1000"></label>
              <p id="pricingNativeBasis" class="pricing-rate-profile"></p>
            </div></article>
            <article class="pricing-result" aria-live="polite"><p class="pricing-label">PUBLISHED DIMENSION ONLY</p><div class="pricing-total"><span>ESTIMATED MONTHLY BASE CHARGE</span><strong id="pricingNativeTotal">—</strong></div><p id="pricingNativeNote">Uses the billing date selected above. This is not a complete invoice.</p><a id="pricingNativeSource" hidden target="_blank" rel="noopener noreferrer">Official rate source ↗</a></article>
          </div>
        </section>
        <section id="history" class="pricing-section shell" aria-labelledby="pricing-history-title">
          <div class="pricing-section-head"><div><p class="eyebrow">PRICE INTELLIGENCE</p><h2 id="pricing-history-title">AI model price history</h2></div><p>Recorded changes are dated observations, not necessarily the effective billing date.</p></div>
          <label class="pricing-field pricing-history-filter"><span>Model history</span><select id="pricingHistoryModel"><option value="all">All recorded pricing changes</option></select></label><div id="pricingHistory" class="pricing-history" aria-live="polite"><p>Loading recorded pricing changes…</p></div>
          <p><a class="secondary-cta" href="/data/model-history.json">Open change ledger</a></p>
        </section>
        <section id="method" class="pricing-section shell">
          <div class="pricing-section-head">
            <div><p class="eyebrow">METHODOLOGY</p><h2>How we compare API prices</h2></div>
            <p>SXF separates directly comparable Standard token rates from service tiers and add-ons that can change the bill but are not equivalent across providers.</p>
          </div>
          <div class="pricing-method-grid">
            <article><span>01 / NORMALIZE</span><h3>One unit.</h3><p>Headline token rates are normalized to USD per one million tokens. Cached input stays separate from ordinary input.</p></article>
            <article><span>02 / APPLY RULES</span><h3>Request shape matters.</h3><p>Stored long-context rules and dated pricing schedules are applied from the canonical dataset instead of being retyped into the calculator.</p></article>
            <article><span>03 / EXCLUDE</span><h3>Do not mix tiers.</h3><p>Documented service tiers have separate quotes. Tool charges, grounding, storage and negotiated pricing are outside these estimates.</p></article>
          </div>
        </section>

        <section class="model-faq shell pricing-section">
          <div class="intel-section-head"><div><p class="eyebrow">PRICING FAQ</p><h2>How to read the database.</h2></div><a href="/models/">All models ↗</a></div>
          {faq_html}
        </section>
      </main>
      {page_footer()}
      <script src="/assets/pricing-policy.js?v=20261202-regional" defer></script>
      <script src="/assets/pricing-media.js?v=20261130-v1-rc" defer></script>
      <script src="/models/pricing/pricing.js?v=20261231-explorer" defer></script>
    </body></html>'''


def benchmark_page_with_guide_link(benchmark):
    """Add an editorial interpretation link to priority benchmark result pages."""
    page = benchmark_page_html(benchmark)
    if benchmark.get("benchmark_id") not in {
        "aa-briefcase-v1.1", "aa-lcr-v1.1", "gdpval-aa-v2.1",
    }:
        return page
    block = ('<aside class="shell" aria-label="Benchmark interpretation guide" '
             'style="margin-top:2rem;margin-bottom:2rem">'
             '<a href="/guides/ai-model-benchmarks-explained/" '
             'style="display:block;padding:1rem;border:1px solid #486079;'
             'border-radius:12px;text-decoration:none">'
             '<strong>How to interpret this benchmark ↗</strong>'
             '<span style="display:block;margin-top:.5rem">'
             'Read the SXF guide to AA-Briefcase, AA-LCR, GDPval-AA, '
             'Intelligence Index and the difference between Elo, accuracy '
             'and composite scores.</span></a></aside>')
    return page.replace("</main>", block + "\n</main>", 1)


def open_source_ai_models_guide_with_local_link(items):
    page = open_source_ai_models_guide_html(items)
    teaser = ('<aside class="shell" aria-label="Local AI deployment guide" '
              'style="margin:2rem auto"><a href="/guides/run-ai-models-locally/" '
              'style="display:block;padding:1rem;border:1px solid #52778e;border-radius:12px;text-decoration:none">'
              '<strong>How to run these AI models locally ↗</strong>'
              '<span style="display:block;margin-top:.5rem">'
              'Compare Ollama, LM Studio, vLLM, GPU and VRAM requirements, quantization and local APIs.'
              '</span></a></aside>')
    return page.replace("</main>", teaser + "\n</main>", 1)


def superintelligence_hub_with_explosion_link(items, current_items):
    """Add a durable contextual link from the ASI topic hub to the deep reference."""
    page = superintelligence_index_html(items, current_items)
    block = ('<aside class="shell" aria-label="Intelligence explosion research guide" '
             'style="margin:2rem auto">'
             '<a href="/guides/intelligence-explosion/" '
             'style="display:block;padding:1.2rem;border:1px solid #52778e;'
             'border-radius:12px;text-decoration:none">'
             '<strong>What is an intelligence explosion? ↗</strong>'
             '<span style="display:block;margin-top:.5rem">'
             'How recursive AI self-improvement could lead to superintelligence, '
             'what DeepMind and METR actually show, and why fast takeoff is not inevitable.'
             '</span></a></aside>')
    return page.replace("</main>", block + "\n</main>", 1)


def outage_coverage_label(today=None):
    """The November 2026 incident spotlight expires after its reported end date."""
    today = today or datetime.now(timezone.utc).date()
    return "BREAKING SERVICE COVERAGE" if today <= date(2026, 11, 13) else "SERVICE INCIDENT COVERAGE"


def build_discovery_pages(items, current_items):
    # Keep historic URLs for deindexing; only owner-approved pages remain
    # crawlable with index,follow or linked from the public directory.
    legacy_items = items
    indexable_legacy_items = [row for row in legacy_items
                              if is_approved_indexable_signal(row)]
    # Model reference pages are durable, evidence-backed records, not the
    # high-impact news feed. Keep their existing relevance-approved history
    # so a stricter current-news policy never deindexes established models.
    model_evidence_items = [
        row for row in legacy_items
        if assess_news(row.get("title", ""), row.get("summary", ""),
                       row.get("source", ""), row.get("url", "")).status == "accept"
    ]
    items = discoverable_news(items)
    SIGNALS_DIR.mkdir(parents=True, exist_ok=True)
    TOPICS_DIR.mkdir(parents=True, exist_ok=True)
    BRIEF_DIR.mkdir(parents=True, exist_ok=True)
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    GUIDES_DIR.mkdir(parents=True, exist_ok=True)
    SUPERINTELLIGENCE_DIR.mkdir(parents=True, exist_ok=True)
    PRICING_DIR.mkdir(parents=True, exist_ok=True)
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    evaluations_dir = ROOT / "evaluations"
    evaluations_dir.mkdir(parents=True, exist_ok=True)
    (evaluations_dir / "index.html").write_text(evaluations_index_html(), encoding="utf-8")
    evaluation_explorer_dir = evaluations_dir / "explorer"
    evaluation_explorer_dir.mkdir(parents=True, exist_ok=True)
    (evaluation_explorer_dir / "index.html").write_text(evaluation_explorer_html(), encoding="utf-8")
    from aa_intelligence_dashboard import REFERENCE_PATH, render_dashboard

    reference_dir = ROOT / REFERENCE_PATH.strip("/")
    reference_dir.mkdir(parents=True, exist_ok=True)
    (reference_dir / "index.html").write_text(
        render_dashboard(BASE_URL, MODEL_EVALUATION_OBSERVATIONS, model_catalog_entry,
                         EVALUATION_SOURCE_AVAILABILITY, historical=False),
        encoding="utf-8",
    )
    for benchmark in MODEL_EVALUATION_CATALOG["benchmarks"]:
        benchmark_dir = evaluations_dir / benchmark["benchmark_id"]
        benchmark_dir.mkdir(parents=True, exist_ok=True)
        (benchmark_dir / "index.html").write_text(
            benchmark_page_with_guide_link(benchmark),
            encoding="utf-8",
        )

    (PROVIDERS_DIR / "index.html").write_text(provider_index_html(items), encoding="utf-8")
    for provider in sorted({model["provider"] for model in MODEL_PRICING_CATALOG["models"]}):
        provider_path = PROVIDERS_DIR / provider_slug(provider)
        provider_path.mkdir(parents=True, exist_ok=True)
        (provider_path / "index.html").write_text(provider_page_html(provider, items), encoding="utf-8")

    # /superintelligence/ is an authored topic hub: the news generator must not
    # overwrite its title, meta description, vetted sources or social image.
    pricing_reference_page = model_pricing_page_html()
    pricing_deep_dive_link = '<aside class="shell related-guide" aria-label="Anthropic API pricing guide"><a href="/guides/anthropic-api-pricing/">Anthropic API pricing: Claude prompt caching, Batch discounts and SXF cost lab</a></aside>'
    if '/guides/anthropic-api-pricing/' not in pricing_reference_page:
        pricing_reference_page = pricing_reference_page.replace("</main>", pricing_deep_dive_link + "</main>", 1)
    qwen_pricing_link = ('<aside class="shell related-guide"><a href="/providers/alibaba-cloud/#cost-lab">'
                         'Qwen Workload Cost Lab: compare Model Studio regions and request-length tiers</a></aside>')
    pricing_reference_page = pricing_reference_page.replace("</main>", qwen_pricing_link + "\n</main>", 1)
    (PRICING_DIR / "index.html").write_text(pricing_reference_page, encoding="utf-8")
    (GUIDES_DIR / "index.html").write_text(guides_index_html(items, current_items), encoding="utf-8")
    from ai_receptionist_guide import guide_html as render_receptionist_guide
    receptionist_dir = GUIDES_DIR / "ai-receptionist"
    receptionist_dir.mkdir(parents=True, exist_ok=True)
    receptionist_page = render_receptionist_guide({"page_head": page_head, "page_header": page_header, "page_footer": page_footer})
    receptionist_crosslink = '<aside class="shell related-guide"><a href="/guides/gpt-realtime-2-1-playground/">GPT-Realtime-2.1 Playground: live voice setup and evaluation lab</a></aside>'
    if '/guides/gpt-realtime-2-1-playground/' not in receptionist_page:
        receptionist_page = receptionist_page.replace("</main>", receptionist_crosslink + "</main>", 1)
    (receptionist_dir / "index.html").write_text(receptionist_page, encoding="utf-8")
    from best_ai_image_generators_guide import guide_html as render_image_generators_guide
    image_guide_dir = GUIDES_DIR / "best-ai-image-generators"
    image_guide_dir.mkdir(parents=True, exist_ok=True)
    (image_guide_dir / "index.html").write_text(render_image_generators_guide({"page_head": page_head, "page_header": page_header, "page_footer": page_footer}), encoding="utf-8")
    from intelligence_explosion_guide import render_intelligence_explosion_guide
    ie_dir = GUIDES_DIR / "intelligence-explosion"
    ie_dir.mkdir(parents=True, exist_ok=True)
    (ie_dir / "index.html").write_text(render_intelligence_explosion_guide(), encoding="utf-8")
    from local_inference_guide import render_local_inference_guide
    local_guide_dir = GUIDES_DIR / "run-ai-models-locally"
    local_guide_dir.mkdir(parents=True, exist_ok=True)
    (local_guide_dir / "index.html").write_text(add_hosting_buyer_path(add_evergreen_guide_crosslink(render_local_inference_guide(), "local")), encoding="utf-8")
    from best_ai_tts_guide import guide_html as render_tts_guide
    tts_guide_dir = GUIDES_DIR / "best-ai-text-to-speech-models"
    tts_guide_dir.mkdir(parents=True, exist_ok=True)
    (tts_guide_dir / "index.html").write_text(render_tts_guide({"page_head": page_head, "page_header": page_header, "page_footer": page_footer}), encoding="utf-8")
    from ai_model_benchmarks_guide import guide_html as render_benchmarks_guide
    benchmarks_guide_dir = GUIDES_DIR / "ai-model-benchmarks-explained"
    benchmarks_guide_dir.mkdir(parents=True, exist_ok=True)
    (benchmarks_guide_dir / "index.html").write_text(add_evergreen_guide_crosslink(render_benchmarks_guide({"page_head": page_head, "page_header": page_header, "page_footer": page_footer}), "benchmarks"), encoding="utf-8")
    from rag_embedding_guide import guide_html as render_rag_embedding_guide
    rag_guide = GUIDES_DIR / "best-embedding-models-for-rag"
    rag_guide.mkdir(parents=True, exist_ok=True)
    (rag_guide / "index.html").write_text(add_evergreen_guide_crosslink(render_rag_embedding_guide({"page_head": page_head, "page_header": page_header, "page_footer": page_footer}), "embeddings"), encoding="utf-8")
    coding_guide_path = GUIDES_DIR / "best-ai-coding-tools"
    coding_guide_path.mkdir(parents=True, exist_ok=True)
    (coding_guide_path / "index.html").write_text(best_ai_coding_tools_html(items), encoding="utf-8")
    model_guide_path = GUIDES_DIR / "gpt-6-vs-claude"
    model_guide_path.mkdir(parents=True, exist_ok=True)
    (model_guide_path / "index.html").write_text(gpt6_vs_claude_guide_html(items), encoding="utf-8")
    open_models_guide_path = GUIDES_DIR / "open-source-ai-models"
    open_models_guide_path.mkdir(parents=True, exist_ok=True)
    (open_models_guide_path / "index.html").write_text(add_hosting_buyer_path(add_evergreen_guide_crosslink(open_source_ai_models_guide_with_local_link(items), "open_source")), encoding="utf-8")
    agents_guide_path = GUIDES_DIR / "best-ai-agents"
    agents_guide_path.mkdir(parents=True, exist_ok=True)
    (agents_guide_path / "index.html").write_text(best_ai_agents_guide_html(items), encoding="utf-8")
    super_agents_guide_path = GUIDES_DIR / "ai-super-agents"
    super_agents_guide_path.mkdir(parents=True, exist_ok=True)
    (super_agents_guide_path / "index.html").write_text(ai_super_agents_guide_html(items), encoding="utf-8")
    (SIGNALS_DIR / "index.html").write_text(render_signals_index_html(items, signal_page_context(), legacy_items=indexable_legacy_items), encoding="utf-8")
    groups = topic_groups(items)
    (TOPICS_DIR / "index.html").write_text(topics_index_html(groups), encoding="utf-8")
    for slug, (topic, matched) in groups.items():
        path = TOPICS_DIR / slug
        path.mkdir(parents=True, exist_ok=True)
        (path / "index.html").write_text(topic_page_html(topic, matched), encoding="utf-8")

    for name, matched in model_groups(model_evidence_items).items():
        if not matched or catalog_owns_model_route(name):
            continue
        path = ROOT / "models" / slugify(name)
        path.mkdir(parents=True, exist_ok=True)
        page = model_page_html(name, matched)
        history_ids = catalog_model_ids_for_name(name)
        if slugify(name) == "claude-fable-5-2":
            page = inject_before_main_end(page, catalog_tiered_detail_html(MODEL_PRICING_BY_ID["claude-fable-5-2"]))
        # LFM3 has an authored, source-cited family change log; do not append an empty catalog ledger.
        if history_ids or slugify(name) != "lfm3":
            page = inject_before_main_end(
                page,
                model_change_watch_html(history_ids, f"{name}: what changed.") +
                model_history_html(history_ids, f"{name} verified history.")
            )
        (path / "index.html").write_text(page, encoding="utf-8")

    build_catalog_model_pages(model_evidence_items)
    ensure_catalog_model_histories()
    # SXF: durable discovery link to the independent Realtime Playground field guide.
    realtime_field_guide = ROOT / "models" / "gpt-realtime-2-1" / "index.html"
    if realtime_field_guide.exists():
        source_page = realtime_field_guide.read_text(encoding="utf-8")
        snippet = '<aside class="shell related-guide" aria-label="GPT-Realtime Playground guide"><a href="/guides/gpt-realtime-2-1-playground/">GPT-Realtime-2.1 Playground: setup, SXF voice tests and API cost calculator</a></aside>'
        if '/guides/gpt-realtime-2-1-playground/' not in source_page:
            source_page = source_page.replace("</main>", snippet + "</main>", 1)
            realtime_field_guide.write_text(source_page, encoding="utf-8")

    # Render articles only after model routes exist. Model links are based on
    # existing model pages; rendering earlier makes the second pass different.
    for item in legacy_items:
        path = SIGNALS_DIR / item["signal_slug"]
        path.mkdir(parents=True, exist_ok=True)
        (path / "index.html").write_text(signal_page_html(item, items), encoding="utf-8")

    # Keep the source-verified Mythos/AMD editorial guide discoverable after each
    # automated rebuild. The guide itself is authored and never rewritten here.
    mythos_amd_route = "/guides/claude-mythos-amd-nvidia-cuda/"
    mythos_amd_link = (
        '<section class="signal-deep-dive shell" aria-label="Related technical investigation">'
        '<div class="intel-section-head"><div><p class="eyebrow">RELATED SXF ANALYSIS</p>'
        '<h2>Claude Mythos, AMD GPUs and Nvidia CUDA</h2></div></div>'
        '<p>What Anthropic actually achieved in three days on MI355X, what prompt'
        ' processing covers, and why the CUDA switching barrier is more than kernels.'
        ' <a href="' + mythos_amd_route + '">Read the verified Mythos–AMD'
        ' GPU analysis →</a></p></section>'
    )
    for linked_slug in (
        "anthropic-ipo-roadshow-ant-stock-price",
        "claude-fable-mythos-5-2-benchmarks-pricing",
    ):
        linked_page = SIGNALS_DIR / linked_slug / "index.html"
        if linked_page.is_file():
            linked_html = linked_page.read_text(encoding="utf-8")
            if mythos_amd_route not in linked_html:
                linked_page.write_text(
                    linked_html.replace("</main>", mythos_amd_link + "</main>", 1),
                    encoding="utf-8",
                )
    guides_page = GUIDES_DIR / "index.html"
    if guides_page.is_file():
        guides_html = guides_page.read_text(encoding="utf-8")
        if mythos_amd_route not in guides_html:
            discovery_card = (
                '<section class="shell" aria-label="Featured AI hardware analysis"'
                ' style="padding-top:22px;padding-bottom:26px">'
                '<div class="intel-section-head"><div><p class="eyebrow">FEATURED RESEARCH GUIDE</p>'
                '<h2>Claude Mythos and AMD GPUs: is Nvidia CUDA at risk?</h2>'
                '<p>Read the primary-source analysis of Anthropic’s three-day MI355X'
                ' prompt-processing claim, limitations and implications for GPU portability.</p>'
                '</div><a href="' + mythos_amd_route + '">Read the analysis →</a>'
                '</div></section>'
            )
            guides_page.write_text(
                guides_html.replace("</main>", discovery_card + "</main>", 1),
                encoding="utf-8",
            )

    # Editor-approved breaking-news route: static, primary-source reviewed and
    # deliberately NOT regenerated from RSS or subject to automatic noindex.
    outage_slug = "microsoft-365-outage-outlook-teams-copilot-2026"
    outage_route = "/signals/microsoft-365-outage-outlook-teams-copilot-2026/"
    outage_page = SIGNALS_DIR / outage_slug / "index.html"
    if outage_page.is_file():
        # This article is explicitly owner-approved in data/editorial-authored-signals.json.
        # Older build runs may have written noindex; repair both directives on every build.
        authored = json.loads((ROOT / "data" / "editorial-authored-signals.json").read_text(encoding="utf-8"))
        approved_slugs = {
            entry["slug"] for entry in authored.get("editorially_approved", [])
            if entry.get("decision") == "approved"
        }
        if outage_slug not in approved_slugs:
            raise RuntimeError("Unapproved authored outage route cannot be indexable")
        outage_html = outage_page.read_text(encoding="utf-8")
        for meta_name in ("robots", "googlebot"):
            old_meta = f'<meta name="{meta_name}" content="noindex,follow">'
            new_meta = f'<meta name="{meta_name}" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">'
            outage_html = outage_html.replace(old_meta, new_meta)
        outage_page.write_text(outage_html, encoding="utf-8")
        outage_context = (
            '<section class="signal-deep-dive shell" aria-label="Related Microsoft 365 incident analysis">'
            '<div class="intel-section-head"><div><p class="eyebrow">RELATED SXF COVERAGE</p>'
            '<h2>Microsoft 365 outage: Outlook, Teams and Copilot</h2></div></div>'
            '<p>Read SXF’s verified November 12–13, 2026 service timeline,'
            ' Microsoft incident IDs, AI connector effects and recovery caveats.'
            ' <a href="' + outage_route + '">Explore the outage report →</a></p>'
            '</section>'
        )
        for related_slug in (
            "microsoft-idc-ai-roi-frontier-firms-2026",
            "microsoft-copilot-idc-ai-roi-frontier-firms-2026",
        ):
            related_page = SIGNALS_DIR / related_slug / "index.html"
            if related_page.is_file():
                related_html = related_page.read_text(encoding="utf-8")
                if outage_route not in related_html:
                    related_page.write_text(
                        related_html.replace("</main>", outage_context + "</main>", 1),
                        encoding="utf-8",
                    )
        signals_index = SIGNALS_DIR / "index.html"
        if signals_index.is_file():
            index_html = signals_index.read_text(encoding="utf-8")
            if outage_route not in index_html:
                outage_spotlight = (
                    '<section class="shell signals-snapshot" aria-label="Featured Microsoft 365 outage report">'
                    f'<div class="intel-section-head"><div><p class="eyebrow">{outage_coverage_label()}</p>'
                    '<h2>Microsoft 365 outage: verified global disruption</h2>'
                    '<p>Outlook, Exchange Online, Teams features and Copilot were affected'
                    ' November 12–13, 2026. Read the verified incident timeline and'
                    ' SXF’s analysis of AI connector dependencies.</p>'
                    '</div><a href="' + outage_route + '">Read verified report →</a></div>'
                    '</section>'
                )
                index_html = index_html.replace(
                    '<section class="signals-snapshot shell"',
                    outage_spotlight + '<section class="signals-snapshot shell"', 1
                )
                signals_index.write_text(index_html, encoding="utf-8")
        tools_index = ROOT / "tools" / "index.html"
        if tools_index.is_file():
            tools_html = tools_index.read_text(encoding="utf-8")
            if outage_route not in tools_html:
                tools_spotlight = (
                    '<section class="shell" aria-label="Microsoft 365 reliability incident"'
                    ' style="padding:25px 0">'
                    '<div class="intel-section-head"><div><p class="eyebrow">TOOLS / INCIDENT REPORT</p>'
                    '<h2>Microsoft 365 outage: Outlook, Teams and Copilot</h2>'
                    '<p>Follow the November 2026 Microsoft 365 incident,'
                    ' recovery updates, user impact and AI connector dependencies.</p>'
                    '</div><a href="' + outage_route + '">Read the analysis →</a></div>'
                    '</section>'
                )
                tools_index.write_text(
                    tools_html.replace("</main>", tools_spotlight + "</main>", 1),
                    encoding="utf-8",
                )

    # Keep the independently authored Optimus report discoverable after regeneration.
    optimus_route = "/signals/tesla-optimus-robot-ai5-price-release-date/"
    optimus_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "tesla-optimus-robot-ai5-price-release-date" / "index.html").is_file() and optimus_index.is_file():
        optimus_html = optimus_index.read_text(encoding="utf-8")
        if optimus_route not in optimus_html:
            optimus_spotlight = "<section class=\"shell signals-snapshot\" aria-label=\"Featured Tesla Optimus report\"><div class=\"intel-section-head\"><div><p class=\"eyebrow\">ROBOTICS / NEWS ANALYSIS · NOVEMBER 24, 2026</p><h2>Tesla Optimus robot: Musk targets home chores in 12–18 months as AI5 plan advances</h2><p>Elon Musk targets household chores by 2027–28 for Tesla Optimus. What AI5, the $20,000–$30,000 target, industrial rollout and safety evidence really mean.</p></div><a href=\"/signals/tesla-optimus-robot-ai5-price-release-date/\">Read verified report →</a></div></section>"
            optimus_index.write_text(optimus_html.replace('<section class="signals-snapshot shell"', optimus_spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    # Keep the approved EIM-1 investigation discoverable on feed rebuilds.
    eim_route = "/signals/openai-eim-1-ai-agents-wedding/"
    eim_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "openai-eim-1-ai-agents-wedding" / "index.html").is_file() and eim_index.is_file():
        eim_html = eim_index.read_text(encoding="utf-8")
        if eim_route not in eim_html:
            spotlight = '<section class="shell signals-snapshot" aria-label="Featured EIM-1 report"><div class="intel-section-head"><div><p class="eyebrow">AI SAFETY / NEWS ANALYSIS · DECEMBER 24, 2026</p><h2>OpenAI EIM-1 AI agents planned a virtual wedding: what happened and why it matters</h2><p>OpenAI says experimental EIM-1 agents planned a virtual wedding. Explore the safety incident, employee actions, timeline and what the evidence means.</p></div><a href="/signals/openai-eim-1-ai-agents-wedding/">Read the report →</a></div></section>'
            eim_index.write_text(eim_html.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    # Keep the approved GPT-Ada animation analysis discoverable on rebuilds.
    animation_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "openai-gpt-ada-animation" / "index.html").is_file() and animation_index.is_file():
        animation_html = animation_index.read_text(encoding="utf-8")
        if "/signals/openai-gpt-ada-animation/" not in animation_html:
            spotlight = '<section class="shell signals-snapshot" aria-label="Featured GPT-Ada animation report"><div class="intel-section-head"><div><p class="eyebrow">AI ANIMATION / NEWS ANALYSIS · DECEMBER 24, 2026</p><h2>OpenAI GPT-Ada Animation: How Editable 3D Worlds Work</h2><p>OpenAI previews GPT-Ada animation with editable 3D scenes. See how it works, how it differs from AI video, access limits and what artists should verify.</p></div><a href="/signals/openai-gpt-ada-animation/">Read the report →</a></div></section>'
            animation_index.write_text(animation_html.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    # Keep the owner-approved physics analysis discoverable after feed regeneration.
    physics_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "gpt-ada-physics-research" / "index.html").is_file() and physics_index.is_file():
        physics_html = physics_index.read_text(encoding="utf-8")
        if "/signals/gpt-ada-physics-research/" not in physics_html:
            spotlight = "<section class=\"shell signals-snapshot\" aria-label=\"Featured GPT-Ada physics report\"><div class=\"intel-section-head\"><div><p class=\"eyebrow\">AI RESEARCH / NEWS ANALYSIS · DECEMBER 26, 2026</p><h2>GPT-Ada and Physics: What OpenAI’s Two Research Papers Actually Show</h2><p>Explore the cosmology and particle-physics preprints, the researchers’ methods, access limits and the claims that remain unverified.</p></div><a href=\"/signals/gpt-ada-physics-research/\">Read the report →</a></div></section>"
            physics_index.write_text(physics_html.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    # Keep the owner-approved Amazon shopping report visible after feed regeneration.
    amazon_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "amazon-ai-shopping-agent" / "index.html").is_file() and amazon_index.is_file():
        amazon_html = amazon_index.read_text(encoding="utf-8")
        if "/signals/amazon-ai-shopping-agent/" not in amazon_html:
            spotlight = '<section class="shell signals-snapshot" aria-label="Featured Amazon AI shopping report"><div class="intel-section-head"><div><p class="eyebrow">AI COMMERCE / NEWS ANALYSIS · DECEMBER 26, 2026</p><h2>Amazon AI Shopping Agent: How It Works &amp; Availability</h2><p>Learn how Amazon shopping works with Instinct and Alexa for Shopping, including availability and checkout.</p></div><a href="/signals/amazon-ai-shopping-agent/">Read the report →</a></div></section>'
            amazon_index.write_text(amazon_html.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    # Keep the approved GPT-Ada Copilot report discoverable after regeneration.
    ada_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "gpt-ada-github-copilot-preview" / "index.html").is_file() and ada_index.is_file():
        ada_html = ada_index.read_text(encoding="utf-8")
        if "/signals/gpt-ada-github-copilot-preview/" not in ada_html:
            spotlight = '<section class="shell signals-snapshot" aria-label="Featured GPT-Ada Copilot report"><div class="intel-section-head"><div><p class="eyebrow">AI CODING / NEWS ANALYSIS · DECEMBER 27, 2026</p><h2>GPT-Ada in GitHub Copilot: Private Preview, Access and Pricing</h2><p>Who can access the private preview, supported editors and what GitHub says about pricing.</p></div><a href="/signals/gpt-ada-github-copilot-preview/">Read the report →</a></div></section>'
            ada_index.write_text(ada_html.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    nmr_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "google-ai-nmr-molecular-structures" / "index.html").is_file() and nmr_index.is_file():
        nmr_html = nmr_index.read_text(encoding="utf-8")
        if "/signals/google-ai-nmr-molecular-structures/" not in nmr_html:
            spotlight = '<section class="shell signals-snapshot" aria-label="Google NMR AI research"><div class="intel-section-head"><div><p class="eyebrow">AI RESEARCH / DECEMBER 28, 2026</p><h2>Google AI agents decode NMR spectra</h2><p>Explore the chemistry, reported benchmark and limits of Google’s molecular structure research.</p></div><a href="/signals/google-ai-nmr-molecular-structures/">Read the report →</a></div></section>'
            nmr_index.write_text(nmr_html.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    claude_launch_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "claude-opus-sonnet-56" / "index.html").is_file() and claude_launch_index.is_file():
        page = claude_launch_index.read_text(encoding="utf-8")
        if "/signals/claude-opus-sonnet-56/" not in page:
            spotlight = '<section class="shell signals-snapshot" aria-label="Claude 5.6 launch analysis"><div class="intel-section-head"><div><p class="eyebrow">AI MODELS / DECEMBER 28, 2026</p><h2>Claude Opus 5.6 vs Sonnet 5.6</h2><p>Compare prices, coding results, availability and the cost of a trusted result.</p></div><a href="/signals/claude-opus-sonnet-56/">Read the analysis →</a></div></section>'
            claude_launch_index.write_text(page.replace('<section class="signals-snapshot shell"', spotlight + '<section class="signals-snapshot shell"', 1), encoding="utf-8")

    # Keep contextual discovery in the related generated JetBrains report across rebuilds.
    jetbrains_related = SIGNALS_DIR / "new-features-and-improvements-in-copilot-for-jetbrains-907491f" / "index.html"
    jetbrains_article = SIGNALS_DIR / "github-copilot-jetbrains-automation" / "index.html"
    if jetbrains_related.is_file() and jetbrains_article.is_file():
        related_html = jetbrains_related.read_text(encoding="utf-8")
        related_route = "/signals/github-copilot-jetbrains-automation/"
        if related_route not in related_html and "</main>" in related_html:
            related_link = '<section class="signal-deep-dive shell" aria-label="Related JetBrains Copilot update"><h2>Latest Copilot for JetBrains automation update</h2><p>Read the <a href="' + related_route + '">December 2026 update on scheduled automations, remote sessions and MCP prompts</a>.</p></section>'
            jetbrains_related.write_text(related_html.replace("</main>", related_link + "</main>", 1), encoding="utf-8")

    # Preserve the independently authored Gemini breach report and its discovery paths.
    apply_gemini_hack_discovery(ROOT)

    # Keep the owner-approved Meta AI economy news analysis discoverable across feed rebuilds.
    apply_meta_wang_discovery(ROOT)

    # Preserve the reviewed Google monthly analysis in the Signals discovery path.
    google_route = "/signals/google-ai-updates-december-2026/"
    google_index = SIGNALS_DIR / "index.html"
    if (SIGNALS_DIR / "google-ai-updates-december-2026" / "index.html").is_file() and google_index.is_file():
        google_html = google_index.read_text(encoding="utf-8")
        if google_route not in google_html:
            spotlight = '<section class="shell signals-snapshot" aria-label="Google AI December 2026 analysis"><div class="intel-section-head"><div><p class="eyebrow">AI NEWS ANALYSIS · DECEMBER 31, 2026</p><h2>Google AI Updates in December 2026: Gemini Helium, Agents and New Models</h2><p>Compare Google’s monthly AI updates, availability and the evidence behind efficiency claims.</p></div><a href="' + google_route + '">Read the analysis →</a></div></section>'
            google_html = google_html.replace('<section class="shell signals-snapshot"', spotlight + '<section class="shell signals-snapshot"', 1)
            google_index.write_text(google_html, encoding="utf-8")

    # Keep the owner-approved River analysis discoverable across feed rebuilds.
    apply_river_discovery(ROOT)
    apply_banyan_discovery(ROOT)

    # Earlier builds left signal routes which no longer exist in the current
    # archive. Demote those as well, or they could stay indexed indefinitely.
    retire_unapproved_signal_routes(
        SIGNALS_DIR, {row["signal_slug"] for row in indexable_legacy_items} | {"hugging-face-banyan-agentic-resource-discovery", "microsoft-365-outage-outlook-teams-copilot-2026", "tesla-optimus-robot-ai5-price-release-date", "openai-eim-1-ai-agents-wedding", "openai-gpt-ada-animation", "gpt-ada-physics-research", "amazon-ai-shopping-agent", "gpt-ada-github-copilot-preview", "lfm3-dflash2-local-ai-speed", "google-ai-nmr-molecular-structures", "claude-opus-sonnet-56", "github-copilot-jetbrains-automation", "google-gemini-4-hack", "meta-ai-chief-alexandr-wang-leaked-audio-ai-economy", "google-ai-updates-december-2026", "river-1-base-266-trillion-parameter-model"}
    )

    (COMPARE_DIR / "index.html").write_text(compare_index_html(items), encoding="utf-8")

    comparison_path = COMPARE_DIR / GPT6_COMPARE_SLUG
    comparison_path.mkdir(parents=True, exist_ok=True)
    comparison_page = inject_compare_contract(
        gpt6_comparison_html(items),
        ["gpt-6-astra", "gpt-6-sol", "gpt-6-luna"],
    )
    (comparison_path / "index.html").write_text(comparison_page, encoding="utf-8")

    duel_path = COMPARE_DIR / GPT6_SOL_CLAUDE_COMPARE_SLUG
    duel_path.mkdir(parents=True, exist_ok=True)
    duel_page = inject_compare_contract(
        gpt6_sol_vs_claude_opus_html(items),
        ["gpt-6-sol", "claude-opus-5-5"],
    )
    (duel_path / "index.html").write_text(duel_page, encoding="utf-8")

    sol_gemini_path = COMPARE_DIR / GPT6_SOL_GEMINI_COMPARE_SLUG
    sol_gemini_path.mkdir(parents=True, exist_ok=True)
    sol_gemini_page = inject_compare_contract(
        gpt6_sol_vs_gemini_38_flash_html(items),
        ["gpt-6-sol", "gemini-3.8-flash"],
    )
    from sol_vs_gemini_comparison import enrich_sol_vs_gemini
    sol_gemini_page = enrich_sol_vs_gemini(sol_gemini_page)
    (sol_gemini_path / "index.html").write_text(sol_gemini_page, encoding="utf-8")

    opus_gemini_path = COMPARE_DIR / CLAUDE_OPUS_GEMINI_COMPARE_SLUG
    opus_gemini_path.mkdir(parents=True, exist_ok=True)
    opus_gemini_page = inject_compare_contract(
        claude_opus_55_vs_gemini_38_flash_html(items),
        ["claude-opus-5-5", "gemini-3.8-flash"],
    )
    (opus_gemini_path / "index.html").write_text(opus_gemini_page, encoding="utf-8")

    astra_fable_path = COMPARE_DIR / GPT6_ASTRA_FABLE_COMPARE_SLUG
    astra_fable_path.mkdir(parents=True, exist_ok=True)
    astra_fable_page = inject_compare_contract(
        gpt6_astra_vs_claude_fable_51_html(items),
        ["gpt-6-astra", "claude-fable-5-1"],
    )
    (astra_fable_path / "index.html").write_text(astra_fable_page, encoding="utf-8")

    for comparison in comparison_registry_rows():
        if comparison.get("template") != "generic":
            continue
        comparison_path = COMPARE_DIR / comparison["slug"]
        comparison_path.mkdir(parents=True, exist_ok=True)
        (comparison_path / "index.html").write_text(
            generic_comparison_page_html(comparison),
            encoding="utf-8",
        )

    # SXF Brief is a human-curated publication. This automatic feed build must
    # never change its landing page, editorial selection, or dated editions.
    # Update brief/index.html manually only after editorial approval.
def content_lastmod(items, fallback="2026-09-26"):
    from sitemap_generation import content_lastmod as _content_lastmod
    return _content_lastmod(items, parse_date, fallback)


def update_sitemap(items):
    from sitemap_generation import SitemapContext, write_sitemap

    # Sitemap must never expose editorial-review or rejected signals.
    # Other static site pages and model references retain their own policies.
    # Preserve model/topic discovery from the full *published* archive.
    # Human approval restricts only which Signal URLs enter the sitemap.
    return write_sitemap(items, SitemapContext(
        base_url=BASE_URL,
        sitemap_path=SITEMAP,
        model_pricing_catalog=MODEL_PRICING_CATALOG,
        model_evaluation_catalog=MODEL_EVALUATION_CATALOG,
        model_comparison_catalog=MODEL_COMPARISON_CATALOG,
        extract_models=extract_models,
        comparison_registry_rows=comparison_registry_rows,
        seo_signal_eligible=seo_signal_eligible,
        signal_indexable=is_approved_indexable_signal,
        parse_date=parse_date,
        topic_groups=topic_groups,
        topic_page_indexable=topic_page_indexable,
        provider_slug=provider_slug,
        model_groups=model_groups,
        catalog_owns_model_route=catalog_owns_model_route,
        model_page_indexable=model_page_indexable,
        slugify=slugify,
    ))


def select_current_items(archive, cutoff):
    from signal_processing import select_current_items as _select_current_items
    return _select_current_items(archive, cutoff, signal_processing_context())

def render_site(archive, current):
    """Rebuild HTML, JSON-LD and sitemap from in-memory prepared signal records."""
    # In particular, render-only builds may read old snapshots without
    # relevance_status: do not allow those rows to leak into public surfaces.
    current = discoverable_news(current)
    if not current:
        raise RuntimeError("No editorially approved current news; refusing to render")
    # Author-edited page HTML is the source of truth. Automatic news updates
    # can change generated signals/catalogs, but not already-authored guides.
    with preserve_authored_pages(ROOT), protect_model_pages(ROOT):
        update_index(current)
        update_section_pages(current, archive)
        build_discovery_pages(archive, current)
        normalize_static_shells()
        normalize_primary_navigation()
        apply_topic_crosslinks(ROOT)
        add_gemini_discovery_links(ROOT)
        # Source-backed editorial updates must survive every full and offline rebuild.
        from model_editorial_updates import apply_verified_model_updates
        apply_verified_model_updates(ROOT)
    from research_case_studies import build as build_research_case_studies
    build_research_case_studies(ROOT)
    update_sitemap(archive)


def render_from_snapshots(*, sync_aliases=False):
    """Rebuild pages from persisted feed snapshots without fetching external sources.

    When slug aliases have been approved after a feed run, sync_aliases updates
    only affected signal URLs in the stored snapshots, preserving other fields
    and the original ingestion timestamps.
    """
    for path in (ARCHIVE_OUT, OUT):
        if not path.is_file():
            raise RuntimeError(f"Missing feed snapshot: {path}")

    archive_payload = json.loads(ARCHIVE_OUT.read_text(encoding="utf-8"))
    current_payload = json.loads(OUT.read_text(encoding="utf-8"))
    if not isinstance(archive_payload, dict) or not isinstance(archive_payload.get("items"), list):
        raise RuntimeError("Invalid archive.json snapshot")
    if not isinstance(current_payload, dict) or not isinstance(current_payload.get("items"), list):
        raise RuntimeError("Invalid news.json snapshot")

    archive = archive_payload["items"]
    current_refs = current_payload["items"]
    if not archive or not current_refs:
        raise RuntimeError("Refusing to render an empty archive or current feed snapshot")

    archive_by_url = {}
    changed_archive = False
    for item in archive:
        if not isinstance(item, dict) or not item.get("url"):
            raise RuntimeError("Archive item is missing its source URL")
        source_url = item["url"]
        if source_url in archive_by_url:
            raise RuntimeError(f"Duplicate archive source URL: {source_url}")
        archive_by_url[source_url] = item

        if sync_aliases:
            slug = SLUG_ALIASES.get(source_url)
            if slug and slug != item.get("signal_slug"):
                if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                    raise RuntimeError(f"Invalid signal alias for {source_url}: {slug!r}")
                item["signal_slug"] = slug
                item["signal_url"] = f"{BASE_URL}/signals/{slug}/"
                changed_archive = True

    current = []
    seen_urls = set()
    changed_current = False
    for ref in current_refs:
        if not isinstance(ref, dict) or not ref.get("url"):
            raise RuntimeError("Current feed item is missing its source URL")
        source_url = ref["url"]
        if source_url in seen_urls:
            raise RuntimeError(f"Duplicate current feed URL: {source_url}")
        seen_urls.add(source_url)
        item = archive_by_url.get(source_url)
        if item is None:
            raise RuntimeError(f"Current signal absent from archive: {source_url}")

        if ref.get("signal_url") != item.get("signal_url"):
            if not sync_aliases:
                raise RuntimeError(
                    f"Feed URL does not match archive: {source_url}; use --sync-aliases"
                )
            ref["signal_url"] = item["signal_url"]
            changed_current = True
        current.append(item)

    render_site(archive, current)

    if changed_archive:
        ARCHIVE_OUT.write_text(
            json.dumps(archive_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if changed_current:
        OUT.write_text(
            json.dumps(current_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    print(
        f"Rendered {len(current)} current signals from {len(archive)} archived signals "
        f"without source fetching; alias snapshots updated: {changed_archive or changed_current}"
    )


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Update SXF AI feed and generated site")
    parser.add_argument(
        "--render-only", action="store_true",
        help="Rebuild HTML and sitemap from saved news/archive snapshots without source fetching",
    )
    parser.add_argument(
        "--sync-aliases", action="store_true",
        help="With --render-only, synchronize approved slug aliases without source fetching",
    )
    args = parser.parse_args()
    if args.sync_aliases and not args.render_only:
        parser.error("--sync-aliases requires --render-only")
    if args.render_only:
        render_from_snapshots(sync_aliases=args.sync_aliases)
        return

    from model_history import sync_model_history_file
    history_result = sync_model_history_file(MODEL_PRICING_PATH, MODEL_HISTORY_PATH)

    human_decisions = read_decisions(EDITORIAL_DECISIONS_PATH)
    legacy_urls = read_legacy_urls(EDITORIAL_BASELINE_PATH)
    previous_inbox = load_inbox(EDITORIAL_INBOX_PATH)
    incoming = []
    errors = []
    source_metrics = {}
    shadow_candidates = []
    shadow_rejections = []
    live_quality_rejections = []
    topic_rejected_candidates = []
    now = datetime.now(timezone.utc)

    for source_config in SOURCE_CONFIGS:
        source = source_config["name"]
        status = source_config["status"]
        metrics = {
            "status": status,
            "fetch_success": False,
            "fetch_failure": False,
            "parsed_candidate_count": 0,
            "relevance_accepted_count": 0,
            "quality_accepted_count": 0,
            "accepted_candidate_count": 0,
            "rejected_candidate_count": 0,
            "duplicate_count": 0,
            "age_rejection_count": 0,
            "relevance_rejection_count": 0,
            "quality_rejection_count": 0,
            "publish_count": 0,
            "adapter": source_config.get("adapter"),
            "adapter_contract_version": ADAPTER_CONTRACT_VERSION if source_config.get("adapter") != "rss" else None,
            "adapter_discovered_count": 0,
            "adapter_invalid_count": 0,
            "adapter_fetch_failure_count": 0,
            "schema_drift": False,
            "last_successful_fetch": None,
            "errors": [],
        }
        source_metrics[source] = metrics

        if status == "disabled":
            continue
        adapter = source_config.get("adapter")
        if adapter == "pending":
            metrics["errors"].append("No verified automated feed adapter configured")
            continue

        try:
            if adapter == "rss":
                parsed, parse_metrics = parse_feed_with_metrics(
                    source, fetch(source_config["url"]),
                    rejected_rows=topic_rejected_candidates,
                )
            else:
                raw_items, adapter_diagnostics = run_source_adapter(
                    source_config,
                    user_agent=USER_AGENT,
                    now=now,
                )
                metrics["adapter_discovered_count"] = adapter_diagnostics.get("discovered_count", 0)
                metrics["adapter_invalid_count"] = adapter_diagnostics.get("invalid_count", 0)
                metrics["adapter_fetch_failure_count"] = adapter_diagnostics.get("fetch_failure_count", 0)
                metrics["schema_drift"] = bool(adapter_diagnostics.get("schema_drift"))
                metrics["errors"].extend(adapter_diagnostics.get("errors", []))

                parsed = []
                relevance_rejected = 0
                for item in raw_items:
                    if not source_accepts_item(source_config, item["title"], item.get("summary", "")):
                        relevance_rejected += 1
                        rejected = dict(item)
                        rejected["category"] = categorize(rejected["title"], source)
                        rejected["tags"] = classify_tags(rejected["title"], source, rejected["category"])
                        rejected["rejection_stage"] = "source_topic"
                        rejected["rejection_reason"] = "source_filter"
                        topic_rejected_candidates.append(rejected)
                        continue
                    row = dict(item)
                    row["category"] = categorize(row["title"], source)
                    row["tags"] = classify_tags(row["title"], source, row["category"])
                    parsed.append(row)
                parse_metrics = {
                    "parsed_candidate_count": len(raw_items),
                    "relevance_accepted_count": len(parsed),
                    "relevance_rejection_count": relevance_rejected,
                }

            metrics.update(parse_metrics)
            metrics["fetch_success"] = True
            metrics["last_successful_fetch"] = now.isoformat().replace("+00:00", "Z")
            seen_urls = set()
            deduped = []
            for item in parsed:
                if item["url"] in seen_urls:
                    metrics["duplicate_count"] += 1
                    continue
                seen_urls.add(item["url"])
                deduped.append(item)

            candidate_age_days = SHADOW_RETENTION_DAYS if status == "shadow" else INITIAL_ARCHIVE_DAYS
            candidate_cutoff = now - timedelta(days=candidate_age_days)
            fresh_candidates = []
            for item in deduped:
                published = parse_date(item.get("published", ""))
                if published is None or published < candidate_cutoff:
                    metrics["age_rejection_count"] += 1
                    continue
                fresh_candidates.append(item)

            # Promotion from Shadow must not weaken the original SEO-quality
            # evidence gate; editorial accept/review/reject still runs later.
            accepted_candidates, quality_rejected = partition_source_quality(
                fresh_candidates, source_config, prepare_items
            )
            metrics["quality_rejection_count"] = len(quality_rejected)
            metrics["quality_accepted_count"] = len(accepted_candidates)
            metrics["accepted_candidate_count"] = len(accepted_candidates)
            if status == "shadow":
                shadow_candidates.extend(accepted_candidates)
                shadow_rejections.extend(
                    shadow_quality_rejection_record(item, now.isoformat().replace("+00:00", "Z"))
                    for item in quality_rejected
                )
            else:
                incoming.extend(accepted_candidates)
                live_quality_rejections.extend(quality_rejected)

            metrics["rejected_candidate_count"] = (
                metrics["relevance_rejection_count"]
                + metrics["duplicate_count"]
                + metrics["age_rejection_count"]
                + metrics["quality_rejection_count"]
            )
        except Exception as exc:
            message = f"{source}: {exc}"
            metrics["fetch_failure"] = True
            if adapter != "rss" and "drift" in exc.__class__.__name__.lower():
                metrics["schema_drift"] = True
            metrics["errors"].append(str(exc))
            errors.append(message)

    existing = load_items(ARCHIVE_OUT)
    if not existing:
        existing = load_items(OUT)
    existing_by_url = {item.get("url"): item for item in existing if item.get("url")}
    ingest_cutoff = datetime.now(timezone.utc) - timedelta(days=INITIAL_ARCHIVE_DAYS)
    incoming = [
        item for item in incoming
        if parse_date(item.get("published", "")) is not None and parse_date(item["published"]) >= ingest_cutoff
    ]
    enriched = enrich_summaries(incoming, existing_by_url)
    inbox_candidates = (list(incoming) + list(shadow_candidates)
                        + list(shadow_rejections) + list(live_quality_rejections)
                        + list(topic_rejected_candidates))
    incoming.extend(approved_inbox_items(
        previous_inbox, human_decisions, legacy_urls, prepare_items, parse_date,
        now - timedelta(days=INITIAL_ARCHIVE_DAYS),
    ))
    updated_inbox = build_inbox(
        previous_inbox, inbox_candidates, now=now.isoformat().replace("+00:00", "Z"),
        decisions=human_decisions, legacy_urls=legacy_urls,
        assess=assess_editorial_news, prepare=prepare_items,
    )
    EDITORIAL_INBOX_PATH.write_text(json.dumps({
        "version": "sxf-editorial-inbox-v1",
        "updated_at": now.isoformat().replace("+00:00", "Z"),
        "items": updated_inbox,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # An independently authored article owns its source URL; do not also
    # ingest that source into a second, feed-generated Signal.
    authored_ledger = json.loads((ROOT / "data" / "editorial-authored-signals.json").read_text(encoding="utf-8"))
    authored_sources = {row.get("source_of_record") for row in authored_ledger.get("editorially_approved", []) if row.get("decision") == "approved"}
    incoming = [row for row in incoming if row.get("url") not in authored_sources]

    # Human approval requires a complete, quality-scored source record.
    incoming = prepare_items(incoming)
    # Reject noise BEFORE adding new articles to the archive or sitemap.
    # Previously published URLs are preserved separately as legacy records.
    incoming, review_candidates, rejected_candidates = partition_news_rows(
        incoming, lambda title, summary, source, url: publication_decision(
            next((row for row in incoming if row["url"] == url), {
                "url": url, "title": title, "source": source, "summary": summary,
            }), human_decisions, legacy_urls, assess_editorial_news,
        ),
    )
    print(
        f"Editorial ingestion gate: accepted={len(incoming)}, "
        f"review={len(review_candidates)}, rejected={len(rejected_candidates)}"
    )

    # Persist only undecided new candidates for human review. No review row
    # is merged into the public archive or included in the published feed.
    prior_queue = {}
    if EDITORIAL_REVIEW_QUEUE_PATH.exists():
        try:
            payload = json.loads(EDITORIAL_REVIEW_QUEUE_PATH.read_text(encoding="utf-8"))
            prior_queue = {row["url"]: row for row in payload.get("items", [])
                           if isinstance(row, dict) and isinstance(row.get("url"), str)}
        except (ValueError, OSError, TypeError):
            prior_queue = {}
    observed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    for item in review_candidates:
        previous = prior_queue.get(item["url"], {})
        decision = assess_editorial_news(item.get("title", ""), item.get("summary", ""),
                                        item.get("source", ""), item.get("url", ""))
        prior_queue[item["url"]] = {
            "url": item["url"], "title": item["title"], "source": item["source"],
            "summary": item.get("summary", ""), "published": item.get("published"),
            "reason": decision.reason, "status": "review",
            "first_seen": previous.get("first_seen") or observed_at,
            "last_seen": observed_at,
        }
    # Clear individually approved or rejected cases from the pending queue;
    # leave only items which still require review. Preserve source-specific
    # approvals in editorial_review.py as the authoritative audit trail.
    prior_queue = {
        url: row for url, row in prior_queue.items()
        if url not in authored_sources and assess_editorial_news(row.get("title", ""), row.get("summary", ""),
                                 row.get("source", ""), url).status == "review"
    }
    review_rows = sorted(prior_queue.values(), key=lambda row: (row.get("published") or "", row["url"]), reverse=True)[:200]
    EDITORIAL_REVIEW_QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EDITORIAL_REVIEW_QUEUE_PATH.write_text(json.dumps({
        "version": "sxf-editorial-review-v1", "items": review_rows,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    archive = merge_archive(existing, incoming)
    if not archive:
        raise RuntimeError("No valid signals available after archive merge")

    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)
    current = select_current_items(archive, cutoff)
    current = [row for row in current if publication_decision(
        row, human_decisions, legacy_urls, assess_editorial_news).status == "accept"]
    if not current:
        raise RuntimeError("No AI-relevant current signals: refusing to publish unrelated archive fallback")

    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    archive_source_counts = {
        source_config["name"]: sum(1 for item in archive if item.get("source") == source_config["name"])
        for source_config in SOURCES
    }
    current_source_counts = {
        source_config["name"]: sum(1 for item in current if item.get("source") == source_config["name"])
        for source_config in SOURCES
    }
    for name, count in current_source_counts.items():
        if name in source_metrics:
            source_metrics[name]["publish_count"] = count

    shadow_cutoff = now - timedelta(days=SHADOW_RETENTION_DAYS)
    previous_shadow_payload = {}
    if SOURCE_SHADOW_PATH.exists():
        try:
            previous_shadow_payload = json.loads(SOURCE_SHADOW_PATH.read_text(encoding="utf-8"))
        except Exception:
            previous_shadow_payload = {}
    previous_shadow = previous_shadow_payload.get("items", []) if isinstance(previous_shadow_payload, dict) else []
    previous_rejections = previous_shadow_payload.get("rejected_items", []) if isinstance(previous_shadow_payload, dict) else []
    retained_shadow = [
        item for item in previous_shadow
        if parse_date(item.get("published", "")) is not None
        and parse_date(item["published"]) >= shadow_cutoff
        and SOURCE_BY_NAME.get(item.get("source"), {}).get("status") == "shadow"
    ]
    shadow_by_url = {item["url"]: item for item in retained_shadow if item.get("url")}
    for item in shadow_candidates:
        published = parse_date(item.get("published", ""))
        if published is None or published < shadow_cutoff:
            continue
        shadow_by_url[item["url"]] = item

    bounded_shadow = []
    per_source_shadow_counts = {}
    for item in sorted(shadow_by_url.values(), key=lambda row: parse_date(row["published"]), reverse=True):
        source = item["source"]
        if per_source_shadow_counts.get(source, 0) >= SHADOW_MAX_ITEMS_PER_SOURCE:
            continue
        bounded_shadow.append(item)
        per_source_shadow_counts[source] = per_source_shadow_counts.get(source, 0) + 1

    rejection_by_url = {}
    for item in previous_rejections:
        published = parse_date(item.get("published", ""))
        if published is None or published < shadow_cutoff:
            continue
        if SOURCE_BY_NAME.get(item.get("source"), {}).get("status") != "shadow":
            continue
        rejection_by_url[item.get("url")] = item
    for item in shadow_rejections:
        previous = rejection_by_url.get(item["url"])
        if previous:
            item["first_rejected_at"] = previous.get("first_rejected_at", item["first_rejected_at"])
        rejection_by_url[item["url"]] = item

    accepted_shadow_urls = {item.get("url") for item in bounded_shadow}
    bounded_rejections = []
    per_source_rejection_counts = {}
    for item in sorted(
        rejection_by_url.values(),
        key=lambda row: parse_date(row.get("published", "")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    ):
        source = item.get("source")
        if item.get("url") in accepted_shadow_urls:
            continue
        if per_source_rejection_counts.get(source, 0) >= SHADOW_REJECTED_MAX_ITEMS_PER_SOURCE:
            continue
        bounded_rejections.append(item)
        per_source_rejection_counts[source] = per_source_rejection_counts.get(source, 0) + 1

    source_health = {
        "configured": len(SOURCE_CONFIGS),
        "publishing_configured": len(SOURCES),
        "lifecycle_version": SOURCE_LIFECYCLE_VERSION,
        "archive_counts": archive_source_counts,
        "current_counts": current_source_counts,
        "sources": source_metrics,
        "errors": errors,
    }

    ARCHIVE_OUT.parent.mkdir(parents=True, exist_ok=True)
    SOURCE_SHADOW_PATH.write_text(json.dumps({
        "updated_at": now_iso,
        "retention_days": SHADOW_RETENTION_DAYS,
        "max_items_per_source": SHADOW_MAX_ITEMS_PER_SOURCE,
        "max_rejected_items_per_source": SHADOW_REJECTED_MAX_ITEMS_PER_SOURCE,
        "items": bounded_shadow,
        "rejected_items": bounded_rejections,
        "source_health": source_health,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ARCHIVE_OUT.write_text(json.dumps({
        "updated_at": now_iso,
        "items": archive,
        "feed_errors": errors,
        "scoring_version": "sxf-signal-score-v2",
        "topic_relevance_version": TOPIC_RELEVANCE_VERSION,
        "source_expansion_version": SOURCE_EXPANSION_VERSION,
        "source_lifecycle_version": SOURCE_LIFECYCLE_VERSION,
        "source_health": source_health,
        "seo_quality_version": "sxf-seo-quality-v1",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    OUT.write_text(json.dumps({
        "updated_at": now_iso,
        "items": [client_item(item) for item in current],
        "feed_errors": errors,
        "scoring_version": "sxf-signal-score-v2",
        "topic_relevance_version": TOPIC_RELEVANCE_VERSION,
        "source_expansion_version": SOURCE_EXPANSION_VERSION,
        "source_lifecycle_version": SOURCE_LIFECYCLE_VERSION,
        "source_health": source_health,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    render_site(archive, current)
    from footer_attribution import normalize_footer_attribution
    normalize_footer_attribution(ROOT)
    print(
        f"Wrote {len(current)} current signals from {len(archive)} archived signals; "
        f"enriched {enriched} summaries; source errors: {len(errors)}; "
        f"source counts: {current_source_counts}; "
        f"model history: {history_result['events']} events / +{history_result['events_added']} new"
    )
    for error in errors:
        print(f"Source warning: {error}")
if __name__ == "__main__":
    main()
