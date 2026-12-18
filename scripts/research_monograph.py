"""Render long-form publications from reviewed, static HTML manuscript fragments."""
from __future__ import annotations

import re
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

from research_case_studies import (
    BASE, CATEGORIES, Publication, absolute, breadcrumbs, date_html, document,
    html_link, link_list, publication_meta, safe_href,
)

TAGS = frozenset("h2 h3 p a strong em cite figure img figcaption table thead tbody tr th td blockquote pre code ul ol li hr".split())
VOID = {"img", "hr"}
ATTRIBUTES = {
    "h2": {"id"}, "a": {"href"}, "img": {"src", "alt", "height", "width", "loading", "decoding"},
    "th": {"scope", "colspan", "class"}, "td": {"colspan", "class"}, "code": {"class"}, "p": {"class"},
    "table": {"aria-label"}, "blockquote": {"class"},
}
HEADING = re.compile(r'<h2 id="([a-z0-9-]+)">([^<]+)</h2>')
IMAGE = re.compile(r"<img\b[^>]+>")


class ManuscriptValidator(HTMLParser):
    def __init__(self, root: Path):
        super().__init__(convert_charrefs=False)
        self.root = root
        self.stack: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS or any(value is None or name not in ATTRIBUTES.get(tag, ()) for name, value in attrs):
            raise ValueError(f"Unsupported manuscript markup: {tag}")
        values = dict(attrs)
        if len(values) != len(attrs):
            raise ValueError(f"Duplicate manuscript attribute: {tag}")
        if tag == "h2":
            anchor = values.get("id", "")
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", anchor) or anchor in self.ids:
                raise ValueError(f"Invalid manuscript chapter ID: {anchor}")
            self.ids.add(anchor)
        if tag == "a" and not safe_href(values.get("href", "")):
            raise ValueError("Invalid manuscript link")
        if tag == "img":
            src = values.get("src", "")
            if (not re.fullmatch(r"/assets/research/[a-z0-9/-]+\.(?:svg|webp|png|jpg|jpeg)", src)
                    or not (self.root / src.lstrip("/")).is_file() or not values.get("alt", "").strip()
                    or any(not re.fullmatch(r"[1-9][0-9]*", values.get(d, "")) for d in ("width", "height"))):
                raise ValueError(f"Invalid manuscript image: {src}")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID:
            raise ValueError(f"Invalid self-closing manuscript element: {tag}")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise ValueError(f"Misnested manuscript tag: {tag}")

    def handle_decl(self, decl):
        raise ValueError("Document declarations are unsupported in manuscripts")

    def handle_pi(self, data):
        raise ValueError("Processing instructions are unsupported in manuscripts")


def chapter_links(items: list[tuple[str, str]]) -> str:
    return "<ol>" + "".join(
        f'<li><a href="#{anchor}">{escape(unescape(label))}</a></li>' for anchor, label in items
    ) + "</ol>"


def figure_view(match: re.Match[str]) -> str:
    tag = match[0]
    src = re.search(r' src="([^"]+)"', tag)[1]
    alt = re.search(r' alt="([^"]+)"', tag)[1]
    return (f'<a class="paper-figure-link" href="{src}" aria-label="Enlarge figure. {alt}">'
            f'{tag}<span aria-hidden="true">↗</span></a>')


def render_manuscript(root: Path, slug: str) -> tuple[str, str]:
    source = (root / "scripts/research_manuscripts" / f"{slug}.html").read_text(encoding="utf-8").strip()
    validator = ManuscriptValidator(root)
    validator.feed(source)
    validator.close()
    headings = list(HEADING.finditer(source))
    if validator.stack or not headings or len(headings) != len(validator.ids):
        raise ValueError(f"Invalid manuscript chapters: {slug}")
    entries = [(m[1], m[2]) for m in headings]
    intro = source[:headings[0].start()]
    if intro.strip():
        intro = f'<div class="paper-preface">{intro}</div>'
    chapters = []
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(source)
        content = IMAGE.sub(figure_view, source[heading.end():end])
        table_index = 0

        def responsive_table(match: re.Match[str]) -> str:
            nonlocal table_index
            table_index += 1
            label = f"{unescape(heading[2])}, table {table_index}"
            return (f'<div class="paper-table" tabindex="0" role="region" aria-label="{escape(label)}">'
                    f'{match[0]}</div>')

        content = re.sub(r"<table\b.*?</table>", responsive_table, content, flags=re.DOTALL)
        siblings = "".join(
            html_link(f"#{entries[j][0]}", f"{direction}: {unescape(entries[j][1])}")
            for j, direction in ((i - 1, "Previous"), (i + 1, "Next")) if 0 <= j < len(entries)
        )
        chapters.append(f'<section class="paper-chapter" aria-labelledby="{heading[1]}">{heading[0]}'
                        f'{content}<nav class="paper-adjacent" aria-label="Adjacent chapters">{siblings}</nav></section>')
    return chapter_links(entries), intro + "".join(chapters)


