#!/usr/bin/env python3
"""Read-only official-document change detection and actual-date review queue.
A matching fingerprint is not a new verification of a model's numeric rates.
Never edits the catalog or automatically approves an observed change.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from build_reverification_queue import build_queue, review_interval
from lifecycle_monitor import validate_sources, lifecycle_report
from benchmark_monitor import observe_methodology, build_report as benchmark_report
from aa_intelligence_dashboard import load_review

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 8 * 1024 * 1024
GOOGLE_PRICING = "https://aistudio.google.com/docs/pricing"
GOOGLE_PRICING_FALLBACK = "https://ai.google.dev/gemini-api/docs/pricing?frmapp=yes"


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in {"script","style","noscript","svg"}:
            self.hidden += 1
    def handle_endtag(self, tag):
        if tag in {"script","style","noscript","svg"} and self.hidden:
            self.hidden -= 1
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

def fingerprint(raw, content_type):
    if "html" in content_type:
        parser=VisibleText()
        parser.feed(raw.decode("utf-8",errors="replace"))
        text=" ".join(parser.parts)
    else:
        text=raw.decode("utf-8",errors="replace")
    text=re.sub(r"\s+"," ",text).strip()
    if len(text)<100:
        raise ValueError("No substantial readable document")
    return hashlib.sha256(text.encode()).hexdigest()

def observe(url, *, accept="text/html,text/plain,application/json"):
    if urlparse(url).scheme!="https":
        return {"error":"HTTPS required"}
    try:
        req=Request(url,headers={"User-Agent":"SXF-Pricing-Monitor/1.0","Accept":accept})
        with urlopen(req,timeout=25) as response:
            if urlparse(response.geturl()).scheme!="https":
                raise ValueError("Non-HTTPS redirect")
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise ValueError("Document too large")
            return {"sha256":fingerprint(raw,response.headers.get("Content-Type","")),
                    "resolved_url":response.geturl(),"http_status":response.status}
    except Exception as exc:
        return {"error":str(exc)[:300]}

KLING_PRICING = "https://kling.ai/dev/pricing?scrollTo=video-package"


def kling_fingerprint(text):
    # The public package page lists native units for several models.
    # Fingerprint only the price section. Never infer USD or a model-specific rate.
    start, _, tail = text.partition("Model Version")
    body, separator, _ = tail.partition("More Pricing")
    if "Video API" not in start or not separator or "Units/s" not in body or "Kling" not in body:
        raise ValueError("Kling public package pricing is incomplete")
    return fingerprint(body.encode(), "text/plain")


def observe_kling(primary_error):
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page(locale="en-US", accept_downloads=False)
                response = page.goto(KLING_PRICING, wait_until="domcontentloaded", timeout=20000)
                if not response or not response.ok or page.url != KLING_PRICING:
                    raise ValueError("Unexpected Kling source")
                page.get_by_text("More Pricing", exact=True).first.wait_for(timeout=10000)
                first = kling_fingerprint(page.locator("body").inner_text())
                page.wait_for_timeout(1200)
                if page.url != KLING_PRICING or first != kling_fingerprint(page.locator("body").inner_text()):
                    raise ValueError("Kling package prices are unstable")
                return {"sha256": first, "http_status": response.status, "resolved_url": page.url,
                        "fallback_source": KLING_PRICING + "#rendered", "primary_error": primary_error}
            finally:
                browser.close()
    except Exception as exc:
        return {"error": primary_error, "fallback_error": str(exc)[:240]}


def observe_pricing_document(url):
    result = observe(url)
    if url == KLING_PRICING and "error" in result:
        return observe_kling(result["error"])
    alternatives = {
        GOOGLE_PRICING: GOOGLE_PRICING_FALLBACK,
        "https://ai.google.dev/gemini-api/docs/pricing": GOOGLE_PRICING_FALLBACK,
        "https://www.byteplus.com/en/product/modelark/pricing":
            "https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1",
        **{f"https://aistudio.google.com/docs/{doc}": f"https://ai.google.dev/gemini-api/docs/{doc}?frmapp=yes"
           for doc in ("changelog", "deprecations")},
    }
    source = alternatives.get(url.split("#")[0])
    if "sha256" in result or not source:
        return result
    fallback = observe(source, accept="text/markdown,text/plain,*/*")
    if "sha256" in fallback:
        final = urlparse(fallback.get("resolved_url", source))
        allowed = {urlparse(source).hostname}
        if "ai.google.dev" in allowed:
            allowed.add("aistudio.google.com")
        if final.scheme != "https" or final.hostname not in allowed:
            return {**result, "fallback_error": "Unexpected official documentation redirect"}
        return {**fallback, "fallback_source": source, "primary_error": result["error"]}
    return {**result, "fallback_error": fallback["error"]}


def review_queue(models, today):
    queue=[]
    target=today.isoformat()
    for m in models:
        checked=date.fromisoformat(m["provenance"]["verified_at"])
        lifecycle=m["lifecycle"]["status"]
        due=checked+timedelta(days=review_interval(m)[1])
        periods=m.get("pricing",{}).get("standard",[])
        active=[p for p in periods if p["start"]<=target and (not p.get("end") or target<=p["end"])]
        upcoming=[p["end"] for p in active if lifecycle!="deprecated" and p.get("end")
                  and date.fromisoformat(p["end"])<=today+timedelta(days=7)]
        tier_windows = []
        if lifecycle != "deprecated":
            week = (today + timedelta(days=7)).isoformat()
            for name, tier in sorted(m.get("service_tiers", {}).items()):
                end = tier.get("valid_through")
                successor = tier.get("scheduled", {}).get("start")
                if end and end <= week and (not successor or today.isoformat() < successor):
                    tier_windows.append({"tier": name, "valid_through": end, "scheduled_start": successor,
                                         "status": "expired" if end < target else "ending",
                                         "source_url": tier["source_url"]})
        if today>=due or upcoming or tier_windows or (periods and not active and lifecycle!="deprecated"):
            queue.append({"model_id":m["model_id"],"provider":m["provider"],"last_verified":checked.isoformat(),
                          "review_due":due.isoformat(),"ending_periods":upcoming,"service_tier_windows":tier_windows,
                          "no_active_period":bool(periods and not active),
                          "source_url":m["provenance"]["evidence"]["pricing"]})
    return sorted(queue,key=lambda r:(not r["no_active_period"],not bool(r["ending_periods"] or r["service_tier_windows"]),r["review_due"],r["model_id"]))

def observation_record(result, prior, models):
    """Retain unresolved changes; repeat retrieval is not numeric verification."""
    digest = result.get("sha256")
    previous = prior.get("sha256") or prior.get("last_successful_sha256")
    fingerprints = dict(prior.get("fingerprints", {}))
    if not fingerprints and previous:
        fingerprints[prior.get("fallback_source") or "primary"] = previous
    source = result.get("fallback_source") or "primary"
    prior_digest = fingerprints.get(source)
    changed = bool(digest and prior_digest and digest != prior_digest)
    if digest:
        fingerprints[source] = digest
    pending = bool(prior.get("pending_change") or prior.get("state") == "changed" or changed)
    state = "unavailable"
    if digest:
        state = "baseline" if not prior_digest else "changed" if changed else "unchanged"
    return {**result, "models": models,
            "last_successful_sha256": digest or previous,
            "fingerprints": fingerprints,
            "pending_change": pending,
            "state": state}


def monitored_urls(models, transitions):
    urls = {}
    for model in models:
        sources = {model["provenance"]["evidence"]["pricing"]}
        sources.update(tier["source_url"] for tier in model.get("service_tiers", {}).values())
        if model.get("media_billing"):
            sources.add(model["media_billing"]["source_url"])
        pricing = model.get("pricing", {})
        regional = pricing.get("regional", {})
        sources.update(contract["source_url"] for contract in regional.get("contracts", []))
        tiered = pricing.get("tiered", {})
        if tiered.get("source_url"):
            sources.add(tiered["source_url"])
        sources.update(review["source_url"] for review in model.get("rate_reviews", []))
        for url in sources:
            urls.setdefault(url, set()).add(model["model_id"])
    for transition in transitions:
        urls.setdefault(transition["source_url"], set()).add(transition["model_id"])
    return {url: sorted(ids) for url, ids in urls.items()}


def pending_model_count(candidates, published_ids):
    """Count source-linked current additions once in the private editorial report."""
    pending = set()
    for item in candidates:
        model_id = item["observed_identity"].get("provider_native_id")
        if (not model_id or model_id in published_ids or item["change_type"] != "new_model" or
                item["review"]["status"] != "pending" or item["identity_resolution"]["status"] != "new"):
            continue
        proposed = item.get("proposed_record") or {}
        lifecycle = proposed.get("lifecycle") or {}
        if isinstance(lifecycle, str):
            lifecycle = {"status": lifecycle}
        change = item.get("diff", {}).get("lifecycle", {}).get("after") or {}
        if isinstance(change, str):
            change = {"status": change}
        if (lifecycle.get("status") or change.get("status")) in {"deprecated", "redirected", "legacy", "historical"}:
            continue
        if any(source["source_type"] == "official_model_doc" for source in item["evidence"]):
            pending.add((item["provider"], model_id))
    return len(pending)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--previous",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--model", action="append", default=[], help="Limit review to this published model ID. Repeat as needed.")
    parser.add_argument("--pricing-and-lifecycle-only", action="store_true",
                        help="Observe all official documents without contacting third-party benchmark sites.")
    parser.add_argument("--queue-only", action="store_true", help="Report review windows and pending coverage without fetching sources.")
    args=parser.parse_args()
    if (args.model or args.queue_only) and args.previous.resolve() == args.output.resolve():
        parser.error("Use a separate output for a targeted or queue-only report.")
    catalog=json.loads((ROOT/"data/model-pricing.json").read_text())
    models=catalog["models"]
    old=json.loads(args.previous.read_text()) if args.previous.exists() else {}
    lifecycle=json.loads((ROOT/"data/model-lifecycle.json").read_text())["transitions"]
    published_ids = {model["model_id"] for model in models}
    selected = set(args.model)
    if selected - published_ids:
        parser.error("Unknown catalog model IDs: " + ", ".join(sorted(selected - published_ids)))
    if selected:
        models = [model for model in models if model["model_id"] in selected]
        lifecycle = [transition for transition in lifecycle if transition["model_id"] in selected]
    urls = {} if args.queue_only else monitored_urls(models, lifecycle)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(observe_pricing_document,sorted(urls)))
    observations={}
    for url,result in zip(sorted(urls),results):
        prior=old.get("observations",{}).get(url,{})
        observations[url]=observation_record(result, prior, urls[url])
    lifecycle_sources = []
    lifecycle_results = {}
    if not args.model and not args.queue_only:
        config = json.loads((ROOT / "data/lifecycle-sources.json").read_text())
        lifecycle_sources = validate_sources(config, {model["provider"] for model in models})
        with ThreadPoolExecutor(max_workers=5) as pool:
            fetched = pool.map(observe_pricing_document, [source["url"] for source in lifecycle_sources])
            lifecycle_results = {source["id"]: result for source, result in zip(lifecycle_sources, fetched)}
    now=datetime.now(timezone.utc)
    freshness = build_queue({**catalog, "models": models}, now.date())
    report={"checked_at":now.isoformat(), "catalog_snapshot":catalog["source_verified"],
            "as_of":freshness["as_of"], "freshness":freshness["summary"],"observations":observations,"review_queue":review_queue(models,now.date())}
    if not args.model and not args.queue_only:
        report["lifecycle"] = lifecycle_report(lifecycle_sources, lifecycle_results, old.get("lifecycle", {}),
                                               models, lifecycle, now.date(), observation_record)
        print("SXF lifecycle source observations:", report["lifecycle"]["summary"])
    if not (args.model or args.queue_only or args.pricing_and_lifecycle_only):
        evaluations = json.loads((ROOT / "data/model-evaluations.json").read_text())
        review = load_review()
        report["benchmark_methodology"] = benchmark_report(
            evaluations, observe_methodology(fingerprint), old.get("benchmark_methodology", {}), observation_record,
            reviewed_version=review["current"]["version"], reviewed_at=review["reviewed_at"],
        )
        print("SXF benchmark methodology:", json.dumps({k: report["benchmark_methodology"][k] for k in
            ("state", "catalog_versions", "reviewed_version", "observed_version", "historical_observations", "coverage")}))
    if args.model or args.queue_only:
        candidates = json.loads((ROOT / "data/model-candidates/queue.json").read_text())["candidates"]
        report["editorial_pending_new_model_count"] = pending_model_count(candidates, published_ids)
        report["selected_model_ids"] = sorted(selected)
        report["source_fetch_skipped"] = args.queue_only
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
    temporary.replace(args.output)
    counts={state:sum(row["state"]==state for row in observations.values()) for state in ("baseline","changed","unchanged","unavailable")}
    print("SXF official-document observations:",counts)
    print("Models requiring review:",len(report["review_queue"]))
    if any(row["pending_change"] for row in observations.values()) or counts["unavailable"] or report["review_queue"]:
        print("::warning::Pricing review required. Inspect report artifact; no prices have been changed.")
if __name__=="__main__":
    main()
