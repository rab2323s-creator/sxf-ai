#!/usr/bin/env python3
"""Price-specific regression tests independent of mutable public rate pages."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from weekly_pricing_contracts import compare_component, prepare_expanded, apply_expanded, proposed
from verify_official_expanded_prices import standard, band_rates, alibaba, parse, SOURCES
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


class NewModelPricing(unittest.TestCase):
    """Fixed approval-snapshot fixtures; future real price updates may change the live catalog."""
    def setUp(self):
        archive = ROOT / "data/model-candidates/approved-2026-12-30-pricing-covered-models.json"
        self.models = {c["proposed_record"]["model_id"]: c["proposed_record"]
                       for c in json.loads(archive.read_text())["approved_candidates"]}
        self.assertEqual(len(self.models), 22)

    @staticmethod
    def openai_doc():
        rows = [
            '<a id="text-tokens"></a>',
            'Prices per 1M tokens.',
            'Short applies up to 272,000 input tokens. Long rates apply to all input and output tokens.',
            '### Standard pricing data',
            '| Model | Short context input | Short context output | Short context cached input | Short context 30m write | Short context 12h write | Long context input | Long context output | Long context cached input | Long context 30m write | Long context 12h write |',
        ]
        for mid, short, long in (
            ("gpt-5.5", "$5 | $30 | $0.5", "$10 | $45 | $1"),
            ("gpt-5.5-pro", "$30 | $180 | -", "$60 | $270 | -"),
            ("gpt-5.4", "$2.5 | $15 | $0.25", "$5 | $22.5 | $0.5"),
            ("gpt-5.4-pro", "$30 | $180 | -", "$60 | $270 | -"),
        ):
            rows.append(f"| {mid} (<272K context length) | {short} | - | - | {long} | - | - |")
        rows += [
            '| Model | Input | Output | Cached input |',
            '| gpt-5.4-mini | $0.75 | $4.5 | $0.075 |',
            '| gpt-5.2 | $1.75 | $14 | $0.175 |',
            '| gpt-5.2-pro | $21 | $168 | - |',
            '### Fast pricing data',
            '| gpt-5.4-mini | $9 | $99 | $0.9 |',
            '<a id="image-tokens"></a>',
            'Prices per 1M tokens unless noted.',
            '<a id="image-generation"></a>',
            '### Grouped Pricing Table data',
            '| Model | Modality | Input | Output | Cached input |',
        ]
        for mid in ("gpt-image-2.6-sunburst", "gpt-image-2.6-flare"):
            rows += [f"| {mid} | Image | $8 | $30 | $2 |", f"| {mid} | Text | $5 | - | $1.25 |"]
        rows += ['### Grouped Pricing Table data', '| gpt-image-2.6-flare | Image | $4 | $15 | $1 |']
        return "\n".join(rows)

    @staticmethod
    def claude_doc():
        rows = ["All prices are in USD.", "**MTok:** Million tokens.", "## Model pricing",
                "| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |"]
        for label, rates in (
            ("Fable 5", [10, 12.5, 20, 1, 50]),
            ("Mythos 5 ([limited availability](https://support.claude.com/articles/14604842))", [10, 12.5, 20, 1, 50]),
            ("Opus 5", [5, 6.25, 10, .5, 25]), ("Opus 4.8", [5, 6.25, 10, .5, 25]),
            ("Opus 4.7", [5, 6.25, 10, .5, 25]), ("Opus 4.6", [5, 6.25, 10, .5, 25]),
            ("Sonnet 4.6", [3, 3.75, 6, .3, 15]),
        ):
            rows.append("| Claude " + label + " | " + " | ".join(f"${r} / MTok" for r in rates) + " |")
        return "\n".join(rows + ["## Cloud platform pricing"])

    def test_all_22_approval_contracts_match_and_update(self):
        docs = {
            "openai": self.openai_doc(),
            "claude": self.claude_doc(),
            "google": '# Gemini Developer API pricing\n## Gemini Helium {#gemini-helium}\n`gemini-helium`\nStandard\n<table>'
                      '<tr><th>Feature</th><th>Free Tier</th><th>Paid Tier, per 1M tokens in USD</th></tr>'
                      '<tr><td>Input price</td><td>Free</td><td>$1.50</td></tr>'
                      '<tr><td>Output price (including thinking tokens)</td><td>Free</td><td>$7.50</td></tr>'
                      '<tr><td>Context caching price</td><td>Free</td><td>$0.075\nImplicit caching only (explicit caching is not supported).</td></tr></table>',
            "eleven": "ElevenAPI per 1,000 characters. Batch transcription with Scribe v3, Scribe v2 or Scribe v2 Medical costs $0.20 per hour. Realtime with Scribe v3 Live or Scribe v2 Realtime costs $0.22 per hour. Billing is per second with no minimum.",
            "zai": "All prices are in USD. Prices per 1M tokens.\n### Latest Models\n"
                   "| Model | Input | Cached Input | Cached Input Storage | Output |\n"
                   "| GLM-5.3-Flash | $0.15 | $0.03 | Limited-time Free | $0.50 |\n"
                   "| GLM-5.3-FlashX | $0.37 | $0.075 | Limited-time Free | $1.25 |\n"
                   "### Text Models\n| GLM-5.3-FlashX-Legal | $9 | $9 | Free | $9 |",
        }
        for mid, model in self.models.items():
            with self.subTest(model=mid):
                key = next(k for k in docs if SOURCES[k][0] == model["provider"])
                report = {"provider": model["provider"], "source": SOURCES[key][1],
                          "source_sha256": SHA, "observed_at": "2026-12-30T12:00:00+00:00"}
                contracts = parse(key, docs[key], model, "2026-12-30")
                row = {"model_id": mid, "contracts": contracts}
                verified, issues = proposed(model, report, row, {"provenance": {}})
                self.assertEqual(issues, [])
                self.assertFalse(verified["differences"])
                if "tiered" in contracts:
                    rate = contracts["tiered"][0]["bands"][0]["rates"]
                    rate["input"] = str(float(rate["input"]) + 1)
                else:
                    rate = next(iter(contracts["media"].values()))
                    rate["rate"] = str(float(rate["rate"]) + 1)
                updated, issues = proposed(model, report, row, {"provenance": {}})
                self.assertEqual(issues, [])
                self.assertEqual(len(updated["differences"]), 1)
                self.assertEqual(updated["model"]["provenance"], model["provenance"])
                if "tiered" in contracts:
                    self.assertEqual(updated["model"]["pricing"]["previous_tiered"], model["pricing"]["tiered"])
                self.assertNotEqual(updated["model"], model)

    def test_openai_exact_label_and_scope_reject_ambiguity(self):
        m = self.models["gpt-5.4"]
        body = self.openai_doc()
        with self.assertRaises(ValueError):
            parse("openai", body.replace("272,000 input tokens", "300,000 input tokens"), m, DAY)
        row = next(line for line in body.splitlines() if line.startswith("| gpt-5.4 (<"))
        with self.assertRaises(ValueError):
            parse("openai", body.replace(row, row + "\n" + row), m, DAY)

class ThreePopularModels(unittest.TestCase):
    def test_exact_identity_units_and_update(self):
        meta = '<p>Muse Ember 1.1 has no long-context rates</p><p>Muse Ember 1.1 ( <code>muse-ember-1.1</code> ) rates:</p><table><tr><th>Usage</th><th>Standard mode (per 1M tokens)</th></tr><tr><td>Cached input</td><td>$0.002</td></tr><tr><td>Input</td><td>$0.07</td></tr><tr><td>Output</td><td>$0.35</td></tr></table>'
        kimi = '<p>1 MTok = 1,000,000 tokens. The Kimi API is pay-as-you-go.</p><script>columns:[{title:`Model`},{title:`Input`},{title:`Output`},{title:_jsx(Tooltip,{children:`Cached Input`})},{title:_jsx(Tooltip,{children:`5m writes`})},{title:_jsx(Tooltip,{children:`1h writes`})}],rows:[[_jsx(_components.a,{href:`/guide/kimi-k3-1-pro-quickstart`,children:`kimi-k3.1-pro`}),`$2.00 / MTok`,`$10.00 / MTok`,`$0.20 / MTok`,`$2.00 / MTok`,`$4.00 / MTok`],[_jsx(_components.a,{href:`/guide/kimi-k3-1-pro-quickstart`,children:`kimi-k3.1-pro-highspeed`}),`$4.00 / MTok`,`$20.00 / MTok`,`$0.20 / MTok`,`$4.00 / MTok`,`$8.00 / MTok`]]})</script>'
        minimax = r"""## LLM
