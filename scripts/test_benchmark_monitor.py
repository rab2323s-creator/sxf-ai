#!/usr/bin/env python3
"""Offline tests for S7, including the actual committed evaluation catalog."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import benchmark_monitor as b
from pricing_integrity_monitor import observation_record

ROOT = Path(__file__).resolve().parents[1]
INTRO = '<h1>Artificial Analysis Intelligence Benchmarking Methodology</h1>'
H2 = '<h2>Artificial Analysis Intelligence Index</h2>'
def html(version):
    return (INTRO + '<h3>Artificial Analysis Intelligence Index v'+version+'</h3>' + H2 +
            '<p>References to version v4.3.2</p><h3>Artificial Analysis Intelligence Index v4.3.2</h3>').encode()

class Tests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "data/model-evaluations.json").read_text())

    def report(self, result, previous=None):
        before = deepcopy(self.data)
        r = b.build_report(self.data, result, previous or {}, observation_record)
        self.assertEqual(self.data, before)
        return r

    def test_explicit_heading(self):
        self.assertEqual(b.current_version(html("5.0.2")), "5.0.2")
        self.assertEqual(b.current_version(html("12.1")), "12.1")
        self.assertIsNone(b.current_version(b"<h3>Artificial Analysis Intelligence Index v5.0.2</h3>"))
        self.assertIsNone(b.current_version((INTRO+H2+'<h3>Artificial Analysis Intelligence Index v4.3.2</h3>').encode()))
        self.assertIsNone(b.current_version((INTRO+'<h3>Artificial Analysis Intelligence Index v5</h3><h3>Artificial Analysis Intelligence Index v6</h3>'+H2).encode()))

    def test_first_baseline_detects_unrepresented_version(self):
        r = self.report({"sha256": "a"*64, "observed_version": "999.1"})
        self.assertEqual(r["observation"]["state"], "baseline")
        self.assertEqual(r["state"], "version_review")
        self.assertGreater(r["historical_observations"], 0)

    def test_known_version_and_fingerprint_change(self):
        baseline = self.report({"sha256": "a"*64, "observed_version": "999.1"})
        version = baseline["catalog_versions"][0]
        r = self.report({"sha256": "a"*64, "observed_version": version})
        self.assertEqual(r["state"], "available")
        changed = self.report({"sha256": "b"*64, "observed_version": version}, r)
        self.assertEqual(changed["state"], "methodology_review")
        self.assertEqual(self.report({"sha256": "b"*64, "observed_version": version}, changed)["state"], "methodology_review")

    def test_failure_retains_history_but_not_current_version(self):
        old = self.report({"sha256": "a"*64, "observed_version": "999.1"})
        new = self.report({"error": "Unavailable"}, old)
        self.assertEqual(new["state"], "unavailable")
        self.assertIsNone(new["observed_version"])
        self.assertEqual(new["observation"]["last_successful_sha256"], "a"*64)

    def test_reviewed_methodology_and_score_catalog_are_independent(self):
        def report(version):
            return b.build_report(
                self.data, {"sha256": "a" * 64, "observed_version": version},
                {}, observation_record, reviewed_version="5.0.2",
            )
        checked = report("5.0.2")
        self.assertEqual(checked["state"], "available")
        self.assertEqual(checked["catalog_versions"], ["4.3.2"])
        self.assertEqual(checked["reviewed_version"], "5.0.2")
        self.assertEqual(report("4.3.2")["state"], "version_review")
        self.assertEqual(report("5.1")["state"], "version_review")

    def test_cross_origin_redirect_rejected(self):
        self.assertIsNone(b.SameOriginRedirect().redirect_request(None,None,301,"",{},"https://other.invalid/"))

if __name__ == "__main__":
    unittest.main()
