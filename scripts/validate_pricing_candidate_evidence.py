#!/usr/bin/env python3
"""Check normalized primary-source observations without promoting candidates."""
from datetime import date
from urllib.parse import urlparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_model_candidates import validate_queue
def check(condition,message):
    if not condition:
        raise ValueError(message)
def as_date(value):
    parsed=date.fromisoformat(value)
    check(parsed.isoformat()==value,"Invalid date")
    return parsed
def amount(value):
    check(isinstance(value,str),"Rates must be decimal strings")
    try:
        n=Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid price") from exc
    check(n.is_finite() and n>=0,"Nonfinite or negative price")
    return n
def validate_regional_observation(candidate, observation):
    label = candidate["candidate_id"]
    check(candidate["provider"] == "Amazon" and observation["currency"] == "USD", label + ": billing scope")
    region, version = observation["region"], observation["offer_version"]
    check(region == "us-east-1" and isinstance(version, str) and version.isdigit() and len(version) == 14,
          label + ": unsupported AWS price-list version or region")
    source = urlparse(observation["source_url"])
    check(source.scheme == "https" and source.netloc == "pricing.us-east-1.amazonaws.com" and
          source.path == f"/offers/v1.0/aws/AmazonBedrock/{version}/{region}/index.json" and not source.query,
          label + ": invalid versioned AWS source")
    observed = as_date(observation["observed_at"])
    check(any(e["url"] == observation["source_url"] and e["source_type"] == "official_pricing" and
              e["retrieved_at"][:10] == observed.isoformat() for e in candidate["evidence"]),
          label + ": missing AWS price evidence")
    seen = set()
    for rate in observation["rates"]:
        key = (rate["service_tier"], rate["dimension"])
        check(key not in seen and key[0] in {"Standard", "Batch"} and key[1].endswith(("_input", "_output")),
              label + ": invalid or duplicate AWS rate")
        seen.add(key)
        check(rate["unit"] in {"1K tokens", "seconds", "Images Processed"} and
              len(rate["sku"]) == 16 and rate["sku"].isalnum() and as_date(rate["effective_from"]) <= observed,
              label + ": invalid AWS price dimension")
        amount(rate["amount"])
    check(bool(seen), label + ": empty AWS price list")


MULTIMODAL_CONTRACTS = {
    "gemini-4-live-translate": ("Paid", {"audio_input", "audio_output"},
                                {"audio_input_per_minute", "audio_output_per_minute"}),
    **{model_id: ("Paid", {"audio_input", "text_output"},
                  {"audio_input_per_minute", "text_output_per_minute"})
       for model_id in ("gemini-transcribe-1", "gemini-transcribe-live-1")},
    "gemini-4-live": ("Paid", {"text_input", "audio_input", "image_video_input", "text_output", "audio_output"},
                      {"audio_input_per_minute", "audio_output_per_minute"}),
    "gemini-nano-banana-3": ("Standard", {"text_image_video_input", "text_thinking_output", "image_output"},
                            {"image_1k", "image_2k", "image_4k", "image_8k"}),
}


def validate_multimodal_observation(candidate, observation):
    label = candidate["candidate_id"]
    model_id = candidate["observed_identity"]["provider_native_id"]
    check(candidate["provider"] == "Google" and model_id in MULTIMODAL_CONTRACTS, label + ": unsupported media contract")
    tier, rate_keys, equivalent_keys = MULTIMODAL_CONTRACTS[model_id]
    check(observation["currency"] == "USD" and observation["service_tier"] == tier
          and observation["meter"] == "tokens" and observation["quantity"] == 1_000_000, label + ": billing scope")
    check(set(observation["rates"]) == rate_keys and set(observation["reported_equivalents"]) == equivalent_keys,
          label + ": incomplete or unexpected media dimensions")
    observed = as_date(observation["observed_at"])
    check(observed.isoformat() == candidate["detected_at"][:10] and observation["effective_from"] is None,
          label + ": observation date mismatch or unsupported effective date")
    source = "https://aistudio.google.com/docs/pricing#" + model_id
    check(observation["source_url"] == source and any(
        item["url"] == source and item["source_type"] == "official_pricing" and item["retrieved_at"][:10] == observed.isoformat()
        for item in candidate["evidence"]
    ), label + ": missing primary media price evidence")
    for value in [*observation["rates"].values(), *observation["reported_equivalents"].values()]:
        amount(value)
    check(candidate["review"]["status"] != "approved" or candidate["validation"]["status"] == "passed",
          label + ": premature approval")


def validate_observations(queue,registry):
    validate_queue(queue,registry)
    verified=[]
    for c in queue["candidates"]:
        regional = c.get("diff", {}).get("regional_pricing", {}).get("after")
        if regional is not None:
            validate_regional_observation(c, regional)
            verified.append(c)
            continue
        o=c.get("diff",{}).get("pricing",{}).get("after")
        if not isinstance(o,dict) or "observed_at" not in o:
            continue
        if o.get("contract_type") == "multimodal":
            validate_multimodal_observation(c, o)
            verified.append(c)
            continue
        label=c["candidate_id"]
        check(o["currency"]=="USD" and o["service_tier"]=="Standard",label+": billing scope")
        check(o["meter"]=="tokens" and o["quantity"]==1000000,label+": billing quantity")
        check(any(e["url"]==o["source_url"] and e["source_type"]=="official_pricing" for e in c["evidence"]),label+": missing primary price evidence")
        observed=as_date(o["observed_at"])
        check(o["observed_at"]==c["detected_at"][:10],label+": observation date mismatch")
        periods=o["periods"]
        check(bool(periods),label+": no rate periods")
        previous=None
        current=0
        for i,p in enumerate(periods):
            start=as_date(p["effective_from"]) if p["effective_from"] else None
            end=as_date(p["effective_through"]) if p["effective_through"] else None
            check(start is not None or i==0,label+": unknown start only allowed for first observation")
            check(start is None or end is None or start<=end,label+": reversed period")
            if i:
                check(previous is not None and start is not None and start>previous,label+": overlap or unknown transition")
            previous=end
            if (start is None or start<=observed) and (end is None or observed<=end):
                current+=1
            rates=p["rates"]
            check({"input","cached_input","output"}<=set(rates),label+": incomplete token prices")
            for value in rates.values(): amount(value)
        check(current==1,label+": ambiguous observed rate")
        bands = o.get("context_bands_by_service_tier")
        if bands is not None:
            expected = {"Standard", "Batch", "Fast"}
            if c["observed_identity"]["provider_native_id"] != "gpt-6.3-astra":
                expected.add("Flex")
            check(set(bands) == expected, label + ": incomplete service tiers")
            check(len(periods) == 1 and bands["Standard"]["short_context"] == periods[0]["rates"],
                  label + ": inconsistent short-context Standard prices")
            dimensions = {"input", "output", "cached_input", "cache_write_30m", "cache_write_12h"}
            for tier in bands.values():
                check(set(tier) == {"short_context", "long_context"}, label + ": incomplete context bands")
                for rates in tier.values():
                    check(set(rates) == dimensions, label + ": incomplete context-band dimensions")
                    for rate in rates.values():
                        amount(rate)
        check(c["review"]["status"]!="approved" or c["validation"]["status"]=="passed",label+": premature approval")
        verified.append(c)
    return verified
def main():
    queue=json.loads((ROOT/"data/model-candidates/queue.json").read_text())
    registry=json.loads((ROOT/"data/model-identity/registry.json").read_text())
    result=validate_observations(queue,registry)
    print(f"PASS: {len(result)} normalized primary-source price observations; no automatic publication")
if __name__=="__main__":
    main()
