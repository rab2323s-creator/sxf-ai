#!/usr/bin/env python3
"""Offline regression for official-source monitoring across successive fetches."""
import sys
import unittest
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pricing_integrity_monitor import observation_record, review_queue, fingerprint


class MonitorTests(unittest.TestCase):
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

    def test_empty_document_is_not_evidence(self):
        with self.assertRaises(ValueError):
            fingerprint(b"<html>blocked</html>", "text/html")


if __name__ == "__main__":
    unittest.main()
