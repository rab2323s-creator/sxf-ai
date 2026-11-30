#!/usr/bin/env python3
"""Regression test for SXF catalog scale guards."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate_catalog_scale as module

metrics = module.validate_scale()
assert metrics["catalog_models"] >= 28
assert metrics["stress_models"] == 500
assert metrics["index_bytes_per_model"] <= module.MAX_INDEX_BYTES_PER_MODEL
assert metrics["stress_index_bytes"] <= module.MAX_INDEX_BYTES_AT_500

print(
    f"Scale guard regression OK: {metrics['catalog_models']} live models; "
    f"500-model stress index={metrics['stress_index_bytes']} bytes"
)
