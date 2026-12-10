#!/usr/bin/env python3
"""Read-only daily Data Ops report. No model calls, raw provider payloads or catalog writes."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta, date
import json
import os
from pathlib import Path
import re
import subprocess

from build_reverification_queue import build_queue
from pricing_integrity_monitor import review_queue

ROOT = Path(__file__).resolve().parents[1]
MONITOR = "pricing-integrity-monitor.yml"
AUDIT = "pricing-source-audit.yml"
LOCAL = "refresh-local-llms.yml"
NEWS = "update-news.yml"
PRODUCTION = "production-integrity.yml"
WORKFLOWS = (MONITOR, AUDIT, LOCAL, NEWS, PRODUCTION)
OFFICIAL = ("official-openai-prices.json", "official-anthropic-google-prices.json",
            "official-deepseek-xai-mistral-prices.json", "official-specialist-prices.json",
            "official-remaining-prices.json")
MARKER = "<!-- sxf-data-ops-daily-v1 -->"
TITLE = "SXF Data Operations — daily maintenance"
LABEL = "data-ops"


def load(path):
    try:
        if path.stat().st_size > 32 * 1024 * 1024:
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def timestamp(value):
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(timezone.utc) if t.tzinfo else None
    except (AttributeError, ValueError, TypeError):
        return None


def fresh(doc, now, hours, key):
    t = timestamp(doc.get(key)) if isinstance(doc, dict) else None
    return t is not None and timedelta(0) <= now - t <= timedelta(hours=hours)


def rows(doc, key):
    value = doc.get(key) if isinstance(doc, dict) else None
    if isinstance(value, list) and all(isinstance(x, dict) for x in value):
        return value
    return None


def safe_id(value):
    # Only public, catalog-style identifiers. No arbitrary provider text or URLs.
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._:/-]{1,120}", value) else "(identifier withheld)"


def run_id(run):
    v = run.get("databaseId")
    return v if type(v) is int and v > 0 else None


def operational_runs(history, workflow):
    events = {"schedule", "workflow_dispatch"} | ({"push"} if workflow == LOCAL else set())
    return sorted((r for r in history.get(workflow, []) if isinstance(r, dict)
                   and r.get("event") in events and r.get("status") == "completed"
                   and timestamp(r.get("createdAt")) and run_id(r)),
                  key=lambda r: (timestamp(r["createdAt"]), run_id(r)), reverse=True)


def build(root, inputs, now, commit, history):
    report = {"schema_version": 1, "generated_at": now.isoformat(),
              "main_commit": commit, "findings": [], "sections": {}}
    sections = report["sections"]
    def finding(level, code, message, count=None):
        entry = {"severity": level, "code": code, "message": message}
        if count is not None:
            entry["count"] = count
        report["findings"].append(entry)

    def unavailable(key):
        sections[key] = {"state": "unavailable"}
        finding("P2", "missing_" + key, key.replace("_", " ") + " unavailable or stale.")

    catalog = load(root / "data/model-pricing.json")
    try:
        q = build_queue(catalog, now.date())
        pricing = review_queue(catalog["models"], now.date())
        overdue = [x for x in q["items"] if x["status"] in ("due", "overdue")]
        counts = Counter(x["priority"] for x in overdue)
        sections["reverification"] = {"state": "available", **q["summary"],
                                      "due_or_overdue_by_priority": dict(counts),
                                      "critical_ids": [safe_id(x["model_id"]) for x in overdue if x["priority"] == "critical"],
                                      "pricing_review_count": len(pricing)}
        for priority, level in (("critical", "P1"), ("high", "P2"), ("medium", "P3"), ("low", "P3")):
            if counts[priority]:
                finding(level, "reverification_" + priority, "Models due or overdue for " + priority + " reverification.", counts[priority])
    except (ValueError, KeyError, TypeError, AttributeError):
        unavailable("reverification")

    queue = rows(load(root / "data/model-candidates/queue.json"), "candidates")
    known_ids = None
    if queue is None or any(not isinstance(x.get("review"), dict) or not isinstance(x.get("candidate_id"), str) for x in queue):
        unavailable("candidate_queue")
    else:
        known_ids = {x["candidate_id"] for x in queue}
        pending = [x for x in queue if x["review"].get("status") == "pending"]
        sections["candidate_queue"] = {"state": "available", "pending": len(pending), "total": len(queue)}
        if pending:
            finding("P2", "pending_review", "Existing candidates await editorial review.", len(pending))

    local = load(root / "data/local-llm-catalog.json")
    try:
        age = (now.date() - date.fromisoformat(local["generatedAt"])).days
        verification = local["verification"]
        if age < 0 or not isinstance(verification["failedRepositories"], list):
            raise ValueError()
        failures = len(verification["failedRepositories"])
        sections["local_catalog"] = {"state": "available", "age_days": age,
                                     "generated_at": local["generatedAt"], "failed_repositories": failures}
        if age > 14:
            finding("P2", "local_stale", "Local artifact catalog is older than 14 days.", age)
        if failures:
            finding("P2", "local_sources_failed", "Local catalog has failed source repositories.", failures)
    except (ValueError, KeyError, TypeError):
        unavailable("local_catalog")

    lifecycle = rows(load(root / "data/model-lifecycle.json"), "transitions")
    if lifecycle is None:
        unavailable("lifecycle")
    else:
        sections["lifecycle"] = {"state": "available", "recorded_transitions": len(lifecycle),
                                 "dedicated_monitor": "deferred_to_S3"}

    sections["workflow_history"] = {}
    for workflow in WORKFLOWS:
        runs = operational_runs(history, workflow)
        if not runs:
            sections["workflow_history"][workflow] = {"state": "unavailable"}
            finding("P2", "workflow_history_missing", workflow + " operational history unavailable.")
            continue
        latest = runs[0]
        # An explicit successful recovery supersedes previous failed runs.
        status = latest.get("conclusion")
        permitted = {"success", "failure", "cancelled", "timed_out", "action_required", "skipped", "neutral", "stale"}
        sections["workflow_history"][workflow] = {"state": "available", "run_id": run_id(latest),
                                                   "conclusion": status if status in permitted else "unknown"}
        failed = {"failure", "timed_out", "cancelled", "action_required"}
        if len(runs) >= 2 and all(r.get("conclusion") in failed for r in runs[:2]):
            finding("P1", "workflow_repeated_failure", workflow + " failed on its latest two completed operational runs.")
        elif status != "success":
            finding("P2", "workflow_not_successful", workflow + " latest operational run was not successful.")
        limit = {MONITOR: 12, AUDIT: 48, LOCAL: 336, NEWS: 12, PRODUCTION: 12}[workflow]
        if now - timestamp(latest["createdAt"]) > timedelta(hours=limit):
            finding("P2", "workflow_stale", workflow + " has no recent completed operational run.")

    latest = inputs / "monitor"
    previous = inputs / "previous"
    observations = load(latest / "report.json")
    prior = load(previous / "report.json")
    valid_obs = fresh(observations, now, 12, "checked_at") and isinstance(observations.get("observations"), dict)
    if not valid_obs:
        unavailable("source_fingerprints")
    else:
        current = observations["observations"]
        if not current or any(not isinstance(v, dict) for v in current.values()):
            unavailable("source_fingerprints")
        else:
            missing = {k for k, v in current.items() if v.get("state") == "unavailable"}
            changed = sum(v.get("pending_change") is True for v in current.values())
            sections["source_fingerprints"] = {"state": "available", "observed": len(current),
                                               "unavailable": len(missing), "pending_changes": changed}
            if missing:
                finding("P2", "source_unavailable", "Official document observations unavailable.", len(missing))
            previous_obs = prior.get("observations") if isinstance(prior, dict) else None
            if (fresh(prior, now, 24, "checked_at") and isinstance(previous_obs, dict)
                and timestamp(prior["checked_at"]) < timestamp(observations["checked_at"])):
                repeated = sum(isinstance(previous_obs.get(k), dict) and previous_obs[k].get("state") == "unavailable" for k in missing)
                if repeated:
                    finding("P1", "source_repeated_unavailable", "Official documents unavailable on two consecutive monitor observations.", repeated)
            else:
                finding("P2", "previous_monitor_missing", "Previous monitor evidence unavailable; consecutive source failures cannot be assessed.")
            if changed:
                finding("P3", "fingerprint_review", "Unresolved document fingerprint changes; not numeric price verification.", changed)

    lifecycle_evidence = observations.get("lifecycle") if valid_obs else None
    if isinstance(lifecycle_evidence, dict) and lifecycle_evidence.get("publication") == "review_only":
        lifecycle_rows = lifecycle_evidence.get("observations")
        if isinstance(lifecycle_rows, dict) and lifecycle_rows and all(isinstance(v, dict) for v in lifecycle_rows.values()):
            counts = Counter(v.get("state") for v in lifecycle_rows.values())
            pending_lifecycle = sum(v.get("pending_change") is True for v in lifecycle_rows.values())
            reminders = rows(lifecycle_evidence, "recorded_transition_reminders") or []
            sections["lifecycle_monitor"] = {"state": "partial" if counts["unavailable"] else "available",
                "sources": len(lifecycle_rows), "providers": len({v.get("provider") for v in lifecycle_rows.values() if isinstance(v.get("provider"), str)}),
                "pending_source_changes": pending_lifecycle, "unavailable_sources": counts["unavailable"],
                "baseline_sources": counts["baseline"], "recorded_transition_reminders": len(reminders)}
            if pending_lifecycle:
                finding("P2", "lifecycle_source_change", "Lifecycle source changes need editorial review; no model retirement inferred.", pending_lifecycle)
            if counts["unavailable"]:
                finding("P2", "lifecycle_source_unavailable", "Lifecycle sources unavailable.", counts["unavailable"])
            if reminders:
                finding("P2", "recorded_transition_due", "Previously recorded transition dates within 30 days; reconfirm evidence.", len(reminders))
            if "lifecycle" in sections and sections["lifecycle"]["state"] == "available":
                sections["lifecycle"]["dedicated_monitor"] = "source_fingerprints_partial_coverage"
        else:
            unavailable("lifecycle_monitor")
    else:
        unavailable("lifecycle_monitor")

    summaries = Counter()
    mismatches = set()
    for filename in OFFICIAL:
        document = load(latest / filename)
        reports = rows(document, "reports") if document and "reports" in document else [document] if document else None
        if not reports:
            finding("P2", "official_report_missing", filename + " unavailable.")
            summaries["unavailable_reports"] += 1
            continue
        for item in reports:
            if not fresh(item, now, 12, "observed_at") or item.get("state") != "available" or rows(item, "models") is None:
                summaries["unavailable_reports"] += 1
                finding("P2", "official_evidence_unavailable", filename + " contains unavailable or stale provider evidence.")
                continue
            summaries["available_reports"] += 1
            for model in item["models"]:
                fields = rows(model, "fields") or []
                if any(f.get("status") == "difference" for f in fields):
                    mid = model.get("model_id")
                    if isinstance(mid, str):
                        mismatches.add(mid)
                elif model.get("status") == "stored_values_match":
                    summaries["matching_model_records"] += 1
                else:
                    summaries["other_model_records"] += 1
    sections["official_prices"] = {"state": "partial" if summaries["unavailable_reports"] else "available",
                                   **dict(summaries), "difference_models": len(mismatches)}
    if mismatches:
        finding("P1", "official_numeric_difference", "Official verifier observed numeric differences; editorial confirmation required.", len(mismatches))

    pending_doc = load(latest / "pending-candidates.json")
    pending_rows = rows(pending_doc, "candidates")
    if not valid_obs or pending_rows is None or known_ids is None or any(not isinstance(x.get("candidate_id"), str) for x in pending_rows):
        unavailable("monitor_candidates")
    else:
        new_ids = {x["candidate_id"] for x in pending_rows if x["candidate_id"] not in known_ids}
        sections["monitor_candidates"] = {"state": "available", "observed": len(pending_rows),
                                         "ids_not_in_queue": len(new_ids)}
        if new_ids:
            finding("P2", "monitor_candidates_new", "Monitor candidate IDs not in the queue; deduplication and review required.", len(new_ids))

    engine = load(latest / "data-engine.json")
    discovery = rows(engine, "discovery")
    source_rows = rows(engine, "sources")
    if (valid_obs and fresh(engine, now, 12, "observed_at") and engine.get("publication") == "review_only"
        and discovery is not None and source_rows is not None):
        official_docs = [s for s in source_rows if s.get("kind") == "official_document"]
        if not official_docs:
            unavailable("public_discovery")
        else:
            available_docs = [s for s in official_docs if s.get("state") == "available"]
            leads = [r for r in discovery if r.get("disposition") in ("official_document_only", "identity_review")
                     and any(o.get("kind") == "official_document" for o in (rows(r, "observations") or []))]
            sections["public_discovery"] = {"state": "available" if len(available_docs) == len(official_docs) else "partial",
                "configured_sources": len(official_docs), "available_sources": len(available_docs),
                "available_providers": len({s["provider"] for s in available_docs if isinstance(s.get("provider"), str)}),
                "document_review_leads": len(leads)}
            if leads:
                finding("P2", "public_document_review", "Official document model references require identity and field-level review.", len(leads))
            if len(available_docs) != len(official_docs):
                finding("P2", "public_discovery_partial", "One or more public discovery sources unavailable.", len(official_docs) - len(available_docs))
    else:
        unavailable("public_discovery")

    audit = load(inputs / "audit" / "pricing-source-audit.json")
    sources = rows(audit, "sources")
    models = rows(audit, "models")
    if not fresh(audit, now, 48, "checked_at_utc") or not sources or models is None:
        unavailable("aggregator_audit")
    else:
        differences = sum(x.get("audit_status") == "review_difference" for x in models)
        crosschecks = sum(x.get("audit_status") == "cross_checked_third_party" for x in models)
        down = sum(x.get("available") is not True for x in sources)
        sections["aggregator_audit"] = {"state": "partial" if down else "available", "differences": differences,
                                        "cross_checked": crosschecks, "sources_unavailable": down}
        if differences:
            finding("P2", "aggregator_leads", "Third-party price differences are review leads, not official errors.", differences)
        if down:
            finding("P2", "aggregator_partial", "One or more third-party sources unavailable.", down)

    production = load(inputs / "production" / "production-integrity.json")
    production_run = sections["workflow_history"].get(PRODUCTION, {})
    summary = production.get("summary") if isinstance(production, dict) else None
    checked_rows = rows(production, "rows")
    try:
        if (not fresh(production, now, 12, "checked_at") or production.get("schema_version") != 1
            or production_run.get("conclusion") != "success"
            or not isinstance(summary, dict) or not checked_rows
            or not re.fullmatch(r"[0-9a-f]{40}", production.get("reference_commit", ""))
            or summary.get("state") not in {"current", "recent_deployment", "mixed_snapshot", "attention", "inconclusive"}
            or production.get("reference_status") not in {"stable", "advanced", "unknown"}
            or type(production.get("history_complete")) is not bool):
            raise ValueError()
        allowed = {"current", "recent", "mismatch", "unavailable", "indexing_header", "invalid_response", "deployment_pending"}
        counts = Counter(row.get("state") for row in checked_rows)
        reported_counts = summary.get("counts")
        if (not isinstance(reported_counts, dict) or set(reported_counts) != allowed
            or set(counts) - allowed or any(type(v) is not int or v < 0 for v in reported_counts.values())
            or any(reported_counts[k] != counts[k] for k in allowed)
            or summary.get("checked") != len(checked_rows)):
            raise ValueError()
        paths = {row["path"] for row in checked_rows}
        confirmed = summary.get("confirmed_paths")
        if (len(paths) != len(checked_rows) or not isinstance(confirmed, list)
            or len(set(confirmed)) != len(confirmed) or not set(confirmed) <= paths
            or (confirmed and (production["reference_status"] != "stable" or not production["history_complete"]
                               or summary["state"] != "attention"))
            or (summary["state"] == "current" and (counts["current"] != len(checked_rows)
                or production["reference_status"] != "stable" or not production["history_complete"]))):
            raise ValueError()
        sections["production_parity"] = {"state": summary["state"], "checked": len(checked_rows),
            "reference_commit": production["reference_commit"][:12], "checked_at": timestamp(production["checked_at"]).isoformat(),
            "counts": reported_counts, "confirmed_discrepancies": len(confirmed)}
        if confirmed:
            finding("P1", "production_repeated_discrepancy", "Repeated production discrepancy against the same approved reference; investigate cache, deployment and content.", len(confirmed))
        elif summary["state"] != "current":
            finding("P2", "production_review", "Production observation is not fully current; inspect deployment grace, unavailable responses or discrepancies.")
    except (ValueError, KeyError, TypeError, AttributeError):
        unavailable("production_parity")
    benchmark = observations.get("benchmark_methodology") if valid_obs else None
    if (isinstance(benchmark, dict) and benchmark.get("schema_version") == 1
        and benchmark.get("publication") == "review_only"
        and benchmark.get("coverage") == "composite_index_only"
        and benchmark.get("state") in {"available", "unavailable", "version_review", "methodology_review"}
        and isinstance(benchmark.get("catalog_versions"), list) and benchmark["catalog_versions"]
        and all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){0,3}", v) for v in benchmark["catalog_versions"])
        and (benchmark.get("reviewed_version") is None or
             isinstance(benchmark["reviewed_version"], str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){0,3}", benchmark["reviewed_version"]))
        and (benchmark.get("observed_version") is None or
             isinstance(benchmark["observed_version"], str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){0,3}", benchmark["observed_version"]))
        and type(benchmark.get("historical_observations")) is int and benchmark["historical_observations"] >= 0):
        state = benchmark["state"]
        version = benchmark["observed_version"]
        reviewed_version = benchmark.get("reviewed_version")
        reviewed_at = benchmark.get("reviewed_at")
        try:
            reviewed_day = date.fromisoformat(reviewed_at) if reviewed_at else None
        except (ValueError, TypeError):
            reviewed_day = None
        known_versions = [reviewed_version] if reviewed_version else benchmark["catalog_versions"]
        if ((state == "unavailable") != (version is None)
            or (version is not None and (state == "version_review") != (version not in known_versions))):
            unavailable("benchmark_methodology")
        else:
            sections["benchmark_methodology"] = {"state": state, "coverage": "composite_index_only",
                "catalog_versions": benchmark["catalog_versions"], "reviewed_version": reviewed_version, "observed_version": version,
                "historical_observations": benchmark["historical_observations"],
                "reviewed_at": reviewed_day.isoformat() if reviewed_day else None}
            if reviewed_day and (now.date() - reviewed_day).days > 30:
                finding("P2", "benchmark_editorial_review_due", "Published benchmark methodology review is more than 30 days old.")
            if state == "version_review":
                finding("P2", "benchmark_version_review", "Evaluator methodology version differs from the reviewed baseline; preserve historical scores and review the new methodology.")
            elif state == "methodology_review":
                finding("P2", "benchmark_methodology_review", "Evaluator methodology fingerprint changed; verify scope and comparability before updates.")
            elif state == "unavailable":
                finding("P2", "benchmark_methodology_unavailable", "Evaluator methodology could not be verified; no score or version change inferred.")
    else:
        unavailable("benchmark_methodology")
    report["findings"].sort(key=lambda x: (x["severity"], x["code"], x["message"]))
    report["severity_counts"] = {p: sum(x["severity"] == p for x in report["findings"]) for p in ("P1", "P2", "P3")}
    return report


def markdown(report):
    counts = report["severity_counts"]
    lines = [MARKER, "# SXF daily data maintenance", "",
             "Generated: " + report["generated_at"] + " · main " + report["main_commit"][:12],
             "", " · ".join(f"{p}: {n}" for p, n in counts.items()), "",
             "Observations only. No canonical records changed. Missing evidence is not an all-clear.", "",
             "## Findings"]
    for row in report["findings"]:
        suffix = f" ({row['count']})" if "count" in row else ""
        lines.append(f"- **{row['severity']}** — {row['message']}{suffix}")
    if not report["findings"]:
        lines.append("- No findings in the implemented checks.")
    lines.extend(["", "## Section status", ""])
    for key, value in report["sections"].items():
        if key == "workflow_history":
            for name, run in value.items():
                lines.append(f"- {name}: {run.get('conclusion', run['state'])}" +
                             (f" (run {run['run_id']})" if "run_id" in run else ""))
        else:
            # Values are constructed above from counts, dates and fixed strings.
            lines.append("- " + key.replace("_", " ") + ": " + json.dumps(value, sort_keys=True))
    lines.extend(["", "Production parity covers sampled public resources, not full browser behavior or search-engine indexing. Benchmark methodology monitoring is limited to the Artificial Analysis composite index; historical scores remain unchanged. Lifecycle monitoring detects source-level changes with partial coverage; model-level facts require review.",
                  "Detailed source evidence remains in the original workflow artifacts.", ""])
    return "\n".join(lines)


def gh(*args, required=False, payload=None):
    result = subprocess.run(["gh", *args], input=payload, text=True, capture_output=True, timeout=100)
    if result.returncode:
        if required:
            raise RuntimeError("GitHub report operation failed; inspect permissions and Actions run.")
        return None
    return result.stdout


def collect(inputs):
    history = {}
    for workflow in WORKFLOWS:
        raw = gh("run", "list", "--workflow", workflow, "--branch", "main", "--limit", "30",
                 "--json", "databaseId,event,status,conclusion,createdAt")
        try:
            history[workflow] = json.loads(raw) if raw else []
            if not isinstance(history[workflow], list):
                history[workflow] = []
        except ValueError:
            history[workflow] = []
    for workflow, artifact, directories in (
        (MONITOR, "official-pricing-review", ("monitor", "previous")),
        (AUDIT, "pricing-source-audit", ("audit",)),
        (PRODUCTION, "production-integrity", ("production",)),
    ):
        for run, directory in zip(operational_runs(history, workflow), directories):
            target = inputs / directory
            target.mkdir(parents=True, exist_ok=True)
            gh("run", "download", str(run_id(run)), "--name", artifact, "--dir", str(target))
    return history


def complete_critical_evidence(report):
    """Missing/partial evidence must not close an existing P1 incident."""
    sections = report["sections"]
    return (sections.get("reverification", {}).get("state") == "available"
            and sections.get("official_prices", {}).get("state") == "available"
            and sections.get("source_fingerprints", {}).get("state") == "available"
            and sections.get("source_fingerprints", {}).get("unavailable") == 0
            and sections.get("production_parity", {}).get("state") == "current"
            and all(sections.get("workflow_history", {}).get(w, {}).get("conclusion") == "success" for w in WORKFLOWS)
            and not any(r["code"] == "previous_monitor_missing" for r in report["findings"]))


def sync_issue(report, body):
    # Only invoked from default-branch schedule/dispatch workflow. No raw artifact text.
    repo = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid repository")
    endpoint = "repos/" + repo
    # Search by exact title AND our marker; do not adopt unrelated issues.
    raw = gh("api", "--paginate", "--slurp", endpoint + "/issues?state=all&creator=github-actions%5Bbot%5D&per_page=100",
             required=True)
    matches = [x for page in json.loads(raw) for x in page
               if "pull_request" not in x and x.get("title") == TITLE
               and (x.get("body") or "").startswith(MARKER)]
    if len(matches) > 1:
        raise RuntimeError("Duplicate managed Data Ops issues; resolve manually.")
    has_p1 = report["severity_counts"]["P1"] > 0
    if not matches and not has_p1:
        return
    if gh("api", endpoint + "/labels/" + LABEL) is None:
        gh("api", "--method", "POST", endpoint + "/labels", "--input", "-", required=True,
           payload=json.dumps({"name": LABEL, "color": "B60205", "description": "SXF data maintenance"}))
    fields = {"title": TITLE, "body": body, "labels": [LABEL]}
    if matches:
        retain_open = matches[0].get("state") == "open" and not has_p1 and not complete_critical_evidence(report)
        fields["state"] = "open" if has_p1 or retain_open else "closed"
        if retain_open:
            fields["body"] = body + "\nPrevious critical incident remains open: evidence is incomplete; absence of a new P1 is not confirmed recovery. Review prior issue history.\n"
        number = matches[0]["number"]
        gh("api", "--method", "PATCH", endpoint + "/issues/" + str(number), "--input", "-",
           required=True, payload=json.dumps(fields))
    else:
        gh("api", "--method", "POST", endpoint + "/issues", "--input", "-",
           required=True, payload=json.dumps(fields))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--now", help="Fixed UTC ISO timestamp for offline reproduction")
    parser.add_argument("--commit", required=True)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--publish-issue", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        parser.error("--commit must be a full Git SHA")
    now = timestamp(args.now) if args.now else datetime.now(timezone.utc)
    if now is None:
        parser.error("Invalid --now")
    if args.publish_issue and (not args.collect or os.environ.get("GITHUB_REF") != "refs/heads/main"
                               or os.environ.get("GITHUB_EVENT_NAME") not in {"schedule", "workflow_dispatch"}):
        parser.error("Issue publishing requires a trusted main scheduled/manual run")
    history = collect(args.inputs) if args.collect else load(args.inputs / "history.json") or {}
    if not args.now:
        now = datetime.now(timezone.utc)
    report = build(args.root, args.inputs, now, args.commit, history)
    body = markdown(report)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "daily-data-report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (args.output / "daily-data-report.md").write_text(body, encoding="utf-8")
    if args.publish_issue:
        sync_issue(report, body)
    return 1 if report["severity_counts"]["P1"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