### Official Models
| **Model** | **Input** \$ / M tokens | **Output** \$ / M tokens | **Prompt caching Read** \$ / M tokens |
| **MiniMax-M4** | \$0.80 | \$3.10 | \$0.05 |
| **MiniMax-M4-Highspeed** | \$1.60 | \$6.20 | \$0.10 |
| **MiniMax-M4** US Hosting (by partners) | \$1.20 | \$4.65 | \$0.075 |
### Third-Party Models
## Video"""
        samples = [("meta", "muse-ember-1.1", meta, "$0.07", "$0.08", "muse-ember-1.1", "muse-ember-1.0"),
                   ("kimi", "kimi-k3.1-pro", kimi, "$10.00", "$11.00", "children:`kimi-k3.1-pro`", "children:`kimi-k3`"),
                   ("minimax", "MiniMax-M4", minimax, "$0.80", "$0.90", "**MiniMax-M4** |", "**MiniMax-M3** |")]
        for key,mid,body,old,new,identity,wrong in samples:
            with self.subTest(model=mid):
                model=MODELS[mid]
                report={"source":SOURCES[key][1],"provider":model["provider"],"source_sha256":SHA,"observed_at":"2026-12-30T12:00:00+00:00"}
                def proposal(doc):
                    row={"model_id":mid,"contracts":parse(key,doc,model,"2026-12-30")}
                    return proposed(model,report,row,{"provenance":{}})
                match,issues=proposal(body)
                self.assertEqual(issues,[]);self.assertEqual(match["verified"],["tiered"]);self.assertEqual(match["differences"],[])
                changed,issues=proposal(body.replace(old,new,1))
                self.assertEqual(issues,[]);self.assertEqual(len(changed["differences"]),1)
                self.assertEqual(changed["model"]["pricing"]["previous_tiered"],model["pricing"]["tiered"])
                self.assertEqual(changed["model"]["provenance"],model["provenance"])
                with self.assertRaises(ValueError):proposal(body.replace(identity,wrong,1))
        with self.assertRaises(ValueError):parse("minimax",minimax,{**MODELS["MiniMax-M4"],"model_id":"MiniMax-M4-Highspeed"},DAY)
        with self.assertRaises(ValueError):parse("kimi",kimi.replace("5m writes","Monthly writes"),MODELS["kimi-k3.1-pro"],DAY)
        with self.assertRaises(ValueError):parse("meta",meta.replace("per 1M tokens","per 1K tokens"),MODELS["muse-ember-1.1"],DAY)


