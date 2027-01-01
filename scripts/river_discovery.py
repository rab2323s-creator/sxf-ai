"""Preserve discovery for the owner-approved River-1-Base news analysis."""
from pathlib import Path

SLUG = "river-1-base-266-trillion-parameter-model"
ROUTE = f"/signals/{SLUG}/"
COVER = "/assets/images/river-1-base-266-trillion-parameter-ai-model.webp"
SPOTLIGHT = (
    '<section class="shell signals-snapshot" aria-label="River-1-Base model analysis">'
    '<div class="intel-section-head"><div><p class="eyebrow">AI MODELS / NEWS ANALYSIS · JANUARY 1, 2027</p>'
    '<h2>River-1-Base: The 2.66 Trillion-Parameter AI Model Challenging DeepSeek</h2>'
    '<p>Explore the sparse architecture, reported benchmarks, estimated training cost, '
    'million-token context, license and download requirements.</p></div>'
    f'<a href="{ROUTE}">Read the analysis →</a></div></section>'
)


def apply_river_discovery(root: Path) -> None:
    """Restore the backlink after every automated Signals index rebuild."""
    if not (root / "signals" / SLUG / "index.html").is_file():
        return
    index = root / "signals/index.html"
    if index.is_file():
        page = index.read_text(encoding="utf-8")
        if f'href="{ROUTE}"' not in page:
            anchor = '<section class="shell signals-snapshot"'
            if anchor not in page:
                raise ValueError("Missing Signals spotlight insertion point")
            index.write_text(page.replace(anchor, SPOTLIGHT + anchor, 1), encoding="utf-8")
