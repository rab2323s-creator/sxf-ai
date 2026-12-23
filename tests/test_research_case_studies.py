"""Regression checks for the static research catalog and its publishing boundary."""
from __future__ import annotations

import hashlib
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
        self.assertIn("AI Industry Research &amp; Expert Interviews", html)
        publications = load_catalog(ROOT)
        if len(publications) > PAGE_SIZE:
            self.assertIn("publication-index.json", html)
            self.assertEqual(len(json.loads((page.parent / "publication-index.json").read_text())), len(publications))
        else:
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
        series = BASE + HUB + "hermoso-agentic-marketing/"
        for route in (series, series + "analysis/", series + "interview/"):
            self.assertEqual(locations.count(route), 1)
        self.assertFalse(any(url and url.endswith(".pdf") for url in locations))
        self.assertIn(HUB, Document(ROOT / "research/index.html").values("a", "href"))
        self.assertIn("scripts", (ROOT / ".assetsignore").read_text(encoding="utf-8").splitlines())

    def test_enterprise_agent_followup(self):
        catalog = {pub["id"]: pub for pub in load_catalog(ROOT)}
        key = "enterprise-ai-agents"
        primary = catalog[key]
        canonical = primary["canonical"]
        self.assertEqual(primary["schema_type"], "ScholarlyArticle")
        self.assertEqual(canonical, HUB + key + "/")
        for suffix in ("", "-analysis", "-evidence"):
            pub = catalog[key + suffix]
            page = ROOT / pub["canonical"].strip("/") / "index.html"
            doc = Document(page)
            self.assertEqual(doc.values("link", "href", rel="canonical"), [BASE + pub["canonical"]])
            self.assertEqual(sum(name == "h1" for name, _ in doc.tags), 1)
            self.assertNotIn("noindex", page.read_text())
            self.assertTrue((ROOT / pub["pdf"].lstrip("/")).read_bytes().startswith(b"%PDF-"))
            self.assertIn(f'{pub["pdf"]}\n  Link: <{BASE}{pub["pdf"]}>; rel="canonical"\n  X-Robots-Tag: index, follow',
                          (ROOT / "_headers").read_text())
            for companion in ("", "-analysis", "-evidence"):
                self.assertIn(catalog[key + companion]["canonical"], doc.values("a", "href"))
            for link in doc.values("a", "href"):
                target = urlsplit(link)
                if target.netloc or target.scheme or not target.path.startswith(canonical):
                    continue
                path = ROOT / target.path.lstrip("/")
                if target.path.endswith("/"):
                    path /= "index.html"
                self.assertTrue(path.is_file(), link)
                if target.fragment:
                    self.assertTrue(any(attrs.get("id") == target.fragment for _, attrs in Document(path).tags), link)
        for previous in ("emagi-digital-employees", "strawberry-photon", "hermoso-agentic-marketing"):
            page = ROOT / catalog[previous]["canonical"].strip("/") / "index.html"
            self.assertIn(canonical, Document(page).values("a", "href"))
        assets = ROOT / canonical.strip("/") / "evidence/assets"
        results = json.loads((assets / "verified-results.json").read_text())
        self.assertEqual(len(results["test_register"]), 13)
        self.assertEqual([a["target_code_occurrences"] for a in results["memory_archive_checks"]["archives"]], [0, 7, 0])
        self.assertEqual([a["retained_code_occurrences"] for a in results["memory_archive_checks"]["archives"]], [0, 7, 4])
        self.assertFalse(results["attachment"]["byte_identity_independently_verified"])
        for value, digest in results["read_only_reference_digests"].items():
            self.assertEqual(hashlib.sha256(value.encode()).hexdigest(), digest)
        for name in ("verified-results.json", "test-register.csv"):
            self.assertIn(hashlib.sha256((assets / name).read_bytes()).hexdigest() + "  " + name,
                          (assets / "evidence-checksums.txt").read_text())

    def test_strawberry_technical_interview(self):
        catalog = {pub["id"]: pub for pub in load_catalog(ROOT)}
        key = "strawberry-photon"
        primary = catalog[key]
        interview = catalog[key + "-interview"]
        canonical = primary["canonical"]
        self.assertEqual(interview["canonical"], canonical + "interview/")
        self.assertEqual(interview["authors"], primary["authors"])
        self.assertEqual(interview["respondent"], "Laurits, on behalf of Strawberry")
        self.assertEqual(interview["type"], "Research Interview")
        self.assertIn(interview["canonical"], [link["href"] for link in primary["interviews"]])
        series = [catalog[key + suffix]["canonical"] for suffix in ("", "-analysis", "-evidence", "-interview")]
        for route in series:
            path = ROOT / route.strip("/") / "index.html"
            doc = Document(path)
            links = doc.values("a", "href")
            self.assertEqual(doc.values("link", "href", rel="canonical"), [BASE + route])
            self.assertEqual(sum(name == "h1" for name, _ in doc.tags), 1)
            for companion in series:
                self.assertIn(companion, links)
            for link in links:
                target = urlsplit(link)
                if target.scheme or target.netloc or not target.path.startswith(canonical):
                    continue
                dest = ROOT / target.path.lstrip("/")
                if target.path.endswith("/"):
                    dest /= "index.html"
                self.assertTrue(dest.is_file(), link)
                if target.fragment:
                    self.assertTrue(any(attrs.get("id") == target.fragment for _, attrs in Document(dest).tags), link)
        route = interview["canonical"]
        article = ROOT / route.strip("/") / "index.html"
        content = article.read_text(encoding="utf-8")
        self.assertEqual(content.count("<strong>Strawberry:</strong>"), 6)
        self.assertEqual(content.count("<strong>SXF / AI:"), 6)
        questions_and_answers = content.split("<strong>SXF / AI:")[1:]
        for section in questions_and_answers:
            self.assertEqual(section.count("<strong>Strawberry:</strong>"), 1)
            self.assertIn("</strong></p>\n<p><strong>Strawberry:</strong></p>", section)
        self.assertIn("Laurits, on behalf of Strawberry", content)
        self.assertIn("We don't publish internal reliability metrics, and we haven't reproduced the 230,400-configuration result.", content)
        self.assertIn("Strawberry provided 7,000 complimentary credits", content)
        self.assertIn("SXF / AI retained editorial control", content)
        for page in ("research/index.html", "research/case-studies/index.html",
                     "guides/ai-browser-agents-comparison/index.html"):
            self.assertIn(route, Document(ROOT / page).values("a", "href"))
        index = json.loads((ROOT / HUB.strip("/") / "publication-index.json").read_text())
        self.assertEqual(sum(row["path"] == route for row in index), 1)
        self.assertEqual(sum(r == route for r, _, _ in sitemap_routes(ROOT)), 1)
        tree = ElementTree.parse(ROOT / "sitemap.xml")
        locations = [loc.text for loc in tree.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertEqual(locations.count(BASE + route), 1)
        pdf = ROOT / interview["pdf"].lstrip("/")
        source = ROOT / "scripts/research_assets" / interview["slug"] / pdf.name
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))
        self.assertEqual(pdf.read_bytes(), source.read_bytes())
        self.assertIn(interview["pdf"], Document(article).values("a", "href"))
        self.assertIn(f'{interview["pdf"]}\n  Link: <{BASE}{interview["pdf"]}>; rel="canonical"\n  X-Robots-Tag: index, follow',
                      (ROOT / "_headers").read_text())

    def test_hermoso_publications(self):
        catalog = {pub["id"]: pub for pub in load_catalog(ROOT)}
        key = "hermoso-agentic-marketing"
        linkedin = "https://www.linkedin.com/in/rabeh-abou-ghazy/"
        expected = {"": (19, 17, 11), "-analysis": (7, 1, 3), "-interview": (5, 0, 0)}
        for suffix, (chapters, tables, figures) in expected.items():
            pub = catalog[key + suffix]
            with self.subTest(path=pub["canonical"]):
                path = ROOT / pub["canonical"].strip("/") / "index.html"
                html = path.read_text(encoding="utf-8")
                doc = Document(path)
                self.assertEqual(doc.values("link", "href", rel="canonical"), [BASE + pub["canonical"]])
                self.assertEqual(doc.values("meta", "content", name="author"),
                                 ["Rabeh Abou Ghazy & SXF / AI Research Team"])
                self.assertEqual(sum(name == "h1" for name, _ in doc.tags), 1)
                self.assertEqual(len(doc.values("section", "aria-labelledby", **{"class": "paper-chapter"})), chapters)
                self.assertEqual(sum(name == "table" for name, _ in doc.tags), tables)
                self.assertEqual(len(doc.values("a", "href", **{"class": "paper-figure-link"})), figures)
                schema = json.loads(html.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0])
                article = schema["@graph"][0]
                self.assertEqual(article["author"][0]["sameAs"], [linkedin])
                self.assertEqual(article["publisher"]["name"], "SXF / AI Research")
                self.assertNotIn("Andrew Donatello", json.dumps(article["author"]))
                for link in doc.values("a", "href"):
                    parsed = urlsplit(link)
                    if parsed.netloc not in {"", "sxf.si"} or parsed.scheme == "mailto":
                        continue
                    target = ROOT / parsed.path.lstrip("/") if parsed.path else path
                    if parsed.path.endswith("/"):
                        target /= "index.html"
                    self.assertTrue(target.is_file(), link)
                    if parsed.fragment and target.suffix == ".html":
                        self.assertTrue(any(attrs.get("id") == parsed.fragment for _, attrs in Document(target).tags), link)

        primary = catalog[key]
        self.assertEqual(primary["featured"], 2)
        pdf_url = primary["pdf"]
        self.assertTrue((ROOT / pdf_url.lstrip("/")).read_bytes().startswith(b"%PDF-"))
        self.assertIn(f'{pdf_url}\n  Link: <{BASE}{pdf_url}>; rel="canonical"\n  X-Robots-Tag: index, follow',
                      (ROOT / "_headers").read_text(encoding="utf-8"))

    def test_emagi_publications(self):
        key = "emagi-digital-employees"
        catalog = {pub["id"]: pub for pub in load_catalog(ROOT)}
        self.assertEqual(catalog[key]["featured"], 1)
        headers = (ROOT / "_headers").read_text()
        for suffix, tables, figures in (("", 14, 9), ("-analysis", 0, 2), ("-interview", 0, 0), ("-evidence", 2, 0)):
            pub = catalog[key + suffix]
            page = ROOT / pub["canonical"].strip("/") / "index.html"
            html = page.read_text()
            doc = Document(page)
            self.assertEqual(doc.values("link", "href", rel="canonical"), [BASE + pub["canonical"]])
            self.assertEqual(doc.values("a", "href", **{"class": "paper-download"}), [pub["pdf"]])
            self.assertEqual(sum(name == "table" for name, _ in doc.tags), tables)
            self.assertEqual(len(doc.values("a", "href", **{"class": "paper-figure-link"})), figures)
            self.assertIn(f'{pub["pdf"]}\n  Link: <{BASE}{pub["pdf"]}>; rel="canonical"\n  X-Robots-Tag: index, follow', headers)
            self.assertTrue((ROOT / pub["pdf"].lstrip("/")).read_bytes().startswith(b"%PDF-"))
            self.assertNotIn("noindex", html)
            self.assertIn("complimentary trial access and model resources", html)
            for companion in ("", "-analysis", "-interview", "-evidence"):
                self.assertIn(catalog[key + companion]["canonical"], doc.values("a", "href"))
        # Fingerprint only the seven original Q&As. Editorial notes are outside the quoted record.
        interview = (ROOT / "scripts/research_manuscripts" / f"{key}-interview.html").read_text()
        quoted = interview.split('<h2 id="1-', 1)[1].split('<h2 id="closing-note', 1)[0]
        self.assertEqual(quoted.count('class="paper-question"'), 7)
        self.assertEqual(quoted.count("Mykola Kolomyts, Founder, EmAGI:"), 7)
        self.assertEqual(hashlib.sha256(quoted.encode()).hexdigest(),
                         "8479a86515e028c215324f0bb523a69ca65670effd68974c90b58226b624e9bf")
        self.assertIn("www.mckinsey.com/", interview.split('<h2 id="closing-note', 1)[1])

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
            self.assertIn(f'Link: <{BASE}{target["canonical"]}>; rel="canonical"\n  X-Robots-Tag: noindex',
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
