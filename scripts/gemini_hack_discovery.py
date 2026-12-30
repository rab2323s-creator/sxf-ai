"""Durable discovery links for the independently authored Gemini 4 breach analysis."""
from pathlib import Path

SLUG = "google-gemini-4-hack"
ROUTE = f"/signals/{SLUG}/"
RELATED_GENERATED_PAGES = (
    "topics/ai-security/index.html",
    "topics/google-ai/index.html",
    "signals/gemini-4-hydrogen-github-copilot-availability/index.html",
    "signals/gemini-4-carbon-github-copilot-availability/index.html",
)

SPOTLIGHT = (
    '<section class="shell signals-snapshot" aria-label="Google Gemini 4 hack analysis">'
    '<div class="intel-section-head"><div><p class="eyebrow">AI SECURITY / NEWS ANALYSIS · DECEMBER 30, 2026</p>'
    '<h2>Google Gemini 4 Hack: Stolen Code vs. Model Weights</h2>'
    '<p>What Google confirmed, three possible breach scenarios, the unanswered attribution question '
    'and the implications for frontier AI lab security.</p></div>'
    f'<a href="{ROUTE}">Read the analysis →</a></div></section>'
)
CONTEXT_LINK = (
    '<section class="signal-deep-dive shell" aria-label="Related Gemini 4 security analysis">'
    '<div class="intel-section-head"><div><p class="eyebrow">RELATED SXF COVERAGE</p>'
    '<h2>Google Gemini 4 hack: code theft and model security</h2></div></div>'
    '<p>Understand the difference between stolen code and trained model weights, '
    'the three possible theft scenarios and their implications for AI labs. '
    f'<a href="{ROUTE}">Read the Gemini 4 security analysis →</a></p></section>'
)


def apply_gemini_hack_discovery(root: Path) -> None:
    """Reinsert contextual links after each feed render; never rewrite the article."""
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
