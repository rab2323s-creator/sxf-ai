#!/usr/bin/env python3
"""All-row integrity contract for the generated pricing explorer."""
import json
import re
import sys
from math import isclose
from html import unescape
from pathlib import Path
from subprocess import check_output
from decimal import Decimal
ROOT = Path(__file__).resolve().parents[1]
catalog = json.loads((ROOT / "data/model-pricing.json").read_text())
html = (ROOT / "models/pricing/index.html").read_text()
rows = re.findall(r'<tr data-pricing-row[^>]*>[\s\S]*?</tr>', html)
assert len(rows) == len(catalog["models"]), "catalog membership mismatch"
indexed = {}
for row in rows:
    model_id = unescape(re.search(r"<small>(.*?)</small>", row).group(1))
    assert model_id not in indexed, model_id
    indexed[model_id] = row
assert set(indexed) == {m["model_id"] for m in catalog["models"]}
def money(value):
    s = format(Decimal(str(value)), "f")
    if "." not in s:
        return "$" + s + ".00"
    a, b = s.split(".")
    return "$" + a + "." + b.ljust(2, "0")
queue = json.loads((ROOT / "data/model-reverification.json").read_text())
due_dates = {m["model_id"]: m["due_at"] for m in queue["items"]}
js_due_dates = json.loads(check_output(["node", "-e", """
    const {reviewInterval} = require('./assets/pricing-policy.js');
    const {models} = require('./data/model-pricing.json');
    console.log(JSON.stringify(Object.fromEntries(models.map(m => {
        const due = new Date(m.provenance.verified_at);
        due.setUTCDate(due.getUTCDate() + reviewInterval(m));
        return [m.model_id, due.toISOString().slice(0,10)];
    }))));
"""], cwd=ROOT))
assert js_due_dates == due_dates
for m in catalog["models"]:
    row = indexed[m["model_id"]]
    text = unescape(row)
    checked = m["provenance"]["verified_at"]
    lifecycle = m["lifecycle"]["status"]
    assert f'data-due="{due_dates[m["model_id"]]}"' in row, m["model_id"]
    assert f'data-checked="{checked}"' in row, m["model_id"]
    assert f'data-meter="{m["pricing_basis"]["meter"]}"' in row, m["model_id"]
    assert f'data-lifecycle="{lifecycle}"' in row, m["model_id"]
    assert f'data-status="{m["pricing_status"]}"' in row, m["model_id"]
    assert '<details class="pricing-details">' in row, m["model_id"]
    assert row.count('<td class="price">') == 3, m["model_id"]
    for scope in m.get("pricing",{}).get("tiered",{}).get("scopes",[]):
        for tier in scope["tiers"]:
            lo,hi = tier["min_input_tokens"],tier["max_input_tokens"]
            bounds = f"{lo:,}–{hi:,}" if hi is not None else f"{lo:,}+"
            expected = f'{scope["scope"]} ({", ".join(scope["regions"])}): {bounds} input tokens/request · {money(tier["input"])} input / {money(tier["output"])} output per MTok'
            assert expected in text, (m["model_id"],expected)
    if m["model_id"] != "qwen3.5-397b-a17b":
        assert "Global (Frankfurt/Virginia)" not in text, m["model_id"]
assert 'rel="canonical" href="https://sxf.si/models/pricing/"' in html
for key in ["pricingMeter","pricingLifecycle","pricingStatus","pricingSort","pricingExport","pricingRequests","pricingMonthly","pricingHistory"]:
    assert html.count('id="'+key+'"') == 1, key
sol=next(m for m in catalog["models"] if m["model_id"]=="gpt-5.6-sol")
assert sol["pricing"]["standard"][0]["end"] == "2026-11-30"
assert "data-until=" in indexed[sol["model_id"]]
css = (ROOT / "models/pricing/pricing.css").read_text()
assert "white-space:normal" in css and "table-layout:fixed" in css
print(f"PASS: all {len(rows)} catalog rows, native tier boundaries, provenance, expiry and controls")

sys.path.insert(0, str(ROOT / "scripts"))
from update_news import estimate_standard_cost

cost, _ = estimate_standard_cost("gpt-6-astra", 271001, 0, on_date="2026-11-30", cache_write_tokens=1000)
assert isclose(cost, 5.44502)
for kwargs in ({"cached_input_tokens": 1}, {"cache_write_tokens": 1, "cache_write_kind": "cache_write_5m"}):
    try:
        estimate_standard_cost("amazon.nova-2-lite-v1:0", on_date="2026-11-30", **kwargs)
    except RuntimeError as error:
        assert str(error).startswith("No published "), error
    else:
        raise AssertionError("An undocumented cache price was accepted")
print("PASS: Python cache-write estimate and unsupported cache prices")
