"""Render the published SXF / AI Research catalog into the static site."""
from __future__ import annotations

import argparse
import json
import re
from collections.abc import Iterable
from datetime import date
from hashlib import sha256
from html import escape
from pathlib import Path
from typing import NotRequired, TypedDict, cast
from urllib.parse import urlsplit

from html_shell import page_footer, page_head, page_header
from sitemap_lastmod import berlin_day

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://sxf.si"
HUB = "/research/case-studies/"
TITLE = "AI Case Studies, Agentic AI & Technical Research | SXF / AI"
HEADING = "AI Case Studies & Independent Technical Research"
DESCRIPTION = "Explore independent AI case studies, agentic AI systems, technical evaluations, AI architecture, benchmarks and real-world research from SXF / AI."
HERO_ALT = "An axonometric wireframe of interlocking computational layers in muted green"
SOCIAL = "/assets/og/sxf-research-social.webp"
LAUNCH_DATE = "2026-12-01"
PAGE_SIZE = 12
PUBLISH_TYPES = {
    "Technical Case Study", "Original Research", "Technical Evaluation",
    "Architecture Analysis", "Editorial Analysis", "Comparative Study", "Research Interview", "Benchmark Report", "Evidence Note",
    "Conceptual Research",
}
# Categories are sections of the hub and do not have separate indexable URLs.
CATEGORIES = {
    "agents": ("Agentic AI", "AI Agents & Agentic AI Case Studies",
        "Autonomous workflows, agent orchestration, memory, reliability and tool use.",
        (("/guides/what-is-agentic-ai/", "How agentic AI works"),
         ("/research/ai-agent-memory/", "AI agent memory"),
         ("/research/ai-agent-reliability/", "AI agent reliability metrics"),
         ("/guides/ai-agent-frameworks-comparison/", "AI agent frameworks compared"))),
    "benchmarks": ("Benchmarks", "AI Models, Performance & Benchmarks",
        "Model evaluation, repeatable measurements and the conditions behind a performance result.",
        (("/evaluations/", "AI model benchmarks and evaluation evidence"),
         ("/compare/", "Compare AI models"),
         ("/models/pricing/", "AI model API pricing"))),
    "architecture": ("System Architecture", "AI Infrastructure & System Architecture",
        "Systems design, developer platforms, APIs and the interfaces that connect models to tools.",
        (("/guides/model-context-protocol-mcp/", "Model Context Protocol architecture"),
         ("/guides/llm-gateway/", "LLM gateways and production infrastructure"))),
    "applications": ("Real-World Applications", "Real-World AI Applications & Evaluations",
        "Hands-on investigations of products, platforms and practical implementations.",
        (("/guides/ai-agent-evaluation-checklist/", "AI agent evaluation checklist"),
         ("/guides/best-ai-agents/", "AI agent comparison guide"))),
    "interviews": ("Research Interviews", "AI Industry Research & Expert Interviews",
        "Original technical conversations with founders, engineers and researchers.", ()),
}
HEADERS_MARKER = "# SXF research PDF canonical headers"
INDEXABLE_RESEARCH_PDFS = {
    "/research/case-studies/enterprise-ai-agents/assets/enterprise-ai-agents-research.pdf",
    "/research/case-studies/enterprise-ai-agents/assets/enterprise-ai-agents-editorial-analysis.pdf",
    "/research/case-studies/enterprise-ai-agents/assets/enterprise-ai-agents-evidence-note.pdf",
    "/research/case-studies/emagi-digital-employees/assets/emagi-digital-employees-research.pdf",
    "/research/case-studies/emagi-digital-employees/assets/emagi-editorial-analysis.pdf",
    "/research/case-studies/emagi-digital-employees/assets/emagi-founder-interview.pdf",
    "/research/case-studies/emagi-digital-employees/assets/emagi-evidence-note.pdf",
    "/research/case-studies/hermoso-agentic-marketing/assets/hermoso-agentic-marketing-research.pdf",
    "/research/case-studies/strawberry-photon/assets/strawberry-photon-research.pdf",
    "/research/case-studies/strawberry-photon/assets/strawberry-photon-technical-interview.pdf",
    "/research/case-studies/strawberry-photon/assets/strawberry-photon-editorial-analysis.pdf",
    "/research/case-studies/strawberry-photon/assets/strawberry-photon-evidence-note.pdf",
}


class Link(TypedDict):
    label: str
    href: str


class Author(TypedDict):
    name: str
    type: str
    url: NotRequired[str]
    sameAs: NotRequired[list[str]]


class Artwork(TypedDict):
    src: str
    alt: str
    width: int
    height: int
    caption: NotRequired[str]


class Section(TypedDict):
    heading: str
    paragraphs: list[str]
    table: NotRequired[dict[str, list]]


class Revision(TypedDict):
    date: str
    note: str


