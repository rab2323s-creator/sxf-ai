#!/usr/bin/env python3
"""S2: append only eligible public, identity-only monitor candidates for human review."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import subprocess

from validate_model_candidates import validate_queue
from validate_model_identity import resolve_identity, normalize_identity_token

ROOT = Path(__file__).resolve().parents[1]
# Exact current monitor sources, not arbitrary URLs supplied by an observation.
# A private/account-specific inventory alone is not safe to commit to a public repo.
PUBLIC_CORROBORATION = {
    "OpenAI": ("https://api.openai.com/v1/models", "https://developers.openai.com/api/docs/models/all.md"),
    "Anthropic": ("https://api.anthropic.com/v1/models", "https://platform.claude.com/docs/en/models/overview.md"),
    "Google": ("https://generativelanguage.googleapis.com/v1beta/models", "https://aistudio.google.com/docs/models.md"),
}
WARNING = "Official inventory and public document index establish observed identity only. Pricing, lifecycle, access and specifications require field-level verification."
PENDING = {"status": "pending", "reviewed_by": None, "reviewed_at": None}
MAX_NEW = 30


def read(path):
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("Input exceeds size limit")
    return json.loads(path.read_text(encoding="utf-8"))


def load_archives(directory):
    """Read identity-only deduplication keys from all supported historical formats.

    Old archives record canonical models rather than v1 candidate objects.
    Do not validate historical identity resolution against today's registry or
    silently skip unrecognized archives.
    """
    archives = []
    for path in sorted(directory.glob("approved-*.json")):
        document = read(path)
        keys = [key for key in ("approved_candidates", "candidates", "models") if key in document]
        if len(keys) != 1 or not isinstance(document[keys[0]], list):
            raise ValueError(f"{path.name}: unsupported approval archive format")
        key = keys[0]
        for row in document[key]:
            if not isinstance(row, dict):
                raise ValueError(f"{path.name}: invalid approval archive record")
            review = row.get("review")
            if not isinstance(review, dict) or review.get("status") != "approved":
                raise ValueError(f"{path.name}: missing archived approval")
            if key == "approved_candidates":
                observed = row.get("observed_identity")
                if not isinstance(observed, dict):
                    raise ValueError(f"{path.name}: missing archived identity")
                native_id = observed.get("provider_native_id")
                name = observed.get("display_name")
            else:
                native_id = row.get("model_id")
                name = row.get("model")
            cid, provider = row.get("candidate_id"), row.get("provider")
            if (not all(isinstance(v, str) and v.strip() for v in (cid, provider, name))
                or (native_id is not None and (not isinstance(native_id, str) or not native_id.strip()))
                or (key != "approved_candidates" and native_id is None)):
                raise ValueError(f"{path.name}: malformed archived identity")
            archives.append({"candidate_id": cid, "provider": provider,
                             "observed_identity": {"provider_native_id": native_id,
                                                   "display_name": name}})
    return archives


def time(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must have timezone")
    return parsed.astimezone(timezone.utc)


def identity(candidate):
    observed = candidate.get("observed_identity", {})
    return candidate["provider"], observed.get("provider_native_id")


def name_key(candidate):
    return candidate["provider"], normalize_identity_token(candidate.get("observed_identity", {}).get("display_name", ""))


def candidate_id(provider, native_id):
    # Same encoding as pricing_data_engine.cjs's digestKey.
    return "cand_discovery_" + "".join(f"{ord(ch):06x}" for ch in json.dumps([provider, native_id], ensure_ascii=False, separators=(",", ":")))


def merge(queue, registry, archives, incoming, report, catalog_bytes, now):
    validate_queue(queue, registry)
    validate_queue(incoming, registry)
    if report.get("publication") != "review_only" or report.get("schema_version") != "1.0":
        raise ValueError("Unexpected monitor contract")
    observed = time(report["observed_at"])
    if not timedelta(0) <= now - observed <= timedelta(hours=12):
        raise ValueError("Monitor artifact is stale or future-dated")
    if report.get("catalog_sha256") != hashlib.sha256(catalog_bytes).hexdigest():
        raise ValueError("Monitor catalog differs from current main; wait for new observation")
    if report.get("candidate_queue") != incoming:
        raise ValueError("Monitor candidate artifact disagrees with engine report")
    if len(incoming["candidates"]) > 500:
        raise ValueError("Unexpectedly large candidate batch; manual review required")

    existing = queue["candidates"]
    prior = existing + archives
    ids = {x["candidate_id"] for x in prior}
    keys = {identity(x) for x in prior}
    names = {name_key(x) for x in prior}
    available = {(s.get("provider"), s.get("kind"), s.get("source")) for s in report["sources"] if s.get("state") == "available"}
    discovery = {}
    for row in report["discovery"]:
        # Document-only hints have no native identity and are not candidates.
        if not isinstance(row.get("provider_native_id"), str):
            continue
        key = (row.get("provider"), row.get("provider_native_id"))
        if key in discovery:
            raise ValueError("Duplicate discovery identity")
        discovery[key] = row
    counts = Counter()
    additions = []
    for c in sorted(incoming["candidates"], key=lambda x: x["candidate_id"]):
        provider, native_id = identity(c)
        display = c["observed_identity"]["display_name"]
        if c["candidate_id"] in ids or (provider, native_id) in keys or name_key(c) in names:
            counts["duplicate_or_prior_review"] += 1
            continue
        if (c["change_type"] != "new_model" or c["review"] != PENDING
            or c["validation"]["status"] != "pending" or c["validation"]["errors"]
            or c.get("proposed_record") is not None or c.get("canonical_model_id") is not None
            or c["identity_resolution"]["status"] != "new"
            or c["diff"] != {"model_id": {"before": None, "after": native_id}}):
            counts["unsupported_or_reviewed"] += 1
            continue
        if (not isinstance(native_id, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}", native_id)
            or not isinstance(display, str) or not 1 <= len(display) <= 120 or not display.isprintable()
            or c["candidate_id"] != candidate_id(provider, native_id)
            or time(c["detected_at"]) != observed):
            counts["unsupported_identity"] += 1
            continue
        if provider not in PUBLIC_CORROBORATION:
            counts["no_public_corroboration"] += 1
            continue
        api, doc = PUBLIC_CORROBORATION[provider]
        row = discovery.get((provider, native_id), {})
        observations = {(o.get("kind"), o.get("source")) for o in row.get("observations", [])}
        if (row.get("disposition") != "official_candidate" or row.get("document_id_hint") != native_id
            or ("official_api", api) not in observations or ("official_document", doc) not in observations
            or (provider, "official_api", api) not in available or (provider, "official_document", doc) not in available
            or not any(e["url"] == api and e["source_type"] == "official_api_reference"
                       and time(e["retrieved_at"]) == observed for e in c["evidence"])):
            counts["no_public_corroboration"] += 1
            continue
        # The public docs establish the slug, but the API display name could be
        # account-specific. Use the public slug, not arbitrary inventory text.
        resolved = resolve_identity(registry, provider, native_id, native_id)
        if resolved["status"] != "new":
            counts["identity_review"] += 1
            continue
        # Never pass through provider text, unknown fields, review metadata or rates.
        clean = {"candidate_id": c["candidate_id"], "detected_at": report["observed_at"], "provider": provider,
                 "canonical_model_id": None, "change_type": "new_model",
                 "observed_identity": {"provider_native_id": native_id, "display_name": native_id},
                 "identity_resolution": resolved, "proposed_record": None,
                 "diff": {"model_id": {"before": None, "after": native_id}},
                 "evidence": [{"url": api, "source_type": "official_api_reference", "retrieved_at": report["observed_at"]},
                              {"url": doc, "source_type": "official_model_doc", "retrieved_at": report["observed_at"]}],
                 "validation": {"status": "pending", "errors": [], "warnings": [WARNING]},
                 "review": dict(PENDING)}
        if name_key(clean) in names:
            counts["duplicate_or_prior_review"] += 1
            continue
        additions.append(clean)
        ids.add(clean["candidate_id"])
        keys.add(identity(clean))
        names.update((name_key(clean), name_key(c)))
        if len(additions) > MAX_NEW:
            raise ValueError("Batch exceeds review limit; no queue changes written")
    result = {**queue, "candidates": existing + additions}
    validate_queue(result, registry)
    return result, {"incoming": len(incoming["candidates"]), "added": len(additions), "skipped": dict(sorted(counts.items()))}


def gh(*args):
    return subprocess.run(["gh", *args], check=True, text=True, capture_output=True, timeout=90).stdout


def collect(inputs):
    # Only use a successful completed default-branch operational run of the
    # trusted workflow, never PR artifacts or an older successful fallback.
    runs = []
    for event in ("schedule", "workflow_dispatch"):
        runs.extend(json.loads(gh("run", "list", "--workflow", "pricing-integrity-monitor.yml",
                                  "--branch", "main", "--event", event, "--limit", "10",
                                  "--json", "databaseId,event,status,conclusion,createdAt")))
    complete = sorted((r for r in runs if r["status"] == "completed"), key=lambda r: (time(r["createdAt"]), r["databaseId"]), reverse=True)
    if not complete or complete[0]["conclusion"] != "success":
        raise ValueError("Latest completed operational monitor run unavailable or unsuccessful")
    run = complete[0]["databaseId"]
    inputs.mkdir(parents=True, exist_ok=True)
    gh("run", "download", str(run), "--name", "official-pricing-review", "--dir", str(inputs))
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Append candidates on the checked-out review workspace only")
    args = parser.parse_args()
    run = collect(args.inputs) if args.collect else None
    directory = args.root / "data/model-candidates"
    path = directory / "queue.json"
    archives = load_archives(directory)
    result, summary = merge(read(path), read(args.root / "data/model-identity/registry.json"), archives,
                            read(args.inputs / "pending-candidates.json"), read(args.inputs / "data-engine.json"),
                            (args.root / "data/model-pricing.json").read_bytes(), datetime.now(timezone.utc))
    summary.update({"monitor_run": run, "mode": "apply" if args.apply else "dry-run", "publication": "review_only"})
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    if args.apply and summary["added"]:
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(path)


if __name__ == "__main__":
    main()
