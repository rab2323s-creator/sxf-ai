#!/usr/bin/env python3
"""Offline synthetic fixtures for daily reporting. No network or provider calls."""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_daily_data_report as daily

NOW = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
SHA = "a" * 40


class DailyReportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inputs = self.root / "inputs"
        self.addCleanup(self.temp.cleanup)
        self.history = {name: [self.run_record(1), self.run_record(2, 6)] for name in daily.WORKFLOWS}
        self.put("data/model-pricing.json", {"source_verified": "2026-12-09", "models": [{
            "model_id": "test-model", "provider": "Test", "model": "Test",
            "provenance": {"verified_at": "2026-12-09", "evidence": {"pricing": "https://example.test/prices"}},
            "lifecycle": {"status": "current"}, "pricing_status": "official-paid"}]})
        self.put("data/model-candidates/queue.json", {"candidates": []})
        self.put("data/local-llm-catalog.json", {"generatedAt": "2026-12-09", "verification": {"failedRepositories": []}})
        self.put("data/model-lifecycle.json", {"transitions": []})
        for name, hours in (("monitor", 1), ("previous", 7)):
            self.put("inputs/" + name + "/report.json", {"checked_at": (NOW-timedelta(hours=hours)).isoformat(),
                "observations": {"https://example.test/prices": {"state": "unchanged", "pending_change": False}},
                "lifecycle": {"publication": "review_only", "observations": {"test": {"provider": "Test", "state": "unchanged", "pending_change": False}}, "recorded_transition_reminders": []}})
        self.edit("inputs/monitor/report.json", lambda x: x.update(benchmark_methodology={
            "schema_version": 1, "publication": "review_only", "coverage": "composite_index_only",
            "state": "available", "catalog_versions": ["4.3.2"], "observed_version": "4.3.2",
            "historical_observations": 1}))
        for name in daily.OFFICIAL:
            self.put("inputs/monitor/" + name, {"observed_at": NOW.isoformat(), "state": "available",
                "models": [{"model_id": "test-model", "status": "stored_values_match", "fields": [{"status": "match"}]}]})
        self.put("inputs/monitor/pending-candidates.json", {"candidates": []})
        self.put("inputs/monitor/data-engine.json", {"observed_at": NOW.isoformat(), "publication": "review_only",
            "sources": [{"kind": "official_document", "provider": "Test", "state": "available"}], "discovery": []})
        self.put("inputs/production/production-integrity.json", {"schema_version": 1, "checked_at": NOW.isoformat(),
            "reference_commit": SHA, "reference_status": "stable", "history_complete": True,
            "summary": {"state": "current", "checked": 1, "confirmed_paths": [], "counts": {
                "current": 1, "recent": 0, "mismatch": 0, "unavailable": 0, "indexing_header": 0,
                "invalid_response": 0, "deployment_pending": 0}},
            "rows": [{"path": "models/index.html", "state": "current"}]})
        self.put("inputs/audit/pricing-source-audit.json", {"checked_at_utc": NOW.isoformat(),
            "sources": [{"available": True}], "models": [{"audit_status": "cross_checked_third_party"}]})

    def put(self, path, value):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(value))

    def edit(self, path, mutate):
        obj = json.loads((self.root / path).read_text())
        mutate(obj)
        self.put(path, obj)

    def run_record(self, number, hours=1, conclusion="success"):
        return {"databaseId": number, "event": "schedule", "status": "completed",
                "conclusion": conclusion, "createdAt": (NOW-timedelta(hours=hours)).isoformat()}

    def report(self):
        return daily.build(self.root, self.inputs, NOW, SHA, self.history)

    def expect(self, code, level):
        matches = [r for r in self.report()["findings"] if r["code"] == code]
        self.assertEqual(len(matches), 1, matches)
        self.assertEqual(matches[0]["severity"], level)

    def test_baseline_deterministic(self):
        r = self.report()
        self.assertEqual(r["findings"], [])
        self.assertEqual(json.dumps(r, sort_keys=True), json.dumps(self.report(), sort_keys=True))
        self.assertEqual(r["sections"]["production_parity"]["state"], "current")

    def test_missing(self):
        (self.inputs / "monitor/report.json").unlink()
        self.expect("missing_source_fingerprints", "P2")
        self.assertEqual(self.report()["sections"]["source_fingerprints"]["state"], "unavailable")

    def test_stale(self):
        self.edit("inputs/audit/pricing-source-audit.json", lambda x: x.update(checked_at_utc="2026-12-01T00:00:00Z"))
        self.expect("missing_aggregator_audit", "P2")

    def test_lifecycle_change_is_review_only(self):
        self.edit("inputs/monitor/report.json", lambda x: x["lifecycle"]["observations"]["test"].update(pending_change=True))
        self.expect("lifecycle_source_change", "P2")
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_lifecycle_missing(self):
        self.edit("inputs/monitor/report.json", lambda x: x.pop("lifecycle"))
        self.expect("missing_lifecycle_monitor", "P2")

    def test_public_discovery_lead_is_not_candidate(self):
        self.edit("inputs/monitor/data-engine.json", lambda x: x["discovery"].append({
            "disposition": "official_document_only", "observations": [{"kind": "official_document"}],
            "display_name": "PRIVATE_UNTRUSTED_SENTINEL"}))
        self.expect("public_document_review", "P2")
        report = self.report()
        self.assertEqual(report["sections"]["public_discovery"]["document_review_leads"], 1)
        self.assertEqual(report["sections"]["monitor_candidates"]["ids_not_in_queue"], 0)
        self.assertNotIn("PRIVATE_UNTRUSTED_SENTINEL", json.dumps(report))

    def test_public_discovery_partial(self):
        self.edit("inputs/monitor/data-engine.json", lambda x: x["sources"][0].update(state="unavailable"))
        self.expect("public_discovery_partial", "P2")
        self.assertEqual(self.report()["sections"]["public_discovery"]["state"], "partial")

    def test_public_discovery_missing(self):
        (self.inputs / "monitor/data-engine.json").unlink()
        self.expect("missing_public_discovery", "P2")

    def test_production_missing(self):
        (self.inputs / "production/production-integrity.json").unlink()
        self.expect("missing_production_parity", "P2")
        self.assertFalse(daily.complete_critical_evidence(self.report()))

    def test_production_discrepancy(self):
        def drift(x):
            x["summary"].update(state="attention", confirmed_paths=["models/index.html"])
            x["summary"]["counts"].update(current=0, mismatch=1)
            x["rows"][0]["state"] = "mismatch"
        self.edit("inputs/production/production-integrity.json", drift)
        self.expect("production_repeated_discrepancy", "P1")

    def test_production_first_difference_not_p1(self):
        def drift(x):
            x["summary"].update(state="attention")
            x["summary"]["counts"].update(current=0, mismatch=1)
            x["rows"][0]["state"] = "mismatch"
        self.edit("inputs/production/production-integrity.json", drift)
        self.expect("production_review", "P2")
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_production_inconsistent_artifact(self):
        self.edit("inputs/production/production-integrity.json", lambda x: x["summary"]["counts"].update(current=2))
        self.expect("missing_production_parity", "P2")

    def test_production_reference_moved(self):
        self.edit("inputs/production/production-integrity.json", lambda x: (x.update(reference_status="advanced"),
                  x["summary"].update(state="inconclusive")))
        self.expect("production_review", "P2")
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_no_close_on_unknown_evidence(self):
        (self.inputs / "production/production-integrity.json").unlink()
        report = self.report()
        existing = {"number": 123, "title": daily.TITLE, "body": daily.MARKER, "state": "open"}
        def mock(*args, **kwargs):
            return json.dumps([[existing]]) if "--paginate" in args else "{}"
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "owner/repo"}), patch.object(daily, "gh", side_effect=mock) as gh:
            daily.sync_issue(report, daily.markdown(report))
            writes = [c for c in gh.call_args_list if "--method" in c.args]
            payload = json.loads(writes[0].kwargs["payload"])
            self.assertEqual(payload["state"], "open")
            self.assertIn("evidence is incomplete", payload["body"])

    def test_reviewed_benchmark_version_is_distinct_from_catalog_versions(self):
        self.edit("inputs/monitor/report.json", lambda x: x["benchmark_methodology"].update(
            state="available", observed_version="5.0.2", reviewed_version="5.0.2"))
        report = self.report()
        benchmark = report["sections"]["benchmark_methodology"]
        self.assertEqual(benchmark["catalog_versions"], ["4.3.2"])
        self.assertEqual(benchmark["reviewed_version"], "5.0.2")
        self.assertEqual(benchmark["state"], "available")

    def test_old_editorial_review_flags_fresh_monitor_observation(self):
        self.edit("inputs/monitor/report.json", lambda x: x["benchmark_methodology"].update(
            state="available", observed_version="5.0.2", reviewed_version="5.0.2", reviewed_at="2026-10-25"))
        self.expect("benchmark_editorial_review_due", "P2")

    def test_benchmark_version_review(self):
        self.edit("inputs/monitor/report.json", lambda x: x["benchmark_methodology"].update(
            state="version_review", observed_version="5.0.2"))
        self.expect("benchmark_version_review", "P2")
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_benchmark_unavailable(self):
        self.edit("inputs/monitor/report.json", lambda x: x["benchmark_methodology"].update(
            state="unavailable", observed_version=None))
        self.expect("benchmark_methodology_unavailable", "P2")

    def test_benchmark_missing(self):
        self.edit("inputs/monitor/report.json", lambda x: x.pop("benchmark_methodology"))
        self.expect("missing_benchmark_methodology", "P2")

    def test_benchmark_inconsistent(self):
        self.edit("inputs/monitor/report.json", lambda x: x["benchmark_methodology"].update(
            state="available", observed_version="5.0.2"))
        self.expect("missing_benchmark_methodology", "P2")

    def test_numeric(self):
        self.edit("inputs/monitor/" + daily.OFFICIAL[0], lambda x: x["models"][0]["fields"][0].update(status="difference"))
        self.expect("official_numeric_difference", "P1")

    def test_partial_not_mismatch(self):
        self.edit("inputs/monitor/" + daily.OFFICIAL[0], lambda x: x.update(state="unavailable"))
        self.expect("official_evidence_unavailable", "P2")
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_repeated_source_failure(self):
        for name in ("monitor", "previous"):
            self.edit("inputs/" + name + "/report.json", lambda x: x["observations"]["https://example.test/prices"].update(state="unavailable"))
        self.expect("source_repeated_unavailable", "P1")

    def test_fingerprint(self):
        self.edit("inputs/monitor/report.json", lambda x: x["observations"]["https://example.test/prices"].update(pending_change=True))
        self.expect("fingerprint_review", "P3")

    def test_failed_workflow_and_recovery(self):
        self.history[daily.LOCAL] = [self.run_record(1, 1, "failure"), self.run_record(2, 6, "failure")]
        self.expect("workflow_repeated_failure", "P1")
        self.history[daily.LOCAL].append({**self.run_record(3, 0), "event": "workflow_dispatch"})
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_critical_preview(self):
        self.edit("data/model-pricing.json", lambda x: x["models"][0].update(lifecycle={"status": "preview"},
                  provenance={"verified_at": "2026-11-25", "evidence": {"pricing": "https://example.test/prices"}}))
        self.expect("reverification_critical", "P1")

    def test_high(self):
        self.edit("data/model-pricing.json", lambda x: x["models"][0]["provenance"].update(verified_at="2026-10-01"))
        self.expect("reverification_high", "P2")

    def test_medium(self):
        self.edit("data/model-pricing.json", lambda x: x["models"][0].update(pricing_status="unknown",
                  provenance={"verified_at": "2026-09-01", "evidence": {"pricing": "https://example.test/prices"}}))
        self.expect("reverification_medium", "P3")

    def test_local_age(self):
        self.edit("data/local-llm-catalog.json", lambda x: x.update(generatedAt="2026-11-01"))
        self.expect("local_stale", "P2")

    def test_aggregator_only(self):
        self.edit("inputs/audit/pricing-source-audit.json", lambda x: x["models"][0].update(audit_status="review_difference"))
        self.expect("aggregator_leads", "P2")
        self.assertEqual(self.report()["severity_counts"]["P1"], 0)

    def test_new_candidate(self):
        self.put("inputs/monitor/pending-candidates.json", {"candidates": [{"candidate_id": "example"}]})
        self.expect("monitor_candidates_new", "P2")

    def test_no_raw_provider_payload(self):
        secret = "PRIVATE_PAYLOAD_SENTINEL"
        self.edit("inputs/monitor/report.json", lambda x: x["observations"].update({secret: {"state": "changed", "error": secret}}))
        self.edit("inputs/monitor/" + daily.OFFICIAL[0], lambda x: x.update(error=secret, source=secret))
        r = self.report()
        self.assertNotIn(secret, json.dumps(r))
        self.assertNotIn(secret, daily.markdown(r))

    def test_single_issue(self):
        report = self.report()
        report["severity_counts"]["P1"] = 1
        existing = {"number": 123, "title": daily.TITLE, "body": daily.MARKER, "state": "closed"}
        def mock(*args, **kwargs):
            if "--paginate" in args:
                return json.dumps([[existing]])
            return "{}"
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "owner/repo"}), patch.object(daily, "gh", side_effect=mock) as gh:
            daily.sync_issue(report, daily.markdown(report))
            daily.sync_issue(report, daily.markdown(report))
            report["severity_counts"]["P1"] = 0
            daily.sync_issue(report, daily.markdown(report))
            writes = [c for c in gh.call_args_list if "--method" in c.args]
            self.assertEqual(len(writes), 3)
            self.assertTrue(all("PATCH" in c.args and "repos/owner/repo/issues/123" in c.args for c in writes))
            self.assertEqual([json.loads(c.kwargs["payload"])["state"] for c in writes], ["open", "open", "closed"])


if __name__ == "__main__":
    unittest.main()