class Publication(TypedDict):
    id: str
    slug: str
    status: str
    title: str
    subtitle: NotRequired[str]
    breadcrumb: NotRequired[str]
    abstract: str
    type: str
    category: str
    secondary_categories: list[str]
    tags: list[str]
    authors: list[Author]
    published: str
    revised: str
    cover: NotRequired[Artwork]
    card_cover: NotRequired[Artwork]
    social: NotRequired[Artwork]
    seo_title: str
    description: str
    canonical: str
    methodology: str
    primary_sources: list[Link]
    disclosures: list[str]
    limitations: NotRequired[list[str]]
    revisions: NotRequired[list[Revision]]
    reading_minutes: NotRequired[int]
    related: list[str]
    featured: NotRequired[int]
    full_paper: NotRequired[str]
    method_url: NotRequired[str]
    pdf: NotRequired[str]
    interviews: NotRequired[list[Link]]
    evidence: NotRequired[list[Link]]
    schema_type: NotRequired[str]
    layout: NotRequired[str]
    parent: NotRequired[str]
    respondent: NotRequired[str]
    research_period: NotRequired[str]


def absolute(url: str) -> str:
    return BASE + url if url.startswith("/") else url


def safe_href(href: str) -> bool:
    if re.search(r'[\s\\<>"\x00-\x1f]', href):
        return False
    url = urlsplit(href)
    if href.startswith("/") and not href.startswith("//"):
        return not url.query and all(part not in {".", ".."} for part in url.path.split("/"))
    return url.scheme == "https" and bool(url.hostname) and url.username is None


def pdf_directory(pub: Publication) -> str:
    """Companion editions share the study's download directory."""
    return (HUB + pub["parent"] + "/" if "parent" in pub else pub["canonical"]) + "assets/"


