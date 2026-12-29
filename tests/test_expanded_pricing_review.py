#!/usr/bin/env python3
"""Price-specific regression tests independent of mutable public rate pages."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from weekly_pricing_contracts import compare_component, prepare_expanded, apply_expanded
from verify_official_expanded_prices import standard, band_rates, alibaba
from verify_official_deepseek_xai_mistral_prices import mistral_snapshot_rows
from pricing_rate_review import reviewed_standard_period
from build_model_index import compact_standard_rate
from model_history import value_hash

ROOT=Path(__file__).resolve().parents[1]
CATALOG=json.loads((ROOT/"data/model-pricing.json").read_text())
MODELS={m["model_id"]:m for m in CATALOG["models"]}
DAY="2026-12-29"
SHA="a"*64

class ExpandedReview(unittest.TestCase):
    def patch(self,mid,kind,obs):
        m=deepcopy(MODELS[mid])
        return m, compare_component(m,kind,obs,DAY,m["provenance"]["evidence"]["pricing"],SHA,m["provenance"]["verified_at"])

    def test_native_updates_index_and_preserves_history(self):
        m=deepcopy(MODELS["mistral-ocr-4-1"])
        old=deepcopy(m["pricing"])
        p,_,diffs=compare_component(m,"standard",standard({"page":"0.005"},"pages",1,"OCR"),DAY,
             "https://docs.mistral.ai/inference/pricing",SHA,"2026-12-21")
        self.assertTrue(diffs)
        self.assertEqual(p["standard"],old["standard"])
        m["pricing"]=p
        self.assertEqual(compact_standard_rate(m,DAY),{"page":0.005})
        self.assertEqual(compact_standard_rate(m,"2026-12-21"),old["standard"][-1]["rates"])
        self.assertIsNone(compact_standard_rate(m,"2026-12-25"))
        self.assertIsNone(p["standard_observations"][-1]["effective_from"])
        with self.assertRaises(ValueError):
            compare_component(m,"standard",standard({"page":"0.005"},"pages",1000),DAY,"https://docs.mistral.ai/inference/pricing",SHA,DAY)

    def test_token_band_and_history(self):
        m=deepcopy(MODELS["claude-haiku-5-5"])
        old=deepcopy(m["pricing"])
        bands=[{"scope":s["scope"],"bands":[band_rates({k:str(v*2) for k,v in b.items() if k not in ("min_input_tokens","max_input_tokens")},b["min_input_tokens"],b["max_input_tokens"]) for b in s["tiers"]]} for s in old["tiered"]["scopes"]]
        p,_,diffs=compare_component(m,"tiered",bands,DAY,old["tiered"]["source_url"],SHA,"2026-12-15")
        self.assertTrue(diffs)
        self.assertEqual(p["previous_tiered"],old["tiered"])
        self.assertIn(old["previous_tiered"],p["tiered_history"])
        with self.assertRaises(ValueError):
            compare_component(m,"tiered",bands[:1],DAY,old["tiered"]["source_url"],SHA,"2026-12-15")

    def test_regional_rates(self):
        m=deepcopy(MODELS["qwen3.8-max"])
        old=deepcopy(m["pricing"]["regional"])
        contracts=deepcopy(old["contracts"])
        b=contracts[0]["bands"][0]["rates"]
        b["input"]=str(b["input"]*2)
        p,_,diffs=compare_component(m,"regional",contracts,DAY,old["contracts"][0]["source_url"],SHA,"2026-12-15")
        self.assertTrue(diffs)
        self.assertEqual(p["regional_history"][-1],old)
        self.assertEqual(p["regional"]["effective_from"],None)
        with self.assertRaises(ValueError):
            compare_component(m,"regional",contracts[:-1],DAY,"https://example.com",SHA,"2026-12-15")

    def test_media_unit(self):
        m=deepcopy(MODELS["gpt-live-1"])
        old=deepcopy(m["media_billing"])
        rates={d["id"]:{"rate":str(d["rate"]*2),"unit":d["unit"],"quantity":d["quantity"]} for d in old["dimensions"]}
        _,media,changes=compare_component(m,"media",rates,DAY,old["source_url"],SHA,"2026-12-15")
        self.assertTrue(changes);self.assertEqual(media["observed_at"],DAY)
        self.assertEqual(m["media_billing"],old)
        rates[next(iter(rates))]["quantity"]=99
        with self.assertRaises(ValueError):
            compare_component(m,"media",rates,DAY,old["source_url"],SHA,"2026-12-15")

    def test_idempotent_evidence_and_no_general_provenance(self):
        m=deepcopy(MODELS["mistral-ocr-4-1"])
        mid=m["model_id"]
        cat={"models":[m]}
        manifest={"source_verified":DAY,"provenance":{}}
        source={"provider":"Mistral AI","source":"https://docs.mistral.ai/inference/pricing","observed_at":DAY+"T10:00:00+00:00","source_sha256":SHA}
        row={"model_id":mid,"contracts":{"standard":standard({"page":"0.006"},"pages",1,"OCR")}}
        checked,manual=prepare_expanded(cat,manifest,{mid:(source,row)})
        self.assertIn(mid,checked)
        def new_report():return {"models":[{"model_id":mid,"state":"manual_review","observations":[]}],"observed_price_changes_proposed":[],"price_only_reviews_proposed":[],"unavailable_sources":[],"new_difference_observations":[]}
        ledger={"observations":[]};updates={};report=new_report()
        apply_expanded(cat,manifest,ledger,updates,report,checked,manual,[])
        self.assertEqual(len(ledger["observations"]),1)
        self.assertEqual(manifest["provenance"]["pricing_contract_reviews"][mid]["pricing_change"]["after_sha256"],value_hash(updates[mid]))
        revised={**m,"pricing":updates[mid]}
        self.assertEqual(revised["provenance"],m["provenance"])
        again,manual=prepare_expanded({"models":[revised]},manifest,{mid:(source,row)})
        second={};apply_expanded({"models":[revised]},manifest,ledger,second,new_report(),again,manual,[])
        self.assertEqual(second,{})
        self.assertEqual(len(ledger["observations"]),1)
        bad={"model_id":mid,"contracts":{"standard":standard({},"pages",1)}}
        no,manual=prepare_expanded(cat,manifest,{mid:(source,bad)})
        self.assertFalse(no);self.assertIn(mid,manual)

    def test_mistral_speech_version_and_unit(self):
        table={"header":["Model","Input","Cached input","Output"],"unit":"Prices as marked","rows":[
            {"cells":["Voxtral Mini Transcribe 3.1","$0.0045 /Min","-","-"],"links":["/models/voxtral-mini-transcribe-3-1"]},
            {"cells":["Voxtral Mini TTS 3.1","$14 /M Chars","-","-"],"links":["/models/voxtral-mini-tts-3-1"]},
            {"cells":["Voxtral Small Transcribe 3.1","$0.005 /Min","-","-"],"links":["/models/wrong-version"]}]}
        rates=mistral_snapshot_rows([table])
        self.assertEqual(str(rates["voxtral-mini-transcribe-3-1"]["minute"]),"0.0045")
        self.assertEqual(str(rates["voxtral-mini-tts-3-1"]["character"]),"14")
        self.assertNotIn("voxtral-small-transcribe-3-1",rates)

    def test_alibaba_flat_scopes_and_duplicate_identity(self):
        m=deepcopy(MODELS["qwen3-tts-flash"])
        def table(price):
            return ("<table><tr><th>Billing item</th><th>Price (USD)</th><th>Unit</th></tr>"
                    f"<tr><td>Speech synthesis</td><td>{price}</td><td>Per 10,000 characters</td></tr></table>")
        html=("<h1>qwen3-tts-flash</h1><h2>Pricing</h2><h4>China (Beijing)</h4>"+table("0.12")
              +"<h4>Singapore</h4><p>Deployment scope: International</p>"+table("0.15")+table("0.15"))
        contracts=alibaba(html,m,DAY)["regional"]
        self.assertEqual([x["rates"]["character"] for x in contracts],["0.12","0.15"])
        with self.assertRaises(ValueError):alibaba(html+table("0.2"),m,DAY)

    def test_alibaba_qwen4_row_scopes(self):
        m=deepcopy(MODELS["qwen4-max"])
        def table(scope=None):
            h=["Model ID"]+(["Service Deployment Scope"] if scope else [])+["Pattern","Input tokens per request","Input unit price (per million tokens)","Output unit price (per million tokens)"]
            values=["qwen4-max"]+([scope] if scope else [])+["Non-thinking and thinking modes","0&lt;Token≤1M","$1","$2"]
            def row(tag,values):return "<tr>"+"".join(f"<{tag}>{v}</{tag}>" for v in values)+"</tr>"
            return "<table>"+row("th",h)+row("td",values)+"</table>"
        html="<h1>qwen4-max</h1><h2>Model Price</h2>"
        for region,groups in (("Singapore",["International","Global"]),("China (Beijing)",[None]),("Hong Kong (China)",["Global"]),("Germany (Frankfurt)",["Global"]),("United States (Virginia)",["Global","Virginia"]),("Japan (Tokyo)",["Global"])):
            html+="<h4>"+region+"</h4>"+"".join(table(scope) for scope in groups)
        rows=alibaba(html,m,DAY)["tiered"]
        self.assertEqual({s["scope"] for s in rows},{"International","China","Global","Virginia"})

    def test_alibaba_explicit_decimal_bands_and_historical_fallback(self):
        m=deepcopy(MODELS["qwen3.5-397b-a17b"])
        def t(input,output):
            return ("<table><tr><th>Billing item</th><th>Price (USD)</th><th>Unit</th></tr>"
                    f"<tr><td>Input</td><td>{input}</td><td>Per million tokens</td></tr>"
                    f"<tr><td>Output</td><td>{output}</td><td>Per million tokens</td></tr></table>")
        html="<h1>qwen3.5-397b-a17b</h1><h2>Pricing</h2>"
        for region,scope in (("China (Beijing)","China"),("Germany (Frankfurt)","Global"),("United States (Virginia)","Global")):
            html+=f"<h4>{region}</h4><p>Deployment scope: {scope}</p><p>Input&lt;=128k</p>"+t("0.2","1.2")+"<p>128k&lt;Input&lt;=256k</p>"+t("0.4","2.4")
        html+="<h4>Singapore</h4><p>Deployment scope: International</p>"+t("0.6","3.6")
        result=alibaba(html,m,DAY)
        self.assertNotIn("tiered",result)
        self.assertEqual(result["regional"][0]["bands"][1]["min_input_tokens"],128001)

if __name__=="__main__":unittest.main()
