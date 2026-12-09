#!/usr/bin/env python3
"""S3 lifecycle source fingerprints and recorded transition reminders.

No semantic model-status inference, no canonical writes, no automatic approval.
"""
from datetime import date, timedelta
from urllib.parse import urlparse
import re

KINDS = {"deprecation_list", "changelog", "model_index", "lifecycle_policy"}
STATES = {"baseline", "changed", "unchanged", "unavailable"}


def validate_sources(config, providers):
    if config.get("schema_version") != 1 or not isinstance(config.get("sources"), list):
        raise ValueError("Invalid lifecycle source registry")
    seen_ids, seen_urls = set(), set()
    for row in config["sources"]:
        sid, provider, url, kind = (row[k] for k in ("id", "provider", "url", "kind"))
        parsed = urlparse(url)
        if (not re.fullmatch(r"[a-z0-9-]{1,80}", sid) or sid in seen_ids
            or url in seen_urls or provider not in providers or kind not in KINDS
            or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.port is not None):
            raise ValueError("Invalid or duplicate lifecycle source")
        seen_ids.add(sid)
        seen_urls.add(url)
    return sorted(config["sources"], key=lambda x: x["id"])


def lifecycle_observation(source, result, prior, observation_record):
    """Fingerprint changes are source-level leads, not proven lifecycle changes."""
    url = source["url"]
    # Do not accept unrelated redirect destinations as lifecycle evidence.
    resolved = urlparse(result.get("resolved_url", url))
    if resolved.scheme != "https" or resolved.hostname != urlparse(url).hostname:
        result = {"error": "Lifecycle source redirected to a different host; review source mapping"}
    if prior.get("url") != url or prior.get("kind") != source["kind"] or prior.get("provider") != source["provider"]:
        prior = {}
    return {**observation_record(result, prior, []), **source}


def lifecycle_report(sources, results, old, models, transitions, today, observation_record):
    observations = {}
    previous = old.get("observations", {}) if isinstance(old, dict) else {}
    for source in sources:
        sid = source["id"]
        observations[sid] = lifecycle_observation(source, results[sid], previous.get(sid, {}), observation_record)
    signals = []
    for sid, row in observations.items():
        if row["pending_change"]:
            signals.append({"change_type": "lifecycle_change", "scope": "source", "source_id": sid,
                            "provider": row["provider"], "source_url": row["url"],
                            "status": "needs_editorial_review", "model_id": None,
                            "evidence_state": row["state"],
                            "reason": "Document fingerprint changed; verify specific lifecycle facts before creating a model candidate."})
    reminders = []
    known = {m["model_id"]: m for m in models}
    for transition in transitions:
        effective = transition.get("effective_at")
        if not effective or transition["model_id"] not in known:
            continue
        days = (date.fromisoformat(effective) - today).days
        if 0 <= days <= 30:
            reminders.append({"model_id": transition["model_id"], "kind": transition["kind"],
                              "effective_at": effective, "days_until": days,
                              "source_url": transition["source_url"],
                              "reason": "Previously recorded transition date; check current primary evidence."})
    configured = {s["provider"] for s in sources}
    all_providers = {m["provider"] for m in models}
    return {"schema_version": 1, "publication": "review_only", "observations": observations,
            "signals": signals, "recorded_transition_reminders": sorted(reminders, key=lambda x: (x["days_until"], x["model_id"])),
            "coverage": {"configured_providers": sorted(configured), "catalog_providers": len(all_providers),
                         "not_configured": sorted(all_providers - configured)},
            "summary": {"sources": len(sources), "pending_changes": len(signals),
                        "unavailable": sum(r["state"] == "unavailable" for r in observations.values()),
                        "baseline": sum(r["state"] == "baseline" for r in observations.values())}}
