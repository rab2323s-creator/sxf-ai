#!/usr/bin/env python3
"""Offline S6 regression tests; never contact production."""
import copy
from datetime import datetime, timezone, timedelta
from pathlib import Path
import subprocess
import tempfile
import unittest

import production_integrity as p

NOW = datetime(2026, 12, 10, 7, tzinfo=timezone.utc)
PATH = "models/index.html"
A, B = p.blob_hash(b"current"), p.blob_hash(b"older")
HEAD, OLD = "a" * 40, "b" * 40
SNAPSHOTS = [{"commit": HEAD, "hashes": {PATH: A, "robots.txt": A}},
             {"commit": OLD, "hashes": {PATH: B, "robots.txt": B}}]


class IntegrityTests(unittest.TestCase):
    def row(self, digest=A, **kw):
        return p.compare(PATH, {"http_status": 200, "hash": digest, **kw}, SNAPSHOTS, {PATH}, True)

    def prior(self, row, hours=6):
        return {"schema_version": 1, "reference_status": "stable", "history_complete": True,
                "checked_at": (NOW-timedelta(hours=hours)).isoformat(), "rows": [row]}

    def test_exact_git_blob(self):
        actual = subprocess.check_output(["git", "hash-object", "--stdin"], input=b"current").decode().strip()
        self.assertEqual(A, actual)

    def test_current(self):
        self.assertEqual(self.row()["state"], "current")
        self.assertEqual(p.summarize([self.row()], SNAPSHOTS, True, "stable", {}, NOW)["state"], "current")

    def test_grace(self):
        row = self.row(B)
        self.assertEqual(row["state"], "recent")
        result = p.summarize([row], SNAPSHOTS, True, "stable", self.prior(row), NOW)
        self.assertEqual(result["state"], "recent_deployment")
        self.assertEqual(result["confirmed_paths"], [])

    def test_mixed_snapshot(self):
        other = p.compare("robots.txt", {"http_status": 200, "hash": B}, SNAPSHOTS, set(), True)
        result = p.summarize([self.row(), other], SNAPSHOTS, True, "stable", {}, NOW)
        self.assertEqual(result["state"], "mixed_snapshot")

    def test_repeated_drift(self):
        row = self.row("f" * 40)
        self.assertEqual(row["state"], "mismatch")
        self.assertEqual(p.summarize([row], SNAPSHOTS, True, "stable", {}, NOW)["confirmed_paths"], [])
        self.assertEqual(p.summarize([row], SNAPSHOTS, True, "stable", self.prior(row), NOW)["confirmed_paths"], [PATH])

    def test_changed_reference_and_stale_previous(self):
        row = self.row("f" * 40)
        old = {**row, "expected_hash": B}
        for previous in (self.prior(old), self.prior(row, 30), self.prior(row, 0.1)):
            self.assertEqual(p.summarize([row], SNAPSHOTS, True, "stable", previous, NOW)["confirmed_paths"], [])
        for stable, history in (("advanced", True), ("unknown", True), ("stable", False)):
            self.assertEqual(p.summarize([row], SNAPSHOTS, history, stable, self.prior(row), NOW)["state"], "inconclusive")
            self.assertEqual(p.summarize([row], SNAPSHOTS, history, stable, self.prior(row), NOW)["confirmed_paths"], [])

    def test_http_and_network(self):
        for status in (None, 429, 503):
            row = p.compare(PATH, {"http_status": status, "reason": "network_error"}, SNAPSHOTS, {PATH}, True)
            self.assertEqual(p.summarize([row], SNAPSHOTS, True, "stable", self.prior(row), NOW)["confirmed_paths"], [])
        row = p.compare(PATH, {"http_status": 404, "reason": "http_status"}, SNAPSHOTS, {PATH}, True)
        self.assertEqual(p.summarize([row], SNAPSHOTS, True, "stable", self.prior(row), NOW)["confirmed_paths"], [PATH])

    def test_new_page_pending(self):
        snaps = copy.deepcopy(SNAPSHOTS)
        del snaps[1]["hashes"][PATH]
        row = p.compare(PATH, {"http_status": 404, "reason": "http_status"}, snaps, {PATH}, True)
        self.assertEqual(row["state"], "deployment_pending")
        self.assertEqual(p.summarize([row], snaps, True, "stable", self.prior(row), NOW)["confirmed_paths"], [])

    def test_indexing_header_only_on_indexed_pages(self):
        self.assertEqual(self.row(noindex_header=True)["state"], "indexing_header")
        row = p.compare(PATH, {"http_status": 200, "hash": A, "noindex_header": True}, SNAPSHOTS, set(), True)
        self.assertEqual(row["state"], "current")

    def test_content_type(self):
        self.assertTrue(p.valid_mime("tools/example.mjs", "text/javascript"))
        self.assertFalse(p.valid_mime("api/v1/models.json", "text/html"))
        self.assertEqual(self.row(reason="content_type_mismatch")["state"], "invalid_response")

    def test_redirect_policy(self):
        self.assertIsNone(p.NoRedirect().redirect_request(None, None, 301, "", {}, "https://other.invalid/"))

    def test_sitemap_origin(self):
        raw = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://sxf.si/models/</loc></url></urlset>'
        self.assertEqual(p.sitemap_paths(raw), {PATH})
        with self.assertRaises(ValueError):
            p.sitemap_paths(raw.replace(b"sxf.si", b"other.invalid"))

    def test_real_repository_selection_and_api(self):
        indexed = p.sitemap_paths((p.ROOT / "sitemap.xml").read_bytes())
        paths = p.selection(p.ROOT, indexed, NOW.date())
        self.assertEqual(len(paths), len(set(paths)))
        self.assertTrue(set(p.FIXED) <= set(paths))
        self.assertGreaterEqual(len(paths), 60)
        self.assertEqual((p.ROOT / "api/v1/models.json").read_bytes(), (p.ROOT / "data/model-pricing.json").read_bytes())
        self.assertIn("tools/ai-project-cost-calculator/lab.mjs", paths)
        self.assertTrue(any(x.startswith("models/") and x.endswith("/index.html") and x not in p.FIXED for x in paths))
        self.assertTrue(any(x.startswith("signals/") and x not in p.FIXED for x in paths))

    def test_real_history_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", tmp], check=True)
            for i, body in enumerate((b"older", b"current")):
                (root / "robots.txt").write_bytes(body)
                p.git(root, "add", "robots.txt")
                # Use deterministic committer date for the grace boundary.
                import os
                stamp = (NOW-timedelta(hours=3 if i == 0 else 1)).isoformat()
                subprocess.run(["git", "-C", tmp, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", str(i)], check=True, env={**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})
            snapshots, complete = p.history(root, ["robots.txt"], NOW)
            self.assertTrue(complete)
            self.assertEqual(len(snapshots), 2)
            self.assertEqual(snapshots[0]["hashes"]["robots.txt"], A)
            self.assertEqual(snapshots[1]["hashes"]["robots.txt"], B)


if __name__ == "__main__":
    unittest.main()
