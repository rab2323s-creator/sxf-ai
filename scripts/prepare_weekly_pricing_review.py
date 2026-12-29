#!/usr/bin/env python3
"""Turn the existing read-only official adapters into review-only PR proposals.

The manifest's Standard token review is pricing-specific. Model provenance,
identity, historical intervals never change on the strength
of an undated observation. Confirmed observations can prepare a current estimate; explicit dated transitions can prepare a new period. The private observation ledger is not pricing data.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
from pricing_rate_review import latest_standard_observation, observation_rates
import re

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path("data/model-catalog/manifest.json")
CATALOG = Path("data/model-pricing.json")
LEDGER = Path("data/model-candidates/pricing-review-observations.json")
# These are the exact report files emitted by the existing verifier commands.
SOURCES = {
    "official-openai-prices.json": {"OpenAI": {"https://developers.openai.com/api/docs/pricing.md"}},
    "official-anthropic-google-prices.json": {
        "Anthropic": {"https://platform.claude.com/docs/en/about-claude/pricing.md"},
        "Google": {"https://aistudio.google.com/docs/pricing.md"},
    },
    "official-deepseek-xai-mistral-prices.json": {
        "DeepSeek": {"https://api-docs.deepseek.com/quick_start/pricing/"},
        "xAI": {"https://docs.grok.com/developers/pricing"},
        "Mistral AI": {"https://docs.mistral.ai/inference/pricing"},
    },
    "official-specialist-prices.json": {
        "Runway": {"https://docs.dev.runwayml.com/guides/pricing/"},
        "Ideogram": {"https://ideogram.ai/pricing/api/"},
        "Black Forest Labs": {"https://docs.bfl.ai/quick_start/pricing"},
        "ElevenLabs": {"https://elevenlabs.io/pricing/api"},
    },
    "official-remaining-prices.json": {
        "Meta": {"https://github.com/meta-llama/llama-models/blob/main/models/llama4/MODEL_CARD.md"},
        "Alibaba Cloud": {"https://www.alibabacloud.com/help/en/model-studio/qwen3-8-max"},
        "Cohere": {"https://docs.cohere.com/v2/changelog"},
        "Amazon": {"https://aws.amazon.com/blogs/machine-learning/pair-nova-2-lite-with-claude-for-cost-optimized-document-processing/"},
        "Moonshot AI": {"https://www.kimi.com/en/blog/kimi-k3"},
        "Z.ai": {"https://docs.z.ai/guides/overview/pricing"},
        "MiniMax": {"https://platform.minimax.io/subscribe/token-plan?tab=api-enterprise"},
        "Kling AI": {"https://kling.ai/quickstart/klingai-video-3-model-user-guide"},
        "ByteDance": {"https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1"},
        "Deepgram": {"https://deepgram.com/pricing"},
        "Stability AI": {"https://docs.stability.ai/pricing.md"},
        "Ideogram": {"https://ideogram.ai/blog/ideogram-api-pricing/"},
    },
}
TOKEN_KEYS = {"input", "output", "cached_input", "cache_write", "cache_write_5m",
              "cache_write_1h", "cache_write_12h"}
FLAT_PROVIDERS = {"OpenAI", "Anthropic", "Google", "xAI", "Mistral AI"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def money(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        amount = Decimal(str(value))
        return amount if amount.is_finite() and amount >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def day_of(value):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc).date()
    except (AttributeError, ValueError):
        return None


def read_reports(directory, today):
    """Reject missing, stale, future, malformed or unexpected-source reports."""
    reports, failures = [], []
    now = datetime.now(timezone.utc)
    for filename, allowed in SOURCES.items():
        try:
            payload = load(directory / filename)
            if payload.get("schema_version") != "1.0":
                raise ValueError("unexpected report schema")
            rows = payload.get("reports", [payload])
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError("invalid reports")
        except (OSError, ValueError, AttributeError):
            rows = []
        for provider, urls in allowed.items():
            for source in sorted(urls):
                matches = [r for r in rows if r.get("provider") == provider and r.get("source") == source]
                if len(matches) != 1:
                    failures.append({"provider": provider, "source": source, "reason": "missing_or_duplicate_report"})
                    continue
                report = matches[0]
                stamp = report.get("observed_at")
                models = report.get("models")
                if (report.get("state") != "available" or report.get("publication") != "evidence_only"
                        or day_of(stamp) not in {today, today - timedelta(days=1)}
                        or not re.fullmatch(r"[a-f0-9]{64}", str(report.get("source_sha256", "")))
                        or not isinstance(models, list)
                        or not all(isinstance(m, dict) and isinstance(m.get("model_id"), str) for m in models)
                        or len({m["model_id"] for m in models}) != len(models)):
                    failures.append({"provider": provider, "source": source, "reason": "unavailable_or_invalid_evidence"})
                    continue
                # A verification run crossing midnight is valid; old artifacts or
                # timestamps from the future cannot renew a price review.
                observed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if not timedelta(0) <= now - observed <= timedelta(hours=24):
                    failures.append({"provider": provider, "source": source, "reason": "stale_or_future_evidence"})
                    continue
                reports.append(report)
    return reports, failures


def active_period(model, day):
    snapshot = latest_standard_observation(model, day)
    if snapshot:
        return observation_rates(snapshot)
    periods = [p for p in model.get("pricing", {}).get("standard", [])
               if p["start"] <= day and (p["end"] is None or day <= p["end"])]
    return periods[0] if len(periods) == 1 else None


def fully_checked_flat(model, report, row, observed_day):
    """A deliberately narrow Global Standard contract, not all model prices."""
    basis = model["pricing_basis"]
    pricing = model["pricing"]
    if (model["provider"] not in FLAT_PROVIDERS or model["pricing_status"] != "official-paid"
            or model["lifecycle"]["status"] != "current" or not model.get("calculator_eligible")
            or model.get("limited_access") or model.get("rate_reviews")
            or basis["meter"] != "tokens" or basis["quantity"] != 1_000_000
            or basis["display_unit"] != "per 1 million tokens"
            or not set(pricing) <= {"standard", "standard_observations", "long_context", "cache_write_12h_observed_at"}
            or row.get("scope") not in (None, "Global")
            or row.get("additional_published_fields")
            or (model["provider"] == "Mistral AI"
                and report.get("evidence_method") != "browser_verified_standard_usd_global")):
        return None
    period = active_period(model, observed_day)
    if period is None:
        return None
    if set(period) - {"start", "end", "observed_at", "effective_from", "source_url", "checked_at"} - TOKEN_KEYS:
        return None
    amounts = {k: v for k, v in period.items() if k in TOKEN_KEYS}
    if not {"input", "output"} <= amounts.keys() <= TOKEN_KEYS or not set(basis["dimensions"]) <= amounts.keys():
        return None
    fields = row.get("fields")
    if not isinstance(fields, list) or not fields:
        return None
    observed, long_observed = {}, {}
    long_rule = pricing.get("long_context")
    for field in fields:
        if not isinstance(field, dict):
            return None
        dim = field.get("dimension")
        if not isinstance(dim, str):
            return None
        target = observed
        if model["provider"] in {"OpenAI", "xAI"}:
            if dim.startswith("short."):
                dim = dim.removeprefix("short.")
            elif dim.startswith("long.") and long_rule:
                dim = dim.removeprefix("long.")
                target = long_observed
            else:
                return None
        old, new = money(field.get("catalog_amount")), money(field.get("observed_usd"))
        if dim in target or dim not in amounts or old is None or new is None:
            return None
        expected = money(amounts[dim])
        if target is long_observed:
            multiplier = money(long_rule.get("multipliers", {}).get(dim))
            if multiplier is None:
                return None
            expected *= multiplier
        if old != expected or field.get("status") != ("match" if old == new else "difference"):
            return None
        target[dim] = field
    if set(observed) != set(amounts):
        return None
    if long_rule:
        # The existing context policy must be independently verified by the
        # adapter. Only renew the base when every long-context rate agrees
        # with its existing multiplier, both before and after the change.
        if set(long_observed) != set(amounts):
            return None
        for dim, field in observed.items():
            mult = money(long_rule.get("multipliers", {}).get(dim))
            if money(field["observed_usd"]) * mult != money(long_observed[dim]["observed_usd"]):
                return None
    combined = [*observed.values(), *long_observed.values()]
    if row.get("status") != ("stored_values_match" if all(f["status"] == "match" for f in combined) else "review_required"):
        return None
    return period, observed


def difference_fields(row):
    fields = row.get("fields")
    if not isinstance(fields, list):
        return []
    out = []
    for field in fields:
        if (not isinstance(field, dict) or field.get("status") != "difference"
                or not isinstance(field.get("dimension"), str)):
            continue
        old, new = money(field.get("catalog_amount")), money(field.get("observed_usd"))
        if old is not None and new is not None and old != new:
            out.append({**field, "catalog_amount": format(old.normalize(), "f"), "observed_usd": format(new.normalize(), "f")})
    return out


def proposal(model, report, row, observed_day, differences, effective_from=None):
    """Append a stable review observation, never an effective price interval."""
    payload = {
        "model_id": model["model_id"], "provider": model["provider"],
        "currency": "USD", "canonical_basis": model["pricing_basis"],
        "reported_scope": row.get("scope", report.get("scope")),
        "source_url": report["source"],
        "comparison_status": row["status"],
        "active_standard_period": active_period(model, observed_day),
        "differences": sorted(differences, key=lambda x: x["dimension"]),
        "effective_from": effective_from,
    }
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return {"observation_id": fingerprint, **payload,
            "observed_at": report["observed_at"], "source_sha256": report["source_sha256"],
            "review_status": "pending", "publication": "evidence_only"}


def dated_change(model, report, row, observed_day, previous_review_date):
    """Only Google's explicit, contiguous before/after price-table dates.

    Never convert an observation/launch/promotion end date into an effective date.
    A conflict with an already dated schedule or an earlier reviewed price is
    sent to the human queue. All dimensions must have verified numeric evidence.
    """
    if (model["provider"] != "Google" or report["source"] != "https://aistudio.google.com/docs/pricing.md"
            or set(model["pricing"]) != {"standard"}):
        return None
    checked = fully_checked_flat(model, report, row, observed_day)
    if not checked:
        return None
    period, fields = checked
    periods = model["pricing"]["standard"]
    if period["end"] is not None or period != periods[-1]:
        return None
    changed = {k: f for k, f in fields.items() if f["status"] == "difference"}
    if not changed:
        return None
    dates = set()
    for field in changed.values():
        transition = field.get("documented_transition")
        if not isinstance(transition, dict):
            return None
        effective = transition.get("effective_from")
        try:
            if date.fromisoformat(effective).isoformat() != effective:
                return None
        except (ValueError, TypeError):
            return None
        if (money(transition.get("previous_usd")) != money(field["catalog_amount"])
                or money(transition.get("observed_usd")) != money(field["observed_usd"])):
            return None
        dates.add(effective)
    if len(dates) != 1:
        return None
    effective = dates.pop()
    if not max(period["start"], previous_review_date, model["provenance"]["verified_at"]) < effective <= observed_day:
        return None
    # Keep every previously approved interval and close only the open interval
    # with a documented boundary. Store whole amounts as JSON numbers.
    result = deepcopy(periods)
    result[-1]["end"] = (date.fromisoformat(effective) - timedelta(days=1)).isoformat()
    new = {**period, "start": effective}
    for key, field in changed.items():
        amount = money(field["observed_usd"])
        if amount is None:
            return None
        numeric = int(amount) if amount == amount.to_integral_value() else float(amount)
        if money(numeric) != amount:
            return None
        new[key] = numeric
    result.append(new)
    return effective, result


def observed_change(model, report, row, observed_day, previous_review_date):
    """Prepare a separate current-price snapshot, never an effective interval."""
    checked = fully_checked_flat(model, report, row, observed_day)
    if not checked:
        return None
    _, fields = checked
    previous = max(previous_review_date, model["provenance"]["verified_at"],
                   model["pricing"].get("standard_observations", [{}])[-1].get("observed_at", ""))
    periods = model["pricing"]["standard"]
    # A scheduled or closed contract, same-day ambiguity or a contradicted
    # documented transition needs human resolution instead.
    if not periods or periods[-1]["end"] is not None or not periods[-1]["start"] <= previous < observed_day:
        return None
    if any(field.get("documented_transition") for field in fields.values()):
        return None
    rates = {}
    for key, field in fields.items():
        amount = money(field["observed_usd"])
        numeric = int(amount) if amount == amount.to_integral_value() else float(amount)
        if money(numeric) != amount:
            return None
        rates[key] = numeric
    if not any(field["status"] == "difference" for field in fields.values()):
        return None
    pricing = deepcopy(model["pricing"])
    pricing.setdefault("standard_observations", []).append({
        "observed_at": observed_day, "previous_verified_at": previous,
        "effective_from": None, "scope": "Global", "source_url": report["source"],
        "source_sha256": report["source_sha256"], "rates": rates,
    })
    return pricing



def price_review(reviews, manifest, model_id, report, observed_day):
    reviews[model_id] = {**reviews.get(model_id, {}), "verified_at": observed_day,
                         "scope": "Global", "source_url": report["source"],
                         "tier_snapshot_at": None}
    manifest["source_verified"] = max(manifest["source_verified"], observed_day)



def plan(catalog, manifest, ledger, reports, failures, today):
    manifest = deepcopy(manifest)
    ledger = deepcopy(ledger)
    reviews = manifest.setdefault("provenance", {}).setdefault("standard_token_reviews", {})
    models = {m["model_id"]: m for m in catalog["models"]}
    indexed = defaultdict(list)
    for report in reports:
        for row in report["models"]:
            mid = row["model_id"]
            if mid in models and models[mid]["provider"] == report["provider"]:
                indexed[mid].append((report, row))

    if not isinstance(ledger.get("observations"), list) or ledger.get("schema_version") != "1.0":
        raise ValueError("invalid pricing observation ledger")
    known = {item["observation_id"] for item in ledger["observations"]}
    if len(known) != len(ledger["observations"]):
        raise ValueError("duplicate observation IDs")
    results = []
    updated = []
    added = []
    price_updates = {}
    dated_updates, observed_updates = [], []
    # Prioritize the existing price-only date, falling back to model provenance.
    def freshness(m):
        return reviews.get(m["model_id"], {}).get("verified_at", m["provenance"]["verified_at"])
    for model in sorted(models.values(), key=lambda m: (
            m["pricing_status"] != "official-paid" or m["lifecycle"]["status"] != "current",
            freshness(m), m["model_id"])):
        mid = model["model_id"]
        old_date = freshness(model)
        result = {"model_id": mid, "provider": model["provider"],
                  "previous_review_date": old_date, "state": "unavailable",
                  "reason": "no_valid_official_observation", "observations": []}
        candidates = indexed[mid]
        if candidates:
            result["state"] = "manual_review"
            result["reason"] = "scope_or_coverage_requires_human_review"
        for report, row in candidates:
            observed_day = day_of(report["observed_at"]).isoformat()
            result["observations"].append({
                "source_url": report["source"], "observed_at": report["observed_at"],
                "source_sha256": report["source_sha256"], "row": row,
                "reported_scope": row.get("scope", report.get("scope")),
                "canonical_basis": model["pricing_basis"],
                "effective_from": None,
            })
            differences = difference_fields(row)
            if differences:
                result["state"] = "changed"
                result["reason"] = "observed_difference_pending_effective_date_and_scope_review"
                dated = dated_change(model, report, row, observed_day, old_date) if len(candidates) == 1 else None
                if dated:
                    effective, new_periods = dated
                    price_updates[mid] = {**model["pricing"], "standard": new_periods}
                    dated_updates.append(mid)
                    price_review(reviews, manifest, mid, report, observed_day)
                    result["reason"] = "proposed_explicit_dated_price_change"
                    result["observations"][-1]["effective_from"] = effective
                elif len(candidates) == 1:
                    observed = observed_change(model, report, row, observed_day, old_date)
                    if observed:
                        price_updates[mid] = observed
                        price_review(reviews, manifest, mid, report, observed_day)
                        observed_updates.append(mid)
                        result["reason"] = "proposed_current_observed_price_effective_date_unknown"
                item = proposal(model, report, row, observed_day, differences, dated[0] if dated else None)
                if item["observation_id"] not in known:
                    known.add(item["observation_id"])
                    ledger["observations"].append(item)
                    added.append(item["observation_id"])

        # A second source can disagree or have another scope. Never renew a
        # broad review from ambiguous observations. The raw report remains.
        if len(candidates) == 1 and result["state"] != "changed":
            report, row = candidates[0]
            observed_day = day_of(report["observed_at"]).isoformat()
            checked = fully_checked_flat(model, report, row, observed_day)
            if row.get("status") == "stored_values_match":
                result["state"] = "unchanged"
                result["reason"] = "stored_values_match_for_adapter_scope_only"
                if checked:
                    result["reason"] = "complete_flat_global_standard_match"
                    # The prior date may be a model-wide review; renew only the
                    # price-specific manifest entry, never general provenance.
                    if (date.fromisoformat(observed_day) - date.fromisoformat(old_date)).days >= 30:
                        price_review(reviews, manifest, mid, report, observed_day)
                        updated.append(mid)
                        result["reason"] = "proposed_price_only_review_refresh"
        results.append(result)
    summary = dict(Counter(r["state"] for r in results))
    return manifest, ledger, price_updates, {
        "schema_version": "1.0", "as_of": today.isoformat(), "summary": summary,
        "price_only_reviews_proposed": updated, "new_difference_observations": added,
        "dated_price_changes_proposed": sorted(dated_updates),
        "observed_price_changes_proposed": sorted(observed_updates),
        "unavailable_sources": failures, "models": results,
        "policy": "Review only. Observed amounts are not effective prices. No general provenance or historical intervals overwritten. An undated confirmed price is a distinct observed snapshot. Only an explicit documented transition may close an open period and append a new one.",
    }


def pr_body(report):
    counts = report["summary"]
    lines = ["Automated, **review-only** official pricing evidence. No automatic merge or production deployment.",
             "", "## Observation summary", "",
             "| Result | Models |", "| --- | ---: |"]
    for state in ("changed", "unchanged", "unavailable", "manual_review"):
        lines.append(f"| {state} | {counts.get(state, 0)} |")
    lines += ["", f"Price-only verification renewals proposed: {len(report['price_only_reviews_proposed'])}.",
              f"New numeric difference observations: {len(report['new_difference_observations'])}.",
              f"Explicit dated price changes proposed: {len(report['dated_price_changes_proposed'])}.",
              f"Current observed price changes proposed (effective date unknown): {len(report['observed_price_changes_proposed'])}.",
              f"Unavailable source reports: {len(report['unavailable_sources'])}.", "",
              "## Proposed changes", ""]
    expanded = report.get("expanded", {})
    if expanded:
        lines += [f"Expanded source checks: **{len(expanded['verified_models'])}** models with verified billing components; **{len(expanded['complete_models'])}** with all tracked core components checked; **{len(expanded['changed_models'])}** with actual numeric changes.",
                  "Scope: stored core Standard, native-unit, tiered, regional, variable and media contracts; not every optional service tier or provider offer.", ""]
    for mid in report["price_only_reviews_proposed"]:
        lines.append(f"- Price-only review: `{mid}` (verified stored values matched).")
    for result in report["models"]:
        if result["state"] == "changed":
            disposition = ("proposed dated change" if result["model_id"] in report["dated_price_changes_proposed"] else
                           "proposed observed current price; effective date unknown" if result["model_id"] in report["observed_price_changes_proposed"] else
                           "evidence only; scope or date requires review")
            for obs in result["observations"]:
                for f in (obs["row"]["fields"] if result.get("expanded_verified_components") else difference_fields(obs["row"])):
                    lines.append(f"- `{result['model_id']}` / `{f['dimension']}`: "
                                 f"{f['catalog_amount'] if f['catalog_amount'] is not None else 'not previously published'} → {f['observed_usd']} USD ({disposition}); "
                                 f"billing: {obs['canonical_basis']['display_unit']}; scope: {obs['reported_scope']}; observed: {obs['observed_at'][:10]}; "
                                 f"effective: {obs['effective_from'] or 'unconfirmed'}; "
                                 f"[official source]({obs['source_url']}).")
    lines += ["", "The complete machine-readable report and adapter evidence are in the workflow artifacts.",
              "The private append-only observation file is **not** an approved rate source.",
              "Review exact identity, units, scope/region, source, effective dates and all proposed verification renewals before merging.",
              "Complete undated Standard differences propose a separate current observation; incomplete or ambiguous evidence remains manual. Historical pricing periods are not overwritten.",
              "All general model provenance remains unchanged."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="prepare reviewed-branch source changes; never approve or publish")
    args = parser.parse_args()
    today = datetime.now(timezone.utc).date()
    manifest = load(ROOT / MANIFEST)
    catalog = load(ROOT / CATALOG)
    ledger_path = ROOT / LEDGER
    ledger = load(ledger_path) if ledger_path.exists() else {"schema_version": "1.0", "observations": []}
    reports, failures = read_reports(args.reports_dir, today)
    from weekly_pricing_contracts import read_expanded, prepare_expanded, apply_expanded
    expanded, expanded_failures = read_expanded(args.reports_dir / "official-expanded-prices.json",
                                              {m["model_id"]:m for m in catalog["models"]}, today)
    checked, manual = prepare_expanded(catalog, manifest, expanded)
    original_by_id = {m["model_id"]:m for m in catalog["models"]}
    for r in reports:
        for row in r["models"]:
            mid = row["model_id"]
            if mid in checked and sum(any(x["model_id"] == mid for x in candidate["models"]) for candidate in reports) == 1 and difference_fields(row) and dated_change(original_by_id[mid], r, row, day_of(r["observed_at"]).isoformat(), manifest.get("provenance", {}).get("standard_token_reviews", {}).get(mid, {}).get("verified_at", original_by_id[mid]["provenance"]["verified_at"])):
                checked.pop(mid, None)
    reports = [{**r, "models": [m for m in r["models"] if m["model_id"] not in checked]} for r in reports]
    new_manifest, new_ledger, price_updates, report = plan(catalog, manifest, ledger, reports, failures, today)
    media_updates = apply_expanded(catalog, new_manifest, new_ledger, price_updates, report, checked, manual, expanded_failures)
    write(args.output_dir / "weekly-pricing-review.json", report)
    (args.output_dir / "pr-body.md").write_text(pr_body(report), encoding="utf-8")
    if args.apply:
        # Approved prices are sourced only from the provider files. Validate
        # exact baseline identity/period equality before touching any file.
        pending = set(price_updates) | set(media_updates)
        payloads = []
        original = {m["model_id"]: m for m in catalog["models"]}
        for relative in manifest["catalog_sources"]["providers"] if pending else []:
            path = ROOT / "data/model-catalog" / relative
            payload = load(path)
            changed = False
            for model in payload["models"]:
                mid = model["model_id"]
                if mid not in pending:
                    continue
                if {"provider": payload["provider"], **model} != original[mid]:
                    raise ValueError(f"{mid}: approved source differs from generated catalog")
                if mid in price_updates: model["pricing"] = price_updates[mid]
                if mid in media_updates: model["media_billing"] = media_updates[mid]
                pending.remove(mid)
                changed = True
            if changed:
                payloads.append((path, payload))
        if pending:
            raise ValueError(f"Unknown canonical model for price changes: {sorted(pending)}")
        for path, payload in payloads:
            write(path, payload)
        if new_manifest != manifest:
            write(ROOT / MANIFEST, new_manifest)
        if new_ledger != ledger:
            write(ledger_path, new_ledger)
    print(json.dumps({**report["summary"], "price_only_reviews_proposed": len(report["price_only_reviews_proposed"]),
                      "new_difference_observations": len(report["new_difference_observations"]), "expanded_verified": len(report["expanded"]["verified_models"]), "expanded_complete": len(report["expanded"]["complete_models"]), "expanded_changed": len(report["expanded"]["changed_models"])}))


if __name__ == "__main__":
    main()
