#!/usr/bin/env python3
"""Offline review contract: evidence, chronology, idempotency and history."""
import copy
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
import subprocess
import textwrap
import shutil
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_weekly_pricing_review import plan, read_reports, LEDGER
from model_history import build_initial_history, sync_history
from pricing_rate_review import standard_observation_period
from build_model_catalog import validate_standard_observations
from sitemap_lastmod import refresh_existing_sitemap, validate_sitemap_state

TODAY = date(2026, 12, 29)
SOURCE = "https://aistudio.google.com/docs/pricing.md"
MODEL = {
    "model_id": "gemini-test", "provider": "Google", "model": "Test",
    "family": "Gemini", "pricing_status": "official-paid",
    "lifecycle": {"status": "current"}, "calculator_eligible": True,
    "pricing_basis": {"meter": "tokens", "quantity": 1000000,
                      "dimensions": ["input", "output"], "display_unit": "per 1 million tokens"},
    "pricing": {"standard": [{"start": "2026-09-01", "end": "2026-10-01", "input": 3, "output": 6},
                             {"start": "2026-10-02", "end": None, "input": 2, "output": 4}]},
    "provenance": {"verified_at": "2026-11-01",
                   "evidence": {"pricing": SOURCE, "model_identity": SOURCE}},
    "official_sources": [SOURCE],
}
MANIFEST = {"source_verified": "2026-12-24", "provenance": {"standard_token_reviews": {}}}
LEDGER_EMPTY = {"schema_version": "1.0", "observations": []}


def fixture(new=2, omitted=False, documented=False):
    first = {"dimension": "input", "catalog_amount": 2, "observed_usd": new,
             "status": "match" if new == 2 else "difference"}
    if documented:
        first["documented_transition"] = {"effective_from": "2026-12-20",
                                          "previous_usd": "2", "observed_usd": str(new)}
    fields = [first]
    if not omitted:
        fields.append({"dimension": "output", "catalog_amount": 4, "observed_usd": 4, "status": "match"})
    return {"provider": "Google", "source": SOURCE, "observed_at": "2026-12-29T07:00:00Z",
            "source_sha256": "a" * 64, "state": "available", "publication": "evidence_only",
            "models": [{"model_id": "gemini-test", "status": "stored_values_match" if new == 2 else "review_required",
                        "fields": fields}]}


