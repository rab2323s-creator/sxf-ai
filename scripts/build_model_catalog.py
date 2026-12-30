#!/usr/bin/env python3
"""Build and validate the SXF canonical AI model catalog.

Source of truth:
  data/model-catalog/manifest.json
  data/model-catalog/providers/*.json

Generated compatibility artifact:
  data/model-pricing.json

The generator intentionally uses only Python's standard library so the catalog
can be validated in CI without introducing a package-manager dependency.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import re
from math import isfinite

ROOT = Path(__file__).resolve().parents[1]
# Also support importlib-based catalog validators.
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
CATALOG_DIR = ROOT / "data" / "model-catalog"
MANIFEST_PATH = CATALOG_DIR / "manifest.json"
OUTPUT_PATH = ROOT / "data" / "model-pricing.json"

ALLOWED_PRICING_STATUSES = {
    "official-paid",
    "free-preview",
    "partner-priced",
    "not-published",
    "self-hosted",
}
ALLOWED_LIFECYCLE_STATUSES = {"current", "preview", "legacy", "deprecated"}
ALLOWED_CAPABILITIES = {
    "general", "reasoning", "coding", "agents", "tool-use", "vision", "video", "audio",
    "image-generation", "video-generation", "music-generation", "speech-to-speech", "transcription", "tts", "ocr", "embeddings", "rerank",
    "moderation", "long-context",
}
ALLOWED_PRICING_METERS = {
    "tokens", "pages", "minutes", "characters", "images", "requests",
    "search_units", "instance_hours",
}
ALLOWED_PRICING_DIMENSIONS = {
    "input", "cached_input", "output", "page", "minute", "character",
    "image", "request", "search_unit", "instance_hour",
}
SERVICE_TIER_NAMES = {"Batch", "Fast", "Flex", "Priority", "Ultrafast"}
SERVICE_TIER_TOKEN_RATES = {
    "input", "output", "cached_input", "cache_write",
    "cache_write_5m", "cache_write_1h", "cache_write_12h",
}
REQUIRED_EVIDENCE = {
    "model_identity",
    "context_window",
    "max_output",
    "knowledge_cutoff",
    "reasoning",
    "modalities",
    "pricing",
    "access",
    "lifecycle",
    "capabilities",
}


class CatalogError(ValueError):
    pass


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CatalogError(f"Missing required catalog file: {path.relative_to(ROOT)}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogError(f"Invalid JSON in {path.relative_to(ROOT)}: {exc}") from exc


def require(condition: bool, message: str):
    if not condition:
        raise CatalogError(message)


def valid_https(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def validate_iso_date(value, label: str, allow_null: bool = False):
    if value is None and allow_null:
        return
    require(isinstance(value, str), f"{label} must be an ISO date string")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise CatalogError(f"{label} must be YYYY-MM-DD: {value!r}") from exc


def validate_service_tier_bands(bands, label):
    require(isinstance(bands, list) and bands, f"{label} requires rate bands")
    next_minimum = 0
    for band in bands:
        require(isinstance(band, dict) and set(band) == {"min_input_tokens", "max_input_tokens", "rates"},
                f"{label} has an invalid rate band")
        lower = band["min_input_tokens"]
        upper = band["max_input_tokens"]
        require(type(lower) is int and lower == next_minimum,
                f"{label} bands must be contiguous and start at zero input tokens")
        require(upper is None or (type(upper) is int and upper >= lower),
                f"{label} has an invalid input-token maximum")
        next_minimum = None if upper is None else upper + 1
        rates = band["rates"]
        require(isinstance(rates, dict) and {"input", "output"} <= rates.keys() <= SERVICE_TIER_TOKEN_RATES,
                f"{label} requires input and output rates and permits only known token dimensions")
        require(all(type(rate) in (int, float) and 0 <= rate < float("inf") for rate in rates.values()),
                f"{label} rates must be finite non-negative numbers")
    require(next_minimum is None, f"{label} must include an open-ended last rate band")


def validate_service_tiers(model, label):
    if "service_tiers" not in model:
        return
    tiers = model["service_tiers"]
    require(model.get("pricing_status") == "official-paid" and model.get("pricing_basis", {}).get("meter") == "tokens",
            f"{label}.service_tiers requires official paid token pricing")
    require(isinstance(tiers, dict) and tiers and tiers.keys() <= SERVICE_TIER_NAMES,
            f"{label}.service_tiers contains an unsupported service tier")
    for name, tier in tiers.items():
        scope = f"{label}.service_tiers.{name}"
        required = {"observed_at", "source_url", "bands"}
        require(isinstance(tier, dict) and required <= tier.keys() <= required | {"valid_through", "scheduled"},
                f"{scope} has an invalid observation contract")
        validate_iso_date(tier["observed_at"], f"{scope}.observed_at")
        require(tier["source_url"] in model.get("official_sources", []),
                f"{scope} requires an official source URL")
        validate_service_tier_bands(tier["bands"], f"{scope}.bands")
        if "valid_through" in tier:
            validate_iso_date(tier["valid_through"], f"{scope}.valid_through")
            require(tier["observed_at"] <= tier["valid_through"], f"{scope} expired before it was observed")
        if "scheduled" in tier:
            scheduled = tier["scheduled"]
            require(isinstance(scheduled, dict) and set(scheduled) == {"start", "bands"} and "valid_through" in tier,
                    f"{scope} requires an end date and a separate scheduled rate")
            validate_iso_date(scheduled["start"], f"{scope}.scheduled.start")
            require(tier["valid_through"] < scheduled["start"], f"{scope} scheduled period overlaps the observation")
            validate_service_tier_bands(scheduled["bands"], f"{scope}.scheduled.bands")


def validate_rate_reviews(model: dict, label: str, dimensions: list):
    reviews = model.get("rate_reviews", [])
    require(isinstance(reviews, list), f"{label}.rate_reviews must be an array")
    allowed = set(dimensions)
    if model["pricing_basis"]["meter"] == "tokens":
        allowed.update({"cache_write", "cache_write_5m", "cache_write_1h"})
    seen = set()
    for index, review in enumerate(reviews):
        prefix = f"{label}.rate_reviews[{index}]"
        require(isinstance(review, dict) and set(review) == {"dimension", "status", "observed_at", "source_url", "note"},
                f"{prefix}: invalid rate review")
        dimension = review["dimension"]
        require(isinstance(dimension, str) and dimension in allowed and dimension not in seen,
                f"{prefix}: duplicate or unsupported billing dimension")
        require(review["status"] in ("unconfirmed", "conflicting"), f"{prefix}: invalid review status")
        validate_iso_date(review["observed_at"], f"{prefix}.observed_at")
        require(date.fromisoformat(review["observed_at"]).isoformat() == review["observed_at"],
                f"{prefix}.observed_at must be YYYY-MM-DD")
        source = review["source_url"]
        require(isinstance(source, str) and valid_https(source) and source in model.get("official_sources", []),
                f"{prefix}: review evidence must be listed among official sources")
        require(isinstance(review["note"], str) and review["note"].strip(), f"{prefix}: review note is required")
        seen.add(dimension)


def approved_pricing_source(model, url):
    from verify_official_expanded_prices import SOURCES
    return url in model.get("official_sources", []) or (model["provider"], url) in SOURCES.values()


def validate_media_billing(model: dict, label: str) -> None:
    if "media_billing" not in model:
        return
    billing = model["media_billing"]
    fields = {"observed_at", "source_url", "dimensions"}
    require(isinstance(billing, dict) and set(billing) in (fields, fields | {"region"}),
            f"{label}: invalid observed media billing record")
    require(model["pricing_status"] == "official-paid" and approved_pricing_source(model, billing["source_url"]),
            f"{label}: media billing requires an official paid source")
    if "region" in billing:
        require(model["provider"] == "Amazon" and billing["region"] == "us-east-1" and
                re.fullmatch(r"https://pricing\.us-east-1\.amazonaws\.com/offers/v1\.0/aws/AmazonBedrock/[0-9]{14}/us-east-1/index\.json", billing["source_url"]),
                f"{label}: region must match a versioned AWS US East price list")
    observed = billing["observed_at"]
    try:
        valid_date = isinstance(observed, str) and date.fromisoformat(observed).isoformat() == observed
    except ValueError:
        valid_date = False
    require(valid_date, f"{label}: media billing requires an ISO observation date")
    dimensions = billing["dimensions"]
    require(isinstance(dimensions, list) and bool(dimensions), f"{label}: media billing dimensions are required")
    seen = set(model["pricing_basis"]["dimensions"])
    for component in dimensions:
        require(isinstance(component, dict) and set(component) == {"id", "label", "unit", "quantity", "rate", "discrete"},
                f"{label}: malformed media billing dimension")
        key = component["id"]
        require(isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]*", key) and key not in seen,
                f"{label}: invalid or duplicate media billing dimension")
        seen.add(key)
        for field in ("label", "unit"):
            require(isinstance(component[field], str) and component[field].strip(),
                    f"{label}: media billing requires a {field}")
        for field in ("quantity", "rate"):
            value = component[field]
            require(type(value) in (int, float) and isfinite(value) and value >= 0,
                    f"{label}: media billing {field} must be finite and non-negative")
        require(component["quantity"] > 0 and type(component["discrete"]) is bool,
                f"{label}: invalid media billing unit contract")


def validate_regional_pricing(model, snapshot, label):
    label += ".pricing.regional"
    require(isinstance(snapshot, dict), f"{label}: expected an object")
    require(model["pricing_status"] == "official-paid" and model["access"]["official_api"],
            f"{label}: requires an official paid endpoint")
    required = {"observed_at", "effective_from", "contracts"}
    optional = {"native_unit", "max_input_tokens", "cache_min_input_tokens", "legacy_standard"}
    require(required <= snapshot.keys() <= required | optional and snapshot["effective_from"] is None,
            f"{label}: expected an undated observation")
    validate_iso_date(snapshot["observed_at"], f"{label}.observed_at")
    # Price-only observation date is validated against its scoped manifest review in build_catalog.
    token = model["pricing_basis"]["meter"] == "tokens"
    native = snapshot.get("native_unit")
    if token:
        limit = snapshot.get("max_input_tokens")
        require(native is None and model["pricing_basis"]["quantity"] == 1_000_000 and
                type(limit) is int and type(model["context_window"]) is int and
                0 < limit <= model["context_window"] and type(model["max_output"]) is int,
                f"{label}: invalid documented token limits or billing quantity")
        cache_limit = snapshot.get("cache_min_input_tokens")
        require(cache_limit is None or type(cache_limit) is int and 0 < cache_limit <= limit,
                f"{label}: invalid cache input threshold")
    else:
        units = {"images": ("image", 1), "characters": ("character", 10_000), "minutes": ("second", 1)}
        require(isinstance(native, dict) and set(native) == {"dimension", "quantity", "display_unit"}
                and (native["dimension"], native["quantity"]) == units.get(model["pricing_basis"]["meter"])
                and isinstance(native["display_unit"], str) and native["display_unit"].strip()
                and set(snapshot).isdisjoint({"max_input_tokens", "cache_min_input_tokens", "legacy_standard"}),
                f"{label}: invalid native unit")

    def validate_rates(rates, required_rates, allowed_rates):
        require(isinstance(rates, dict) and required_rates <= rates.keys() <= allowed_rates and
                all(type(rate) in (float, int) and isfinite(rate) and rate >= 0 for rate in rates.values()),
                f"{label}: invalid billing dimensions or amounts")

    def valid_endpoint(contract):
        regions = contract["regions"]
        return (isinstance(contract["scope"], str) and bool(contract["scope"].strip()) and
                isinstance(regions, list) and bool(regions) and
                all(isinstance(region, str) and region.strip() for region in regions) and
                len(set(regions)) == len(regions))

    scopes = {}
    contracts = snapshot["contracts"]
    require(isinstance(contracts, list) and contracts, f"{label}: contracts required")
    for contract in contracts:
        billing_key = "bands" if token else "rates"
        require(isinstance(contract, dict) and set(contract) == {"scope", "regions", "source_url", billing_key}
                and valid_endpoint(contract) and contract["scope"] not in scopes
                and contract["source_url"] in model["official_sources"], f"{label}: invalid endpoint or source")
        scopes[contract["scope"]] = contract["regions"]
        if not token:
            validate_rates(contract["rates"], {native["dimension"]}, {native["dimension"]})
            continue
        bands = contract["bands"]
        require(isinstance(bands, list) and bands, f"{label}: input bands required")
        next_input = 1
        for band in bands:
            require(isinstance(band, dict) and set(band) == {"min_input_tokens", "max_input_tokens", "rates"},
                    f"{label}: malformed band")
            lower, upper = band["min_input_tokens"], band["max_input_tokens"]
            require(type(lower) is int and type(upper) is int and lower == next_input and upper >= lower,
                    f"{label}: input bands must be contiguous, starting at 1")
            next_input = upper + 1
            validate_rates(band["rates"], {"input", "output"},
                           {"input", "output", "cached_input", "explicit_cache_read", "explicit_cache_creation"})
    legacy = snapshot.get("legacy_standard")
    if legacy is not None:
        require(token and model["pricing"].get("standard") and isinstance(legacy, dict)
                and set(legacy) == {"scope", "regions"} and valid_endpoint(legacy)
                and set(legacy["regions"]) <= set(scopes.get(legacy["scope"], [])),
                f"{label}: invalid historical Standard endpoint mapping")


# Exact source contracts already used by the official comparison adapters.
STANDARD_OBSERVATION_SOURCES = {
    "OpenAI": "https://developers.openai.com/api/docs/pricing.md",
    "Anthropic": "https://platform.claude.com/docs/en/about-claude/pricing.md",
    "Google": "https://aistudio.google.com/docs/pricing.md",
    "xAI": "https://docs.grok.com/developers/pricing",
    "Mistral AI": "https://docs.mistral.ai/inference/pricing",
}


def validate_standard_observations(model, label):
    pricing = model["pricing"]
    if "standard_observations" not in pricing:
        return
    observations = pricing["standard_observations"]
    periods = pricing.get("standard", [])
    basis = model["pricing_basis"]
    require(isinstance(observations, list) and bool(observations)
            and model["pricing_status"] == "official-paid"
            and periods and periods[-1]["end"] is None,
            f"{label}: observed Standard snapshots require a comparable open contract")
    keys = set(periods[-1].get("rates", {})) or (set(periods[-1]) - {"start", "end"})
    require(set(basis["dimensions"]) <= keys, f"{label}: invalid observed rate dimensions")
    from verify_official_expanded_prices import SOURCES
    source_urls = {url for provider, url in SOURCES.values() if provider == model["provider"]}
    source_urls.add(STANDARD_OBSERVATION_SOURCES.get(model["provider"]))
    previous = periods[-1]["start"]
    for row in observations:
        require(isinstance(row, dict) and set(row) == {"observed_at", "previous_verified_at", "effective_from",
                "scope", "source_url", "source_sha256", "rates"}
                and row["effective_from"] is None and isinstance(row["scope"], str) and bool(row["scope"])
                and row["source_url"] in source_urls
                and re.fullmatch(r"[a-f0-9]{64}", str(row["source_sha256"])),
                f"{label}: malformed Standard price observation or unknown official source")
        for field in ("observed_at", "previous_verified_at"):
            validate_iso_date(row[field], f"{label}.{field}")
            require(date.fromisoformat(row[field]).isoformat() == row[field], f"{label}: invalid date")
        require(previous <= row["previous_verified_at"] <= row["observed_at"],
                f"{label}: overlapping or unordered observation evidence")
        require(isinstance(row["rates"], dict) and set(row["rates"]) == keys
                and all(type(v) in (int, float) and isfinite(v) and v >= 0 for v in row["rates"].values()),
                f"{label}: incomplete or invalid observed Standard rates")
        previous = row["observed_at"]



def validate_pricing(model: dict, label: str):
    pricing = model.get("pricing")
    require(isinstance(pricing, dict), f"{label}.pricing must be an object")

    basis = model.get("pricing_basis")
    require(isinstance(basis, dict), f"{label}.pricing_basis must be an object")
    require(set(basis) == {"meter", "quantity", "dimensions", "display_unit"},
            f"{label}.pricing_basis must contain only meter, quantity, dimensions, display_unit")
    meter = basis.get("meter")
    quantity = basis.get("quantity")
    dimensions = basis.get("dimensions")
    display_unit = basis.get("display_unit")
    require(meter in ALLOWED_PRICING_METERS, f"{label}.pricing_basis.meter is unsupported: {meter!r}")
    require(isinstance(quantity, (int, float)) and quantity > 0,
            f"{label}.pricing_basis.quantity must be a positive number")
    require(isinstance(dimensions, list) and dimensions and len(dimensions) == len(set(dimensions)),
            f"{label}.pricing_basis.dimensions must be a non-empty unique array")
    unknown_dimensions = set(dimensions) - ALLOWED_PRICING_DIMENSIONS
    require(not unknown_dimensions,
            f"{label}.pricing_basis.dimensions contains unsupported values: {', '.join(sorted(unknown_dimensions))}")
    require(isinstance(display_unit, str) and display_unit.strip(),
            f"{label}.pricing_basis.display_unit must be a non-empty string")
    validate_rate_reviews(model, label, dimensions)

    if meter == "tokens":
        require("input" in dimensions,
                f"{label}: token pricing requires an input dimension")
        if model.get("calculator_eligible") is True:
            require("output" in dimensions,
                    f"{label}: calculator-eligible token pricing requires an output dimension")
    else:
        require(not ({"input", "cached_input", "output"} & set(dimensions)),
                f"{label}: non-token pricing must not use token dimensions")

    schedules = pricing.get("standard", [])
    require(isinstance(schedules, list), f"{label}.pricing.standard must be an array")

    previous_end = None
    previous_was_open = False
    for index, period in enumerate(schedules):
        p = f"{label}.pricing.standard[{index}]"
        require(isinstance(period, dict), f"{p} must be an object")
        validate_iso_date(period.get("start"), f"{p}.start")
        validate_iso_date(period.get("end"), f"{p}.end", allow_null=True)
        start = period["start"]
        end = period.get("end")
        require(not previous_was_open, f"{label} has a pricing period after an open-ended period")
        if end is not None:
            require(start <= end, f"{p} ends before it starts")
        if previous_end is not None:
            require(start > previous_end, f"{label} has overlapping Standard pricing periods")
        previous_end = end
        previous_was_open = end is None

        if meter == "tokens":
            require(isinstance(period.get("input"), (int, float)) and period["input"] >= 0,
                    f"{p}.input must be a non-negative number")
            if "output" in dimensions:
                require(isinstance(period.get("output"), (int, float)) and period["output"] >= 0,
                        f"{p}.output must be a non-negative number")
            for key in ("cached_input", "cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h"):
                if key in period:
                    require(isinstance(period[key], (int, float)) and period[key] >= 0,
                            f"{p}.{key} must be a non-negative number")
            require("rates" not in period, f"{p}.rates is reserved for non-token pricing")
        else:
            rates = period.get("rates")
            require(isinstance(rates, dict) and rates, f"{p}.rates must be a non-empty object")
            require(set(rates) == set(dimensions),
                    f"{p}.rates keys must exactly match pricing_basis.dimensions")
            for key, value in rates.items():
                require(isinstance(value, (int, float)) and value >= 0,
                        f"{p}.rates.{key} must be a non-negative number")
            for token_key in ("input", "cached_input", "output", "cache_write", "cache_write_5m", "cache_write_1h"):
                require(token_key not in period, f"{p}.{token_key} is not valid for {meter} pricing")

    # Documented regional/request-length pricing without a historical effective-from
    # date is intentionally separate from dated, flat Standard calculator pricing.
    tiered = pricing.get("tiered")
    if tiered is not None:
        require(model.get("pricing_status") == "official-paid", f"{label}: tiered rates must be official-paid")
        require(model.get("calculator_eligible") is False, f"{label}: tiered rates must not enter the flat-price calculator")
        require(meter == "tokens" and {"input", "output"} <= set(dimensions),
                f"{label}: tiered rates require token input and output dimensions")
        require(not schedules, f"{label}: tiered-only pricing must not impersonate dated flat Standard rates")
        tiered_fields = {"basis", "verified_at", "source_url", "scopes"}
        require(isinstance(tiered, dict) and tiered_fields <= set(tiered) <= tiered_fields | {"cache_min_input_tokens", "cache_min_basis"},
                f"{label}: invalid tiered pricing contract")
        cache_basis = tiered.get("cache_min_basis", "total_input")
        require(cache_basis in {"total_input", "charged_prefix"} and
                ("cache_min_basis" not in tiered or "cache_min_input_tokens" in tiered),
                f"{label}: invalid tiered cache minimum basis")
        cache_minimum = tiered.get("cache_min_input_tokens", 1)
        require(type(cache_minimum) is int and cache_minimum > 0, f"{label}: invalid tiered cache minimum")
        require(tiered["basis"] == "input_tokens_per_request", f"{label}: unsupported tiered billing basis")
        validate_iso_date(tiered["verified_at"], f"{label}.pricing.tiered.verified_at")
        require(approved_pricing_source(model, tiered["source_url"]),
                f"{label}: tiered pricing source must be an official model source")
        scopes = tiered["scopes"]
        require(isinstance(scopes, list) and scopes, f"{label}: tiered pricing scopes required")
        used_scopes = set()
        for scope in scopes:
            require(isinstance(scope, dict) and set(scope) == {"scope", "regions", "tiers"},
                    f"{label}: invalid tiered scope contract")
            name = scope["scope"]
            require(isinstance(name, str) and name and name not in used_scopes,
                    f"{label}: duplicate/invalid pricing scope")
            used_scopes.add(name)
            regions = scope["regions"]
            require(isinstance(regions, list) and regions and
                    all(isinstance(region, str) and region for region in regions) and
                    len(regions) == len(set(regions)), f"{label}: invalid region list")
            tiers = scope["tiers"]
            require(isinstance(tiers, list) and tiers, f"{label}: pricing tiers required")
            next_input = 1
            for index, tier in enumerate(tiers):
                mandatory = {"min_input_tokens", "max_input_tokens", "input", "output"}
                optional = {"cached_input", "cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h"}
                require(isinstance(tier, dict) and mandatory <= set(tier) <= mandatory | optional,
                        f"{label}: invalid tier contract")
                lower, upper = tier["min_input_tokens"], tier["max_input_tokens"]
                require(type(lower) is int and lower == next_input,
                        f"{label}: tier boundaries must be contiguous from 1 input token")
                require(upper is None or (type(upper) is int and upper >= lower),
                        f"{label}: invalid tier maximum")
                require(upper is not None or index == len(tiers) - 1,
                        f"{label}: open-ended tier must be last")
                for price_key in set(tier) & ({"input", "output"} | optional):
                    rate = tier[price_key]
                    require(type(rate) in (int, float) and 0 <= rate < float("inf"),
                            f"{label}: tier {price_key} must be finite and non-negative")
                if upper is not None:
                    next_input = upper + 1
        require("Global" in used_scopes, f"{label}: a Global reference tier is required")

    long_context = pricing.get("long_context")
    if long_context is not None:
        require(meter == "tokens", f"{label}.pricing.long_context is only valid for token pricing")
        require(isinstance(long_context, dict), f"{label}.pricing.long_context must be an object")
        require(isinstance(long_context.get("threshold_input_tokens"), int) and long_context["threshold_input_tokens"] > 0,
                f"{label}.pricing.long_context.threshold_input_tokens must be a positive integer")
        multipliers = long_context.get("multipliers")
        require(isinstance(multipliers, dict) and multipliers,
                f"{label}.pricing.long_context.multipliers must be a non-empty object")
        for key, value in multipliers.items():
            require(isinstance(value, (int, float)) and value > 0,
                    f"{label}.pricing.long_context.multipliers.{key} must be positive")

    validate_standard_observations(model, label)

    if model.get("calculator_eligible") is True:
        require(model.get("pricing_status") == "official-paid",
                f"{label}: calculator_eligible=true requires pricing_status=official-paid")
        require(meter == "tokens",
                f"{label}: current calculator eligibility requires token pricing")
        require(bool(schedules), f"{label}: calculator_eligible=true requires Standard pricing")


def validate_model(model: dict, provider: str, seen_ids: set[str], seen_aliases: set[str]):
    require(isinstance(model, dict), f"{provider}: each model must be an object")
    model_id = model.get("model_id")
    label = f"{provider}/{model_id or '<missing-id>'}"

    for key in ("family", "model", "model_id", "positioning", "sxf_url", "pricing_status"):
        require(isinstance(model.get(key), str) and model[key].strip(), f"{label}.{key} must be a non-empty string")

    require(model_id not in seen_ids, f"Duplicate model_id: {model_id}")
    require(model_id not in seen_aliases, f"model_id conflicts with an alias: {model_id}")
    seen_ids.add(model_id)

    aliases = model.get("aliases", [])
    require(isinstance(aliases, list), f"{label}.aliases must be an array")
    for alias in aliases:
        require(isinstance(alias, str) and alias.strip(), f"{label}.aliases contains an invalid value")
        require(alias not in seen_ids and alias not in seen_aliases, f"Duplicate/conflicting alias: {alias}")
        seen_aliases.add(alias)

    context_window = model.get("context_window")
    require(context_window is None or (isinstance(context_window, int) and context_window > 0),
            f"{label}.context_window must be a positive integer or null")
    max_output = model.get("max_output")
    require(max_output is None or max_output == "unlimited" or (isinstance(max_output, int) and max_output > 0),
            f"{label}.max_output must be positive, null, or 'unlimited'")

    modalities = model.get("modalities")
    require(isinstance(modalities, dict), f"{label}.modalities must be an object")
    for direction in ("input", "output"):
        values = modalities.get(direction)
        require(isinstance(values, list) and values and all(isinstance(x, str) and x for x in values),
                f"{label}.modalities.{direction} must be a non-empty string array")

    sources = model.get("official_sources")
    require(isinstance(sources, list) and sources, f"{label}.official_sources must be non-empty")
    for source in sources:
        require(isinstance(source, str) and valid_https(source), f"{label} has invalid official source URL: {source!r}")

    access = model.get("access")
    require(isinstance(access, dict), f"{label}.access must be an object")
    require(set(access) == {"official_api", "open_weight", "self_hostable"},
            f"{label}.access must contain only official_api, open_weight, self_hostable")
    for key in ("official_api", "open_weight", "self_hostable"):
        require(isinstance(access.get(key), bool), f"{label}.access.{key} must be boolean")
    require(not access["self_hostable"] or access["open_weight"],
            f"{label}: self_hostable=true requires open_weight=true")

    lifecycle = model.get("lifecycle")
    require(isinstance(lifecycle, dict), f"{label}.lifecycle must be an object")
    require(set(lifecycle) == {"status"}, f"{label}.lifecycle must contain only status")
    require(lifecycle.get("status") in ALLOWED_LIFECYCLE_STATUSES,
            f"{label}.lifecycle.status is unsupported: {lifecycle.get('status')!r}")

    capabilities = model.get("capabilities")
    require(isinstance(capabilities, list) and capabilities, f"{label}.capabilities must be a non-empty array")
    require(len(capabilities) == len(set(capabilities)), f"{label}.capabilities contains duplicates")
    unknown_capabilities = set(capabilities) - ALLOWED_CAPABILITIES
    require(not unknown_capabilities,
            f"{label}.capabilities contains unsupported values: {', '.join(sorted(unknown_capabilities))}")
    require(("reasoning" in capabilities) == bool(model.get("reasoning")),
            f"{label}: reasoning capability must match the reasoning contract")
    input_modalities = {str(value).lower() for value in model.get("modalities", {}).get("input", [])}
    for capability, modality in (("vision", "image"), ("video", "video"), ("audio", "audio")):
        require((capability in capabilities) == (modality in input_modalities),
                f"{label}: {capability} capability must match input modality {modality}")
    require(("long-context" in capabilities) == (isinstance(model.get("context_window"), int) and model["context_window"] >= 500000),
            f"{label}: long-context requires context_window >= 500000")

    status = model.get("pricing_status")
    require(status in ALLOWED_PRICING_STATUSES, f"{label}.pricing_status is unsupported: {status!r}")
    require(isinstance(model.get("calculator_eligible"), bool), f"{label}.calculator_eligible must be boolean")
    if "limited_access" in model:
        require(isinstance(model["limited_access"], bool) and (not model["limited_access"] or access["official_api"]),
                f"{label}.limited_access must be a boolean official API restriction")

    provenance = model.get("provenance")
    require(isinstance(provenance, dict), f"{label}.provenance must be an object")
    validate_iso_date(provenance.get("verified_at"), f"{label}.provenance.verified_at")
    require(isinstance(provenance.get("verification_method"), str) and provenance["verification_method"],
            f"{label}.provenance.verification_method must be a non-empty string")
    evidence = provenance.get("evidence")
    require(isinstance(evidence, dict), f"{label}.provenance.evidence must be an object")
    missing = REQUIRED_EVIDENCE - set(evidence)
    require(not missing, f"{label}.provenance.evidence missing: {', '.join(sorted(missing))}")
    for key, source in evidence.items():
        require(isinstance(source, str) and valid_https(source), f"{label}.provenance.evidence.{key} must be an https URL")

    validate_pricing(model, label)
    if "regional" in model["pricing"]:
        validate_regional_pricing(model, model["pricing"]["regional"], label)
    validate_media_billing(model, label)
    validate_service_tiers(model, label)


def validate_standard_token_review(model, review, snapshot):
    """A price-only check cannot extend an unrelated model or endpoint review."""
    label = model["model_id"] + ".standard_token_review"
    require(isinstance(review, dict) and review.get("scope") == "Global"
            and model["pricing_status"] == "official-paid" and model["pricing_basis"]["meter"] == "tokens"
            and model["pricing_basis"]["quantity"] == 1_000_000 and not model["pricing"].get("regional"),
            f"{label} requires a Global paid per-million token contract")
    validate_iso_date(review.get("verified_at"), label + ".verified_at")
    require(review["verified_at"] <= snapshot, f"{label} postdates the catalog")
    require(valid_https(review.get("source_url", "")), f"{label} requires an official rate source")
    tier = model["pricing"].get("tiered", {})
    require(review.get("tier_snapshot_at") == tier.get("verified_at") and
            (not tier or tier["verified_at"] <= review["verified_at"] and
             any(group["scope"] == "Global" for group in tier["scopes"])),
            f"{label} does not match the reviewed Global snapshot")
    for key in ("min_cached_prefix", "min_cache_input"):
        if key in review:
            require(type(review[key]) is int and review[key] > 0 and valid_https(review.get("cache_source_url", "")),
                    f"{label}.{key} requires a positive count and cache source")


def model_cost_selectable(model, review):
    """Selector membership only. Quotes still require compatible dates, limits and rates."""
    basis = model["pricing_basis"]
    pricing = model["pricing"]
    if (model["pricing_status"] != "official-paid" or basis["meter"] != "tokens"
            or basis["quantity"] != 1_000_000 or pricing.get("variable")
            or "embeddings" in model["capabilities"]):
        return False
    tier = pricing.get("tiered")
    if not tier:
        return model["calculator_eligible"] and bool(pricing.get("standard"))
    return bool(review and review.get("scope") == "Global"
                and review.get("tier_snapshot_at") == tier["verified_at"]
                and not (model.get("limited_access") or pricing.get("regional"))
                and isinstance(model.get("context_window"), int) and isinstance(model.get("max_output"), int)
                and tier["basis"] == "input_tokens_per_request"
                and any(g["scope"] == "Global" and g["tiers"] for g in tier["scopes"]))


def build_catalog() -> dict:
    manifest = load_json(MANIFEST_PATH)
    sources = manifest.get("catalog_sources")
    require(isinstance(sources, dict), "manifest.catalog_sources must be an object")

    provider_paths = sources.get("providers")
    model_order = sources.get("model_order")
    require(isinstance(provider_paths, list) and provider_paths, "manifest.catalog_sources.providers must be non-empty")
    require(isinstance(model_order, list) and model_order, "manifest.catalog_sources.model_order must be non-empty")
    require(len(model_order) == len(set(model_order)), "manifest.catalog_sources.model_order contains duplicate ids")

    seen_ids: set[str] = set()
    seen_aliases: set[str] = set()
    indexed = {}

    for relative in provider_paths:
        require(isinstance(relative, str) and relative.startswith("providers/"),
                f"Invalid provider source path: {relative!r}")
        payload = load_json(CATALOG_DIR / relative)
        provider = payload.get("provider")
        models = payload.get("models")
        require(isinstance(provider, str) and provider.strip(), f"{relative}: provider must be non-empty")
        require(isinstance(models, list), f"{relative}: models must be an array")
        for source_model in models:
            require("provider" not in source_model, f"{relative}: model entries must inherit provider from the provider file")
            model = {"provider": provider, **source_model}
            validate_model(model, provider, seen_ids, seen_aliases)
            indexed[model["model_id"]] = model

    missing = [model_id for model_id in model_order if model_id not in indexed]
    extras = sorted(set(indexed) - set(model_order))
    require(not missing, f"manifest model_order references missing models: {', '.join(missing)}")
    require(not extras, f"Provider files contain models absent from manifest model_order: {', '.join(extras)}")

    # Price-only reviews live outside the immutable approved model records.
    reviews = manifest.get("provenance", {}).get("standard_token_reviews", {})
    require(isinstance(reviews, dict), "Standard token reviews must be keyed by model ID")
    for model_id, review in reviews.items():
        require(model_id in indexed, f"Standard token review references unknown model: {model_id}")
        validate_standard_token_review(indexed[model_id], review, manifest["source_verified"])

    contract_reviews = manifest.get("provenance", {}).get("pricing_contract_reviews", {})
    from verify_official_expanded_prices import SOURCES
    for model_id, record in contract_reviews.items():
        require(model_id in indexed and isinstance(record.get("components"), dict), "Invalid scoped pricing review")
        model = indexed[model_id]
        sources = {url for provider, url in SOURCES.values() if provider == model["provider"]}
        for kind, review in record["components"].items():
            require(kind in {"standard", "tiered", "regional", "variable", "media"} and
                    review.get("source_url") in sources and re.fullmatch(r"[a-f0-9]{64}", review.get("source_sha256", "")),
                    f"{model_id}: invalid scoped pricing evidence")
            validate_iso_date(review.get("verified_at"), model_id+".pricing_review")
            require(review["verified_at"] <= manifest["source_verified"], "Pricing review postdates catalog")
    for model_id, model in indexed.items():
        regional = model["pricing"].get("regional")
        if regional:
            bound = max(model["provenance"]["verified_at"], contract_reviews.get(model_id, {}).get("components", {}).get("regional", {}).get("verified_at", ""))
            require(regional["observed_at"] <= bound, f"{model_id}: regional price observation lacks scoped verification")
        observations = model["pricing"].get("standard_observations", [])
        if observations:
            review = max(reviews.get(model_id, {}).get("verified_at", ""), contract_reviews.get(model_id, {}).get("components", {}).get("standard", {}).get("verified_at", ""))
            require(observations[-1]["observed_at"] <= review <= manifest["source_verified"],
                    f"{model_id}: price-only review must cover the latest observation")

    output = {}
    for key, value in manifest.items():
        if key == "catalog_sources":
            output["models"] = [indexed[model_id] for model_id in model_order]
        else:
            output[key] = value

    output["calculator_policy"]["model_cost_selectable_ids"] = [
        model_id for model_id in model_order
        if model_cost_selectable(indexed[model_id], reviews.get(model_id))
    ]

    require(output.get("pricing_statuses") == [
        "official-paid", "free-preview", "partner-priced", "not-published", "self-hosted"
    ], "manifest.pricing_statuses must preserve the public catalog contract")

    return output


def rendered(catalog: dict) -> str:
    # The same public payload is loaded by the calculator on first paint.
    # Compact nested billing and evidence objects while keeping model fields
    # and top-level sections on separate lines for useful review diffs.
    # Avoid indentation overhead in the public first-paint catalog payload.
    def encode(value, depth=0):
        if depth >= 3 or not isinstance(value, (dict, list)) or not value:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if isinstance(value, dict):
            parts = [json.dumps(key, ensure_ascii=False) + ":" + encode(item, depth + 1)
                     for key, item in value.items()]
            start, end = "{", "}"
        else:
            parts = [encode(item, depth + 1) for item in value]
            start, end = "[", "]"
        return start + "\n" + ",\n".join(parts) + "\n" + end

    return encode(catalog) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Validate sources and fail if generated output is stale")
    args = parser.parse_args()

    try:
        catalog = build_catalog()
        expected = rendered(catalog)
        if args.check:
            actual = OUTPUT_PATH.read_text(encoding="utf-8") if OUTPUT_PATH.exists() else ""
            if actual != expected:
                raise CatalogError(
                    "data/model-pricing.json is stale. Run: python scripts/build_model_catalog.py"
                )
            print(f"Model catalog OK: {len(catalog['models'])} models")
            return 0

        OUTPUT_PATH.write_text(expected, encoding="utf-8")
        print(f"Wrote {OUTPUT_PATH.relative_to(ROOT)} with {len(catalog['models'])} models")
        return 0
    except CatalogError as exc:
        print(f"catalog error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
