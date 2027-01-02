"""Keep the owner-approved Banyan report discoverable after news rebuilds."""
from pathlib import Path

ROUTE = '/signals/hugging-face-banyan-agentic-resource-discovery/'
SPOTLIGHT = ('<section class="shell signals-snapshot" aria-label="Banyan data discovery analysis">'
             '<div class="intel-section-head"><div><p class="eyebrow">AI AGENTS / NEWS ANALYSIS · JANUARY 2, 2027</p>'
             '<h2>Hugging Face Banyan and Agentic Resource Discovery 1.0</h2>'
             '<p>How agents find public data, what the reported tests show and what teams must verify.</p></div>'
             f'<a href="{ROUTE}">Read the analysis →</a></div></section>')
RELATED = {
    'github-copilot-mcp-apps': 'See how Banyan uses MCP to help agents discover data sources.',
    'hugging-face-openrouter-inference-routing-guide': 'Explore Hugging Face Banyan’s approach to discovering source data for agents.',
    'custom-skills-agents-and-mcp-servers-in-usage-metrics-api-be8869e': 'Read how ARD and Banyan connect agent discovery with data catalogs.',
    'amazon-ai-shopping-agent': 'For another agent workflow, see how Banyan helps discover public datasets.',
}

def apply_banyan_discovery(root: Path) -> None:
    if not (root / ROUTE.lstrip('/') / 'index.html').is_file():
        return
    index = root / 'signals/index.html'
    page = index.read_text(encoding='utf-8')
    if f'href="{ROUTE}"' not in page:
        anchor = '<section class="shell signals-snapshot"'
        if anchor not in page:
            raise ValueError('Missing Signals spotlight insertion point')
        index.write_text(page.replace(anchor, SPOTLIGHT + anchor, 1), encoding='utf-8')
    for slug, text in RELATED.items():
        path = root / 'signals' / slug / 'index.html'
        page = path.read_text(encoding='utf-8')
        if f'href="{ROUTE}"' not in page:
            link = f'<p class="shell"><a href="{ROUTE}">{text}</a></p>'
            if '</main>' not in page:
                raise ValueError(f'Missing main element: {path}')
            path.write_text(page.replace('</main>', link + '</main>', 1), encoding='utf-8')
