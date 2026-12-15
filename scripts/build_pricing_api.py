#!/usr/bin/env python3
"""Build the versioned public pricing API without a second source of truth."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_model_candidates import validate_queue, REGISTRY_PATH

SOURCE = ROOT / "data/model-pricing.json"
TARGET = ROOT / "api/v1/models.json"
CANDIDATES = ROOT / "data/model-candidates/queue.json"
SCHEMA_VERSION = "1.6"


def expected_snapshot() -> bytes:
    raw = SOURCE.read_bytes()
    data = json.loads(raw)
    if data["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Catalog schema changed: review the API v1 compatibility contract before publication")
    models = data["models"]
    if not models or len({m["model_id"] for m in models}) != len(models):
        raise ValueError("Public catalog is empty or contains duplicate model IDs")
    if any(not m["official_sources"] or not m["provenance"]["verified_at"] or not m["provenance"]["evidence"] for m in models):
        raise ValueError("Public catalog has missing source evidence")
    candidate_ids = {
        candidate["observed_identity"]["provider_native_id"]
        for candidate in validate_queue(json.loads(CANDIDATES.read_text(encoding="utf-8")),
                                        json.loads(REGISTRY_PATH.read_text(encoding="utf-8")))
        if candidate["change_type"] == "new_model" and candidate["review"]["status"] != "approved"
    }
    public_ids = {identifier for model in models for identifier in (model["model_id"], *model.get("aliases", []))}
    if public_ids & candidate_ids:
        raise ValueError(f"Unapproved candidates in public API: {sorted(public_ids & candidate_ids)}")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = expected_snapshot()
    if args.check:
        if not TARGET.exists() or TARGET.read_bytes() != expected:
            raise SystemExit("API v1 differs from canonical catalog. Run python scripts/build_pricing_api.py")
    else:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        temporary = TARGET.with_suffix(".json.tmp")
        temporary.write_bytes(expected)
        temporary.replace(TARGET)
    print("Pricing API v1 matches the canonical catalog byte for byte")


if __name__ == "__main__":
    main()