class ReviewTests(unittest.TestCase):
    def run_plan(self, reports, model=None, manifest=None, ledger=None):
        return plan({"models": [copy.deepcopy(model or MODEL)]},
                    copy.deepcopy(manifest or MANIFEST), copy.deepcopy(ledger or LEDGER_EMPTY),
                    reports, [], TODAY)

    def test_match_renews_only_price_date(self):
        manifest, ledger, prices, report = self.run_plan([fixture()])
        self.assertEqual(MODEL["provenance"]["verified_at"], "2026-11-01")
        self.assertEqual(manifest["provenance"]["standard_token_reviews"]["gemini-test"]["verified_at"], "2026-12-29")
        self.assertFalse(prices)
        self.assertEqual(ledger, LEDGER_EMPTY)
        self.assertEqual(report["price_only_reviews_proposed"], ["gemini-test"])
        again, _, _, report = self.run_plan([fixture()], manifest=manifest)
        self.assertEqual(again, manifest)
        self.assertEqual(report["price_only_reviews_proposed"], [])

    def test_undated_change_is_proposed_and_deduplicated(self):
        manifest, ledger, prices, report = self.run_plan([fixture(1)])
        pricing = prices["gemini-test"]
        self.assertEqual(pricing["standard"], MODEL["pricing"]["standard"])
        obs = pricing["standard_observations"][0]
        self.assertEqual(obs["rates"], {"input": 1, "output": 4})
        self.assertIsNone(obs["effective_from"])
        self.assertEqual(obs["previous_verified_at"], "2026-11-01")
        self.assertEqual(report["observed_price_changes_proposed"], ["gemini-test"])
        self.assertEqual(manifest["provenance"]["standard_token_reviews"]["gemini-test"]["verified_at"], "2026-12-29")
        updated = {**MODEL, "pricing": pricing}
        validate_standard_observations(updated, "fixture")
        old = pricing["standard"][-1]
        for target in ("2026-11-02", "2026-12-28", "2026-12-31"):
            self.assertIsNone(standard_observation_period(pricing, old, target, "2026-12-30"))
        self.assertEqual(standard_observation_period(pricing, old, "2026-11-01", "2026-12-30"), old)
        for target in ("2026-12-29", "2026-12-30"):
            self.assertEqual(standard_observation_period(pricing, old, target, "2026-12-30")["input"], 1)
        history = build_initial_history({"source_verified": "2026-12-24", "models": [MODEL]})
        synced, events = sync_history({**manifest, "models": [updated]}, history)
        self.assertEqual(synced["events"][:-1], history["events"])
        self.assertEqual(events[0]["verified_at"], "2026-12-29")
        self.assertEqual(events[0]["changes"][0]["field"], "pricing")
        self.assertEqual(updated["provenance"], MODEL["provenance"])
        matched = fixture(1)
        matched["models"][0]["fields"][0].update(catalog_amount=1, status="match")
        matched["models"][0]["status"] = "stored_values_match"
        _, _, repeated, _ = self.run_plan([matched], model=updated, manifest=manifest, ledger=ledger)
        self.assertFalse(repeated)
        self.assertEqual(report["summary"]["changed"], 1)
        self.assertIsNone(ledger["observations"][0]["effective_from"])
        self.assertEqual(ledger["observations"][0]["review_status"], "pending")
        replay = fixture(1)
        replay["source_sha256"] = "b" * 64
        replay["observed_at"] = "2026-12-29T08:00:00Z"
        _, again, _, report = self.run_plan([replay], ledger=ledger)
        self.assertEqual(again, ledger)
        self.assertFalse(report["new_difference_observations"])

    def test_dated_change_preserves_historical_periods_and_history(self):
        manifest, ledger, prices, report = self.run_plan([fixture(1, documented=True)])
        periods = prices["gemini-test"]["standard"]
        self.assertEqual(periods[0], MODEL["pricing"]["standard"][0])
        self.assertEqual(periods[1], {**MODEL["pricing"]["standard"][1], "end": "2026-12-19"})
        self.assertEqual(periods[2], {"start": "2026-12-20", "end": None, "input": 1, "output": 4})
        self.assertEqual(ledger["observations"][0]["effective_from"], "2026-12-20")
        self.assertEqual(report["dated_price_changes_proposed"], ["gemini-test"])
        before = {"source_verified": "2026-12-24", "models": [MODEL]}
        history = build_initial_history(before)
        after_model = copy.deepcopy(MODEL)
        after_model["pricing"]["standard"] = periods
        after = {**manifest, "models": [after_model]}
        synced, events = sync_history(after, history)
        self.assertEqual(synced["events"][:-1], history["events"])
        self.assertEqual(events[0]["verified_at"], "2026-12-29")
        self.assertEqual(events[0]["changes"][0]["field"], "pricing")
        self.assertEqual(after_model["provenance"], MODEL["provenance"])
        # A price review cannot authorize unrelated changes or rewrite history.
        for change in ("model", "history"):
            broken = copy.deepcopy(after)
            if change == "model":
                broken["models"][0]["model"] = "Changed"
            else:
                broken["models"][0]["pricing"]["standard"][0]["input"] = 10
            with self.assertRaises(RuntimeError):
                sync_history(broken, history)

    def test_missing_partial_ambiguous_regional_or_unidentified(self):
        regional = {**MODEL, "pricing": {**MODEL["pricing"], "regional": {"contracts": []}}}
        ambiguous = fixture()
        ambiguous["models"][0]["additional_published_fields"] = [{"dimension": "cache_write", "observed_usd": "3"}]
        wrong_scope = fixture(1)
        wrong_scope["models"][0]["scope"] = "US-only"
        for reports, model in [([wrong_scope], MODEL), ([], MODEL), ([fixture(omitted=True)], MODEL),
                               ([fixture(), fixture()], MODEL), ([ambiguous], MODEL),
                               ([fixture()], regional), ([fixture(1, omitted=True, documented=True)], MODEL),
                               ([fixture(1, documented=True)], regional)]:
            manifest, _, prices, _ = self.run_plan(reports, model=model)
            self.assertEqual(manifest, MANIFEST)
            self.assertFalse(prices)

    def test_wrong_old_or_effective_date_cannot_change_price(self):
        for changed in ({"previous_usd": "5"}, {"effective_from": "2027-01-01"},
                        {"effective_from": "2026-10-01"}):
            report = fixture(1, documented=True)
            report["models"][0]["fields"][0]["documented_transition"].update(changed)
            manifest, _, prices, _ = self.run_plan([report])
            self.assertEqual(manifest, MANIFEST)
            self.assertFalse(prices)


    def test_selective_render_refreshes_sitemap_after_restoring_unrelated_pages(self):
        # Exercise the actual production staging tail in an isolated Git repo.
        # Full-site rendering can modify both allowed catalog pages and signals.
        repository = Path(__file__).resolve().parents[1]
        workflow = (repository / ".github/workflows/weekly-pricing-review.yml").read_text()
        start = "          # Keep only catalog consumers"
        end = "      - name: Validate the proposed catalog and downstream calculations"
        stage_tail = textwrap.dedent(start + workflow.split(start, 1)[1].split(end, 1)[0])
        base = "https://sxf.si"
        price_url, signal_url = base + "/models/example/", base + "/signals/example/"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def put(relative, content):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            def run(*args):
                subprocess.run(args, cwd=root, check=True, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
            def page(title):
                return "<html><head><title>" + title + "</title></head><body><main><h1>" + title + "</h1></main></body></html>"
            price = "models/example/index.html"
            signal = "signals/example/index.html"
            put(price, page("Old price"))
            put(signal, page("Approved signal"))
            for path in ("data/model-catalog/manifest.json", "data/model-pricing.json",
                         "data/model-index.json", "data/model-reverification.json",
                         "data/model-history.json", "api/v1/models.json",
                         "providers/example/index.html", "compare/example/index.html",
                         "tools/example/index.html"):
                put(path, "{}")
            put("sitemap.xml", '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "".join(f"  <url><loc>{url}</loc><lastmod>2026-01-01</lastmod></url>\n"
                          for url in (price_url, signal_url)) + "</urlset>\n")
            (root / "scripts").mkdir()
            shutil.copyfile(repository / "scripts/sitemap_lastmod.py", root / "scripts/sitemap_lastmod.py")
            sitemap = root / "sitemap.xml"
            state = root / "data/sitemap-lastmod-state.json"
            refresh_existing_sitemap(sitemap, base)
            baseline = json.loads(state.read_text())["pages"]
            run("git", "init", "-q")
            run("git", "add", ".")
            run("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-qm", "approved baseline")
            put(price, page("New verified price"))
            put(signal, page("Unrelated temporary render"))
            refresh_existing_sitemap(sitemap, base)
            run("bash", "-ec", stage_tail)
            validate_sitemap_state(sitemap, base)
            final = json.loads(state.read_text())["pages"]
            self.assertEqual((root / signal).read_text(), page("Approved signal"))
            self.assertEqual(final[signal_url], baseline[signal_url])
            self.assertNotEqual(final[price_url]["hash"], baseline[price_url]["hash"])
            self.assertEqual((root / price).read_text(), page("New verified price"))
            staged = subprocess.check_output(["git", "diff", "--cached", "--name-only"],
                                             cwd=root, text=True).splitlines()
            self.assertEqual(set(staged), {price, "sitemap.xml", "data/sitemap-lastmod-state.json"})

    def test_report_reader_rejects_bad_sources_and_missing_reports(self):
        now = datetime.now(timezone.utc)
        valid = fixture()
        valid["observed_at"] = now.isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "official-anthropic-google-prices.json"
            for bad in ({"source": "https://example.com/prices"}, {"state": "unavailable"},
                        {"source_sha256": "not-a-hash"}, {"observed_at": "2020-01-01T00:00:00Z"}):
                path.write_text(json.dumps({"schema_version": "1.0", "reports": [{**valid, **bad}]}))
                reports, failures = read_reports(directory, now.date())
                self.assertFalse(reports)
                self.assertTrue(failures)
            path.write_text(json.dumps({"schema_version": "1.0", "reports": [valid]}))
            self.assertEqual(len(read_reports(directory, now.date())[0]), 1)


if __name__ == "__main__":
    unittest.main()
