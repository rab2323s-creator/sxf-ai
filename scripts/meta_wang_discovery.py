"""Keep the owner-approved Meta AI leaked-audio analysis discoverable."""
from pathlib import Path

SLUG = "meta-ai-chief-alexandr-wang-leaked-audio-ai-economy"
ROUTE = f"/signals/{SLUG}/"
COVER = "/assets/images/news/meta-ai-alexandr-wang-leaked-audio-ai-economy.webp"
RELATED_GENERATED_PAGES = ("topics/ai-agents/index.html",)
RELATED_AUTHORED_PAGES = (
    "research/ai-agent-reliability/index.html",
    "research/organizational-agi/index.html",
    "ai-agent-cost/index.html",
)

SPOTLIGHT = (
    '<section class="shell signals-snapshot" aria-label="Alexandr Wang leaked audio analysis">'
    '<div class="intel-section-head"><div><p class="eyebrow">AI ECONOMY / NEWS ANALYSIS · DECEMBER 30, 2026</p>'
    '<h2>Meta AI Chief Alexandr Wang: Leaked Audio and the Future AI Economy</h2>'
    '<p>What Wang reportedly said about AI building businesses and making money, '
    'his apology, and the implications for AI agents, entrepreneurs and economic power.</p></div>'
    f'<a href="{ROUTE}">Read the analysis →</a></div></section>'
)
CONTEXT_LINK = (
    '<section class="signal-deep-dive shell" aria-label="Related AI economy news analysis">'
    '<div class="intel-section-head"><div><p class="eyebrow">RELATED SXF COVERAGE</p>'
    '<h2>Meta AI chief Alexandr Wang on AI, business and economic power</h2></div></div>'
    '<p>Read SXF’s news analysis of the reported leaked remarks, his apology, '
    'and the distinction between automating business tasks and operating a reliable business. '
    f'<a href="{ROUTE}">Explore the AI economy analysis →</a></p></section>'
)


def apply_meta_wang_discovery(root: Path) -> None:
    """Restore the spotlight and links on generated pages without rewriting authored HTML."""
    if not (root / "signals" / SLUG / "index.html").is_file():
        return
    index = root / "signals/index.html"
    if index.is_file():
        page = index.read_text(encoding="utf-8")
        if ROUTE not in page:
            anchor = '<section class="shell signals-snapshot"'
            if anchor not in page:
                raise ValueError("Missing Signals spotlight insertion point")
            index.write_text(page.replace(anchor, SPOTLIGHT + anchor, 1), encoding="utf-8")
    for route in RELATED_GENERATED_PAGES:
        target = root / route
        if not target.is_file():
            continue
        page = target.read_text(encoding="utf-8")
        if ROUTE not in page:
            if "</main>" not in page:
                raise ValueError(f"Missing contextual link insertion point: {route}")
            target.write_text(page.replace("</main>", CONTEXT_LINK + "</main>", 1), encoding="utf-8")
