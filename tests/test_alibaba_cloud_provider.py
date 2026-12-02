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
from alibaba_cloud_provider_page import CONTENT, DESCRIPTION, ROUTE, SECTIONS, TITLE, has_weights, rate_rows, review_status
from datetime import date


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
        refs = data["reference"]
        priced = sum(model.get("pricing_status") == "official-paid" and
                     bool(rate_rows(model, refs.get(model["model_id"], {}))) for model in self.models)
        weights = sum(has_weights(model, refs.get(model["model_id"], {})) for model in self.models)
        active = sum(model["lifecycle"]["status"] == "current" for model in self.models)
        for key, value in (("tracked", len(self.models)), ("priced", priced), ("weights", weights), ("active", active)):
            self.assertIn(f'data-coverage="{key}">{value}</dd>', page)
        queue = json.loads((ROOT / "data/model-candidates/queue.json").read_text())
        for candidate in queue["candidates"]:
            if candidate["provider"] == "Alibaba Cloud" and candidate["review"]["status"] == "pending":
                native_id = candidate["observed_identity"]["provider_native_id"]
                if native_id not in catalog_ids:
                    self.assertNotIn(f'data-model-id="{native_id}"', page)
        self.assertIn("Newest model verification", page)
        self.assertIn("Newest approved rate observation", page)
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
            future["lifecycle"] = {"status": "deprecated"}
            specialist = {
                **future, "model_id": "test-qwen-image", "model": "Test image",
                "sxf_url": "/models/test-qwen-image/", "capabilities": ["image-generation"],
                "access": {"open_weight": True}, "pricing_status": "official-paid",
                "pricing": {"standard": [{"start": "2026-01-02", "rates": {"image": 0.04}}]},
                "pricing_basis": {"meter": "images", "quantity": 1, "dimensions": ["image"], "display_unit": "per image"},
            }
            generator.MODEL_PRICING_CATALOG["models"] = updated + [future, specialist]
            page = generator.provider_page_html("Alibaba Cloud", [])
            self.assertIn("Test &lt;Qwen&gt;", page)
            new_row = re.search(r'data-model-id="test-qwen-new".*?</tr>', page, re.S).group()
            self.assertIn("Unpublished", new_row)
            self.assertIn("Access unrecorded", new_row)
            self.assertIn("No stored rate", new_row)
            self.assertIn("$0.123456", page)
            self.assertIn(f'"numberOfItems":{len(updated) + 2}', page)
            self.assertIn(f'data-coverage="tracked">{len(updated) + 2}', page)
            self.assertIn('data-use="Image generation"', page)
            self.assertIn('data-lifecycle="deprecated"', new_row)
            self.assertIn('data-specialist hidden', page)
            self.assertIn('image USD 0.04', page)
            text_options = re.search(r'<select name="compare">(.*?)</select>', page).group(1)
            self.assertNotIn('test-qwen-image', text_options)
            generator.MODEL_PRICING_CATALOG["models"] = updated[1:]
            self.assertNotIn(f'data-model-id="{updated[0]["model_id"]}"',
                             generator.provider_page_html("Alibaba Cloud", []))
        finally:
            generator.MODEL_PRICING_CATALOG = catalog

    def test_supplemental_price_observations(self):
        from decimal import Decimal
        from regional_pricing import regional_rate_rows
        from build_model_catalog import CatalogError, validate_model

        data = json.loads((CONTENT / "alibaba-cloud-rate-observations.json").read_text())
        archive = json.loads((ROOT / "data/model-candidates/approved-alibaba-2026-12-02.json").read_text())
        prior = {c["observed_identity"]["provider_native_id"]:
                 c["diff"]["pricing"]["after"].get("unapproved_regional_observation")
                 for c in archive["approved_candidates"]
                 if isinstance(c.get("diff", {}).get("pricing", {}).get("after"), dict)}
        models = {model["model_id"]: model for model in self.models}
        seen = set()
        for observation in data["observations"]:
            model_id = observation["model_id"]
            self.assertIn(model_id, models)
            self.assertNotIn(model_id, seen)
            seen.add(model_id)
            self.assertEqual(observation["currency"], "USD")
            self.assertIsNone(observation["effective_from"])
            self.assertEqual(urlsplit(observation["source_url"]).hostname, "www.alibabacloud.com")
            self.assertIn(observation["source_url"], models[model_id]["official_sources"])
            date.fromisoformat(observation["reviewed_on"])
            self.assertTrue(observation["contracts"])
            for contract in observation["contracts"]:
                self.assertTrue(contract["regions"])
                self.assertTrue(contract["rates"])
                for amount, unit in contract["rates"].values():
                    self.assertIsInstance(amount, str)
                    value = Decimal(amount)
                    self.assertTrue(value.is_finite() and value > 0)
                    self.assertIn(unit, {"Per 1M tokens", "Per image", "Per 10,000 characters", "Per second"})
        for model_id in ("qwen3.8-27b", "qwen-image-2.1-pro", "qwen3-tts-flash", "qwen3-asr-flash"):
            observation = next(o for o in data["observations"] if o["model_id"] == model_id)
            expected = copy.deepcopy(prior[model_id])
            if model_id == "qwen-image-2.1-pro":
                next(c for c in expected["contracts"] if c["scope"] == "China")["request_band"] = "Beijing listed rate; scope label differs in pricing guide"
            self.assertEqual({key: value for key, value in observation.items() if key != "model_id"}, expected)
        q35 = next(o for o in data["observations"] if o["model_id"] == "qwen3.5-397b-a17b")
        self.assertEqual({c.get("request_band") for c in q35["contracts"] if c["scope"] == "Global"},
                         {"1–128,000 input tokens", "128,001–256,000 input tokens"})
        approved = json.loads((ROOT / "data/model-candidates/approved-alibaba-regional-2026-12-02.json").read_text())
        self.assertEqual(set(approved["approved_models"]), seen)
        from hashlib import sha256
        original = (ROOT / approved["evidence"]).read_bytes()
        self.assertEqual(sha256(original).hexdigest(), approved["evidence_sha256"])
        rate_ids = {"Input":"input", "Output":"output", "Input(Implicit Cache)":"cached_input",
                    "Explicit Cache Read":"explicit_cache_read", "Explicit Cache Creation":"explicit_cache_creation",
                    "Image Generation":"image", "TTS":"character", "Audio Duration":"second"}
        for observation in data["observations"]:
            mid = observation["model_id"]
            regional = models[mid]["pricing"]["regional"]
            encoded = json.dumps(regional, sort_keys=True, separators=(",", ":")).encode()
            self.assertEqual(sha256(encoded).hexdigest(), approved["approved_models"][mid]["record_sha256"])
            for index, row in enumerate(observation["contracts"]):
                contracts = [item for item in regional["contracts"] if item["scope"] == row["scope"]]
                if mid == "qwen-image-2.1-pro" and row["scope"] == "China":
                    self.assertFalse(contracts)
                    continue
                contract, = contracts
                self.assertEqual(contract["regions"], row["regions"])
                band_index = sum(item["scope"] == row["scope"] for item in observation["contracts"][:index])
                rates = contract["bands"][band_index]["rates"] if "bands" in contract else contract["rates"]
                for key, (amount, _) in row["rates"].items():
                    self.assertEqual(Decimal(str(rates[rate_ids[key]])), Decimal(amount))
        self.assertTrue(all(models[mid]["pricing"]["regional"]["effective_from"] is None for mid in seen))
        self.assertNotIn("qwen-observed-rates", self.page)
        self.assertNotIn("data-regional-observation-lab", self.page)
        self.assertEqual(sum(len(list(regional_rate_rows(models[mid]))) for mid in seen), 18)
        for mid in seen:
            model = models[mid]
            for scope, regions, band, rates, observed, unit, source in regional_rate_rows(model):
                self.assertIn(f"Observed Standard · {scope}", self.page)
                self.assertIn(source, self.page)
                self.assertIn(unit, self.page)
            detail = (ROOT / model["sxf_url"].strip("/") / "index.html").read_text()
            self.assertIn("Verified list-price observations", detail)
            self.assertIn("Effective start dates are unknown", detail)
        invalid = copy.deepcopy(models["qwen3.5-397b-a17b"])
        invalid["pricing"]["regional"]["contracts"][0]["bands"][1]["min_input_tokens"] -= 1
        with self.assertRaisesRegex(CatalogError, "contiguous"):
            validate_model(invalid, "Alibaba Cloud", set(), set())

    def test_structured_token_plan_and_review_cutoff(self):
        plan = json.loads((CONTENT / "alibaba-cloud-token-plan.json").read_text())
        self.assertEqual(len(plan["editions"]), 2)
        for edition in plan["editions"]:
            self.assertIn(edition["source"], self.page)
            for tier in edition["tiers"]:
                self.assertIn(f'<td>{tier["name"]}</td>', self.page)
                self.assertIn(f'{tier["monthly_credits"]:,}', self.page)
        self.assertIn(plan["credit_example"]["source"], self.page)
        self.assertEqual(review_status("2026-12-02", 30, date(2026, 12, 31)), "Within review window")
        self.assertEqual(review_status("2026-12-02", 30, date(2027, 1, 1)), "Reverification due")


if __name__ == "__main__":
    unittest.main()
