"""Render sitemap XML from prepared signals; no source fetching or global state."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
import re


@dataclass(frozen=True)
class SitemapContext:
    base_url: str
    sitemap_path: Path
    model_pricing_catalog: dict
    model_evaluation_catalog: dict
    model_comparison_catalog: dict
    extract_models: Callable
    comparison_registry_rows: Callable
    seo_signal_eligible: Callable
    parse_date: Callable
    topic_groups: Callable
    topic_page_indexable: Callable
    provider_slug: Callable
    model_groups: Callable
    catalog_owns_model_route: Callable
    model_page_indexable: Callable
    slugify: Callable
    signal_indexable: Callable | None = None



class GuideHeadParser(HTMLParser):
    """Read a guide's canonical and indexability from its HTML head."""

    def __init__(self):
        super().__init__()
        self.canonical = None
        self.robots = []

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == "link" and "canonical" in props.get("rel", "").lower().split():
            self.canonical = props.get("href")
        elif tag == "meta" and props.get("name", "").lower() in {"robots", "googlebot"}:
            self.robots.append(props.get("content", "").lower())


def indexable_guide_urls(site_root: Path, base_url: str):
    """Find publishable guide pages; exclude explicitly noindexed guides."""
    for page in sorted((site_root / "guides").glob("*/index.html")):
        html = page.read_text(encoding="utf-8")
        head = html.split("</head>", 1)[0]
        metadata = GuideHeadParser()
        metadata.feed(head)
        if any("noindex" in value.split(",") or "noindex" in value for value in metadata.robots):
            continue
        expected = f"{base_url}/guides/{page.parent.name}/"
        if metadata.canonical != expected:
            raise ValueError(
                f"Indexable guide must have a matching self-canonical: {page} "
                f"(expected {expected}, got {metadata.canonical})"
            )
        yield expected


def append_missing_guide_rows(rows: list[str], site_root: Path, base_url: str, today: str):
    """Preserve authored guide entries (including images); add new guides automatically."""
    known = {
        match.group(1)
        for row in rows
        if (match := re.search(r"<loc>([^<]+)</loc>", row))
    }
    for url in indexable_guide_urls(site_root, base_url):
        if url not in known:
            rows.append(sitemap_entry(url, today))
            known.add(url)


def append_indexable_brief_issue_rows(rows: list[str], site_root: Path, base_url: str, today: str):
    """Index editorial dated issues only when opted in and self-canonical."""
    for page in sorted((site_root / "brief").glob("*/index.html")):
        slug = page.parent.name
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", slug):
            continue
        metadata = GuideHeadParser()
        metadata.feed(page.read_text(encoding="utf-8").split("</head>", 1)[0])
        if any("noindex" in value for value in metadata.robots):
            continue
        expected = f"{base_url}/brief/{slug}/"
        if metadata.canonical != expected:
            raise ValueError(f"Indexable Brief issue must self-canonicalize: {page}")
        rows.append(sitemap_entry(expected, today))


def sitemap_entry(url, lastmod):
    return f"  <url><loc>{url}</loc><lastmod>{lastmod}</lastmod></url>"

def sitemap_image_entry(url, lastmod, *image_urls):
    image_nodes = "".join(
        f"<image:image><image:loc>{image_url}</image:loc></image:image>"
        for image_url in image_urls
    )
    return f"  <url><loc>{url}</loc><lastmod>{lastmod}</lastmod>{image_nodes}</url>"

def content_lastmod(items, parse_date, fallback="2026-09-26"):
    dates = []
    for item in items:
        modified = parse_date(item.get("modified_at", "")) or parse_date(item.get("published", ""))
        if modified is not None:
            dates.append(modified)
    return max(dates).date().isoformat() if dates else fallback