class PopularExpansion(unittest.TestCase):
    def test_scoped_pricing_and_updates(self):
        archive=ROOT/"data/model-candidates/approved-2026-12-30-popular-expansion.json"
        models={c["proposed_record"]["model_id"]:c["proposed_record"] for c in json.loads(archive.read_text())["approved_candidates"]}
        self.assertEqual(len(models),14)
        def table(head,rows):
            def row(tag,values):return "<tr>"+"".join(f"<{tag}>{v}</{tag}>" for v in values)+"</tr>"
            return "<table>"+row("th",head)+"".join(row("td",r) for r in rows)+"</table>"
        def meta_table(identity,rates):
            return "<p>"+identity+"</p>"+table(["Usage","Standard mode (per 1M tokens)"],zip(["Cached input","Input","Output"],rates))
        meta=meta_table("Muse Wonder Model: <code>muse-wonder-1.0</code> .",["$0.2","$4","$20"])+meta_table("Muse Spark Models: <code>muse-spark-1.3</code> , <code>muse-spark-1.2</code> , and <code>muse-spark-1.1</code> , in Standard mode.",["$0.15","$1.25","$4.25"])
        meta+="<p>Muse Ember 1.0 ( muse-ember-1.0 ) has two price tiers; more than 200K input tokens at higher long-context rates</p>"+table(["Usage","Up to 200K input tokens (per 1M tokens)","Over 200K input tokens (per 1M tokens)"],[("Cached input","$0.004","$0.012"),("Input","$0.1","$0.3"),("Output","$0.5","$1.5")])
        meta+=table(["Model","Usage","Price"],[(mid,"Generated image","$0.01 per image") for mid in ("muse-image-2.0","muse-image-1.0")])
        minimax=r"""## LLM
### Official Models
| **Model** | **Input** \$ / M tokens | **Output** \$ / M tokens | **Prompt caching Read** \$ / M tokens |
| **MiniMax-M3.1-Flash** | \$0.15 | \$0.60 | \$0.015 |
### Third-Party Models
## Video"""
        eleven="ElevenAPI per 1,000 characters. The Text to Speech API costs $0.08 per 1,000 characters on Eleven v4, v3, and Multilingual v2, and $0.04 on Eleven v4 Turbo, v3 Conversational, and Flash and Turbo models. 40,000 for Flash and Turbo v2.5."
        recraft="""## Models
price per image; POST /v1/images/generations
| `model` | Output | Price | Prompt limit |
| `recraftv4_1_flash_v2` (alias `recraftv4_1_flash_v2_raster`) | raster | 0.007 USD | 1000 |
## Other"""
        qwen="<h1>qwen4-35b-a3b</h1><h2>Model Price</h2>"
        for region,scope,rates in (("Singapore","International",[.06,.36,.003,.075,.12,.003]),("China (Beijing)","China",[.057,.339,.003,.071,.113,.003]),*((r,"Global",[.057,.339,.003,.071,.113,.003]) for r in ("Germany (Frankfurt)","United States (Virginia)","Japan (Tokyo)","Hong Kong (China)"))):
            qwen+=f"<h4>{region}</h4><p>Deployment scope: {scope}</p>"+table(["Billing item","Price (USD)","Unit"],[(label,value,"Per million tokens") for label,value in zip(("Input","Output","Input (cache hit)","Explicit cache creation (5m)","Explicit cache creation (1h)","Explicit cache hit"),rates)])
        mistral=mistral_snapshot_rows([{"header":["Model","Input","Cached input","Output"],"unit":"Prices /M Tokens","rows":[{"cells":["Mistral 5 Nano","$0.105","$0.0125","$0.3"],"links":["/models/mistral-5-nano"]},{"cells":["Mistral 5 Flash","$0.21","$0.025","$0.6"],"links":["/models/mistral-5-flash"]}]}])
        google='# Gemini Developer API pricing\n## Gemini 3.1 Flash Lite Image {#gemini-3.1-flash-lite-image}\n`gemini-3.1-flash-lite-image`\nStandard\n'+table(["Feature","Free Tier","Paid Tier, per 1M tokens in USD"],[("Input price","Unavailable","$0.25 (text/image/video)"),("Output price (including thinking tokens)","Unavailable","$1.50 (text and thinking)\n$30 (images)")])
        docs={"meta":meta,"minimax":minimax,"eleven":eleven,"recraft":recraft,"qwen4-35b-a3b":qwen,"mistral":"","google":google}
        for mid,model in models.items():
            with self.subTest(model=mid):
                key=next(k for k in docs if SOURCES[k][0]==model["provider"])
                report={"provider":model["provider"],"source":SOURCES[key][1],"source_sha256":SHA,"observed_at":"2026-12-30T12:00:00+00:00"}
                contracts=parse(key,docs[key],model,"2026-12-30",mistral)
                row={"model_id":mid,"contracts":contracts}
                match,issues=proposed(model,report,row,{"provenance":{}})
                self.assertEqual(issues,[]);self.assertEqual(match["differences"],[])
                if "tiered" in contracts:
                    r=contracts["tiered"][0]["bands"][0]["rates"]
                    r["input"]=str(float(r["input"])+1)
                else:
                    r=next(iter(contracts["media"].values()))
                    r["rate"]=str(float(r["rate"])+1)
                updated,issues=proposed(model,report,row,{"provenance":{}})
                self.assertEqual(issues,[]);self.assertEqual(len(updated["differences"]),1)
                self.assertEqual(updated["model"]["provenance"],model["provenance"])
                if "tiered" in contracts:self.assertEqual(updated["model"]["pricing"]["previous_tiered"],model["pricing"]["tiered"])
        with self.assertRaises(ValueError):alibaba(qwen.replace("Explicit cache creation (5m)","Unknown"),models["qwen4-35b-a3b"],DAY)
        with self.assertRaises(ValueError):parse("recraft",recraft.replace("price per image","price per request"),models["recraftv4_1_flash_v2"],DAY)


