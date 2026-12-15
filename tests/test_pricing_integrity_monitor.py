#!/usr/bin/env python3
"""Offline regression for official-source monitoring across successive fetches."""
import sys
import json
import unittest
from pathlib import Path
from datetime import date
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pricing_integrity_monitor import (GOOGLE_PRICING, GOOGLE_PRICING_FALLBACK,
    fingerprint, monitored_urls, observation_record, observe_pricing_document, pending_model_count, review_queue)

from lifecycle_monitor import validate_sources, lifecycle_observation, lifecycle_report


class MonitorTests(unittest.TestCase):
    def test_dynamic_video_fingerprint(self):
        from pricing_integrity_monitor import kling_fingerprint
        price = "Video API Model Version Kling " + "Rate 1.2 Units/s " * 8 + "More Pricing"
        self.assertEqual(kling_fingerprint(price), kling_fingerprint(price + "Cookie preferences"))
        self.assertNotEqual(kling_fingerprint(price), kling_fingerprint(price.replace("1.2", "2.1")))
        with self.assertRaises(ValueError):
            kling_fingerprint(price.replace("More Pricing", ""))

    def test_change_stays_pending(self):
        baseline = observation_record({"sha256": "a"}, {}, ["model"])
        self.assertEqual(baseline["state"], "baseline")
        self.assertFalse(baseline["pending_change"])
        changed = observation_record({"sha256": "b"}, baseline, ["model"])
        self.assertEqual(changed["state"], "changed")
        self.assertTrue(changed["pending_change"])
        stable = observation_record({"sha256": "b"}, changed, ["model"])
        self.assertEqual(stable["state"], "unchanged")
        self.assertTrue(stable["pending_change"])
        unavailable = observation_record({"error": "timeout"}, stable, ["model"])
        self.assertEqual(unavailable["state"], "unavailable")
        self.assertEqual(unavailable["last_successful_sha256"], "b")
        self.assertTrue(unavailable["pending_change"])
        recovered = observation_record({"sha256": "b"}, unavailable, ["model"])
        self.assertTrue(recovered["pending_change"])

    def test_legacy_change_record_is_retained(self):
        result = observation_record({"sha256": "b"}, {"sha256": "b", "state": "changed"}, ["model"])
        self.assertTrue(result["pending_change"])

    def test_unchanged_baseline_is_not_change(self):
        result = observation_record({"sha256": "a"}, {"sha256": "a", "state": "baseline"}, ["model"])
        self.assertFalse(result["pending_change"])

    def test_expired_price_requires_review(self):
        model = {"model_id": "test", "provider": "Example", "pricing_status": "official-paid",
                 "provenance": {"verified_at": "2026-11-29", "evidence": {"pricing": "https://example.com"}},
                 "lifecycle": {"status": "current"}, "pricing": {"standard": [{"start": "2026-11-01", "end": "2026-11-30"}]}}
        rows = review_queue([model], date(2026, 12, 1))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["no_active_period"])

    def test_service_tier_window_and_sources(self):
        source = "https://example.com/tier"
        contract = "https://example.com/region"
        lifecycle = "https://example.com/lifecycle"
        model = {"model_id": "test", "provider": "Example", "pricing_status": "official-paid",
                 "provenance": {"verified_at": "2026-12-01", "evidence": {"pricing": source}},
                 "lifecycle": {"status": "current"}, "pricing": {"regional": {"contracts": [{"source_url": contract}]}},
                 "service_tiers": {"Flex": {"source_url": source, "valid_through": "2026-12-07",
                                            "scheduled": {"start": "2026-12-10"}}}}
        ending = review_queue([model], date(2026, 12, 4))[0]["service_tier_windows"]
        self.assertEqual(ending, [{"tier": "Flex", "valid_through": "2026-12-07", "scheduled_start": "2026-12-10",
                                   "status": "ending", "source_url": source}])
        expired = review_queue([model], date(2026, 12, 8))[0]["service_tier_windows"]
        self.assertEqual(expired[0]["status"], "expired")
        self.assertEqual(review_queue([model], date(2026, 12, 10)), [])
        self.assertEqual(monitored_urls([model], [{"source_url": lifecycle, "model_id": "test"}]),
                         {source: ["test"], contract: ["test"], lifecycle: ["test"]})

    def test_official_fallback_recovers_unreadable_primary(self):
        with patch("pricing_integrity_monitor.observe", side_effect=[{"error": "HTTP 429"}, {"sha256": "b"}]) as fetch:
            result = observe_pricing_document(GOOGLE_PRICING)
        self.assertEqual(fetch.call_args_list[1].args, (GOOGLE_PRICING_FALLBACK,))
        self.assertEqual(result["fallback_source"], GOOGLE_PRICING_FALLBACK)
        self.assertEqual(result["primary_error"], "HTTP 429")
        prior = {"fingerprints": {"primary": "stable"}, "state": "unavailable"}
        baseline = observation_record(result, prior, ["model"])
        self.assertEqual(baseline["state"], "baseline")
        self.assertFalse(baseline["pending_change"])
        outage = observation_record({"error": "outage"}, baseline, ["model"])
        recovered = observation_record({**result, "sha256": "new fallback"}, outage, ["model"])
        self.assertEqual(recovered["state"], "changed")
        self.assertTrue(recovered["pending_change"])

    def test_lifecycle_markdown_and_unexpected_redirect(self):
        url = "https://aistudio.google.com/docs/deprecations#embedding-models"
        for host in ("aistudio.google.com", "example.net"):
            with patch("pricing_integrity_monitor.observe", side_effect=[
                {"error": "empty shell"}, {"sha256": "b", "resolved_url": "https://" + host + "/docs/deprecations"}
            ]):
                result = observe_pricing_document(url)
                self.assertEqual("sha256" in result, host == "aistudio.google.com")

    def test_pending_coverage_excludes_non_current_and_duplicate_identities(self):
        def candidate(model, status="pending", lifecycle=None):
            return {"provider": "Example", "observed_identity": {"provider_native_id": model},
                    "change_type": "new_model", "review": {"status": status},
                    "identity_resolution": {"status": "new"}, "evidence": [{"source_type": "official_model_doc"}],
                    "diff": {"lifecycle": {"after": {"status": lifecycle}}}}
        rows = [candidate("new"), candidate("new"), candidate("existing"), candidate("old", lifecycle="deprecated"),
                candidate("rejected", status="rejected"), candidate("retired", lifecycle="redirected")]
        self.assertEqual(pending_model_count(rows, {"existing"}), 1)

    def test_lifecycle_registry_current_catalog(self):
        root = Path(__file__).resolve().parents[1]
        models = json.loads((root / "data/model-pricing.json").read_text())["models"]
        config = json.loads((root / "data/lifecycle-sources.json").read_text())
        sources = validate_sources(config, {m["provider"] for m in models})
        self.assertGreaterEqual(len(sources), 10)

    def test_lifecycle_source_signal_persists_without_model_inference(self):
        source = {"id": "test", "provider": "Example", "url": "https://example.com/retirements", "kind": "deprecation_list"}
        def build(digest, old):
            return lifecycle_report([source], {"test": digest}, old, [{"provider": "Example", "model_id": "test-model"}],
                                    [], date(2026, 12, 9), observation_record)
        first = build({"sha256": "a"}, {})
        self.assertEqual(first["signals"], [])
        second = build({"sha256": "b"}, first)
        self.assertEqual(second["signals"][0]["change_type"], "lifecycle_change")
        self.assertIsNone(second["signals"][0]["model_id"])
        self.assertEqual(second["signals"][0]["scope"], "source")
        third = build({"error": "timeout"}, second)
        self.assertEqual(third["summary"]["unavailable"], 1)
        self.assertEqual(len(third["signals"]), 1)
        self.assertEqual(third["publication"], "review_only")

    def test_lifecycle_redirect_and_source_replacement(self):
        source = {"id": "test", "provider": "Example", "url": "https://example.com/retirements", "kind": "deprecation_list"}
        first = lifecycle_observation(source, {"sha256": "a"}, {}, observation_record)
        redirect = lifecycle_observation(source, {"sha256": "b", "resolved_url": "https://other.example/"},
                                         first, observation_record)
        self.assertEqual(redirect["state"], "unavailable")
        self.assertFalse(redirect["pending_change"])
        replacement = lifecycle_observation({**source, "url": "https://example.com/new"}, {"sha256": "b"},
                                            first, observation_record)
        self.assertEqual(replacement["state"], "baseline")

    def test_lifecycle_known_transition_reminders(self):
        model = {"provider": "Example", "model_id": "test-model"}
        transition = {"model_id": "test-model", "kind": "earliest-retirement", "effective_at": "2026-12-20",
                      "source_url": "https://example.com/retirements"}
        report = lifecycle_report([], {}, {}, [model], [transition], date(2026, 12, 9), observation_record)
        self.assertEqual(report["recorded_transition_reminders"][0]["days_until"], 11)
        self.assertEqual(report["recorded_transition_reminders"][0]["kind"], "earliest-retirement")
        self.assertEqual(report["coverage"]["not_configured"], ["Example"])
        self.assertEqual(report["signals"], [])

    def test_empty_document_is_not_evidence(self):
        with self.assertRaises(ValueError):
            fingerprint(b"<html>blocked</html>", "text/html")


if __name__ == "__main__":
    unittest.main()