def load_catalog(root: Path) -> list[Publication]:
    rows = json.loads((root / "scripts/research_catalog.json").read_text(encoding="utf-8"))
    seen_ids: set[str] = set()
    seen_slugs: set[str] = set()
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    seen_descriptions: set[str] = set()
    managed_links: set[str] = set()
    parents: set[str] = set()
    published: list[Publication] = []
    for row in rows:
        slug = row["slug"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug == "page":
            raise ValueError(f"Invalid research slug: {slug}")
        if row["id"] in seen_ids or slug in seen_slugs:
            raise ValueError(f"Duplicate publication ID or slug: {slug}")
        seen_ids.add(row["id"])
        seen_slugs.add(slug)
        if row["status"] in {"draft", "archived"}:
            continue
        if row["status"] != "published":
            raise ValueError(f"Invalid research publication status: {slug}")
        pub = cast(Publication, row)
        dates = [pub["published"], pub["revised"]]
        if (any(date.fromisoformat(d).isoformat() != d for d in dates)
                or not dates[0] <= dates[1] <= berlin_day()):
            raise ValueError(f"Invalid publication or revision date: {slug}")
        categories = [pub["category"], *pub["secondary_categories"]]
        if (not set(categories) <= CATEGORIES.keys() or len(categories) != len(set(categories))
                or pub["type"] not in PUBLISH_TYPES):
            raise ValueError(f"Invalid type or category: {slug}")
        canonical = pub["canonical"]
        parent = pub.get("parent")
        if parent:
            if (not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", parent)
                    or not slug.startswith(parent + "-") or pub.get("layout") != "monograph"
                    or canonical != f"{HUB}{parent}/{slug.removeprefix(parent + '-')}/"):
                raise ValueError(f"Invalid companion publication URL: {slug}")
            parents.add(f"{HUB}{parent}/")
        elif canonical not in {f"/research/{slug}/", f"{HUB}{slug}/"}:
            raise ValueError(f"Invalid publication URL: {slug}")
        if canonical in seen_urls or pub["seo_title"] in seen_titles or pub["description"] in seen_descriptions:
            raise ValueError(f"Duplicate research canonical, SEO title or meta description: {slug}")
        seen_urls.add(canonical)
        seen_titles.add(pub["seo_title"])
        seen_descriptions.add(pub["description"])
        if any(not pub[key].strip() for key in ("title", "abstract", "seo_title", "description", "methodology")):
            raise ValueError(f"Missing publication copy: {slug}")
        if not pub["authors"] or any(a["type"] not in {"Person", "Organization"} or not a["name"].strip() for a in pub["authors"]):
            raise ValueError(f"Invalid authorship: {slug}")
        revisions = pub.get("revisions", [])
        is_native = canonical.startswith(HUB)
        if is_native:
            if pub.get("layout") not in {None, "monograph"} or (pub.get("layout") == "monograph" and not pub.get("social")):
                raise ValueError(f"Invalid native publication layout or social image: {slug}")
            if (not pub.get("primary_sources") or not pub.get("limitations")
                    or not pub.get("disclosures") or not (pub.get("social") or pub.get("cover"))):
                raise ValueError(f"Native publications require a paper, sources, limitations, disclosures and an image: {slug}")
            if pub.get("schema_type", "Article") not in {"Article", "ScholarlyArticle"}:
                raise ValueError(f"Invalid research schema type: {slug}")
            if dates[0] != dates[1] and (not revisions or max(r["date"] for r in revisions) != dates[1]):
                raise ValueError(f"Revised papers require a matching revision history: {slug}")
        else:
            from sitemap_generation import GuideHeadParser
            page = root / canonical.lstrip("/") / "index.html"
            metadata = GuideHeadParser()
            metadata.feed(page.read_text(encoding="utf-8").split("</head>", 1)[0])
            if metadata.canonical != absolute(canonical) or any("noindex" in rule for rule in metadata.robots):
                raise ValueError(f"Legacy research must be indexable and self-canonical: {canonical}")
        if any(not dates[0] < r["date"] <= dates[1] or not r["note"].strip() for r in revisions):
            raise ValueError(f"Invalid revision history: {slug}")
        if pub.get("featured", 0) < 0 or pub.get("reading_minutes", 1) < 1:
            raise ValueError(f"Invalid featured rank or reading time: {slug}")
        if pub.get("featured") and not pub.get("cover"):
            raise ValueError(f"Featured publication requires cover artwork: {slug}")
        links = [link["href"] for field in ("primary_sources", "interviews", "evidence") for link in pub.get(field, [])]
        links.extend(href for href in (pub.get("method_url"), pub.get("full_paper"), pub.get("pdf")) if href)
        links.extend(a["url"] for a in pub["authors"] if "url" in a)
        links.extend(url for a in pub["authors"] for url in a.get("sameAs", []))
        for artwork in (pub.get("cover"), pub.get("social"), pub.get("card_cover")):
            if artwork:
                if not artwork["alt"].strip() or min(artwork["width"], artwork["height"]) < 1:
                    raise ValueError(f"Invalid artwork metadata: {slug}")
                links.append(artwork["src"])
        if any(not safe_href(href) for href in links):
            raise ValueError(f"Invalid research link: {slug}")
        for href in links:
            if absolute(href).startswith(BASE + HUB):
                target = urlsplit(absolute(href)).path
                if (target != HUB and "/assets/" not in target
                        and not re.fullmatch(rf"{HUB}page/[1-9][0-9]*/", target)):
                    managed_links.add(target)
        if "pdf" in pub:
            pdf = pub["pdf"]
            parsed = urlsplit(pdf)
            if (not parsed.path.endswith(".pdf") or parsed.query or parsed.fragment
                    or (is_native and absolute(pdf).startswith(BASE + "/") and not pdf.startswith(pdf_directory(pub)))):
                raise ValueError(f"Invalid PDF address: {slug}")
        published.append(pub)
    if missing := (managed_links | parents) - seen_urls:
        raise ValueError(f"Unpublished research targets in visible links: {', '.join(sorted(missing))}")
    records = {pub["id"]: pub for pub in published}
    for pub in published:
        if "parent" in pub and (pub["parent"] not in records or
                records[pub["parent"]]["canonical"] != f'{HUB}{pub["parent"]}/'):
            raise ValueError(f"Invalid companion parent: {pub['slug']}")
        if set(pub["related"]) - seen_ids or pub["id"] in pub["related"]:
            raise ValueError(f"Invalid related research: {pub['slug']}")
    return sorted(published, key=lambda pub: (pub["published"], pub["id"]), reverse=True)


def page_path(number: int) -> str:
    return HUB if number == 1 else f"{HUB}page/{number}/"


def library_pages(publications: list[Publication]) -> list[list[Publication]]:
    return [publications[i:i + PAGE_SIZE] for i in range(0, len(publications), PAGE_SIZE)] or [[]]


def sitemap_routes(root: Path) -> Iterable[tuple[str, str, str | None]]:
    publications = load_catalog(root)
    for number, page in enumerate(library_pages(publications), 1):
        day = max([LAUNCH_DATE, *(p["revised"] for p in (publications if number == 1 else page))])
        yield page_path(number), day, SOCIAL if number == 1 else None
    for pub in publications:
        art = pub.get("social") or pub.get("cover")
        yield pub["canonical"], pub["revised"], art["src"] if art else None


def html_link(href: str, label: str, css: str = "") -> str:
    attr = f' class="{css}"' if css else ""
    return f'<a{attr} href="{escape(href, quote=True)}">{escape(label)}</a>'


def artwork_html(art: Artwork) -> str:
    return (f'<img src="{escape(art["src"])}" alt="{escape(art["alt"])}" '
            f'width="{art["width"]}" height="{art["height"]}" loading="lazy" decoding="async">')


def date_html(value: str) -> str:
    day = date.fromisoformat(value)
    return f'<time datetime="{value}">{day:%b} {day.day}, {day.year}</time>'


def breadcrumbs(path: str, label: str, parent: tuple[str, str] | None = None) -> tuple[str, dict]:
    crumbs = [("/", "SXF / AI"), ("/research/", "Research"), (HUB, "Case Studies")]
    if parent:
        crumbs.append(parent)
    if path != HUB:
        crumbs.append((path, label))
    html = '<nav class="case-crumbs" aria-label="Breadcrumb"><ol>' + "".join(
        f'<li>{html_link(href, name)}</li>' for href, name in crumbs[:-1]
    ) + f'<li aria-current="page">{escape(crumbs[-1][1])}</li></ol></nav>'
    schema = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": position, "name": name, "item": absolute(href)}
        for position, (href, name) in enumerate(crumbs, 1)
    ]}
    return html, schema


def asset_url(path: str) -> str:
    version = sha256((ROOT / path.lstrip("/")).read_bytes()).hexdigest()[:10]
    return f"{path}?v={version}"


