import copy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from verify_official_remaining_prices import Page,parse,compare,ideogram_guide,SOURCES,allowed_url,qwen_card,kimi_card,deepgram_markdown,stability_markdown
CATALOG=json.loads((Path(__file__).resolve().parents[1]/"data/model-pricing.json").read_text())
def table(header,rows):
    return "<table>"+"".join("<tr>"+"".join("<td>"+v+"</td>" for v in r)+"</tr>" for r in [header]+rows)+"</table>"
class Test(unittest.TestCase):
    def test_qwen_regional_card(self):
        body = "Model Calling ID (model parameter value): qwen3.8-max Model Price China (Beijing) Singapore " + table(
            ["Billing item", "Price (USD)", "Unit"],
            [[k, v, "Per million tokens"] for k, v in (("Input","2"),("Output","3"),("Input (cache hit)","0.1"))])
        self.assertEqual(parse("Alibaba Cloud", Page(body))["qwen3.8-max"]["status"], "conditional_rates_review_required")
        for bad in (body.replace("million","thousand"), body.replace("cache hit","cache write"), body.replace("3.8","3.7")):
            with self.assertRaises(ValueError):
                parse("Alibaba Cloud", Page(bad))

    def test_provider_partition(self):
        existing={"OpenAI","Anthropic","Google","xAI","DeepSeek","Mistral AI","Runway","Ideogram","Black Forest Labs","ElevenLabs"}
        # Recraft is covered exclusively by the expanded weekly adapter, not
        # the remaining-provider legacy observation adapter.
        from verify_official_expanded_prices import SOURCES as expanded_sources, applicable
        expanded_only={"Recraft"}
        self.assertEqual(set(SOURCES),{m["provider"] for m in CATALOG["models"]}-existing-expanded_only)
        self.assertTrue(expanded_only.isdisjoint(SOURCES))
        for provider in expanded_only:
            keys=[key for key,(name,_) in expanded_sources.items() if name==provider]
            self.assertTrue(keys, provider)
            models=[m for m in CATALOG["models"] if m["provider"]==provider and m["pricing_status"]=="official-paid" and m["lifecycle"]["status"]!="deprecated"]
            self.assertTrue(models, provider)
            for model in models:
                self.assertTrue(any(applicable(key,model) for key in keys), model["model_id"])
        self.assertEqual(len(SOURCES),11)
        self.assertTrue(all(u.startswith("https://") for u in SOURCES.values()))
    def test_zai(self):
        h=["Model","Input","Cached Input","Cached Input Storage","Output"]
        r=["GLM-5.3","$1.4","$0.26","Limited-time Free","$4.4"]
        body="All prices are in USD. Prices per 1M tokens."+table(h,[r])
        got=parse("Z.ai",Page(body))["glm-5.3"]
        self.assertEqual(got["fields"]["input"],Decimal("1.4"))
        self.assertEqual(got["status"],"new_observation_review_required")
        def check(prices, day="2026-12-15"):
            rows=compare(CATALOG,"Z.ai",parse("Z.ai",Page(prices)),day)
            return next(m for m in rows if m["model_id"]=="glm-5.3")
        self.assertEqual(check(body)["status"],"stored_values_match")
        self.assertEqual(len(check(body)["fields"]),3)
        self.assertEqual(check(body)["storage_note"],"Limited-time Free")
        self.assertEqual(check(body,"2026-12-14")["status"],"new_observation_review_required")
        changed=check(body.replace("$0.26","$0.27"))
        self.assertEqual(changed["status"],"review_required")
        self.assertEqual([x["dimension"] for x in changed["fields"] if x["status"]=="difference"],["cached_input"])
        for bad in (body.replace("USD","CNY"),body.replace("1M tokens","1K tokens"),body.replace("GLM-5.3","GLM-5.3-Flash"),body+body):
            with self.assertRaises(ValueError):parse("Z.ai",Page(bad))
    def test_ideogram_dated(self):
        h=["Request","Price in US dollars","Endpoint"]
        r=[["Generate an image with Ideogram "+v,"$0.03 Turbo, $0.06 Default, $0.10 Quality","POST /v2/image/generate/ideogram-"+v[0]] for v in ("3.0","4.0")]
        body="November 16, 2026 US dollars Every price above is per result."+table(h,r)
        observed=ideogram_guide(Page(body))
        self.assertEqual(len(observed),2)
        self.assertTrue(all(x["status"]=="dated_example_only" for x in observed.values()))
        for bad in (body.replace("November 16, 2026","November 15, 2026"),body.replace("/generate/","/remix/"),body+body):
            with self.assertRaises(ValueError):ideogram_guide(Page(bad))
    def test_stability(self):
        body="API usage is based on credits. 1 credit = $0.01."+table(["Service","Description","Price (credits)"],[["Stable Image Ultra","image","8"]])
        self.assertEqual(parse("Stability AI",Page(body))["stable-image-ultra"]["fields"]["image"],Decimal("0.08"))
        with self.assertRaises(ValueError):parse("Stability AI",Page(body.replace("Stable Image Ultra","Stable Image Core")))
    def test_stability_markdown_does_not_infer_an_image_price_from_audio(self):
        body = ("# Pricing\n\n> API usage is based on credits. 1 credit = \\$0.01.\n\n"
                "## Audio\n\n| Service | Description | Price (credits) |\n"
                "| - | - | - |\n| Stable Audio 3.0 | audio | 8 |\n")
        observed = stability_markdown(body)
        row = compare(CATALOG, "Stability AI", observed, "2026-12-15")[0]
        self.assertEqual(row["status"], "review_required")
        self.assertEqual(row["fields"], {})
        self.assertEqual(row["catalog_reference"], {"image": 0.08})
        image = "| [Stable Image Ultra](https://docs.stability.ai/ultra) | image | 9 |\n"
        priced = stability_markdown(body + image)["stable-image-ultra"]
        self.assertEqual(priced["fields"], {"image": Decimal("0.09")})
        self.assertEqual(priced["status"], "limited_scope_observation")
        for invalid in (body + image * 2, body + "Stable Image Ultra: 8 credits\n",
                        body.replace("$0.01", "EUR 0.01"), body.split("## Audio")[0]):
            with self.assertRaises(ValueError):
                stability_markdown(invalid)
    def test_meta_and_moonshot(self):
        self.assertEqual(parse("Meta",Page("Llama 4 Scout Llama 4 Maverick"))["llama-4-scout"]["status"],"identity_only")
        self.assertEqual(parse("Moonshot AI",Page("K3 系列模型 1M = 1,000,000 5min 1h"))["kimi-k3"]["status"],"billing_policy_only")
    def test_cohere(self):
        body="All rates are per instance. All rates are per instance, per hour."+table(["Model","Performance Tier","Hourly rate","Monthly rate","Annual rate"],[["Embed 4","Small","$4.00","$2,500","$25,000"]])
        self.assertEqual(parse("Cohere",Page(body))["embed-v4.0"]["status"],"incompatible_billing_scope")
    def test_amazon(self):
        body="Nova 2 Lite fixed per-image pricing For current rates"+table(["Component","Tokens/Page","Rate","Cost/Page"],[["Prompt tokens (estimated)","500","$0.30/M input","$0.00015"],["Output tokens (estimated)","1000","$2.50/M output","$0.0025"]])
        self.assertEqual(parse("Amazon",Page(body))["amazon.nova-2-lite-v1:0"]["status"],"dated_example_only")
    def test_minimax(self):
        body="Standard Priority Input M tokens Output M tokens Cache read M tokens MiniMax-M3 Context ≤ 512K Permanent 50% off $0.6$0.3 $2.4$1.2 $0.12$0.06 MiniMax-M3 Context 512K ~ 1M Permanent 50% off $1.2$0.6 $4.8$2.4 $0.24$0.12"
        self.assertEqual(parse("MiniMax",Page(body))["MiniMax-M3"]["fields"]["up_to_512K"]["input_discount"],Decimal("0.3"))
        with self.assertRaises(ValueError):parse("MiniMax",Page(body.replace("512K ~ 1M","512K ~ 2M")))
    def test_kling(self):
        body="Kling VIDEO 3.0 Model Pricing charged per second"+table(["","1080p","720p"],[[k,"12 Credits/s","9 Credits/s"] for k in ("3.0 Video-Native Audio","3.0 Video-No Native Audio","3.0 Video-Voice Control")])
        self.assertEqual(parse("Kling AI",Page(body))["kling-3.0"]["status"],"incompatible_billing_scope")
    def test_bytedance(self):
        h=["Vision models","Model name","Inference"]
        row=["Video","Dreamina-Seedance-2.0","$4.3 USD/M tokens input with video (480p/720p)$7.0 USD/M tokens input without video (480p/720p)$7.7 USD/M tokens input without video (1080p)"]
        body=table(h,[row])
        self.assertEqual(parse("ByteDance",Page(body+body))["dreamina-seedance-2-0-260128"]["fields"]["input"],Decimal("7.0"))
        with self.assertRaises(ValueError):parse("ByteDance",Page(body+body.replace("$7.0","$8.0")))
    def test_alibaba(self):
        h=["Model ID","Deployment scope","Mode","Input tokens per request","Input price (per 1 million tokens)","Output price (per 1 million tokens) Chain of thought + answer"]
        r=["qwen3.8-max context caching discount","Global","Non-Thinking and Thinking modes","0&lt;Token≤1M","$1.65","$4.951"]
        body=table(h,[r])
        self.assertEqual(parse("Alibaba Cloud",Page(body+body))["qwen3.8-max"]["fields"]["output"],Decimal("4.951"))
        with self.assertRaises(ValueError):parse("Alibaba Cloud",Page(body+body.replace("$4.951","$4.952")))
    def test_deepgram_mode_separation(self):
        header = "| API | Pay as you go | Growth | Enterprise |\n"
        body = ("#### Speech-to-text (Promo pricing)\n##### Streaming\n" + header +
                "| Flux STT English | $0.0065 (was $0.0077) / min | - | - |\n"
                "| Nova-3 Monolingual | $0.0048 / min | - | - |\n##### Pre-recorded\n" + header +
                "| Nova-3 Monolingual | $0.0043 / min | - | - |\n#### Speech-to-text add-ons\n")
        rates = deepgram_markdown(body)
        self.assertEqual(rates["nova-3"]["fields"]["minute"], Decimal("0.0043"))
        self.assertEqual(rates["flux-general-en"]["fields"]["previous_minute"], Decimal("0.0077"))
        for bad in (body.replace("Pre-recorded", "Streaming"), body.replace("min", "hour"), body + body):
            with self.assertRaises(ValueError):
                deepgram_markdown(bad)

    def test_deepgram(self):
        body="Speech-to-text Pay as you go"+table(["API","Pay as you go","Growth","Enterprise"],[["Flux STT English","$0.0077 / min","$0.0065 / min","-"]])
        self.assertEqual(parse("Deepgram",Page(body))["flux-general-en"]["fields"]["observed_rate_sets"],[[Decimal("0.0077")]])
        with self.assertRaises(ValueError):parse("Deepgram",Page(body.replace("/ min","/ hour")))
    def test_redirect_policy(self):
        for url in ("https://docs.cohere.com/v2/docs/model-vault/standard/pricing","https://cohere.com/pricing"):
            self.assertTrue(allowed_url("Cohere",url))
        for url in ("http://cohere.com/pricing","https://cohere.com.evil.example/pricing","https://evil.example","https://user@cohere.com/pricing","https://cohere.com:8080/pricing","https://platform.minimax.io/"):
            self.assertFalse(allowed_url("Cohere",url))
    def test_new_kimi_card(self):
        body="Kimi K3 API pricing 1M tokens (1,000,000 tokens)"+table(["Model","Unit","Input Price (Cache Hit)","Input Price (Cache Miss)","Output Price","Context Window"],[["kimi-k3","1M tokens","$0.30","$3.00","$15.00","1,048,576"]])
        self.assertEqual(kimi_card(Page(body))["kimi-k3"]["fields"]["input"],Decimal("3.00"))
        with self.assertRaises(ValueError):kimi_card(Page(body.replace("kimi-k3","kimi-k3.1")))
    def test_regional_card_keeps_scopes_unresolved(self):
        header=["Billing Item","Price (USD)","Unit"]
        def region(i,o,c):return table(header,[[k,v,"Per 1M tokens"] for k,v in (("Input",i),("Output",o),("Input(Implicit Cache)",c))])
        body="qwen3.8-max Scope: Global"+region("1.65","4.951","0.206")+region("2","6","0.25")
        result=qwen_card(Page(body))["qwen3.8-max"]
        self.assertEqual(len(result["fields"]["distinct_regional_rate_sets"]),2)
        self.assertEqual(result["status"],"conditional_rates_review_required")
    def test_deepgram_multiple_rates(self):
        body="Speech-to-Text Pay As You Go"+table(["Model","Pay As You Go","Growth"],[["Flux English i Real time","$0.0065/min $0.0077/min","$0.0057/min"]])
        result=parse("Deepgram",Page(body))["flux-general-en"]
        self.assertEqual(result["fields"]["observed_rate_sets"],[[Decimal("0.0065"),Decimal("0.0077")]])
        self.assertEqual(result["status"],"conditional_rates_review_required")
    def test_kimi_launch_evidence(self):
        body="Kimi K3: Open Frontier Intelligence Build with the Kimi API: Visit the Kimi API Platform and select kimi-k3. Pricing is $0.30/MTok for cache-hit input, $3.00/MTok for cache-miss input, and $15.00/MTok for output."
        row=parse("Moonshot AI",Page(body))["kimi-k3"]
        self.assertEqual(row["fields"]["input"],Decimal("3.00"))
        self.assertEqual(row["status"],"dated_example_only")
        with self.assertRaises(ValueError):parse("Moonshot AI",Page(body.replace("kimi-k3.","kimi-k3.1.")))
    def test_deepgram_was_notation(self):
        body="Speech-to-text Pay as you go"+table(["API","Pay as you go","Growth","Enterprise"],[["Flux STT English","$0.0065 was $0.0077 / min","$0.0057 / min","-"]])
        row=parse("Deepgram",Page(body))["flux-general-en"]
        self.assertEqual(row["fields"]["observed_rate_sets"],[[Decimal("0.0065"),Decimal("0.0077")]])
        self.assertEqual(row["status"],"conditional_rates_review_required")
    def test_meta_exact_source(self):
        self.assertTrue(allowed_url("Meta",SOURCES["Meta"]))
        self.assertFalse(allowed_url("Meta","https://github.com/unrelated/llama-models/blob/main/models/llama4/MODEL_CARD.md"))
    def test_live_minimax_table(self):
        h=["Model","Input $ / M tokens","Output $ / M tokens","Prompt caching Read $ / M tokens"]
        rows=[["MiniMax-M3 ≤ 512k input tokens Permanent 50% off","$0.60 $0.30","$2.40 $1.20","$0.12 $0.06"],["MiniMax-M3 > 512k input tokens* Permanent 50% off","$1.20 $0.60","$4.80 $2.40","$0.24 $0.12"]]
        body=table(h,rows)
        observed=parse("MiniMax",Page(body))["MiniMax-M3"]
        self.assertEqual(observed["fields"]["over_512K"]["output_discount"],Decimal("2.40"))
        self.assertEqual(observed["status"],"conditional_rates_review_required")
        for bad in (body+body,body.replace("$0.60 $0.30","$0.60 $0.31"),body.replace("MiniMax-M3 ","MiniMax-M3.1 "),body.replace("$ / M tokens","$ / K tokens")):
            with self.assertRaises(ValueError):parse("MiniMax",Page(bad))
    def test_cohere_new_policy(self):
        body="Open Models and Regional Serving in Model Vault Model Vault is priced per GPU, per hour, for both Standard and Encrypted Vaults. embed-v5.0-pro embed-v5.0-fast parse-v5.0"
        result=parse("Cohere",Page(body))
        self.assertEqual(len(result),3)
        self.assertTrue(all(x["status"]=="billing_policy_only" and not x["fields"] for x in result.values()))
        with self.assertRaises(ValueError):parse("Cohere",Page(body.replace("per GPU, per hour","per token")))
    def test_kimi_inline_markup(self):
        body="Kimi K3: Open Frontier Intelligence Build with the Kimi API: select <code>kimi-k3</code>. Pricing is $0.30/MTok for cache-hit input, $3.00/MTok for cache-miss input, and $15.00/MTok for output."
        row=parse("Moonshot AI",Page(body))["kimi-k3"]
        self.assertEqual(row["fields"]["input"],Decimal("3.00"))
        self.assertEqual(row["status"],"dated_example_only")
    def test_stability_vendor_host(self):
        self.assertTrue(allowed_url("Stability AI","https://docs.stability.ai/pricing"))
        self.assertFalse(allowed_url("Stability AI","https://docs.stability.ai.example/pricing"))
    def test_byteplus_live_header_and_unit(self):
        from verify_official_remaining_prices import byteplus_card
        from types import SimpleNamespace
        text="Token prices are USD per million tokens. Input without video Input with video Video pricing is determined by both the token rate and token consumption."
        table=[["Model\u200b","Online inference\u200b","Online inference\u200b","Online inference\u200b","[unavailable cell]","[unavailable cell]","Offline inference\u200b"],
               ["Model","480p and 720p","1080p","4K","[unavailable cell]","Offline inference"],
               ["dreamina-seedance-2-0-260128\u200b","$7.0\u200b","$7.7\u200b","$4.0\u200b","Not supported\u200b"]]
        page=SimpleNamespace(text=[text],tables=[table])
        row=byteplus_card(page)["dreamina-seedance-2-0-260128"]
        self.assertEqual(row["fields"]["resolution_rate_sets"][0]["480p_720p"],Decimal("7.0"))
        self.assertEqual(row["status"],"conditional_rates_review_required")
        for changed in ("USD per thousand tokens","EUR per million tokens"):
            with self.assertRaises(ValueError):byteplus_card(SimpleNamespace(text=[text.replace("USD per million tokens",changed)],tables=[table]))
        for pos,value in ((0,"dreamina-seedance-2-0-fast-260128"),(1,"[unavailable cell]"),(4,"$2.0")):
            bad=copy.deepcopy(table);bad[2][pos]=value
            with self.assertRaises(ValueError):byteplus_card(SimpleNamespace(text=[text],tables=[bad]))
        bad=copy.deepcopy(table);bad[1][2]="720p"
        with self.assertRaises(ValueError):byteplus_card(SimpleNamespace(text=[text],tables=[bad]))
        split=[
            ["Model", "Online inference", "Online inference", "Online inference", "Online inference",
             "[unavailable cell]", "[unavailable cell]", "[unavailable cell]", "Offline inference"],
            ["", "480p", "720p", "1080p", "4K", ""],
            ["dreamina-seedance-2-0-260128", "$7.0", "$7.0", "$7.7", "$4.0", "Not supported"],
        ]
        self.assertEqual(byteplus_card(SimpleNamespace(text=[text],tables=[split]))["dreamina-seedance-2-0-260128"],row)
        split[2][2]="$7.1"
        distinct=byteplus_card(SimpleNamespace(text=[text],tables=[split]))["dreamina-seedance-2-0-260128"]
        self.assertEqual(distinct["fields"]["resolution_rate_sets"], [
            {"480p":Decimal("7.0"), "720p":Decimal("7.1"), "1080p":Decimal("7.7"), "4K":Decimal("4.0")}
        ])
        self.assertEqual(distinct["status"],"conditional_rates_review_required")
        split[1][1:3]=["720p","480p"]
        with self.assertRaises(ValueError):byteplus_card(SimpleNamespace(text=[text],tables=[split]))
    def test_alibaba_transient_recovery(self):
        from verify_official_remaining_prices import fetch_with_recovery,ALIBABA_FALLBACK
        from urllib.error import HTTPError
        calls=[]
        def fetcher(provider,url):
            calls.append(url)
            if len(calls)<3:
                raise HTTPError(url,504,"Gateway Timeout",{},None)
            return b"official",url,[]
        raw,final,chain,count,requested=fetch_with_recovery("Alibaba Cloud",SOURCES["Alibaba Cloud"],fetcher=fetcher,sleep=lambda _:None)
        self.assertEqual(calls,[SOURCES["Alibaba Cloud"],SOURCES["Alibaba Cloud"],ALIBABA_FALLBACK])
        self.assertEqual((raw,final,count,requested),(b"official",ALIBABA_FALLBACK,3,ALIBABA_FALLBACK))
        calls.clear()
        def reject(provider,url):
            calls.append(url)
            raise ValueError("Unapproved vendor redirect")
        with self.assertRaises(ValueError):fetch_with_recovery("Alibaba Cloud",SOURCES["Alibaba Cloud"],fetcher=reject,sleep=lambda _:None)
        self.assertEqual(len(calls),1)
    def test_no_publication(self):
        original=copy.deepcopy(CATALOG)
        for provider in SOURCES:
            rows=compare(CATALOG,provider,{},"2026-12-01")
            self.assertTrue(rows)
            self.assertTrue(all(r["status"]=="exact_scope_not_verified" for r in rows))
        self.assertEqual(CATALOG,original)
if __name__=="__main__":unittest.main()