def write_sitemap(items, context: SitemapContext):
    """Write the same sitemap as the legacy generator using explicit dependencies."""
    BASE_URL = context.base_url
    SITEMAP = context.sitemap_path
    MODEL_PRICING_CATALOG = context.model_pricing_catalog
    MODEL_EVALUATION_CATALOG = context.model_evaluation_catalog

    from aa_intelligence_dashboard import HISTORICAL_ID, REFERENCE_PATH, load_review
    intelligence_changed = load_review()["content_modified"]
    MODEL_COMPARISON_CATALOG = context.model_comparison_catalog
    extract_models = context.extract_models
    comparison_registry_rows = context.comparison_registry_rows
    seo_signal_eligible = context.seo_signal_eligible
    signal_indexable = context.signal_indexable
    parse_date = context.parse_date
    topic_groups = context.topic_groups
    topic_page_indexable = context.topic_page_indexable
    provider_slug = context.provider_slug
    model_groups = context.model_groups
    catalog_owns_model_route = context.catalog_owns_model_route
    model_page_indexable = context.model_page_indexable
    slugify = context.slugify

    def lastmod(records, fallback="2026-09-26"):
        return content_lastmod(records, parse_date, fallback)

    generated_today = datetime.now(timezone.utc).date().isoformat()
    global_lastmod = lastmod(items)
    category_lastmod = {
        category: lastmod([item for item in items if item["category"] == category], global_lastmod)
        for category in ("Models", "Tools", "Research", "Open Source")
    }
    model_collection_items = [
        item for item in items
        if item["category"] == "Models" or extract_models(item["title"])
    ]
    guide_lastmod = max(lastmod(items[:6], "2026-09-26"), "2026-10-05")
    gpt6_compare_items = [
        item for item in items
        if {"GPT-6", "GPT-6 Astra", "GPT-6 Sol", "GPT-6 Luna"}.intersection(extract_models(item["title"]))
    ]
    sol_opus_items = [
        item for item in items
        if {"GPT-6 Sol", "Claude Opus 5.5"}.intersection(extract_models(item["title"]))
    ]

    rows = [
        sitemap_entry(f"{BASE_URL}/", global_lastmod),
        sitemap_entry(f"{BASE_URL}/models/", lastmod(model_collection_items, category_lastmod["Models"])),
        sitemap_entry(f"{BASE_URL}/models/pricing/", MODEL_PRICING_CATALOG["source_verified"]),
        sitemap_entry(f"{BASE_URL}/tools/", category_lastmod["Tools"]),
        sitemap_entry(f"{BASE_URL}/tools/ai-model-cost-calculator/", MODEL_PRICING_CATALOG["source_verified"]),
        sitemap_entry(f"{BASE_URL}/tools/local-llm-vram-finder/", generated_today),
        sitemap_entry(f"{BASE_URL}/tools/ai-project-cost-calculator/", "2026-12-09"),
        sitemap_entry(f"{BASE_URL}/research/", category_lastmod["Research"]),
        sitemap_image_entry(f"{BASE_URL}/research/invoice-ocr-benchmark/", "2026-12-17", f"{BASE_URL}/research/invoice-ocr-benchmark/images/cover.webp"),
        sitemap_image_entry(f"{BASE_URL}/research/speech-to-text-benchmark/", "2026-12-07", f"{BASE_URL}/assets/og/speech-to-text-benchmark.webp", f"{BASE_URL}/research/speech-to-text-benchmark/images/accuracy.svg", f"{BASE_URL}/research/speech-to-text-benchmark/images/robustness.svg", f"{BASE_URL}/research/speech-to-text-benchmark/images/efficiency.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/best-speech-to-text-apis/", "2026-12-07", f"{BASE_URL}/assets/og/speech-to-text-benchmark.webp", f"{BASE_URL}/guides/best-speech-to-text-apis/images/decision.svg", f"{BASE_URL}/guides/best-speech-to-text-apis/images/latency.svg"),
        # The historical pilot and full-study appendix are noindex archives.
        sitemap_entry(f"{BASE_URL}/research/google-ai-mode-vs-chatgpt-search/", "2026-12-31"),
        sitemap_image_entry(f"{BASE_URL}/research/ai-search-citation-quality/", "2027-01-02", f"{BASE_URL}/assets/research/ai-search-citation-quality.webp"),
        sitemap_entry(f"{BASE_URL}/open-source/", category_lastmod["Open Source"]),
        sitemap_entry(f"{BASE_URL}/signals/", global_lastmod),
        sitemap_image_entry(f"{BASE_URL}/signals/tesla-optimus-robot-ai5-price-release-date/", "2026-11-24", f"{BASE_URL}/assets/signals/tesla-optimus-robot-ai5-price-release-date.svg"),
        sitemap_entry(f"{BASE_URL}/signals/hugging-face-banyan-agentic-resource-discovery/", "2027-01-02"),
        sitemap_entry(f"{BASE_URL}/signals/openai-eim-1-ai-agents-wedding/", "2026-12-24"),
        sitemap_entry(f"{BASE_URL}/signals/openai-gpt-ada-animation/", "2026-12-24"),
        sitemap_entry(f"{BASE_URL}/signals/gpt-ada-physics-research/", "2026-12-26"),
        sitemap_entry(f"{BASE_URL}/signals/amazon-ai-shopping-agent/", "2026-12-26"),
        sitemap_entry(f"{BASE_URL}/signals/gpt-ada-github-copilot-preview/", "2026-12-27"),
        sitemap_entry(f"{BASE_URL}/signals/lfm3-dflash2-local-ai-speed/", "2026-12-27"),
        sitemap_entry(f"{BASE_URL}/signals/alibaba-happyshrimp-2-0/", "2026-12-27"),
        sitemap_entry(f"{BASE_URL}/signals/google-ai-nmr-molecular-structures/", "2026-12-28"),
        sitemap_entry(f"{BASE_URL}/signals/claude-opus-sonnet-56/", "2026-12-28"),
        sitemap_entry(f"{BASE_URL}/signals/github-copilot-jetbrains-automation/", "2026-12-29"),
        sitemap_entry(f"{BASE_URL}/signals/google-gemini-4-hack/", "2026-12-30"),
        sitemap_image_entry(f"{BASE_URL}/signals/river-1-base-266-trillion-parameter-model/", "2027-01-01", f"{BASE_URL}/assets/images/river-1-base-266-trillion-parameter-ai-model.webp"),
        sitemap_entry(f"{BASE_URL}/signals/google-ai-updates-december-2026/", "2026-12-31"),
        sitemap_image_entry(f"{BASE_URL}/signals/meta-ai-chief-alexandr-wang-leaked-audio-ai-economy/", "2026-12-30", f"{BASE_URL}/assets/images/news/meta-ai-alexandr-wang-leaked-audio-ai-economy.webp"),
        # Permanently approved, independently authored service-incident report.
        sitemap_image_entry(
            f"{BASE_URL}/signals/microsoft-365-outage-outlook-teams-copilot-2026/",
            "2026-11-13",
            f"{BASE_URL}/assets/signals/microsoft-365-outage-2026.svg",
        ),
        sitemap_entry(f"{BASE_URL}/topics/", global_lastmod),
        sitemap_entry(f"{BASE_URL}/brief/", generated_today),
        sitemap_entry(f"{BASE_URL}/about/", "2026-09-26"),
        sitemap_entry(f"{BASE_URL}/guides/", guide_lastmod),
        # Authored evergreen Wallet dossier: preserve both original WebP images in every feed regeneration.
        sitemap_image_entry(
            f"{BASE_URL}/guides/chatgpt-wallet/", "2026-11-15",
            f"{BASE_URL}/guides/chatgpt-wallet/images/chatgpt-wallet-payment-flow.webp",
            f"{BASE_URL}/guides/chatgpt-wallet/images/agentic-commerce-market-shift.webp",
        ),
        sitemap_image_entry(f"{BASE_URL}/guides/why-does-ai-use-water/", "2026-10-27", f"{BASE_URL}/guides/why-does-ai-use-water/images/ai-water-footprint-explained.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/flux-3-image-klein/", "2026-10-27", f"{BASE_URL}/guides/flux-3-image-klein/images/flux3-klein-decision-card.webp"),
        sitemap_image_entry(f"{BASE_URL}/guides/ai-agent-use-cases/", "2026-10-22", f"{BASE_URL}/guides/ai-agent-use-cases/images/agent-decision-framework.svg", f"{BASE_URL}/guides/ai-agent-use-cases/images/sxf-workflow-fault-injection.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/ai-model-licensing/", "2026-10-21", f"{BASE_URL}/guides/ai-model-licensing/images/ai-model-licensing-evidence-architecture.svg", f"{BASE_URL}/guides/ai-model-licensing/images/sxf-license-evidence-audit.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/llm-gateway/", "2026-10-21", f"{BASE_URL}/guides/llm-gateway/images/llm-gateway-production-architecture.svg", f"{BASE_URL}/guides/llm-gateway/images/sxf-llm-gateway-http-lab.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/vector-database-for-rag/", "2026-10-21", f"{BASE_URL}/guides/vector-database-for-rag/images/vector-rag-reference-architecture.svg", f"{BASE_URL}/guides/vector-database-for-rag/images/vector-filtering-experiment.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/deploy-ai-agents-production/", "2026-10-21", f"{BASE_URL}/guides/deploy-ai-agents-production/images/production-agent-architecture.svg", f"{BASE_URL}/guides/deploy-ai-agents-production/images/agent-deployment-release-gates.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/intelligence-explosion/", "2026-10-16", f"{BASE_URL}/guides/intelligence-explosion/images/recursive-improvement-feedback-loop.svg", f"{BASE_URL}/guides/intelligence-explosion/images/hard-vs-soft-ai-takeoff.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/run-ai-models-locally/", "2026-10-16", f"{BASE_URL}/guides/run-ai-models-locally/images/ollama-lmstudio-vllm-architecture.svg", f"{BASE_URL}/guides/run-ai-models-locally/images/gpu-vram-memory-budget.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/best-ai-text-to-speech-models/", "2026-10-15", f"{BASE_URL}/guides/best-ai-text-to-speech-models/images/tts-model-selection.svg", f"{BASE_URL}/guides/best-ai-text-to-speech-models/images/tts-evaluation-pipeline.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/ai-model-benchmarks-explained/", "2026-12-08", f"{BASE_URL}/guides/ai-model-benchmarks-explained/images/intelligence-index-weights.svg", f"{BASE_URL}/guides/ai-model-benchmarks-explained/images/benchmark-scoring-metrics.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/best-embedding-models-for-rag/", "2026-10-15", f"{BASE_URL}/guides/best-embedding-models-for-rag/images/embedding-spaces-gemini-cohere.svg", f"{BASE_URL}/guides/best-embedding-models-for-rag/images/production-rag-pipeline.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/rag-vs-fine-tuning-vs-long-context/", "2026-10-17", f"{BASE_URL}/guides/rag-vs-fine-tuning-vs-long-context/images/rag-fine-tuning-long-context-architecture.svg", f"{BASE_URL}/guides/rag-vs-fine-tuning-vs-long-context/images/rag-vs-fine-tuning-decision-tree.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/llm-quantization-explained/", "2026-10-17", f"{BASE_URL}/guides/llm-quantization-explained/images/llm-quantization-4bit-vs-8bit-weights.svg", f"{BASE_URL}/guides/llm-quantization-explained/images/llm-vram-kv-cache-memory-budget.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/ai-agent-observability/", "2026-10-17", f"{BASE_URL}/guides/ai-agent-observability/images/ai-agent-observability-tracing-pipeline.svg", f"{BASE_URL}/guides/ai-agent-observability/images/ai-agent-production-incident-trace-waterfall.svg"),
        sitemap_entry(f"{BASE_URL}/guides/ai-agent-evaluation-checklist/", "2026-10-12"),
        sitemap_entry(f"{BASE_URL}/guides/ai-agent-cost/", "2026-10-10"),
        sitemap_entry(f"{BASE_URL}/ai-agent-cost/", "2026-10-09"),
        sitemap_entry(f"{BASE_URL}/research/microsoft-mai-dxo-ai-diagnosis-science/", "2026-11-02"),
        sitemap_entry(f"{BASE_URL}/research/ai-agent-hands-on-2026-11/", "2026-11-03"),
        sitemap_image_entry(f"{BASE_URL}/research/voice-agent-benchmark-analysis/", "2026-11-28", f"{BASE_URL}/guides/best-ai-voice-agent-platforms/images/voice-agent-latency.svg", f"{BASE_URL}/guides/best-ai-voice-agent-platforms/images/voice-agent-test-framework.svg"),
        sitemap_image_entry(f"{BASE_URL}/guides/best-ai-voice-agent-platforms/", "2026-11-28", f"{BASE_URL}/guides/best-ai-voice-agent-platforms/images/voice-agent-architecture.svg", f"{BASE_URL}/guides/best-ai-voice-agent-platforms/images/voice-agent-latency.svg", f"{BASE_URL}/guides/best-ai-voice-agent-platforms/images/voice-agent-cost.svg", f"{BASE_URL}/guides/best-ai-voice-agent-platforms/images/voice-agent-test-framework.svg"),
        sitemap_image_entry(f"{BASE_URL}/research/neuralese/", "2026-12-10", f"{BASE_URL}/research/neuralese/images/communication-channels.svg", f"{BASE_URL}/research/neuralese/images/benchmark-tradeoff.svg", f"{BASE_URL}/research/neuralese/images/risk-framework.svg"),
        sitemap_entry(f"{BASE_URL}/research/ai-agent-reliability/", "2026-10-01"),
        sitemap_entry(f"{BASE_URL}/research/ai-agent-recovery-benchmark/", "2026-12-18"),
        sitemap_entry(f"{BASE_URL}/research/ai-agent-memory/", "2026-10-01"),
        sitemap_entry(f"{BASE_URL}/research/ai-agent-payment-negotiation/", "2026-10-20"),
        sitemap_entry(f"{BASE_URL}/research/ai-coding-agent-architecture/", "2026-10-10"),
        sitemap_entry(f"{BASE_URL}/guides/claude-sonnet-github-copilot/", "2026-10-10"),
        sitemap_entry(f"{BASE_URL}/superintelligence/", "2026-10-01"),
        sitemap_entry(f"{BASE_URL}/compare/", generated_today),
        sitemap_entry(f"{BASE_URL}/evaluations/", MODEL_EVALUATION_CATALOG["source_verified"]),
        sitemap_entry(f"{BASE_URL}/evaluations/explorer/", MODEL_EVALUATION_CATALOG["source_verified"]),
        sitemap_entry(f"{BASE_URL}{REFERENCE_PATH}", intelligence_changed),
    ] + [
        sitemap_entry(
            f'{BASE_URL}/evaluations/{benchmark["benchmark_id"]}/',
            intelligence_changed if benchmark["benchmark_id"] == HISTORICAL_ID else MODEL_EVALUATION_CATALOG["source_verified"],
        )
        for benchmark in MODEL_EVALUATION_CATALOG["benchmarks"]
    ] + [
        sitemap_entry(f"{BASE_URL}/guides/best-ai-coding-tools/", "2026-09-25"),
        sitemap_entry(f"{BASE_URL}/guides/gpt-6-vs-claude/", "2026-09-25"),
        sitemap_entry(f"{BASE_URL}/guides/open-source-ai-models/", "2026-09-26"),
        sitemap_entry(f"{BASE_URL}/guides/best-ai-agents/", "2026-09-26"),
        sitemap_entry(f"{BASE_URL}/guides/ai-agent-security/", "2026-09-26"),
        sitemap_entry(f"{BASE_URL}/guides/github-copilot-alternatives/", "2026-09-26"),
        sitemap_image_entry(
            f"{BASE_URL}/guides/model-context-protocol-mcp/",
            "2026-10-05",
            f"{BASE_URL}/guides/model-context-protocol-mcp/images/mcp-architecture-map.svg"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/github-copilot-memory/",
            "2026-10-05",
            f"{BASE_URL}/guides/github-copilot-memory/images/github-copilot-memory-map.svg"
        ),
        sitemap_entry(f"{BASE_URL}/guides/prompt-injection/", "2026-09-26"),
        sitemap_entry(f"{BASE_URL}/guides/ai-super-agents/", "2026-09-26"),
        sitemap_entry(f"{BASE_URL}/guides/how-to-build-ai-super-agent/", "2026-09-28"),
        sitemap_image_entry(
            f"{BASE_URL}/guides/ai-agent-discovery/",
            "2026-10-03",
            f"{BASE_URL}/guides/ai-agent-discovery/images/ai-agent-discovery-routing-map.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/ai-agent-authorization/",
            "2026-10-03",
            f"{BASE_URL}/guides/ai-agent-authorization/images/ai-agent-authority-chain.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/ai-negotiation-agents/",
            "2026-10-02",
            f"{BASE_URL}/guides/ai-negotiation-agents/images/ai-negotiation-agents-autonomous-bargaining.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/ai-agent-collusion-secret-communication/",
            "2026-10-01",
            f"{BASE_URL}/guides/ai-agent-collusion-secret-communication/images/ai-agent-secret-collusion-steganography.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/can-ai-replicate-itself/",
            "2026-10-01",
            f"{BASE_URL}/guides/can-ai-replicate-itself/images/ai-self-replication-model-escape-map.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/ai-shutdown-resistance/",
            "2026-09-30",
            f"{BASE_URL}/guides/ai-shutdown-resistance/images/ai-shutdown-resistance-instrumental-convergence.webp"
        ),
        sitemap_entry(
            f"{BASE_URL}/guides/ai-deception-alignment-faking/",
            "2026-09-30"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/can-ai-become-conscious/",
            "2026-09-30",
            f"{BASE_URL}/guides/can-ai-become-conscious/images/ai-consciousness-evidence-ladder.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/what-is-agentic-ai/",
            "2026-09-30",
            f"{BASE_URL}/guides/what-is-agentic-ai/images/how-agentic-ai-works.webp",
            f"{BASE_URL}/guides/what-is-agentic-ai/images/agentic-ai-vs-chatbot-generative-ai.webp"
        ),
        sitemap_image_entry(
            f"{BASE_URL}/guides/will-ai-take-over-the-world/",
            "2026-09-29",
            f"{BASE_URL}/guides/will-ai-take-over-the-world/images/ai-takeover-capability-stack.webp",
            f"{BASE_URL}/guides/will-ai-take-over-the-world/images/digital-ai-takeover-vs-robots.webp",
            f"{BASE_URL}/guides/will-ai-take-over-the-world/images/current-ai-vs-takeover-requirements.webp",
            f"{BASE_URL}/guides/will-ai-take-over-the-world/images/ai-takeover-realistic-timeline.webp"
        ),
    ]

    for comparison in comparison_registry_rows():
        rows.append(sitemap_entry(
            f'{BASE_URL}/compare/{comparison["slug"]}/',
            MODEL_COMPARISON_CATALOG["source_verified"],
        ))

    for item in items:
        if not (signal_indexable(item) if signal_indexable is not None
                else item.get("seo_eligible", seo_signal_eligible(item))):
            continue
        modified = parse_date(item.get("modified_at", "")) or parse_date(item["published"])
        rows.append(sitemap_entry(item["signal_url"], modified.date().isoformat()))

    for slug, (_topic, matched) in topic_groups(items).items():
        if topic_page_indexable(matched):
            rows.append(sitemap_entry(f"{BASE_URL}/topics/{slug}/", lastmod(matched)))

    rows.append(sitemap_entry(f"{BASE_URL}/providers/", MODEL_PRICING_CATALOG["source_verified"]))
    for provider in sorted({model["provider"] for model in MODEL_PRICING_CATALOG["models"]}):
        provider_models = [model for model in MODEL_PRICING_CATALOG["models"] if model["provider"] == provider]
        provider_verified = max(model["provenance"]["verified_at"] for model in provider_models)
        rows.append(sitemap_entry(
            f"{BASE_URL}/providers/{provider_slug(provider)}/",
            provider_verified,
        ))

    for model in MODEL_PRICING_CATALOG["models"]:
        if model.get("page_template") not in {"catalog-reference", "editorial-reference"}:
            continue
        rows.append(sitemap_entry(
            BASE_URL + model["sxf_url"],
            model["provenance"]["verified_at"],
        ))

    for name, matched in model_groups(items).items():
        if catalog_owns_model_route(name):
            continue
        if model_page_indexable(name, matched):
            rows.append(sitemap_entry(f"{BASE_URL}/models/{slugify(name)}/", lastmod(matched)))

    # Guide URLs are discovered from self-canonical, indexable HTML so new
    # articles cannot be forgotten when the handwritten guide list grows.
    release_page = SITEMAP.parent / "models" / "latest" / "index.html"
    if release_page.is_file():
        release_html = release_page.read_text(encoding="utf-8")
        meta = GuideHeadParser()
        meta.feed(release_html.split("</head>", 1)[0])
        expected = f"{BASE_URL}/models/latest/"
        if meta.canonical != expected or any("noindex" in value for value in meta.robots):
            raise ValueError("Manual release tracker must be indexable and self-canonical")
        release_date = re.search(r'<time id="release-updated" datetime="(\d{4}-\d{2}-\d{2})"', release_html)
        if not release_date:
            raise ValueError("Manual release tracker needs a dated editorial update")
        rows.append(sitemap_entry(expected, release_date.group(1)))
    append_missing_guide_rows(rows, SITEMAP.parent, BASE_URL, generated_today)
    # Standalone SXF research publication, separate from the case-studies library.
    financial_benchmark = SITEMAP.parent / "research/claude-sonnet-5-6-vs-5-5-benchmark/index.html"
    if financial_benchmark.is_file():
        metadata = GuideHeadParser()
        metadata.feed(financial_benchmark.read_text(encoding="utf-8").split("</head>", 1)[0])
        expected = BASE_URL + "/research/claude-sonnet-5-6-vs-5-5-benchmark/"
        if metadata.canonical != expected or any("noindex" in value for value in metadata.robots):
            raise ValueError("SXF financial benchmark must be indexable and self-canonical")
        rows.append(sitemap_image_entry(expected, "2026-12-22", BASE_URL + "/research/claude-sonnet-5-6-vs-5-5-benchmark/assets/extension-summary.webp", BASE_URL + "/research/claude-sonnet-5-6-vs-5-5-benchmark/assets/study-social.webp"))
    append_indexable_brief_issue_rows(rows, SITEMAP.parent, BASE_URL, generated_today)

    from research_case_studies import sitemap_routes
    existing = {match.group(1) for row in rows if (match := re.search(r"<loc>([^<]+)</loc>", row))}
    for route, revised, image in sitemap_routes(SITEMAP.parent):
        url = BASE_URL + route
        if url in existing:
            continue
        if image and image.startswith("/"):
            rows.append(sitemap_image_entry(url, revised, BASE_URL + image))
        else:
            rows.append(sitemap_entry(url, revised))

    from sitemap_lastmod import synchronize_lastmod
    rows = synchronize_lastmod(rows, SITEMAP, BASE_URL)

    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n' + "\n".join(rows) + "\n</urlset>\n"
    SITEMAP.write_text(xml, encoding="utf-8")