def document(title: str, description: str, path: str, graph: list[dict], main: str,
             *, social: Artwork, article: bool = False, search: bool = False,
             monograph: Publication | None = None) -> str:
    canonical = absolute(path)
    schema = {"@context": "https://schema.org", "@graph": graph}
    head = page_head(title, description, canonical, schema,
                     page_type="article" if article else "website",
                     social_image=(absolute(social["src"]), social["alt"], social["width"], social["height"]),
                     intelligence_css=False)
    stylesheet = asset_url("/assets/research/case-studies.css")
    head = head.replace("</head>", f'<link rel="stylesheet" href="{stylesheet}">\n</head>')
    script = f'<script src="{asset_url("/assets/research/library.js")}" defer></script>' if search else ''
    if monograph:
        byline = escape(" & ".join(author["name"] for author in monograph["authors"]), quote=True)
        dates = "".join(f'<meta property="article:{key}_time" content="{monograph[field]}">\n'
                        for key, field in (("published", "published"), ("modified", "revised")))
        head = head.replace("</head>", f'<meta name="author" content="{byline}">\n{dates}'
                            f'<link rel="stylesheet" href="{asset_url("/assets/research/monograph.css")}">\n</head>')
        script = f'<script src="{asset_url("/assets/research/monograph.js")}" defer></script>'
    html = f'''<!doctype html>
<html lang="en">{head}
<body class="case-studies">
<a class="skip-link" href="#case-main">Skip to research content</a>
{page_header("research")}
<main id="case-main" class="shell case-shell" tabindex="-1">
{main}
</main>
{page_footer(contact_aria_label=None)}
{script}</body>
</html>
'''
    return '\n'.join(line.rstrip() for line in html.splitlines()) + '\n'


def author_links(pub: Publication) -> str:
    return " &amp; ".join(html_link(a["url"], a["name"]) if "url" in a else escape(a["name"])
                          for a in pub["authors"])


def research_byline(pub: Publication) -> str:
    return f'<p class="case-meta case-byline">{author_links(pub)}</p>' if pub.get("layout") == "monograph" else ""


def publication_meta(pub: Publication, *, expanded: bool = False) -> str:
    date_display = date_html(pub["published"])
    if not expanded:
        return f'<p class="case-meta"><span>{escape(pub["type"])}</span>{date_display}</p>'
    authors = author_links(pub)
    read_time = f'<span>{pub["reading_minutes"]} min read</span>' if "reading_minutes" in pub else ""
    modified = f'<span>Revised {date_html(pub["revised"])}</span>' if pub["revised"] != pub["published"] else ""
    return f'<p class="case-meta"><span>{authors}</span>{date_display}{modified}{read_time}</p>'


def link_list(links: Iterable[Link], css: str = "") -> str:
    return f'<ul class="case-links {css}">' + "".join(
        f'<li>{html_link(link["href"], link["label"])}</li>' for link in links
    ) + '</ul>'


def featured_html(pub: Publication, catalog: dict[str, Publication]) -> str:
    links: list[Link] = []
    for field, label in (("method_url", "Research methodology"), ("full_paper", "Full research paper"), ("pdf", "Download PDF")):
        if field in pub:
            links.append({"href": pub[field], "label": label})
    links.extend(pub.get("evidence", []))
    links.extend(pub.get("interviews", []))
    cover = pub.get("cover")
    if cover is None:
        raise ValueError(f'Featured publication is missing its cover: {pub["slug"]}')
    related: list[Link] = [{"href": catalog[key]["canonical"], "label": catalog[key]["title"]}
                          for key in pub["related"] if key in catalog]
    details = ''
    if related:
        details = f'<details class="case-related"><summary>Related research</summary>{link_list(related)}</details>'
    return f'''<article class="case-feature">
  <div class="case-feature-art">{artwork_html(cover)}</div>
  <div class="case-feature-copy">
    <p class="case-kicker">{escape(pub["type"])} <span aria-hidden="true">/</span> {escape(CATEGORIES[pub["category"]][0])}</p>
    <h3>{html_link(pub["canonical"], pub["title"])}</h3>
    {publication_meta(pub, expanded=True)}
    <p class="case-abstract">{escape(pub["abstract"])}</p>
    <p class="case-feature-method">{escape(pub["methodology"])}</p>
    {html_link(pub["canonical"], "Read the study", "case-text-action")}
    {link_list(links, "case-feature-links") if links else ""}
    {details}
  </div>
</article>'''


def card_art(pub: Publication) -> Artwork | None:
    return pub.get("card_cover") or pub.get("cover")


def publication_card(pub: Publication) -> str:
    artwork = card_art(pub)
    return f'''<li class="case-card" data-area="{pub["category"]}">
  <article>
    <div class="case-card-art">{artwork_html(artwork) if artwork else ""}</div>
    <div class="case-card-copy">
      <p class="case-card-label">{escape(CATEGORIES[pub["category"]][0])}</p>
      <h3>{html_link(pub["canonical"], pub["title"])}</h3>
      <p class="case-abstract">{escape(pub["abstract"])}</p>
      {publication_meta(pub)}
      {research_byline(pub)}
    </div>
  </article>
</li>'''


