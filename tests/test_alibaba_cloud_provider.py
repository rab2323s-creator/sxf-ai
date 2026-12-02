#!/usr/bin/env python3
"""Verify the approved Alibaba catalog and the generated provider page agree."""

import copy
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_news as generator
from alibaba_cloud_provider_page import DESCRIPTION, ROUTE, SECTIONS, TITLE


class Links(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.links = []
        self.ids = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if tag in {"a", "link", "script"}:
            ref = values.get("href") or values.get("src")
            if ref:
                self.links.append(ref)


class AlibabaReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / ROUTE.strip("/") / "index.html").read_text()
        cls.models = [model for model in generator.MODEL_PRICING_CATALOG["models"]
                      if model["provider"] == "Alibaba Cloud"]

    def test_metadata_catalog_and_navigation(self):
        page = self.page
        self.assertIn(f'<title>{TITLE.replace("&", "&amp;")}</title>', page)
        self.assertIn(f'content="{DESCRIPTION}"', page)
        self.assertIn(f'<link rel="canonical" href="{generator.BASE_URL + ROUTE}"', page)
        self.assertIn('content="index,follow,', page)
        self.assertEqual(len(re.findall(r"<h1\b", page)), 1)
        self.assertIn('<html lang="en">', page)
        body = Links(page)
        self.assertEqual(len(body.ids), len(set(body.ids)))
        for section, _ in SECTIONS:
            self.assertIn(section, body.ids)
        catalog_ids = [model["model_id"] for model in self.models]
        self.assertEqual(re.findall(r'<tr id="qwen-model-[^"]+" data-model-id="([^"]+)"', page), catalog_ids)
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page).group(1))
        by_type = {entry["@type"]: entry for entry in schema["@graph"]}
        self.assertEqual(set(by_type), {"CollectionPage", "ItemList", "BreadcrumbList"})
        self.assertEqual(by_type["ItemList"]["numberOfItems"], len(self.models))
        self.assertEqual([item["url"] for item in by_type["ItemList"]["itemListElement"]],
                         [generator.BASE_URL + model["sxf_url"] for model in self.models])
        self.assertEqual(by_type["BreadcrumbList"]["itemListElement"][-1]["item"], generator.BASE_URL + ROUTE)
        data = json.loads(re.search(r'<script type="application/json" id="qwen-catalog">(.*?)</script>', page).group(1))
        self.assertEqual(data["models"], self.models)
        self.assertEqual(data["currency"], generator.MODEL_PRICING_CATALOG["currency"])
        self.assertNotIn('"model_id":"qwen4-max"', page)
        self.assertIn("Latest catalog verification", page)
        self.assertIn("Models with recorded rates</dt><dd>2", page)
        self.assertIn("Recorded catalog rate dimensions", page)
        self.assertIn("data-rate-check=", page)
        self.assertIn("Official Model Studio pricing", page)

    def test_links_and_sitemap(self):
        page = self.page
        links = Links(page)
        for ref in links.links:
            target = urlsplit(ref)
            if ref.startswith("#"):
                self.assertIn(target.fragment, links.ids, ref)
            if ref.startswith("/"):
                location = ROOT / target.path.lstrip("/")
                if target.path.endswith("/"):
                    location /= "index.html"
                self.assertTrue(location.is_file(), ref)
        sitemap = (ROOT / "sitemap.xml").read_text()
        self.assertIn(f"<loc>{generator.BASE_URL + ROUTE}</loc><lastmod>", sitemap)
        for route, fragment in (("models/pricing", "cost-lab"), ("guides/open-source-ai-models", "pricing")):
            self.assertIn(ROUTE + "#" + fragment, (ROOT / route / "index.html").read_text())

    def test_future_catalog_updates_and_unknown_fields(self):
        catalog = generator.MODEL_PRICING_CATALOG
        baseline = generator.provider_page_html("Alibaba Cloud", [])
        self.assertEqual(baseline, generator.provider_page_html("Alibaba Cloud", []))
        future = {
            "provider": "Alibaba Cloud", "model_id": "test-qwen-new", "model": "Test <Qwen>",
            "sxf_url": "/models/test-qwen/", "family": "Test",
            "access": {"official_api": None}, "pricing": {"tiered": None},
        }
        try:
            generator.MODEL_PRICING_CATALOG = copy.deepcopy(catalog)
            updated = [model for model in generator.MODEL_PRICING_CATALOG["models"]
                       if model["provider"] == "Alibaba Cloud"]
            updated[0]["pricing"]["standard"][0]["input"] = 0.123456
            generator.MODEL_PRICING_CATALOG["models"] = updated + [future]
            page = generator.provider_page_html("Alibaba Cloud", [])
            self.assertIn("Test &lt;Qwen&gt;", page)
            new_row = re.search(r'data-model-id="test-qwen-new".*?</tr>', page, re.S).group()
            self.assertIn("Unpublished", new_row)
            self.assertIn("Access unrecorded", new_row)
            self.assertIn("No stored rate", new_row)
            self.assertIn("$0.123456", page)
            self.assertIn(f'"numberOfItems":{len(updated) + 1}', page)
            generator.MODEL_PRICING_CATALOG["models"] = updated[1:]
            self.assertNotIn(f'data-model-id="{updated[0]["model_id"]}"',
                             generator.provider_page_html("Alibaba Cloud", []))
        finally:
            generator.MODEL_PRICING_CATALOG = catalog


if __name__ == "__main__":
    unittest.main()
