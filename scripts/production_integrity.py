#!/usr/bin/env python3
"""S6: read-only, deployment-aware checks of public SXF static assets."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://sxf.si"
MAX_BODY = 8 * 1024 * 1024
GRACE_SECONDS = 2 * 3600
MAX_HISTORY = 64
WORKFLOW = "production-integrity.yml"
FIXED = (
    "index.html", "models/index.html", "models/latest/index.html", "models/pricing/index.html",
    "providers/index.html", "compare/index.html", "evaluations/index.html", "evaluations/explorer/index.html",
    "signals/index.html", "brief/index.html", "guides/index.html", "research/index.html", "tools/index.html",
    "guides/ai-agent-cost/index.html", "research/speech-to-text-benchmark/index.html",
    "signals/tesla-optimus-robot-ai5-price-release-date/index.html", "brief/2026-12-08/index.html",
    "tools/ai-project-cost-calculator/index.html", "tools/ai-model-cost-calculator/index.html",
    "tools/local-llm-vram-finder/index.html",
    "api/v1/models.json", "data/model-pricing.json", "data/model-index.json",
    "data/model-history.json", "data/model-evaluations.json", "data/model-comparisons.json",
    "data/local-llm-catalog.json", "data/news.json", "sitemap.xml", "robots.txt",
    "models/explorer.js", "models/pricing/pricing.js", "compare/compare.js", "compare/decision-engine.js",
    "tools/ai-model-cost-calculator/calculator.js", "assets/pricing-policy.js",
    "assets/project-economics.js", "assets/pricing-media.js", "styles.css", "app.js",
    "data/model-lifecycle.json", "data/model-reverification.json", "models/explorer-v2.css",
)
ROTATION = {"models": 10, "signals": 8, "brief": 4, "guides": 4, "research": 4}
SHA = re.compile(r"[0-9a-f]{40}\Z")
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
HARD_HTTP = {404, 410}
ROW_STATES = {"current", "recent", "mismatch", "unavailable", "indexing_header", "invalid_response", "deployment_pending"}


def utc(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Missing timezone")
    return t.astimezone(timezone.utc)


def blob_hash(body):
    return hashlib.sha1(b"blob " + str(len(body)).encode("ascii") + b"\0" + body).hexdigest()


def git(root, *args, timeout=60):
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=timeout, stderr=subprocess.PIPE)


def remote_head(root):
    try:
        value = git(root, "ls-remote", "--refs", "origin", "refs/heads/main", timeout=25).decode().split()
        return value[0] if len(value) == 2 and SHA.fullmatch(value[0]) and value[1] == "refs/heads/main" else None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def public_route(path):
    if path == "index.html":
        return "/"
    if path.endswith("/index.html"):
        return "/" + path[:-len("index.html")]
    return "/" + path


def sitemap_paths(raw):
    doc = ET.fromstring(raw)
    if doc.tag != "{" + NS["s"] + "}urlset":
        raise ValueError("Unexpected sitemap root")
    paths = set()
    for element in doc.findall("s:url/s:loc", NS):
        u = urlsplit(element.text or "")
        if u.scheme != "https" or u.netloc != "sxf.si" or u.query or u.fragment:
            raise ValueError("Unexpected sitemap origin or URL")
        if not re.fullmatch(r"/[A-Za-z0-9._/-]*", u.path) or ".." in u.path.split("/") or "//" in u.path:
            continue
        if u.path.endswith("/"):
            paths.add(u.path.lstrip("/") + "index.html")
    if not paths:
        raise ValueError("Empty sitemap")
    return paths


def selection(root, indexed, day):
    paths = set(FIXED)
    for path in sorted((root / "tools/ai-project-cost-calculator").glob("*")):
        if path.is_file() and path.suffix in {".mjs", ".css"}:
            paths.add(path.relative_to(root).as_posix())
    for group, limit in ROTATION.items():
        pool = sorted(p for p in indexed if p.startswith(group + "/") and p != group + "/index.html"
                      and p not in paths and (root / p).is_file())
        if pool:
            offset = (day.toordinal() * limit) % len(pool)
            paths.update(pool[(offset + i) % len(pool)] for i in range(min(limit, len(pool))))
    if any(not (root / p).is_file() for p in paths):
        raise ValueError("A required monitored file is missing from checkout")
    return sorted(paths)


def history(root, paths, now):
    if git(root, "rev-parse", "--show-object-format").decode().strip() != "sha1":
        raise ValueError("Unsupported Git object format")
    lines = git(root, "log", "--first-parent", "-n", str(MAX_HISTORY), "--format=%H%x09%ct", "HEAD").decode().splitlines()
    result = []
    cutoff = now.timestamp() - GRACE_SECONDS
    boundary = False
    for line in lines:
        commit, stamp = line.split("\t")
        # Always include HEAD, plus the first predecessor outside the grace window.
        raw = git(root, "ls-tree", "-r", "-z", commit, "--", *paths)
        hashes = {}
        for record in raw.split(b"\0"):
            if not record:
                continue
            meta, name = record.split(b"\t", 1)
            _, kind, sha = meta.decode().split()
            if kind == "blob":
                hashes[name.decode()] = sha
        result.append({"commit": commit, "timestamp": int(stamp), "hashes": hashes})
        if int(stamp) <= cutoff:
            boundary = True
            break
    if not result or set(result[0]["hashes"]) != set(paths):
        raise ValueError("Monitored paths do not match tracked HEAD")
    complete = boundary or git(root, "rev-parse", "--is-shallow-repository").decode().strip() == "false" and len(lines) < MAX_HISTORY
    return result, complete


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def valid_mime(path, content_type):
    suffix = Path(path).suffix
    return content_type in {
        ".html": {"text/html"},
        ".json": {"application/json", "text/json"},
        ".xml": {"application/xml", "text/xml"},
        ".txt": {"text/plain"},
        ".js": {"text/javascript", "application/javascript", "application/x-javascript"},
        ".mjs": {"text/javascript", "application/javascript", "application/x-javascript"},
        ".css": {"text/css"},
    }.get(suffix, set())


def fetch(path):
    # Fixed production origin; never follow redirects, never send credentials.
    url = ORIGIN + public_route(path)
    try:
        request = Request(url, headers={"User-Agent": "SXF-Production-Integrity/1.0",
                                        "Accept-Encoding": "identity", "Cache-Control": "no-cache",
                                        "Accept": "*/*"})
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            status = response.status
            mime = response.headers.get_content_type()
            if status != 200 or response.geturl() != url:
                return {"http_status": status, "reason": "unexpected_response"}
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                return {"http_status": status, "reason": "unsupported_encoding"}
            body = response.read(MAX_BODY + 1)
            if len(body) > MAX_BODY:
                return {"http_status": status, "reason": "body_limit"}
            if not valid_mime(path, mime):
                return {"http_status": status, "reason": "content_type_mismatch", "hash": blob_hash(body)}
            robots = ",".join(response.headers.get_all("X-Robots-Tag", []))
            return {"http_status": status, "hash": blob_hash(body),
                    "noindex_header": bool(re.search(r"\bnoindex\b|\bnone\b", robots, re.I))}
    except HTTPError as exc:
        # Keep only numeric status; never copy response bodies or arbitrary headers.
        return {"http_status": exc.code, "reason": "http_status"}
    except (URLError, OSError, TimeoutError, ValueError):
        return {"http_status": None, "reason": "network_error"}


def compare(path, fetched, snapshots, indexed, complete):
    expected = snapshots[0]["hashes"][path]
    actual = fetched.get("hash")
    matching = [s["commit"] for s in snapshots if actual and s["hashes"].get(path) == actual]
    result = {"path": path, "expected_hash": expected, "observed_hash": actual,
              "http_status": fetched.get("http_status"), "matching_commits": matching}
    if fetched.get("reason"):
        reason = fetched["reason"]
        if fetched.get("http_status") in HARD_HTTP and any(path not in s["hashes"] for s in snapshots[1:]):
            state = "deployment_pending"
        elif reason == "content_type_mismatch":
            state = "invalid_response"
        else:
            state = "unavailable"
    elif path in indexed and fetched.get("noindex_header"):
        state, reason = "indexing_header", "indexed_page_has_noindex_header"
    elif actual == expected:
        state, reason = "current", "exact_head_bytes"
    elif matching:
        state, reason = "recent", "exact_recent_commit_bytes"
    else:
        state, reason = "mismatch", "no_matching_recent_blob" if complete else "history_incomplete"
    return {**result, "state": state, "reason": reason}


def previous_rows(previous, now):
    try:
        age = now - utc(previous["checked_at"])
        if (previous.get("schema_version") != 1 or previous.get("reference_status") != "stable"
            or previous.get("history_complete") is not True or not timedelta(minutes=15) <= age <= timedelta(hours=18)):
            return {}
        return {r["path"]: r for r in previous["rows"] if isinstance(r, dict)}
    except (KeyError, TypeError, ValueError, AttributeError):
        return {}


def summarize(rows, snapshots, complete, reference, previous, now):
    prior = previous_rows(previous, now)
    confirmed = []
    common = {s["commit"] for s in snapshots}
    counts = {state: 0 for state in sorted(ROW_STATES)}
    for row in rows:
        counts[row["state"]] += 1
        common &= set(row["matching_commits"])
        old = prior.get(row["path"], {})
        critical = (row["state"] in {"mismatch", "indexing_header", "invalid_response"}
                    or row["state"] == "unavailable" and row["http_status"] in HARD_HTTP)
        # Repeated identical evidence against the same expected blob; missing
        # evidence, network failures and recent deployment snapshots never confirm drift.
        if (critical and complete and reference == "stable" and row["state"] == old.get("state")
            and row["reason"] == old.get("reason") and row["expected_hash"] == old.get("expected_hash")
            and row["observed_hash"] == old.get("observed_hash") and row["http_status"] == old.get("http_status")):
            confirmed.append(row["path"])
    if reference != "stable" or not complete:
        state = "inconclusive"
    elif counts["current"] == len(rows):
        state = "current"
    elif common and counts["current"] + counts["recent"] == len(rows):
        state = "recent_deployment"
    elif counts["current"] + counts["recent"] == len(rows):
        state = "mixed_snapshot"
    else:
        state = "attention"
    return {"state": state, "checked": len(rows), "counts": counts,
            "consistent_recent_commits": sorted(common), "confirmed_paths": sorted(confirmed)}


def collect_previous(directory):
    directory.mkdir(parents=True, exist_ok=True)
    try:
        runs = []
        for event in ("schedule", "workflow_dispatch"):
            raw = subprocess.check_output(["gh", "run", "list", "--workflow", WORKFLOW, "--branch", "main",
                "--event", event, "--limit", "10", "--json", "databaseId,status,conclusion,createdAt"],
                text=True, timeout=45, stderr=subprocess.PIPE)
            runs.extend(json.loads(raw))
        completed = sorted((r for r in runs if r["status"] == "completed"), key=lambda r: (utc(r["createdAt"]), r["databaseId"]), reverse=True)
        if completed and completed[0]["conclusion"] == "success":
            subprocess.run(["gh", "run", "download", str(completed[0]["databaseId"]), "--name", "production-integrity",
                            "--dir", str(directory)], check=True, timeout=60, capture_output=True)
            file = directory / "production-integrity.json"
            if file.stat().st_size <= 2 * 1024 * 1024:
                return json.loads(file.read_text())
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        pass
    return {}


def render(report):
    s = report["summary"]
    lines = ["# SXF production integrity (read only)", "",
             "Reference: " + report["reference_commit"], "Checked: " + report["checked_at"],
             "Reference status: " + report["reference_status"], "Result: " + s["state"], "",
             "HTTP byte comparison only; sampled pages are not a browser or exhaustive content audit.",
             "No deploy, rollback, content edit or catalog write was performed.", "",
             "| Result | Count |", "|---|---:|"]
    lines += [f"| {key} | {value} |" for key, value in s["counts"].items()]
    lines += ["", "## Non-current observations"]
    for row in report["rows"]:
        if row["state"] != "current":
            lines.append(f"- {row['path']}: {row['state']} ({row['reason']}, HTTP {row['http_status']})")
    lines += ["", "Confirmed repeated discrepancies: " + str(len(s["confirmed_paths"])), ""]
    lines += ["- " + p for p in s["confirmed_paths"]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-dir", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    now = datetime.now(timezone.utc)
    indexed = sitemap_paths((root / "sitemap.xml").read_bytes())
    paths = selection(root, indexed, now.date())
    snapshots, complete = history(root, paths, now)
    reference = snapshots[0]["commit"]
    first = remote_head(root)
    previous = collect_previous(args.previous_dir) if args.previous_dir else {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fetch, paths))
    last = remote_head(root)
    status = "stable" if first == last == reference else "unknown" if not first or not last else "advanced"
    end = datetime.now(timezone.utc)
    rows = [compare(p, r, snapshots, indexed, complete) for p, r in zip(paths, results)]
    summary = summarize(rows, snapshots, complete, status, previous, end)
    report = {"schema_version": 1, "checked_at": end.isoformat(), "reference_commit": reference,
              "reference_status": status, "history_complete": complete, "grace_seconds": GRACE_SECONDS,
              "summary": summary, "rows": rows}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "production-integrity.json").write_text(json.dumps(report, indent=2) + "\n")
    (args.output / "production-integrity.md").write_text(render(report))
    print("SXF production integrity:", json.dumps(summary))
    if summary["state"] != "current":
        print("::warning::Production parity requires review. Inspect artifact; no site changes made.")
    # Successful observation is not an all-clear. Daily report escalates
    # confirmed discrepancies; infrastructure errors still fail the run.


if __name__ == "__main__":
    main()