def pagination(number: int, total: int) -> str:
    if total < 2:
        return ""
    previous = html_link(page_path(number - 1) + "#latest", "Previous page") if number > 1 else ""
    next_page = html_link(page_path(number + 1) + "#latest", "Next page") if number < total else ""
    return (f'<nav class="case-pagination" aria-label="Publication pages">{previous}'
            f'<span>Page {number} of {total}</span>{next_page}</nav>')


def search_form(publications: list[Publication]) -> str:
    types = sorted({pub["type"] for pub in publications})
    type_options = "".join(f'<option>{escape(kind)}</option>' for kind in types)
    areas = [
        (key, values[0], sum(key in [pub["category"], *pub["secondary_categories"]] for pub in publications))
        for key, values in CATEGORIES.items()
    ]
    areas = [("", "All Research", len(publications)), *(area for area in areas if area[2])]
    options = "".join(
        f'<label class="case-filter"><input type="radio" name="category" value="{key}"'
        f'{"" if key else " checked"}><span>{escape(label)} <small data-count aria-hidden="true">{count}</small></span></label>'
        for key, label, count in areas
    )
    return f'''<form class="case-controls" id="case-search" role="search" aria-label="Research publications" hidden>
      <div class="case-search-row">
        <label class="case-query"><span class="case-visually-hidden">Search publications</span>
          <input name="query" type="search" placeholder="Search research, tools, or topics" autocomplete="off"></label>
        <label class="case-select"><span class="case-visually-hidden">Publication type</span>
          <select name="type"><option value="">All types</option>{type_options}</select></label>
        <label class="case-select"><span class="case-visually-hidden">Sort publications</span>
          <select name="sort"><option value="recent">Newest first</option><option value="oldest">Oldest first</option><option value="featured">Featured first</option></select></label>
      </div>
      <fieldset class="case-filters"><legend class="case-visually-hidden">Research area</legend>{options}</fieldset>
    </form>'''


def library_view_controls() -> str:
    return '''<div class="case-views" role="group" aria-label="Publication view" hidden>
      <button type="button" aria-pressed="true" data-view="grid">Grid</button>
      <button type="button" aria-pressed="false" data-view="list">List</button>
    </div>'''


def category_html(publications: list[Publication]) -> str:
    sections = []
    for key, (_, heading, description, resources) in CATEGORIES.items():
        if not any(key in [pub["category"], *pub["secondary_categories"]] for pub in publications):
            continue
        links: list[Link] = [{"href": href, "label": label} for href, label in resources]
        sections.append(f'''<section class="case-topic" id="{key}">
  <h2>{escape(heading)}</h2><p>{escape(description)}</p>
  {link_list(links, "case-topic-resources") if links else ""}
  <a class="case-topic-filter" data-case-topic="{key}" href="#latest">Browse {escape(CATEGORIES[key][0])} research</a>
</section>''')
    return '<div class="case-topics">' + "\n".join(sections) + '</div>' if sections else ""


METHODOLOGY = '''<section class="case-section case-method" id="methodology">
  <div class="case-section-heading"><h2>AI Research Methodology &amp; Testing Standards</h2>
  <p>We examine how AI systems are designed, how they behave in real workflows and what the available evidence supports.</p></div>
  <details class="case-method-details">
  <summary>How we test and report</summary>
  <div class="case-method-grid">
    <div><h3>Define the test</h3><p>We specify the question, workflow, system versions and success criteria. Hands-on evaluations record the relevant configurations, inputs and observed outcomes.</p></div>
    <div><h3>Verify the evidence</h3><p>We trace claims to primary documentation, papers and datasets. In architecture analysis, we distinguish documented system design from inferred implementation.</p></div>
    <div><h3>Report observed results</h3><p>We distinguish vendor claims from independent observations and document the test design, failure cases and limitations. Comparisons explain which conditions the results cover.</p></div>
    <div><h3>Disclose relationships and corrections</h3><p>We identify funding or complimentary access when applicable and date meaningful revisions. Send evidence or corrections to <a href="mailto:info@sxf.si">info@sxf.si</a>.</p></div>
  </div>
  <p class="case-method-reference">See <a href="/about/">SXF / AI’s editorial standards</a> and the <a href="/research/google-ai-mode-vs-chatgpt-search/full-study/#protocol">published AI search audit protocol</a>.</p>
  </details>
</section>
<section class="case-section case-partnership" id="collaborations">
  <div><h2>AI Research Partnerships &amp; Collaborations</h2></div>
  <div><p>SXF / AI welcomes research collaborations with teams building emerging AI technologies. Our work focuses on independent technical evaluation, real-world testing, engineering analysis, and evidence-based research that contributes to a deeper understanding of artificial intelligence.</p>
  <p>We welcome proposals from AI companies, engineering teams, infrastructure providers, research organizations, startups, independent researchers and product developers. SXF / AI retains editorial control over methods, findings and conclusions. Collaboration carries no guarantee of positive coverage, rankings or endorsement.</p>
  <a class="case-text-action" href="mailto:info@sxf.si">Contact SXF / AI Research at info@sxf.si</a></div>
</section>'''