def citation(pub: Publication) -> str:
    url = absolute(pub["canonical"])
    year, month, day = pub["published"].split("-")
    authors = " & ".join(a["name"] for a in pub["authors"])
    bib_authors = " and ".join(f'{{{a["name"]}}}' for a in pub["authors"])
    plain = f'{authors}. ({year}-{month}-{day}). {pub["title"]}. SXF / AI Research. {url}'
    bibtex = f'''@misc{{{pub["slug"]}-{year},
  author = {{{bib_authors}}},
  title = {{{pub["title"]}}},
  publisher = {{SXF / AI Research}},
  year = {{{year}}},
  date = {{{pub["published"]}}},
  url = {{{url}}}
}}'''
    return f'''<section class="paper-citation" id="cite">
<h2>Cite This Research</h2>
<p id="paper-cite-text">{escape(plain)}</p>
<button type="button" class="paper-control" data-copy="paper-cite-text" hidden>Copy plain-text citation</button>
<details><summary>BibTeX</summary><pre id="paper-cite-bibtex">{escape(bibtex)}</pre>
<button type="button" class="paper-control" data-copy="paper-cite-bibtex" hidden>Copy BibTeX</button></details>
<p class="paper-copy-status" role="status"></p></section>'''


def render_monograph(root: Path, pub: Publication, records: dict[str, Publication]) -> str:
    parent = records[pub["parent"]] if "parent" in pub else None
    primary = parent or pub
    path = pub["canonical"]
    url = absolute(path)
    crumbs, trail = breadcrumbs(path, pub.get("breadcrumb", pub["title"]),
                                (parent["canonical"], parent.get("breadcrumb", parent["title"])) if parent else None)
    art = pub["social"]
    image = {"@type": "ImageObject", "url": absolute(art["src"]), "width": art["width"],
             "height": art["height"], "caption": art["alt"]}
    authors = [{"@type": a["type"], "name": a["name"],
                **({"url": absolute(a["url"])} if "url" in a else {}),
                **({"sameAs": a["sameAs"]} if a.get("sameAs") else {})} for a in pub["authors"]]
    publisher = {"@type": "Organization", "@id": BASE + "/research/#publisher",
                 "name": "SXF / AI Research", "url": BASE + "/research/"}
    schema = {"@type": pub.get("schema_type", "Article"), "@id": url + "#article", "url": url, "mainEntityOfPage": url,
              "headline": pub["title"], "description": pub["description"], "abstract": pub["abstract"],
              "datePublished": pub["published"], "dateModified": pub["revised"], "inLanguage": "en",
              "author": authors, "publisher": publisher, "image": image,
              "articleSection": CATEGORIES[pub["category"]][0],
              "citation": [absolute(it["href"]) for it in pub["primary_sources"]]}
    if parent:
        schema["isPartOf"] = {"@type": "Article", "@id": absolute(parent["canonical"]) + "#article"}
    collection = [primary] + sorted(
        (item for item in records.values() if item.get("parent") == primary["id"]),
        key=lambda item: (item["type"] == "Evidence Note", item["canonical"]),
    )
    tabs = '<nav class="paper-series" aria-label="Research publications"><ul>' + "".join(
        f'<li><a href="{escape(item["canonical"])}"{" aria-current=page" if item == pub else ""}>'
        f'{escape("Full research study" if item == primary else item["type"].replace("Evidence Note", "Evidence note").replace("Research Interview", "Technical interview").replace("Editorial Analysis", "Editorial analysis"))}</a></li>'
        for item in collection
    ) + "</ul></nav>"
    toc, body = render_manuscript(root, pub["slug"])
    related = [{"href": records[key]["canonical"], "label": records[key]["title"]}
               for key in primary["related"] if key not in {item["id"] for item in collection}]
    download = ""
    if "pdf" in pub:
        pdf = pub["pdf"]
        source = root / "scripts/research_assets" / pub["slug"] / Path(pdf).name
        size = source.stat().st_size
        download = f'<a class="paper-download" href="{escape(pdf)}" download>Download PDF <span>({size / 1024:.0f} KB)</span></a>'
        schema["encoding"] = {"@type": "MediaObject", "contentUrl": absolute(pdf),
                              "encodingFormat": "application/pdf", "contentSize": f"{size} bytes"}
    method = html_link(pub["method_url"], "Research methodology") if "method_url" in pub else ""
    respondent = (f'<p class="paper-respondent">Interview respondent <strong>{escape(pub["respondent"])}</strong></p>'
                  if "respondent" in pub else "")
    abstract = (f'<section class="paper-abstract"><h2>Abstract</h2><p>{escape(pub["abstract"])}</p></section>'
                if pub["abstract"] != pub["subtitle"] and pub.get("schema_type") != "ScholarlyArticle" else "")
    period = pub.get("research_period")
    research_period = f'<p class="paper-period">Research period <span>{escape(period)}</span></p>' if period else ""
    if cover_art := pub.get("cover"):
        cover = (f'<figure class="paper-cover"><img src="{escape(cover_art["src"])}" '
                 f'width="{cover_art["width"]}" height="{cover_art["height"]}" '
                 f'alt="{escape(cover_art["alt"])}" fetchpriority="high">'
                 f'<figcaption>{escape(cover_art.get("caption", cover_art["alt"]))}</figcaption></figure>')
    else:
        cover = ""
    evidence = ""
    if not parent and pub.get("primary_sources"):
        evidence = ('<details class="paper-evidence"><summary>Supporting evidence and source links</summary>'
                    + link_list(pub["primary_sources"]) + '</details>')
    revision_items = "".join(
        f'<li>{date_html(revision["date"])} · {escape(revision["note"])}</li>'
        for revision in pub.get("revisions", [])
    )
    revisions = (f'<section class="paper-related" id="revisions"><h2>Revision history</h2><ul>{revision_items}</ul></section>'
                 if revision_items else "")
    main = f'''{crumbs}<div class="paper-progress" aria-hidden="true"><i></i></div>
<article class="paper" id="paper-top">
<header class="paper-masthead{" has-cover" if cover else ""}">
<div class="paper-heading">
<p class="paper-eyebrow">SXF / AI — INDEPENDENT TECHNICAL RESEARCH</p>
<p class="paper-class">{escape(pub["type"])} <span aria-hidden="true">/</span> {escape(CATEGORIES[pub["category"]][0])}</p>
<h1>{escape(pub["title"])}</h1>
<p class="paper-subtitle">{escape(pub["subtitle"])}</p>
{publication_meta(pub, expanded=True)}
<p class="paper-publisher">Published by SXF / AI Research</p>{research_period}{respondent}
<div class="paper-actions">{download}{method}<a href="#cite">Cite this research</a></div>
</div>{tabs}{cover}
</header>
<div class="paper-reading">
<aside class="paper-rail">
<nav class="paper-desktop-toc" aria-label="Contents"><p>Contents</p>{toc}</nav>
<details class="paper-mobile-toc"><summary>Contents</summary><nav aria-label="Contents">{toc}</nav></details>
</aside>
<div class="paper-prose">{abstract}{body}{evidence}{revisions}{citation(pub)}
{f'<section class="paper-related"><h2>Related research</h2>{link_list(related)}</section>' if related else ""}
<p class="paper-return"><a href="#paper-top">Back to top ↑</a></p>
</div></div></article>
<dialog class="paper-viewer" aria-label="Research figure">
<form method="dialog"><button class="paper-control">Close figure</button></form>
<figure><figcaption></figcaption></figure>
</dialog>'''
    html = document(pub["seo_title"], pub["description"], path, [schema, trail], main,
                    social=art, article=True, monograph=pub)
    if pub.get("schema_type") == "ScholarlyArticle":
        fields = [("citation_title", pub["title"]),
                  *[("citation_author", a["name"]) for a in pub["authors"]],
                  ("citation_publication_date", pub["published"].replace("-", "/")),
                  ("citation_technical_report_institution", "SXF / AI Research")]
        if pub.get("pdf"):
            fields.append(("citation_pdf_url", absolute(pub["pdf"])))
        meta = "".join(f'<meta name="{key}" content="{escape(value, quote=True)}">\n' for key, value in fields)
        html = html.replace("</head>", meta + "</head>", 1)
    return html