class FinalCatalogExpansion(unittest.TestCase):
    def test_exact_source_contracts_and_changes(self):
        archive=ROOT/"data/model-candidates/approved-2026-12-30-200-models.json"
        models={c["proposed_record"]["model_id"]:c["proposed_record"] for c in json.loads(archive.read_text())["approved_candidates"]}
        self.assertEqual(len(models),18)
        def table(head,rows):
            def row(tag,values):return "<tr>"+"".join(f"<{tag}>{v}</{tag}>" for v in values)+"</tr>"
            return "<table>"+row("th",head)+"".join(row("td",r) for r in rows)+"</table>"
        zai="""All prices are in USD.
### Latest Models
Prices per 1M tokens.
### Text Models
Prices per 1M tokens.
| Model | Input | Cached Input | Cached Input Storage | Output |
| GLM-5.2 | $1.4 | $0.26 | Limited-time Free | $4.4 |
| GLM-5.1 | $1.4 | $0.26 | Limited-time Free | $4.4 |
| GLM-5 | $1 | $0.2 | Limited-time Free | $3.2 |
| GLM-4.7 | $0.6 | $0.11 | Limited-time Free | $2.2 |
### Built-in Tools
### Image Generation Models
Prices per image.
| Model | Price |
| GLM-Image | $0.015 |
### Agents
"""
        google="# Gemini Developer API pricing\n"
        for mid,price,audio,out,cache,acache in (("gemini-3.1-flash-lite",".25",".50","1.50",".025",".05"),("gemini-3-flash-preview",".50","1","3",".05",".10"),("gemini-2.5-flash-lite",".10",".30",".40",".01",".03")):
            fmt=lambda v:"$"+("0"+v if v.startswith(".") else v)
            google+=f"\n## {mid} {{#{mid}}}\n`{mid}`\nStandard\n"+table(["Feature","Free Tier","Paid Tier, per 1M tokens in USD"],[("Input price","Free",fmt(price)+" (text / image / video)\n"+fmt(audio)+" (audio)"),("Output price (including thinking tokens)","Free",fmt(out)),("Context caching price","Free",fmt(cache)+" (text / image / video)\n"+fmt(acache)+" (audio)\n$1.00 / 1,000,000 tokens per hour (storage price)")])+"\n"
        for mid,modal,v in (("genie-4","text / reference image","$17.50 (video, audio included)*"),("gemini-omni-1.2-flash","text / image / video","$12.00 (video)*")):
            google+=f"\n## {mid} {{#{mid}}}\n`{mid}`\nStandard\n"+table(["Feature","Free Tier","Paid Tier, per 1M tokens in USD"],[("Input price","Not available",f"$1.50 ({modal})"),("Output price","Not available","$9.00 (text)\n"+v)])+"\n"
        google+="\n## Lyria 4 {#lyria-4}\n`lyria-4`\n"+table(["Feature","Free Tier","Paid Tier, per request in USD"],[("Lyria 4 (Full Song)","Not available","$0.10 per song*")])
        bfl="<p>FLUX 3.1 Image Price per Image FLUX 3.1 Image Fast 25% off until 31 Dec 1K $0.015 $0.01125 /img 1.5K $0.024 $0.018 /img 2K $0.04 $0.03 /img 2.5K $0.066 $0.0495 /img 3.5K $0.089 $0.06675 /img 4K $0.11 $0.0825 /img FLUX 3.1 Image Quality 25% off until 31 Dec 1K $0.03 $0.0225 /img 1.5K $0.042 $0.0315 /img 2K $0.06 $0.045 /img 2.5K $0.13 $0.0975 /img 3.5K $0.203 $0.15225 /img 4K $0.28 $0.21 /img Try now FLUX 3 Image Price per Image FLUX 3 Image 768 × 768 $0.041 /img 1K $0.048 /img 1.5K $0.07 /img 2K $0.10 /img 4K $0.607 /img FLUX 3 Image Klein 768 × 768 $0.008 /img 1K $0.009 /img 1.5K $0.011 /img 2K $0.014 /img 4K $0.036 /img Try now</p>"
        recraft="""## Models
price per image; POST /v1/images/generations
| `model` | Output | Price | Prompt limit |
| `recraftv4_1` (default) | Raster 1K | 0.035 USD | 10000 |
| `recraftv4_1_pro` | Raster 2K | 0.21 USD | 10000 |
## Other"""
        runway="<p>Credits can be purchased for $0.01 per credit in the developer portal for a project. Video Generation Pricing</p>"+table(["Model","Pricing"],[("gen4.5","12 credits per second"),("gen4_turbo","5 credits per second"),("aleph2","28 credits per second (56 credit minimum per generation)")])
        docs={"zai":zai,"google":google,"bfl":bfl,"recraft":recraft,"runway":runway}
        for mid,model in models.items():
            with self.subTest(model=mid):
                key=next(k for k in docs if SOURCES[k][0]==model["provider"])
                report={"provider":model["provider"],"source":SOURCES[key][1],"source_sha256":SHA,"observed_at":"2026-12-30T12:00:00+00:00"}
                contracts=parse(key,docs[key],model,"2026-12-30")
                row={"model_id":mid,"contracts":contracts}
                match,issues=proposed(model,report,row,{"provenance":{}})
                self.assertEqual(issues,[]);self.assertEqual(match["differences"],[])
                if "tiered" in contracts:
                    r=contracts["tiered"][0]["bands"][0]["rates"]
                    r["input"]=str(float(r["input"])+1)
                else:
                    r=next(iter(contracts["media"].values()))
                    r["rate"]=str(float(r["rate"])+1)
                updated,issues=proposed(model,report,row,{"provenance":{}})
                self.assertEqual(issues,[]);self.assertEqual(len(updated["differences"]),1)
                self.assertEqual(updated["model"]["provenance"],model["provenance"])
                if "tiered" in contracts:self.assertEqual(updated["model"]["pricing"]["previous_tiered"],model["pricing"]["tiered"])
        with self.assertRaises(ValueError):parse("runway",runway.replace("56 credit minimum","55 credit minimum"),models["aleph2"],DAY)
        with self.assertRaises(ValueError):parse("bfl",bfl.replace("4K $0.607 /img","4K missing"),models["flux-3-image"],DAY)
        with self.assertRaises(ValueError):parse("google",google.replace("tokens per hour","tokens per day"),models["gemini-3-flash-preview"],DAY)

if __name__=="__main__":unittest.main()