def render_hub(publications: list[Publication], pages: list[list[Publication]], number: int) -> str:
    path = page_path(number)
    title = TITLE if number == 1 else f"AI Case Studies & Technical Research — Page {number} | SXF / AI"
    description = DESCRIPTION if number == 1 else f"Browse page {number} of SXF / AI’s chronological library of independent AI case studies, benchmarks and technical evaluations."
    heading = HEADING if number == 1 else f"AI Case Studies & Technical Research — Page {number}"
    crumb, breadcrumb_schema = breadcrumbs(path, f"Page {number}")
    page = pages[number - 1]
    record_map = {p["id"]: p for p in publications}
    featured = (sorted((p for p in publications if p.get("featured")), key=lambda p: p.get("featured", 0))
                if number == 1 else [])
    lead = ''
    if number == 1:
        primary_target = '#latest' if page else '#methodology'
        primary_label = 'Browse publications' if page else 'Read our methodology'
        hero_actions = html_link(primary_target, primary_label, "case-button")
        if page:
            hero_actions += html_link("#methodology", "Research methodology", "case-secondary-action")
        lead = f'''<header class="case-hero">
  <div class="case-hero-copy">
    <p class="case-kicker">SXF / AI — Independent Research</p>
    <h1>AI Case Studies &amp;<br class="case-desktop-break"> Independent Technical Research</h1>
    <p class="case-subtitle">Independent Research. Empirical Evidence. Technical Depth.</p>
    <p class="case-intro">Investigating the systems, architectures, and engineering decisions shaping artificial intelligence. SXF / AI combines hands-on evaluation, original analysis, technical documentation, primary-source verification, and direct conversations with the teams building emerging AI technologies.</p>
    <div class="case-hero-actions">{hero_actions}</div>
  </div>
  <div class="case-hero-art"><picture>
    <source media="(max-width: 700px)" srcset="/assets/research/research-architecture-small.webp">
    <img src="/assets/research/research-architecture.webp" width="1000" height="750" alt="{HERO_ALT}" fetchpriority="high" decoding="async">
  </picture></div>
</header>'''
    else:
        lead = f'<header class="case-page-heading"><h1>{escape(heading)}</h1>{html_link(HUB, "Back to the research hub", "case-text-action")}</header>'
    if featured:
        lead += f'''<section class="case-section case-featured" id="featured">
  <div class="case-section-heading case-featured-heading"><h2>Featured AI Research &amp; Case Studies</h2></div>
  {"".join(featured_html(p, record_map) for p in featured)}
</section>'''
    library = ''
    if page:
        featured_ids = {pub["id"] for pub in featured}
        cards = [pub for pub in page if pub["id"] not in featured_ids]
        count_suffix = f' · {len(featured)} featured above' if featured else ''
        count = f'{len(publications)} {"publication" if len(publications) == 1 else "publications"}{count_suffix}'
        index_data = ({"url": HUB + "publication-index.json"} if len(publications) > PAGE_SIZE
                      else {"records": search_index(publications)})
        payload = json.dumps(index_data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        library = f'''<section class="case-section case-library" id="latest" data-view="grid">
  <div class="case-section-heading"><h2 id="case-library-heading" tabindex="-1">Latest AI Case Studies &amp; Technical Evaluations</h2></div>
  {search_form(publications)}
  <div class="case-library-toolbar">
    <p class="case-results-status" id="case-results-status" role="status">{count}</p>
    {library_view_controls()}
  </div>
  <div id="case-static-library">
    <ol class="case-list">{"".join(publication_card(p) for p in cards)}</ol>
    {pagination(number, len(pages))}
  </div>
  <ol class="case-list" id="case-results" hidden></ol>
  <div class="case-empty" hidden><p>Try a different search or clear the current filters.</p>
    <button class="case-text-action" type="button" data-case-reset>Clear filters</button>
  </div>
  <button class="case-more" type="button" hidden>Show more results</button>
  <script type="application/json" id="case-publications" data-page-size="{PAGE_SIZE}">{payload}</script>
</section>'''
    tail = (category_html(publications) + '<div class="case-institution">' + METHODOLOGY + '</div>'
            if number == 1 else '')
    collection: dict = {"@type": "CollectionPage", "@id": absolute(path) + "#webpage",
                        "url": absolute(path), "name": heading, "description": description,
                        "inLanguage": "en", "isPartOf": {"@id": BASE + "/#website"},
                        "publisher": {"@type": "Organization", "name": "SXF / AI", "url": BASE + "/"}}
    graph = [collection, breadcrumb_schema]
    for anchor, name, items in (("latest", "Latest AI Case Studies & Technical Evaluations", page),
                                ("featured", "Featured AI Research & Case Studies", featured)):
        if items:
            if anchor == "latest":
                collection["mainEntity"] = {"@id": absolute(path) + "#latest"}
            graph.append({"@type": "ItemList", "@id": absolute(path) + "#" + anchor,
                          "name": name, "numberOfItems": len(items), "itemListElement": [
                {"@type": "ListItem", "position": i, "name": pub["title"], "url": absolute(pub["canonical"])}
                for i, pub in enumerate(items, 1)
            ]})
    return document(title, description, path, graph, crumb + lead + library + tail,
                    social={"src": SOCIAL, "alt": "SXF / AI Research, with an architectural wireframe", "width": 1200, "height": 630},
                    search=bool(page))


def load_manuscript(root: Path, slug: str) -> list[Section]:
    source = root / "scripts" / "research_manuscripts" / f"{slug}.json"
    sections = cast(list[Section], json.loads(source.read_text(encoding="utf-8")))
    if not sections or any(not s["heading"].strip() or not s["paragraphs"]
                           or any(not p.strip() for p in s["paragraphs"]) for s in sections):
        raise ValueError(f"Published manuscript requires sections and paragraphs: {slug}")
    return sections


def section_table(section: Section) -> str:
    """Optional accessible comparison table for a manuscript section."""
    table = section.get("table")
    if table is None:
        return ""
    headers, rows = table["headers"], table["rows"]
    if not headers or not rows or any(len(row) != len(headers) for row in rows):
        raise ValueError(f"Invalid manuscript table: {section['heading']}")
    if any(not isinstance(cell, str) for row in [headers, *rows] for cell in row):
        raise ValueError("Manuscript table cells must be strings")
    cell_style = ' style="padding:.65rem;text-align:left;border-bottom:1px solid #769286;vertical-align:top"'
    head = "".join(f'<th scope="col"{cell_style}>{escape(cell)}</th>' for cell in headers)
    body = "".join("<tr>" + "".join(
        (f'<th scope="row"{cell_style}>{escape(cell)}</th>' if index == 0
         else f'<td{cell_style}>{escape(cell)}</td>') for index, cell in enumerate(row)) + "</tr>" for row in rows)
    return (f'<div style="overflow-x:auto;margin-block:1.25rem"><table style="width:100%;border-collapse:collapse">'
            f'<caption style="text-align:left;padding:.6rem 0">{escape(section["heading"])}</caption>'
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def render_article(pub: Publication, sections: list[Section], record_map: dict[str, Publication]) -> str:
    canonical = pub["canonical"]
    url = absolute(canonical)
    crumb, crumb_data = breadcrumbs(canonical, pub["title"])
    authors = [{**a, "@type": a["type"], **({"url": absolute(a["url"])} if "url" in a else {})} for a in pub["authors"]]
    for author in authors:
        del author["type"]
    assets = pub.get("social") or pub.get("cover")
    if assets is None:
        raise ValueError(f'Publication is missing its social image: {pub["slug"]}')
    article: dict = {
        "@type": pub.get("schema_type", "Article"), "@id": url + "#article", "url": url,
        "mainEntityOfPage": url, "headline": pub["title"], "description": pub["description"], "inLanguage": "en",
        "datePublished": pub["published"], "dateModified": pub["revised"],
        "author": authors, "publisher": {"@type": "Organization", "name": "SXF / AI", "url": BASE + "/"},
        "image": absolute(assets["src"]), "articleSection": CATEGORIES[pub["category"]][0],
        "citation": [absolute(link["href"]) for link in pub["primary_sources"]],
    }
    subtitle = f'<p class="case-subtitle">{escape(pub["subtitle"])}</p>' if "subtitle" in pub else ""
    cover = artwork_html(pub["cover"]) if "cover" in pub else ""
    paper = "".join(f'<section><h2>{escape(s["heading"])}</h2>' + paragraphs(s["paragraphs"]) + section_table(s) + '</section>'
                    for s in sections)
    links = [("Primary sources", pub["primary_sources"]),
             ("Supporting evidence", pub.get("evidence", [])), ("Technical interviews", pub.get("interviews", [])),
             ("Related research", [{"href": record_map[key]["canonical"], "label": record_map[key]["title"]}
                                   for key in pub["related"] if key in record_map])]
    link_sections = "".join(f'<section><h2>{label}</h2>{link_list(items)}</section>' for label, items in links if items)
    revision_items = "".join(f'<li>{date_html(r["date"])} {escape(r["note"])}</li>' for r in pub.get("revisions", []))
    revisions = f'<section><h2>Revision history</h2><ul>{revision_items}</ul></section>' if revision_items else ""
    download = f'<p>{html_link(pub["pdf"], "Download the research paper (PDF)", "case-text-action")}</p>' if "pdf" in pub else ""
    main = f'''{crumb}<article class="case-paper">
<header><p class="case-kicker">{escape(pub["type"])} / {escape(CATEGORIES[pub["category"]][0])}</p>
<h1>{escape(pub["title"])}</h1>{subtitle}{publication_meta(pub, expanded=True)}{download}</header>
{cover}
<section><h2>Abstract</h2><p>{escape(pub["abstract"])}</p></section>
<section id="methodology"><h2>Research methodology</h2><p>{escape(pub["methodology"])}</p></section>
{paper}
<section><h2>Research limitations</h2>{paragraphs(pub.get("limitations", []))}</section>
<section><h2>Disclosures</h2>{paragraphs(pub["disclosures"])}</section>
{link_sections}{revisions}
<p>Send corrections to <a href="mailto:info@sxf.si">info@sxf.si</a>.</p>
<p>{html_link(HUB, "Browse SXF / AI case studies and technical research", "case-text-action")}</p>
</article>'''
    return document(pub["seo_title"], pub["description"], canonical, [article, crumb_data], main,
                    social=assets, article=True)


def paragraphs(items: Iterable[str]) -> str:
    return "".join(f'<p>{escape(item)}</p>' for item in items)


def search_index(publications: list[Publication]) -> list[dict]:
    return [{"path": p["canonical"], "title": p["title"], "abstract": p["abstract"],
             "date": p["published"], "type": p["type"], "category": CATEGORIES[p["category"]][0],
             "categories": [p["category"], *p["secondary_categories"]], "tags": p["tags"],
             "authors": [a["name"] for a in p["authors"]], "featured": p.get("featured", 0),
             "artwork": card_art(p),
             **({"byline": p["authors"]} if p.get("layout") == "monograph" else {})} for p in publications]


def build(root: Path = ROOT, *, check: bool = False) -> None:
    root = root.resolve()
    publications = load_catalog(root)
    pages = library_pages(publications)
    hub = root / HUB.strip("/")
    output = {root / page_path(i).strip("/") / "index.html": render_hub(publications, pages, i).encode()
              for i in range(1, len(pages) + 1)}
    if len(publications) > PAGE_SIZE:
        output[hub / "publication-index.json"] = json.dumps(search_index(publications), ensure_ascii=False).encode() + b"\n"
    record_map = {p["id"]: p for p in publications}
    pdf_rules = []
    for pub in publications:
        if not pub["canonical"].startswith(HUB):
            continue
        public_dir = root / pub["canonical"].strip("/")
        if pub.get("layout") == "monograph":
            from research_monograph import render_monograph
            html = render_monograph(root, pub, record_map)
        else:
            html = render_article(pub, load_manuscript(root, pub["slug"]), record_map)
        output[public_dir / "index.html"] = html.encode()
        # Copy only assets declared on the published record. Draft source files
        # are never read from this Cloudflare-excluded subtree.
        assets = [link["href"] for field in ("evidence", "primary_sources") for link in pub.get(field, [])]
        for art in (pub.get("cover"), pub.get("social"), pub.get("card_cover")):
            if art:
                assets.append(art["src"])
        if "pdf" in pub:
            assets.append(pub["pdf"])
            if pub["pdf"].startswith(pdf_directory(pub)):
                indexable = pub["pdf"] in INDEXABLE_RESEARCH_PDFS
                canonical = pub["pdf"] if indexable else pub["canonical"]
                robots = "index, follow" if indexable else "noindex"
                pdf_rules.append(f'{pub["pdf"]}\n  Link: <{absolute(canonical)}>; rel="canonical"\n  X-Robots-Tag: {robots}')
        for asset in set(assets):
            prefix = pdf_directory(pub) if asset == pub.get("pdf") else pub["canonical"] + "assets/"
            normalized = urlsplit(asset).path
            if not asset.startswith(HUB) or "/assets/" not in normalized:
                continue
            if not normalized.startswith(prefix):
                raise ValueError(f"Publication cannot publish an asset owned by another publication: {asset}")
            name = normalized.removeprefix(prefix)
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name):
                raise ValueError(f"Invalid research asset filename: {asset}")
            if Path(name).suffix.lower() not in {".webp", ".png", ".jpg", ".jpeg", ".avif", ".csv", ".json", ".txt", ".pdf", ".zip"}:
                raise ValueError(f"Unsupported research asset format: {asset}")
            source = root / "scripts" / "research_assets" / pub["slug"] / name
            if source.is_symlink() or source.resolve() != source:
                raise ValueError(f"Research asset sources cannot traverse symlinks: {source}")
            destination = root / prefix.strip("/") / name
            if destination in output:
                raise ValueError(f"Duplicate publication asset: {asset}")
            output[destination] = source.read_bytes()
    headers = root / "_headers"
    existing_headers = headers.read_text(encoding="utf-8").split(HEADERS_MARKER, 1)[0].rstrip()
    header_tail = "\n\n" + HEADERS_MARKER + "\n" + "\n\n".join(sorted(pdf_rules)) if pdf_rules else ""
    output[headers] = (existing_headers + header_tail + "\n").encode()
    existing = set(p for p in hub.rglob("*") if p.is_file())
    stale = existing - output.keys()
    if any(p.is_symlink() for p in hub.rglob("*")) or hub.is_symlink():
        raise ValueError("Generated research directory cannot contain symlinks")
    changed = [p for p, contents in output.items() if not p.is_file() or p.read_bytes() != contents]
    if check and (stale or changed):
        raise SystemExit("Generated research files are out of date. Run python scripts/research_case_studies.py")
    if not check:
        for path in changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(output[path])
        for path in sorted(stale):
            path.unlink()
        for directory in sorted({p.parent for p in stale if p.parent != hub}, reverse=True):
            while hub in directory.parents and directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
                directory = directory.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check that the committed build matches the catalog")
    build(check=parser.parse_args().check)


if __name__ == "__main__":
    main()

