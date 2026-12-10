#!/usr/bin/env python3
"""Read-only AA methodology observation. No scores, licenses or publication inferred."""
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

SOURCE = "https://artificialanalysis.ai/methodology/intelligence-benchmarking"
EVALUATOR = "Artificial Analysis"
FAMILY = "Artificial Analysis Intelligence Index"
VERSION = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){0,3}\Z")
HEADING = re.compile(re.escape(FAMILY) + r" v([0-9]{1,3}(?:\.[0-9]{1,3}){0,3})\Z")
LIMIT = 8 * 1024 * 1024


class Headings(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = None
        self.chunks = []
        self.headings = []

    def handle_starttag(self, tag, attrs):
        if tag in {"h1", "h2", "h3", "h4"}:
            self.active, self.chunks = tag, []

    def handle_data(self, text):
        if self.active:
            self.chunks.append(text)

    def handle_endtag(self, tag):
        if tag == self.active:
            self.headings.append((tag, " ".join("".join(self.chunks).split())))
            self.active, self.chunks = None, []


def current_version(raw):
    """Only explicit version heading in the methodology introduction.
    Ignore navigation, inline references, scores and historical version headings.
    If the source layout changes, return no version rather than guess.
    """
    parser = Headings()
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    intro = False
    matches = set()
    for tag, text in parser.headings:
        if tag == "h1":
            if intro:
                break
            intro = text == "Artificial Analysis Intelligence Benchmarking Methodology"
            continue
        if not intro:
            continue
        if tag == "h2":
            break
        match = HEADING.fullmatch(text)
        if match:
            matches.add(match.group(1))
    return next(iter(matches)) if len(matches) == 1 else None


class SameOriginRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme != "https" or target.netloc != "artificialanalysis.ai"
                or target.path.rstrip("/") != urlsplit(SOURCE).path or target.query or target.fragment):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def observe_methodology(fingerprint):
    try:
        req = Request(SOURCE, headers={"User-Agent": "SXF-Benchmark-Monitor/1.0", "Accept": "text/html",
                                       "Accept-Encoding": "identity"})
        with build_opener(SameOriginRedirect()).open(req, timeout=25) as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                return {"error": "Unexpected methodology response"}
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                return {"error": "Unsupported response encoding"}
            raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                return {"error": "Methodology response exceeds limit"}
            version = current_version(raw)
            # A challenge/login/error page is not a valid new fingerprint.
            if version is None:
                return {"error": "Explicit current methodology version not recognized"}
            return {"sha256": fingerprint(raw, "text/html"), "http_status": 200,
                    "resolved_url": SOURCE, "observed_version": version}
    except Exception:
        return {"error": "Methodology retrieval or parsing unavailable"}


def build_report(dataset, result, previous, observation_record, *, reviewed_version=None, reviewed_at=None):
    """Preserve historical benchmark observations; version drift is a review lead."""
    benchmarks = dataset["benchmarks"]
    relevant = [b for b in benchmarks if b.get("name") == FAMILY and b.get("evaluator") == EVALUATOR]
    versions = sorted({b["version"] for b in relevant if isinstance(b.get("version"), str) and VERSION.fullmatch(b["version"])})
    if not relevant or not versions or any(b.get("version") not in versions for b in relevant):
        raise ValueError("Missing versioned composite benchmark family")
    if reviewed_version is not None and not VERSION.fullmatch(reviewed_version):
        raise ValueError("Invalid reviewed Intelligence Index methodology version")
    known_versions = {reviewed_version} if reviewed_version else set(versions)
    ids = {b["benchmark_id"] for b in relevant}
    prior = previous.get("observation", {}) if isinstance(previous, dict) and previous.get("source_url") == SOURCE else {}
    row = observation_record(result, prior, [])
    version = result.get("observed_version")
    valid = row["state"] != "unavailable" and isinstance(version, str) and VERSION.fullmatch(version)
    if not valid:
        version = None
        state = "unavailable"
    elif version not in known_versions:
        state = "version_review"
    elif row["pending_change"]:
        state = "methodology_review"
    else:
        state = "available"
    return {"schema_version": 1, "publication": "review_only", "source_url": SOURCE,
            "evaluator": EVALUATOR, "benchmark_family": FAMILY, "state": state,
            "catalog_versions": versions, "reviewed_version": reviewed_version, "reviewed_at": reviewed_at,
            "observed_version": version,
            "historical_observations": sum(o.get("benchmark_id") in ids for o in dataset["observations"]),
            "observation": row, "coverage": "composite_index_only",
            "policy": "No score import or automatic version replacement. Compare only equivalent methodology and configuration."}
