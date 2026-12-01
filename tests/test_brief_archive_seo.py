#!/usr/bin/env python3
"""Enforce dated, issue-specific SEO on historical SXF Brief editions.

CI executes this before and after feed regeneration so today's dynamic /brief/
cannot overwrite dated archive titles, descriptions, canonical URLs or schema.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import date
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://sxf.si/brief/"
DATE_SLUG = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATED_ROUTE = re.compile(r"brief/\d{4}-\d{2}-\d{2}/index\.html")
ARCHIVE = ROOT / "brief"
MONTH = {1: "January", 2: "February", 3: "March", 4: "April",
         5: "May", 6: "June", 7: "July", 8: "August",
         9: "September", 10: "October", 11: "November", 12: "December"}


def require_one(pattern: str, html: str, issue: str, what: str) -> str:
    found = re.findall(pattern, html, re.I | re.S)
    assert len(found) == 1, f"{issue}: expected one {what}, got {len(found)}"
    return unescape(found[0]).strip()


def schema_nodes(html: str, issue: str) -> list:
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.I | re.S)
    assert len(scripts) == 1, f"{issue}: expected a single JSON-LD script"
    graph = json.loads(scripts[0])
    return graph.get("@graph", [graph])


def issue_date(html: str) -> date:
    pages = [node for node in schema_nodes(html, "Brief landing") if node.get("@type") == "CollectionPage"]
    assert len(pages) == 1 and pages[0].get("url") == BASE
    issued = date.fromisoformat(pages[0]["datePublished"])
    cover = require_one(r'<div class="sxbf-cover-meta">(.*?)</div>', html, "Brief landing", "cover metadata")
    assert f'<time datetime="{issued}">' in cover, "Brief cover and CollectionPage dates differ"
    return issued


def check_landing_social_image() -> None:
    """Keep the evergreen share image when publishing a new daily Brief."""
    html = (ARCHIVE / "index.html").read_text(encoding="utf-8")
    image = "https://sxf.si/assets/og/sxf-brief-social.webp"
    assert (ROOT / "assets" / "og" / "sxf-brief-social.webp").is_file()
    for key, value in {
        "og:image": image,
        "og:image:type": "image/webp",
        "og:image:width": "1200",
        "og:image:height": "630",
    }.items():
        assert require_one(r'<meta property="' + key + r'" content="([^"]+)"', html, "Brief landing", key) == value
    assert require_one(r'<meta property="og:image:alt" content="([^"]+)"', html, "Brief landing", "OG image alt")
    assert require_one(r'<meta name="twitter:card" content="([^"]+)"', html, "Brief landing", "Twitter card") == "summary_large_image"
    assert require_one(r'<meta name="twitter:image" content="([^"]+)"', html, "Brief landing", "Twitter image") == image
    assert require_one(r'<meta name="twitter:image:alt" content="([^"]+)"', html, "Brief landing", "Twitter image alt")
    print("PASS: SXF Brief landing has dedicated social share image")


def check_archive() -> None:
    pages = sorted(p for p in ARCHIVE.glob("*/index.html") if DATE_SLUG.fullmatch(p.parent.name))
    assert len(pages) >= 46, "Previously published Brief archive pages were lost"
    titles: set[str] = set()
    for page in pages:
        slug = page.parent.name
        issue_date = date.fromisoformat(slug)
        displayed = f"{MONTH[issue_date.month]} {issue_date.day}, {issue_date.year}"
        short_date = f"{MONTH[issue_date.month][:3]} {issue_date.day}, {issue_date.year}"
        canonical = BASE + slug + "/"
        html = page.read_text(encoding="utf-8")
        title = require_one(r"<title>(.*?)</title>", html, slug, "title")
        description = require_one(r'<meta name="description" content="([^"]+)"', html, slug, "description")
        h1_html = require_one(r"<h1\b[^>]*>(.*?)</h1>", html, slug, "H1")
        h1 = re.sub(r"<[^>]+>", " ", h1_html)
        h1 = " ".join(h1.split())
        assert title.startswith("AI News " + short_date + ":"), (slug, title)
        assert title.endswith(" | SXF Brief"), (slug, title)
        assert 45 <= len(title) <= 90, (slug, len(title))
        assert "AI News Today" not in title, slug
        if issue_date >= date(2026, 11, 1):
            # Dated, indexable issues name their primary real stories in H1,
            # rather than duplicating the generic "Top 5 Stories" archive H1.
            topic = title.split(": ", 1)[1].removesuffix(" | SXF Brief")
            assert h1 == f"AI News — {displayed}: {topic}", (slug, h1, title)
            assert 'class="sxbf-cover-issue-title"' in html, slug
            assert 'class="sxbf-cover-brand">SXF <span>Brief</span></div><h1' in html, slug
            assert '<section class="sxbf-cover sxbf-cover-dated">' in html, slug
            assert "SXF Brief" not in h1, (slug, h1)
        else:
            # Historical noindex editions keep their existing dated summary H1.
            assert displayed in h1 and "Top 5 Stories" in h1, (slug, h1)
        assert "AI News Today" not in h1, slug
        assert 90 <= len(description) <= 185, (slug, len(description))
        assert "AI news today" not in description.lower(), slug
        assert title not in titles, f"Duplicate archive title: {slug}"
        titles.add(title)

        assert require_one(r'<link rel="canonical" href="([^"]+)"', html, slug, "canonical") == canonical
        robots = require_one(r'<meta name="robots" content="([^"]+)"', html, slug, "robots")
        expected_indexed = issue_date >= date(2026, 11, 1)
        assert ("noindex" not in robots) == expected_indexed, f"{slug}: indexing policy drift"
        og_title = require_one(r'<meta property="og:title" content="([^"]+)"', html, slug, "OG title")
        assert og_title == title, (slug, og_title)
        assert require_one(r'<meta property="og:description" content="([^"]+)"', html, slug, "OG description") == description

        candidates = schema_nodes(html, slug)
        pageschema = [item for item in candidates if item.get("@type") == "CollectionPage"]
        assert len(pageschema) == 1, f"{slug}: missing CollectionPage"
        node = pageschema[0]
        assert node.get("url") == canonical, (slug, "CollectionPage URL", node.get("url"))
        assert node.get("name") == title, (slug, "CollectionPage name")
        assert node.get("description") == description, (slug, "CollectionPage description")
        assert node.get("datePublished") == slug, (slug, "datePublished")
        if issue_date >= date(2026, 11, 16):
            # New editorial issues require all article and list URLs to remain
            # pinned to their own dated route after any feed regeneration.
            assert node.get("@id") == canonical + "#webpage", (slug, "CollectionPage @id")
            assert require_one(r'<meta property="og:url" content="([^"]+)"', html, slug, "OG URL") == canonical
            assert len(re.findall(r'class="sxbf-full-article" id="story-[1-5]"', html)) == 5, slug
            assert len(re.findall(r'class="sxbf-story-image"', html)) == 4, slug
            assert 'class="sxbf-cover-brand">SXF <span>Brief</span></div><h1' in html, slug
            itemlists = [item for item in candidates if item.get("@type") == "ItemList"]
            articles = [item for item in candidates if item.get("@type") == "NewsArticle"]
            assert len(itemlists) == 1 and len(articles) == 5, (slug, "schema article counts")
            assert itemlists[0].get("@id") == canonical + "#top-five"
            for pos, entry in enumerate(itemlists[0]["itemListElement"], 1):
                link = canonical + f"#story-{pos}"
                assert entry["position"] == pos and entry["item"]["@id"] == link, (slug, pos)
                assert articles[pos - 1]["@id"] == articles[pos - 1]["url"] == link, (slug, pos)
                assert articles[pos - 1]["isPartOf"]["@id"] == canonical + "#webpage"
                assert articles[pos - 1].get("citation", "").startswith("https://"), (slug, pos)
                assert f'href="#story-{pos}"' in html and f'id="story-{pos}"' in html
        # Current issue is not an archive; historic issues must be immutable.
        assert page != ARCHIVE / "index.html"
    assert len(titles) == len(pages)
    print(f"PASS: {len(pages)} dated Brief issues have unique, self-canonical, dated SEO and valid schema")


def check_sitemap() -> None:
    sitemap = ElementTree.parse(ROOT / "sitemap.xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locations = [loc.text for loc in sitemap.findall("s:url/s:loc", ns)]
    landing = (ARCHIVE / "index.html").read_text(encoding="utf-8")
    assert locations.count(BASE) == 1
    assert locations.count(f"{BASE}{issue_date(landing)}/") == 0, "Current issue also appears as a dated sitemap entry"
    for path in ARCHIVE.glob("*/index.html"):
        slug = path.parent.name
        if not DATE_SLUG.fullmatch(slug):
            continue
        html = path.read_text(encoding="utf-8")
        robots = require_one(r'<meta name="robots" content="([^"]+)"', html, slug, "robots")
        assert locations.count(f"{BASE}{slug}/") == int("noindex" not in robots), (slug, "sitemap eligibility")
    print("PASS: sitemap lists each indexable dated Brief once and omits noindex issues")


def check_rollover(base_ref: str) -> None:
    landing = (ARCHIVE / "index.html").read_text(encoding="utf-8")
    previous = subprocess.check_output(
        ["git", "show", f"{base_ref}:brief/index.html"], cwd=ROOT, encoding="utf-8",
    )
    current_date, previous_date = issue_date(landing), issue_date(previous)
    if current_date == previous_date:
        return
    assert current_date > previous_date, "Brief issue date moved backward"
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "--diff-filter=MDT", base_ref, "--", "brief"],
        cwd=ROOT, encoding="utf-8",
    )
    assert not any(DATED_ROUTE.fullmatch(path) for path in changed.splitlines()), "An existing dated Brief changed during rollover"

    slug = previous_date.isoformat()
    path = ARCHIVE / slug / "index.html"
    assert path.is_file(), f"Archive the previous Brief issue at {path.relative_to(ROOT)}"
    archived = path.read_text(encoding="utf-8")
    report_pattern = r'<article class="sxbf-full-article" id="story-[1-5]">.*?</article>'
    for pattern in (
        r'<section class="sxbf-lead sxbf-rule">.*?</section>',
        r'<section class="sxbf-grid".*?</section>',
        r'<section class="sxbf-picture sxbf-rule">.*?</section>',
        r'<section class="sxbf-watch sxbf-rule">.*?</section>',
        report_pattern,
    ):
        blocks = re.findall(pattern, previous, re.S)
        assert blocks and blocks == re.findall(pattern, archived, re.S), f"{slug}: editorial blocks changed in the archive"
    previous_reports = re.findall(report_pattern, previous, re.S)
    current_reports = re.findall(report_pattern, landing, re.S)
    assert len(previous_reports) == len(current_reports) == 5, "Both Brief issues must have five full reports"
    assert set(previous_reports).isdisjoint(current_reports), "Current issue reuses an archived report"
    archive_path = f"/brief/{slug}/"
    assert f'class="sxbf-archive-row" href="{archive_path}"' in landing
    assert 'href="/brief/"' in archived
    print(f"PASS: {slug} is linked and preserves the previous edition's reports, sources, images and analysis")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", help="Check that a new issue archives the edition on this Git base ref")
    args = parser.parse_args()
    check_landing_social_image()
    check_archive()
    check_sitemap()
    if args.base_ref:
        check_rollover(args.base_ref)
