#!/usr/bin/env python3
import copy,json,sys
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_pricing_candidate_evidence import validate_observations
from validate_model_candidates import validate_candidate
from probe_pricing_sources import observations_to_probe
queue=json.loads((ROOT/"data/model-candidates/queue.json").read_text())
registry=json.loads((ROOT/"data/model-identity/registry.json").read_text())
validate_observations(queue,registry)
with TemporaryDirectory() as temporary:
    directory = Path(temporary)
    approval = ROOT / "data/model-candidates/approved-2026-12-16-pr-398.json"
    (directory / approval.name).write_bytes(approval.read_bytes())
    selection, published_evidence = observations_to_probe({**queue, "candidates": []}, registry, directory)
assert selection == "latest_approval"
assert {"amazon.nova-2-sonic-v1:0", "glm-5.4"} <= {
    item["observed_identity"]["provider_native_id"] for item in published_evidence
}
archive=json.loads((ROOT/"data/model-candidates/approved-2026-12-15.json").read_text())["approved_candidates"]
published={m["model_id"]:m for m in json.loads((ROOT/"data/model-pricing.json").read_text())["models"]}
follow_up=json.loads((ROOT/"data/model-candidates/approved-2026-12-17-pr-406.json").read_text())["approved_candidates"]
priority_approval = ROOT / "data/model-candidates/approved-2026-12-23-priority-models.json"
priority_candidates = json.loads(priority_approval.read_text())["approved_candidates"]
priority_new_ids = {
    candidate["observed_identity"]["provider_native_id"]
    for candidate in priority_candidates if candidate["change_type"] == "new_model"
}
assert priority_new_ids == {
    "claude-opus-5-6", "claude-sonnet-5-6", "gpt-live-1.2",
    "voxtral-mini-transcribe-3-1", "voxtral-mini-transcribe-realtime-3-1",
    "voxtral-small-transcribe-3-1", "voxtral-mini-tts-3-1",
}
before_priority = {
    **registry,
    "models": [row for row in registry["models"] if row["canonical_model_id"] not in priority_new_ids],
}
before_priority_ids = {row["canonical_model_id"] for row in before_priority["models"]}
priority_corrections = {}
for candidate in priority_candidates:
    validate_candidate(candidate, before_priority_ids, before_priority)
    record = candidate["proposed_record"]
    assert candidate["review"]["status"] == "approved"
    assert published[record["model_id"]] == record
    if candidate["canonical_model_id"] is not None:
        priority_corrections[candidate["canonical_model_id"]] = candidate
assert set(priority_corrections) == {"gemini-live-duplex-1", "gpt-6.3-astra"}

def assert_published_record(original):
    model_id = original["model_id"]
    current = published[model_id]
    correction = priority_corrections.get(model_id)
    if correction is None:
        assert current == original
        return
    expected_diff = {
        key: {"before": original.get(key), "after": current.get(key)}
        for key in original.keys() | current.keys()
        if original.get(key) != current.get(key)
    }
    assert correction["diff"] == expected_diff

assert {c["candidate_id"] for c in follow_up} == {
    "cand_gemini_live_1", "cand_gemini_live_duplex_1", "cand_parse_v5_1", "cand_gemini_4_argon_redirect_scope"
}
for candidate in follow_up:
    record=candidate["proposed_record"]
    assert candidate["review"]["status"]=="approved"
    assert_published_record(record)
argon_update=next(c["proposed_record"] for c in follow_up if c["canonical_model_id"]=="gemini-4-argon")
added=set()
for candidate in archive:
    assert candidate["review"]["status"]=="approved"
    record=candidate["proposed_record"]
    if candidate["change_type"]=="new_model":
        added.add(record["model_id"])
        if record["model_id"]=="gemini-4-argon":
            assert argon_update["pricing"]==record["pricing"]
            assert argon_update["lifecycle"]==record["lifecycle"]
            assert set(record["official_sources"])<=set(argon_update["official_sources"])
        else:
            assert_published_record(record)
# Replay the evidence against the identities present before the batch was promoted.
registry["models"]=[m for m in registry["models"] if m["canonical_model_id"] not in added]
queue={**queue,"candidates":archive}
rows=validate_observations(queue,registry)
byid={c["observed_identity"]["provider_native_id"]:c for c in rows}
assert {"gpt-6.2-astra","gpt-6.2-sol","claude-fable-5-2","claude-mythos-5-2","gemini-4-carbon","gemini-4-argon","gemini-4-neon","gemini-4-hydrogen"}<=set(byid)
for key in ("gemini-4-carbon","gemini-4-argon"):
    p=byid[key]["diff"]["pricing"]["after"]["periods"]
    assert p[0]["effective_through"]=="2026-11-30"
    assert p[1]["effective_from"]=="2026-12-01"
    assert p[0]["rates"]=={"input":"2","cached_input":"0.1","output":"10"}
    assert p[1]["rates"]=={"input":"4","cached_input":"0.2","output":"20"}
for field,value in (("input","NaN"),("output","-1")):
    bad=copy.deepcopy(queue)
    item=next(c for c in bad["candidates"] if c["observed_identity"]["provider_native_id"]=="gemini-4-carbon")
    item["diff"]["pricing"]["after"]["periods"][0]["rates"][field]=value
    try: validate_observations(bad,registry)
    except ValueError: pass
    else: raise AssertionError("Invalid amount accepted")
bad=copy.deepcopy(queue)
item=next(c for c in bad["candidates"] if c["observed_identity"]["provider_native_id"]=="gemini-4-carbon")
item["diff"]["pricing"]["after"]["periods"][1]["effective_from"]="2026-11-30"
try: validate_observations(bad,registry)
except ValueError: pass
else: raise AssertionError("Overlapping schedule accepted")
for media in ("gemini-4-live", "gemini-nano-banana-3"):
    assert byid[media]["diff"]["pricing"]["after"]["contract_type"] == "multimodal"
bad = copy.deepcopy(queue)
item = next(c for c in bad["candidates"] if c["observed_identity"]["provider_native_id"] == "gemini-4-live")
item["diff"]["pricing"]["after"]["rates"]["audio_input"] = "-3.00"
try:
    validate_observations(bad, registry)
except ValueError:
    pass
else:
    raise AssertionError("Invalid media rate accepted")
print("PASS: verified candidate membership, effective dates, multimodal prices, nonfinite/negative amounts and overlap rejection")

# A new Standard row cannot validate a missing or malformed long-context tier.
for key in ("gpt-6.3-astra", "gpt-6.1-terra"):
    bad = copy.deepcopy(queue)
    item = next(c for c in bad["candidates"] if c["observed_identity"]["provider_native_id"] == key)
    del item["diff"]["pricing"]["after"]["context_bands_by_service_tier"]["Fast"]["long_context"]["output"]
    try:
        validate_observations(bad, registry)
    except ValueError:
        pass
    else:
        raise AssertionError("Incomplete context-specific Fast rates accepted")
for key in ("gemini-transcribe-1", "gemini-transcribe-live-1", "gemini-4-live-translate"):
    pricing = byid[key]["diff"]["pricing"]["after"]
    assert pricing["effective_from"] is None and pricing["meter"] == "tokens"
    assert "audio_input" in pricing["rates"] and "audio_input_per_minute" in pricing["reported_equivalents"]
