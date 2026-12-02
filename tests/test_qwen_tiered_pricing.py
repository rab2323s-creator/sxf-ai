#!/usr/bin/env python3
"""Regression: region-and-input-tier API list prices are displayed, not hidden or flattened."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
model=next(m for m in json.loads((ROOT/"data/model-pricing.json").read_text())["models"] if m["model_id"]=="qwen3.5-397b-a17b")
assert model["calculator_eligible"] is False
assert model["pricing_status"]=="official-paid"
assert not model["pricing"].get("standard")
tiers=model["pricing"]["tiered"]["scopes"]
by_scope={s["scope"]:s for s in tiers}
assert set(by_scope)=={"China","International","Global"}
assert by_scope["Global"]["tiers"]==[
 {"min_input_tokens":1,"max_input_tokens":131072,"input":0.172,"output":1.032},
 {"min_input_tokens":131073,"max_input_tokens":262144,"input":0.43,"output":2.58}
]
assert by_scope["International"]["tiers"][0]["input"]==0.6
assert by_scope["International"]["tiers"][0]["output"]==3.6
# Homepage cards are editorial selections and may rotate as the catalog grows.
# When Qwen is featured, its rates must remain exact; its provider, pricing and
# model pages are always covered by the unconditional assertions below.
p=(ROOT/"index.html").read_text()
anchor=p.find('href="/models/qwen3-5-397b-a17b/"')
if anchor >= 0:
    card=p[anchor:p.index("</article>",anchor)]
    assert "Tiered Global" in card and "$0.172" in card and "$1.032" in card
    assert "Pricing not published" not in card
details=(ROOT/"models/qwen3-5-397b-a17b/index.html").read_text()
for term in ("REGIONAL TIERED PRICING","$0.172","$1.032","$0.43","$2.58","$0.60","$3.60","Singapore","Frankfurt"):
    assert term in details,term
pricing=(ROOT/"models/pricing/index.html").read_text()
start=pricing.index("<small>qwen3.5-397b-a17b</small>")
row=pricing[start:pricing.index("</tr>",start)]
for term in ("$0.172","$1.032","128,000","All regional rates and sources"):
    assert term in row,term
assert "131,072" in details and "128,001–256,000" in details
model_page=(ROOT/"models/index.html").read_text()
start=model_page.index('data-model-id="qwen3.5-397b-a17b"')
row=model_page[start:model_page.index("</tr>",start)]
assert "$0.172" in row and "$1.032" in row and "128,000" in row
provider=(ROOT/"providers/alibaba-cloud/index.html").read_text()
import re
rows=re.findall(r'<tr[^>]*data-rate-model="qwen3.5-397b-a17b">.*?</tr>',provider,re.S)
assert any("Tiered Global" in item and "131,072" in item and "$0.172" in item and "$1.032" in item for item in rows)
assert any("Observed Standard · Global" in item and "128,000" in item and "$0.172" in item and "$1.032" in item for item in rows)
print("PASS: Qwen exact tiered regional API prices, exclusions and generated views")
