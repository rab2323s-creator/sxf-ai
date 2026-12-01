"""Regression checks for the static research catalog and its publishing boundary."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from research_case_studies import BASE, DESCRIPTION, HEADING, HUB, PAGE_SIZE, TITLE, build, load_catalog, page_path, sitemap_routes


class Document(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def values(self, tag, key, **conditions):
        return [attrs[key] for name, attrs in self.tags
                if name == tag and key in attrs and all(attrs.get(k) == v for k, v in conditions.items())]


class ResearchCaseStudiesTest(unittest.TestCase):
    def test_committed_hub(self):
        build(ROOT, check=True)
        page = ROOT / HUB.strip("/") / "index.html"
        html = page.read_text(encoding="utf-8")
        doc = Document(page)
        self.assertIn(f"<title>{TITLE.replace('&', '&amp;')}</title>", html)
        self.assertIn(HEADING.replace("&", "&amp;").replace("&amp; ", '&amp;<br class="case-desktop-break"> '), html)
        self.assertEqual(doc.values("meta", "content", name="description"), [DESCRIPTION])
        self.assertEqual(doc.values("link", "href", rel="canonical"), [BASE + HUB])
        self.assertEqual(sum(name == "h1" for name, _ in doc.tags), 1)
        self.assertNotIn("AI Industry Research &amp; Expert Interviews", html)
        self.assertNotIn("publication-index.json", html)
        schema = json.loads(html.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0])
        graph = schema["@graph"]
        self.assertEqual({node["@type"] for node in graph}, {"BreadcrumbList", "CollectionPage", "ItemList"})
        links = set(doc.values("a", "href"))
        for item_list in (node for node in graph if node["@type"] == "ItemList"):
            items = item_list["itemListElement"]
            self.assertEqual(item_list["numberOfItems"], len(items))
            self.assertEqual([item["position"] for item in items], list(range(1, len(items) + 1)))
            for item in items:
                self.assertIn(urlsplit(item["url"]).path, links)
        for link in links:
            parsed = urlsplit(link)
            if parsed.scheme or not (parsed.path.startswith("/") or parsed.fragment):
                continue
            path = ROOT / parsed.path.lstrip("/") if parsed.path else page
            if parsed.path.endswith("/"):
                path /= "index.html"
            self.assertTrue(path.is_file(), link)
            if parsed.fragment:
                ids = {attrs.get("id") for _, attrs in Document(path).tags}
                self.assertIn(parsed.fragment, ids, link)
        for name, attrs in doc.tags:
            if name == "img":
                self.assertTrue(attrs.get("alt"))
                self.assertTrue(attrs.get("width") and attrs.get("height"))
                self.assertTrue((ROOT / attrs["src"].lstrip("/")).is_file())

    def test_sitemap_and_discovery(self):
        tree = ElementTree.parse(ROOT / "sitemap.xml")
        locations = [loc.text for loc in tree.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        for route, _, _ in sitemap_routes(ROOT):
            self.assertEqual(locations.count(BASE + route), 1, route)
        self.assertTrue(all("/hermoso-agentic-marketing/" not in url for url in locations if url))
        self.assertFalse((ROOT / HUB.strip("/") / "hermoso-agentic-marketing").exists())
        self.assertIn(HUB, Document(ROOT / "research/index.html").values("a", "href"))
        self.assertIn("scripts", (ROOT / ".assetsignore").read_text(encoding="utf-8").splitlines())

    def test_scale_and_lifecycle(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "scripts/research_manuscripts").mkdir(parents=True)
            (root / "_headers").write_text("/*\n  X-Content-Type-Options: nosniff\n", encoding="utf-8")
            publications = []
            for n in range(244):
                slug = f"synthetic-paper-{n:03}"
                url = HUB + slug + "/"
                row = {
                    "id": slug, "slug": slug, "title": f"Case Study {n}", "abstract": "Synthetic test data",
                    "type": "Original Research", "category": "benchmarks", "secondary_categories": ["agents"],
                    "tags": ["test"], "authors": [{"name": "Test author", "type": "Person"}],
                    "published": "2026-11-18", "revised": "2026-11-19", "canonical": url,
                    "revisions": [{"date": "2026-11-19", "note": "Test-only revision note"}],
                    "cover": {"src": "/assets/cover.webp", "alt": "Test-only cover", "width": 1200, "height": 630},
                    "seo_title": f"Test Study {n} | SXF", "description": f"Synthetic test data for study {n}",
                    "methodology": "Synthetic test method", "limitations": ["Synthetic limitations"],
                    "primary_sources": [{"label": "Synthetic source", "href": "https://example.com/"}],
                    "disclosures": ["Synthetic fixture"], "related": ["private-draft"], "status": "published",
                    "schema_type": "ScholarlyArticle",
                }
                (root / f"scripts/research_manuscripts/{slug}.json").write_text(
                    json.dumps([{"heading": "Findings", "paragraphs": ["Test-only markup <script>"]}]), encoding="utf-8")
                publications.append(row)
            target = publications[-1]
            target["pdf"] = target["canonical"] + "assets/report.pdf"
            asset_dir = root / "scripts/research_assets" / target["slug"]
            asset_dir.mkdir(parents=True)
            (asset_dir / "report.pdf").write_bytes(b"TEST PDF FIXTURE")
            (asset_dir / "private-notes.txt").write_bytes(b"PRIVATE NOTES")
            publications.append({"id": "private-draft", "slug": "private-draft", "status": "draft", "title": "UNPUBLISHED"})
            registry = root / "scripts/research_catalog.json"
            registry.write_text(json.dumps(publications), encoding="utf-8")
            build(root)
            build(root, check=True)
            hub = root / HUB.strip("/")
            second = Document(root / page_path(2).strip("/") / "index.html")
            self.assertEqual(second.values("link", "href", rel="canonical"), [BASE + page_path(2)])
            self.assertIn(HUB + "#latest", second.values("a", "href"))
            self.assertIn(page_path(3) + "#latest", second.values("a", "href"))
            data = json.loads((hub / "publication-index.json").read_text(encoding="utf-8"))
            self.assertEqual(len(data), 244)
            self.assertEqual(len(load_catalog(root)), 244)
            self.assertEqual(len(list((hub / "page").glob("*/index.html"))), (243 // PAGE_SIZE))
            self.assertFalse(any("private-draft" in route for route, _, _ in sitemap_routes(root)))
            published = hub / target["slug"]
            article = (published / "index.html").read_text(encoding="utf-8")
            self.assertIn('"@type":"ScholarlyArticle"', article)
            self.assertIn('Revision history', article)
            self.assertIn('&lt;script&gt;', article)
            self.assertNotIn('private-draft', article)
            self.assertTrue((published / "assets/report.pdf").is_file())
            self.assertFalse((published / "assets/private-notes.txt").exists())
            self.assertIn(f'Link: <{BASE}{target["canonical"]}>; rel="canonical"',
                          (root / "_headers").read_text(encoding="utf-8"))

            self.assertIn("Search publications", (hub / "index.html").read_text(encoding="utf-8"))
            for publication in publications[:-1]:
                publication["status"] = "archived"
            registry.write_text(json.dumps(publications), encoding="utf-8")
            build(root)
            self.assertFalse(published.exists())
            self.assertFalse((hub / "publication-index.json").exists())
            self.assertFalse((hub / "page").exists())
            self.assertNotIn("report.pdf", (root / "_headers").read_text(encoding="utf-8"))
            self.assertEqual([route for route, _, _ in sitemap_routes(root)], [HUB])


if __name__ == "__main__":
    unittest.main()
