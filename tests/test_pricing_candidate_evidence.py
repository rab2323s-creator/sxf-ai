#!/usr/bin/env python3
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_pricing_candidate_evidence import validate_observations
queue=json.loads((ROOT/"data/model-candidates/queue.json").read_text())
registry=json.loads((ROOT/"data/model-identity/registry.json").read_text())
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
