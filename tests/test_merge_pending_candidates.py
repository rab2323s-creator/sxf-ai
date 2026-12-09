#!/usr/bin/env python3
import copy
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import merge_pending_candidates as intake

NOW = datetime(2026, 12, 9, 8, tzinfo=timezone.utc)
STAMP = NOW.isoformat()
CATALOG = b"fixture catalog"
API, DOC = intake.PUBLIC_CORROBORATION["OpenAI"]


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.queue = {"schema_version": "1.0", "policy": "Human review", "candidates": []}
        self.registry = {"schema_version": "1.0", "models": []}
        self.c = {"candidate_id": intake.candidate_id("OpenAI", "example-2"),
                  "detected_at": STAMP, "provider": "OpenAI", "canonical_model_id": None,
                  "change_type": "new_model", "observed_identity": {"provider_native_id": "example-2", "display_name": "Example 2"},
                  "identity_resolution": {"status": "new", "matched_model_id": None, "confidence": "high", "possible_duplicates": []},
                  "proposed_record": None, "diff": {"model_id": {"before": None, "after": "example-2"}},
                  "evidence": [{"url": API, "source_type": "official_api_reference", "retrieved_at": STAMP}],
                  "validation": {"status": "pending", "errors": [], "warnings": ["Untrusted inventory text"]},
                  "review": dict(intake.PENDING)}
        self.incoming = {"schema_version": "1.0", "candidates": [self.c]}
        self.report = {"schema_version": "1.0", "publication": "review_only", "observed_at": STAMP,
                       "catalog_sha256": hashlib.sha256(CATALOG).hexdigest(), "candidate_queue": self.incoming,
                       "sources": [{"provider": "OpenAI", "kind": k, "source": u, "state": "available"}
                                   for k, u in [("official_api", API), ("official_document", DOC)]],
                       "discovery": [{"provider": "OpenAI", "provider_native_id": "example-2", "document_id_hint": "example-2",
                                      "disposition": "official_candidate", "observations": [
                                          {"kind": "official_api", "source": API}, {"kind": "official_document", "source": DOC}]}]}

    def merge(self, archives=None, now=NOW):
        return intake.merge(self.queue, self.registry, archives or [], self.incoming, self.report, CATALOG, now)

    def test_append_pending_without_passthrough(self):
        self.c["observed_identity"]["display_name"] = "PRIVATE_ACCOUNT_NAME"
        result, summary = self.merge()
        self.assertEqual(summary["added"], 1)
        self.assertEqual(self.queue["candidates"], [])
        self.assertEqual(result["policy"], "Human review")
        added = result["candidates"][0]
        self.assertEqual(added["review"], intake.PENDING)
        self.assertIsNone(added["proposed_record"])
        self.assertEqual(len(added["evidence"]), 2)
        self.assertNotIn("PRIVATE_ACCOUNT_NAME", json.dumps(result))
        self.assertNotIn("Untrusted inventory text", json.dumps(result))

    def test_idempotent(self):
        self.queue, _ = self.merge()
        before = copy.deepcopy(self.queue)
        result, summary = self.merge()
        self.assertEqual(summary["added"], 0)
        self.assertEqual(result, before)

    def test_existing_different_id_preserved(self):
        prior = copy.deepcopy(self.c)
        prior["candidate_id"] = "cand_manual_example"
        prior["review"] = {"status": "rejected", "reviewed_by": "owner", "reviewed_at": STAMP}
        self.queue["candidates"].append(prior)
        self.assertEqual(self.merge()[0], self.queue)

    def test_archived_identity_not_resurrected(self):
        prior = copy.deepcopy(self.c)
        prior["candidate_id"] = "cand_archive_example"
        self.assertEqual(self.merge([prior])[1]["added"], 0)

    def test_display_name_collision(self):
        prior = copy.deepcopy(self.c)
        prior["candidate_id"] = "cand_manual_other"
        prior["observed_identity"]["provider_native_id"] = "other-id"
        prior["diff"]["model_id"]["after"] = "other-id"
        self.queue["candidates"].append(prior)
        self.assertEqual(self.merge()[1]["added"], 0)

    def test_api_only(self):
        self.report["discovery"][0]["observations"].pop()
        self.assertEqual(self.merge()[1]["skipped"]["no_public_corroboration"], 1)

    def test_document_unavailable(self):
        self.report["sources"][1]["state"] = "unavailable"
        self.assertEqual(self.merge()[1]["added"], 0)

    def test_reviewed_input_not_copied(self):
        self.c["review"] = {"status": "rejected", "reviewed_by": "owner", "reviewed_at": STAMP}
        self.assertEqual(self.merge()[1]["added"], 0)

    def test_extra_price_fields_rejected(self):
        self.c["diff"]["pricing"] = {"before": None, "after": 123}
        self.assertEqual(self.merge()[1]["added"], 0)

    def test_stale(self):
        with self.assertRaises(ValueError):
            self.merge(now=NOW + timedelta(hours=13))

    def test_catalog_drift(self):
        self.report["catalog_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.merge()

    def test_mismatched_artifacts(self):
        self.report["candidate_queue"] = {"schema_version": "1.0", "candidates": []}
        with self.assertRaises(ValueError):
            self.merge()

    def test_multiple_document_only_hints(self):
        self.report["discovery"].extend([{"provider": "OpenAI", "provider_native_id": None, "document_id_hint": slug} for slug in ("one", "two")])
        self.assertEqual(self.merge()[1]["added"], 1)

    def test_real_archives_all_formats(self):
        directory = Path(__file__).resolve().parents[1] / "data/model-candidates"
        archives = intake.load_archives(directory)
        expected = 0
        for path in directory.glob("approved-*.json"):
            doc = intake.read(path)
            expected += len(next(doc[k] for k in ("approved_candidates", "candidates", "models") if k in doc))
        self.assertGreater(expected, 0)
        self.assertEqual(len(archives), expected)
        ids = {intake.identity(row) for row in archives}
        self.assertIn(("OpenAI", "gpt-image-2.5-flare"), ids)
        self.assertIn(("Google", "gemini-nano-banana-2.1"), ids)
        self.assertIn(("Google", "gemini-3.8-live-extended-thinking"), ids)

    def test_legacy_archive_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for key in ("candidates", "models"):
                row = {"candidate_id": "legacy_" + key, "provider": "OpenAI",
                       "model_id": "example-2", "model": "Example 2", "review": {"status": "approved"}}
                (directory / ("approved-" + key + ".json")).write_text(json.dumps({key: [row]}))
            self.assertEqual(self.merge(intake.load_archives(directory))[1]["added"], 0)

    def test_unknown_archive_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "approved-unknown.json").write_text(json.dumps({"unexpected": []}))
            with self.assertRaises(ValueError):
                intake.load_archives(directory)

    def test_malformed_legacy_archive_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "approved-broken.json").write_text(json.dumps({"models": [{"candidate_id": "legacy"}]}))
            with self.assertRaises(ValueError):
                intake.load_archives(directory)

    def test_empty_batch(self):
        self.incoming["candidates"].clear()
        result, summary = self.merge()
        self.assertEqual(result, self.queue)
        self.assertEqual(summary["added"], 0)


if __name__ == "__main__":
    unittest.main()
