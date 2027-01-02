"""Reviewed list/beta separation, weekly price proposals and durable editorial SEO."""
import hashlib
import json
import re
import sys
import unittest
from copy import deepcopy
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from grok5_model_page import render_page, quote, BETA_SHORT, BETA_LONG, BETA_THRESHOLD, TITLE
from verify_official_expanded_prices import observe, parse, SOURCES, applicable
from weekly_pricing_contracts import proposed
from html_shell import page_head

MID = "grok-5-beta"
CATALOG = json.loads((ROOT/"data/model-pricing.json").read_text())
MODEL = next(m for m in CATALOG["models"] if m["model_id"] == MID)
MANIFEST = json.loads((ROOT/"data/model-catalog/manifest.json").read_text())
# Minimal representation of the verified public source contract. The live CI step
# separately downloads the actual official document; this is not live evidence.
MARKDOWN = """# Grok 5 Beta
Global endpoint (`https://api.grok.com/v1`)
| Property | Value |
|---|---|
| Model name | `grok-5-beta` |
## Pricing
Promotional pricing: 50% off list price during the beta; discounted rates shown.
| Prompt tokens | Input | Cached input | Output |
| --- | --- | --- | --- |
| < 256k | $1.00 (list price $2.00) / 1M | $0.10 (list price $0.20) / 1M | $3.00 (list price $6.00) / 1M |
| ≥ 256k | $2.00 (list price $4.00) / 1M | $0.20 (list price $0.40) / 1M | $6.00 (list price $12.00) / 1M |
Long-context rates apply to all tokens in a request once its prompt reaches 256k tokens.
"""
# Fixed launch contract used so tests continue passing if current rates later change.
LAUNCH_MODEL = deepcopy(MODEL)
LAUNCH_MODEL["pricing"] = {"standard": [{"start":"2026-12-31","end":None,"input":2,"cached_input":0.2,"output":6}],
                           "long_context":{"threshold_input_tokens":256000,"condition":"total input tokens at or above 256000","applies_to_entire_request":True,"multipliers":{"input":2,"cached_input":2,"output":2}}}
LAUNCH_MODEL["provenance"]["verified_at"]="2027-01-02"
REPORT = {"source":SOURCES["grok5"][1],"source_sha256":hashlib.sha256(MARKDOWN.encode()).hexdigest(),"observed_at":"2027-01-03T00:00:00+00:00"}
MANIFEST_FIXTURE={"provenance":{}}
class Page(HTMLParser):
    def __init__(self,body):
        self.ids=[];self.anchors=[];self.schemas=[];self.faq=[];self.script=None
        super().__init__();self.feed(body)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if "id" in a:self.ids.append(a["id"])
        if tag=="a" and a.get("href","").startswith("#"):self.anchors.append(a["href"][1:])
        if tag=="script" and a.get("type")=="application/ld+json":self.script=""
    def handle_data(self,data):
        if self.script is not None:self.script+=data
    def handle_endtag(self,tag):
        if tag=="script" and self.script is not None:self.schemas.append(json.loads(self.script));self.script=None

class Grok5Tests(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(MODEL["sxf_url"],"/models/grok-5/")
        self.assertTrue(MODEL["limited_access"])
        self.assertFalse(MODEL["calculator_eligible"])
        self.assertTrue(applicable("grok5",MODEL))
        self.assertFalse(applicable("xai",MODEL))
    def test_parse(self):
        v=parse("grok5",MARKDOWN,LAUNCH_MODEL,"2027-01-02")
        self.assertEqual(v["standard"]["rates"],{"input":"2.00","cached_input":"0.20","output":"6.00"})
        self.assertEqual(v["long"]["min_input_tokens"],256000)
        self.assertEqual(v["beta_promotion_evidence"]["short"]["input"],"1.00")
        p,issues=proposed(LAUNCH_MODEL,REPORT,{"contracts":v},MANIFEST_FIXTURE)
        self.assertFalse(issues); self.assertEqual(p["differences"],[])
    def test_changed_list(self):
        body=MARKDOWN.replace("$3.00 (list price $6.00)", "$4.00 (list price $8.00)").replace("$6.00 (list price $12.00)", "$8.00 (list price $16.00)")
        v=parse("grok5",body,LAUNCH_MODEL,"2027-01-03")
        p,issues=proposed(LAUNCH_MODEL,REPORT,{"contracts":v},MANIFEST_FIXTURE)
        self.assertFalse(issues);self.assertEqual(p["differences"][0]["observed_usd"],8)
        self.assertEqual(p["model"]["pricing"]["standard"],LAUNCH_MODEL["pricing"]["standard"])
        self.assertIsNone(p["model"]["pricing"]["standard_observations"][-1]["effective_from"])
    def test_fail_closed(self):
        for body in [MARKDOWN.replace("$0.10 (list price $0.20) / 1M","N/A"),
                     MARKDOWN.replace("≥ 256k","≥ 200k"),
                     MARKDOWN.replace("`grok-5-beta`","`grok-4.7`"),
                     MARKDOWN.replace("$1.00 (list price $2.00)","$1.50 (list price $2.00)"),
                     MARKDOWN+"\n| < 256k | $2 / 1M | $0.2 / 1M | $6 / 1M |"]:
            with self.assertRaises(ValueError):parse("grok5",body,LAUNCH_MODEL,"2027-01-02")
    def test_promotion_removed(self):
        body=re.sub(r"\$[0-9.]+ \(list price (\$[0-9.]+)\)",r"\1",MARKDOWN)
        body=body.replace("Promotional pricing: 50% off list price during the beta; discounted rates shown.","")
        v=parse("grok5",body,LAUNCH_MODEL,"2027-01-03")
        self.assertNotIn("beta_promotion_evidence",v)
        self.assertEqual(v["standard"]["rates"]["output"],"6.00")
    def test_calculations(self):
        self.assertEqual(quote(255999,0,10000,BETA_SHORT,BETA_LONG,BETA_THRESHOLD),Decimal("0.285999"))
        self.assertEqual(quote(256000,0,10000,BETA_SHORT,BETA_LONG,BETA_THRESHOLD),Decimal("0.572"))
        self.assertEqual(quote(100000,80000,10000,BETA_SHORT,BETA_LONG,BETA_THRESHOLD),Decimal("0.058"))
    def test_editorial(self):
        h=render_page(LAUNCH_MODEL,LAUNCH_MODEL["pricing"]["standard"][0],"2027-01-02",page_head=page_head,page_header=lambda _: "",page_footer=lambda: "")
        p=Page(h)
        self.assertEqual(len(p.ids),len(set(p.ids)))
        self.assertTrue(set(p.anchors)<=set(p.ids))
        self.assertEqual(h.count("<h1>"),1)
        self.assertIn('rel="canonical" href="https://sxf.si/models/grok-5/"',h)
        graph=p.schemas[0]["@graph"]
        self.assertEqual(graph[0]["headline"],TITLE)
        self.assertEqual(len(graph[-1]["mainEntity"]),h.count("<details>"))
        changed=render_page(LAUNCH_MODEL,{"input":5,"cached_input":0.2,"output":8},"2027-01-03",page_head=page_head,page_header=lambda _: "",page_footer=lambda: "")
        self.assertIn("$5 / $8",changed)
        self.assertIn("Launch beta promotional rates",changed)
        self.assertIn("1,822",changed)
if __name__=="__main__":unittest.main()
