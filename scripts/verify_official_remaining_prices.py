#!/usr/bin/env python3
"""Read-only evidence for remaining catalog providers, not price publication.

A source being reachable is not evidence that a price matches. Dated examples,
credits, instance prices and conditional rates are deliberately classified as
review evidence rather than active Standard pricing.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
from verify_official_deepseek_xai_mistral_prices import Page, norm, only
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import time

ROOT=Path(__file__).resolve().parents[1]
SOURCES={
    "Meta":"https://github.com/meta-llama/llama-models/blob/main/models/llama4/MODEL_CARD.md",
    "Alibaba Cloud":"https://www.alibabacloud.com/help/en/model-studio/qwen3-8-max",
    "Cohere":"https://docs.cohere.com/v2/changelog",
    "Amazon":"https://aws.amazon.com/blogs/machine-learning/pair-nova-2-lite-with-claude-for-cost-optimized-document-processing/",
    "Moonshot AI":"https://www.kimi.com/en/blog/kimi-k3",
    "Z.ai":"https://docs.z.ai/guides/overview/pricing",
    "MiniMax":"https://platform.minimax.io/subscribe/token-plan?tab=api-enterprise",
    "Kling AI":"https://kling.ai/quickstart/klingai-video-3-model-user-guide",
    "ByteDance":"https://docs.byteplus.com/en/docs/modelark/model-pricing?redirect=1",
    "Deepgram":"https://deepgram.com/pricing",
    "Stability AI":"https://docs.stability.ai/pricing.md",
}
IDEOGRAM_GUIDE="https://ideogram.ai/blog/ideogram-api-pricing/"

def require(ok,message):
    if not ok: raise ValueError(message)

def decimal(s,pattern=r"\$(\d+(?:\.\d+)?)"):
    m=re.fullmatch(pattern,s)
    require(m is not None,"Unrecognized amount/unit")
    return Decimal(m[1])

def rows(page,header,label):
    return [r for t in page.tables if t and t[0]==header for r in t[1:] if len(r)==len(header) and r[0]==label]

def evidence(scope,fields=None,status="review_required",**extra):
    return {"scope":scope,"fields":fields or {}, "status":status,**extra}


# Explicit vendor-controlled hosts only. No wildcard suffixes, cross-provider
# redirect, userinfo, HTTP downgrade, arbitrary ports or login credentials.
HOSTS={
    "Meta":{"github.com"},
    "Cohere":{"docs.cohere.com","cohere.com"},
    "MiniMax":{"platform.minimax.io"},
    "Stability AI":{"platform.stability.ai","stability.ai","docs.stability.ai"},
    "Alibaba Cloud":{"www.alibabacloud.com","docs.modelstudio.console.alibabacloud.com"},
    "Moonshot AI":{"www.kimi.com"},
    "ByteDance":{"docs.byteplus.com","console.byteplus.com","www.byteplus.com"},
}
def allowed_url(provider,url):
    try:
        parts=urlsplit(url)
        hosts=HOSTS.get(provider,{urlsplit(SOURCES.get(provider,IDEOGRAM_GUIDE)).hostname})
        valid=parts.scheme=="https" and parts.hostname in hosts and parts.port in (None,443) and parts.username is None and parts.password is None
        if provider=="Meta":
            valid=valid and parts.path=="/meta-llama/llama-models/blob/main/models/llama4/MODEL_CARD.md"
        return valid
    except ValueError:
        return False

class VendorRedirect(HTTPRedirectHandler):
    max_redirections=4
    max_repeats=1
    def __init__(self,provider):
        self.provider=provider
        self.chain=[]
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed_url(self.provider,newurl) or len(self.chain)>=4:
            raise ValueError("Unapproved vendor redirect host: "+str(urlsplit(newurl).hostname))
        self.chain.append(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch_vendor(provider,url):
    if not allowed_url(provider,url):
        raise ValueError("Unapproved source URL")
    redirect=VendorRedirect(provider)
    accept="text/markdown" if provider in ("Deepgram","Stability AI") else "text/html"
    with build_opener(redirect).open(Request(url,headers={"User-Agent":"SXF-Price-Verification/1.0","Accept":accept}),timeout=25) as response:
        final=response.geturl()
        if not allowed_url(provider,final) or response.headers.get_content_type()!=accept:
            raise ValueError("Unexpected source response")
        raw=response.read(8*1024*1024+1)
        if len(raw)>8*1024*1024:
            raise ValueError("Response too large")
        return raw,final,redirect.chain


ALIBABA_FALLBACK="https://docs.modelstudio.console.alibabacloud.com/en/model-studio/qwen3-8-max"
TRANSIENT_HTTP={408,429,500,502,503,504}

def transient_fetch_error(exc):
    if isinstance(exc,HTTPError):
        return exc.code in TRANSIENT_HTTP
    if isinstance(exc,URLError):
        return isinstance(exc.reason,(TimeoutError,ConnectionError))
    return isinstance(exc,(TimeoutError,ConnectionError))

def fetch_with_recovery(provider,url,fetcher=None,sleep=None):
    """Two attempts on the primary; one on an exact official mirror.
    Never retry a rejected destination, invalid content or parser error.
    """
    fetcher=fetcher or fetch_vendor
    sleep=sleep or time.sleep
    candidates=[url]
    if provider=="Alibaba Cloud" and url==SOURCES[provider]:
        candidates.extend([url,ALIBABA_FALLBACK])
    for index,candidate in enumerate(candidates):
        try:
            raw,final,chain=fetcher(provider,candidate)
            return raw,final,chain,index+1,candidate
        except Exception as exc:
            if not transient_fetch_error(exc) or index==len(candidates)-1:
                raise
            sleep(index+1)

def clean_cell(s):
    return norm(s.replace("\u200b","").replace("\ufeff",""))

def qwen_card(page):
    # All regional tables may occur on one page. Require explicit Global
    # context and retain each distinct regional rate set, never assume that
    # the cheapest table is Global or choose a region by row order.
    text=norm(" ".join(page.text))
    if "Model Calling ID (model parameter value): qwen3.8-max" in text and "Billing item" in text:
        require("Model Price" in text and "China (Beijing)" in text and "Singapore" in text,
                "Qwen regional price section missing")
        groups=[]
        for table in page.tables:
            if not table or table[0] != ["Billing item","Price (USD)","Unit"]:
                continue
            rates={}
            for label,key in (("Input","input"),("Output","output"),("Input (cache hit)","cached_input")):
                row=only([r for r in table[1:] if len(r)==3 and r[0]==label],"Ambiguous regional rate")
                require(row[2]=="Per million tokens","Qwen unit changed")
                rates[key]=decimal(row[1],r"(\d+(?:\.\d+)?)")
            if rates not in groups: groups.append(rates)
        require(bool(groups),"No complete Qwen price table")
        return {"qwen3.8-max":evidence("Regional list prices only. No promotional or Global scope inferred.",
                {"distinct_regional_rate_sets":groups},status="conditional_rates_review_required")}
    require(re.search(r"\bqwen3\.8-max\b",text,re.I) is not None and "Scope: Global" in text,"Qwen identity/Global scope not confirmed")
    header=["Billing Item","Price (USD)","Unit"]
    groups=[]
    for table in page.tables:
        if not table or table[0]!=header: continue
        rates={}
        for label,key in (("Input","input"),("Output","output"),("Input(Implicit Cache)","cached_input")):
            matches=[r for r in table[1:] if len(r)==3 and r[0]==label]
            if len(matches)!=1 or matches[0][2]!="Per 1M tokens":
                break
            rates[key]=decimal(matches[0][1],r"(\d+(?:\.\d+)?)")
        if len(rates)==3 and rates not in groups: groups.append(rates)
    require(bool(groups),"No complete Qwen regional table")
    return {"qwen3.8-max":evidence("Regional model-card USD rates per 1M tokens; region association requires review",{"distinct_regional_rate_sets":groups},status="conditional_rates_review_required")}

def kimi_card(page):
    text=norm(" ".join(page.text))
    require("Kimi K3 API pricing" in text and "1M tokens (1,000,000 tokens)" in text,"Kimi API scope missing")
    header=["Model","Unit","Input Price (Cache Hit)","Input Price (Cache Miss)","Output Price","Context Window"]
    row=only(rows(page,header,"kimi-k3"),"Kimi K3 exact row missing or duplicated")
    require(row[1]=="1M tokens","Kimi unit mismatch")
    return {"kimi-k3":evidence("Official K3 API pricing guide; cache-write/storage policy and effective date need review",{"cached_input":decimal(row[2]),"input":decimal(row[3]),"output":decimal(row[4])},status="new_observation_review_required")}

def deepgram_markdown(text):
    """Match the exact mode and PAYG column even when the vendor changes tab order."""
    section=only(re.findall(r"^#### Speech-to-text(?: \(Promo pricing\))?\s*$(.*?)(?=^#{1,4} |\Z)",text,re.M|re.S),
                 "Speech-to-text price section missing or ambiguous")
    out={}
    for mode,label,mid in (("Pre-recorded","Nova-3 Monolingual","nova-3"),
                           ("Streaming","Flux STT English","flux-general-en")):
        table=only(re.findall(r"^##### "+mode+r"\s*$(.*?)(?=^##### |\Z)",section,re.M|re.S),
                   "Missing or ambiguous speech mode")
        rows=[[norm(v) for v in line.strip("|").split("|")] for line in table.splitlines() if line.startswith("|")]
        require(rows and rows[0]==["API","Pay as you go","Growth","Enterprise"],"Unexpected speech price header")
        row=only([r for r in rows if len(r)==4 and r[0]==label],"Ambiguous speech row")
        match=re.fullmatch(r"\$(\d+(?:\.\d+)?)(?: \(was \$(\d+(?:\.\d+)?)\))? / min",row[1])
        require(match is not None,"USD per minute scope unconfirmed")
        fields={"minute":Decimal(match[1])}
        if match[2]:
            fields["previous_minute"]=Decimal(match[2])
        out[mid]=evidence(mode+" "+label+" pay-as-you-go USD per audio minute. Promotion dates require review.",
                          fields,status="conditional_rates_review_required")
    return out


def stability_markdown(text):
    require(re.search(r"^# Pricing\s*$", text, re.M), "Stability pricing heading missing")
    credit = only(re.findall(r"^> API usage is based on credits\. 1 credit = \\?\$(\d+(?:\.\d+)?)\.$", text, re.M),
                  "Credit conversion missing or ambiguous")
    tables = re.findall(r"^\| Service \| Description \| Price \(credits\) \|\s*\n((?:\|[^\n]*\|[^\S\n]*\n?)+)",
                        text, re.M)
    require(bool(tables), "Stability service price table missing")
    entries = [[norm(cell) for cell in line.strip().strip("|").split("|")]
               for table in tables for line in table.splitlines()]
    model = "Stable Image Ultra"
    matched = [row for row in entries if re.fullmatch(r"Stable Image Ultra|\[Stable Image Ultra\]\([^)]+\)", row[0])]
    if not matched:
        require(model not in text, "Stable Image Ultra appears without a recognized price")
        return {"stable-image-ultra": evidence("Official pricing table omits Stable Image Ultra; current per-image charge requires review.")}
    row = only(matched, "Stable Image Ultra row ambiguous")
    require(len(row) == 3, "Unexpected Stable Image Ultra price columns")
    value = decimal(row[2], r"(\d+(?:\.\d+)?)") * Decimal(credit)
    return {"stable-image-ultra": evidence("Hosted generation credit price; successful-image charging policy requires independent confirmation",
                                           {"image": value}, status="limited_scope_observation")}


def deepgram_rates(page):
    text=norm(" ".join(page.text))
    require(re.search(r"speech.to.text",text,re.I) and re.search(r"pay.as.you.go",text,re.I),"Speech API scope missing")
    found={}
    for table in page.tables:
        if not table: continue
        header=[x.casefold() for x in table[0]]
        if header not in (["api","pay as you go","growth","enterprise"],["model","pay as you go","growth"],["model","pay as you go"]): continue
        for row in table[1:]:
            if len(row)!=len(header): continue
            for pattern,mid in ((r"^Flux (?:STT )?English(?: i(?: .*)?)?$","flux-general-en"),(r"^Nova-3 Monolingual(?: i(?: .*)?)?$","nova-3")):
                if not re.fullmatch(pattern,row[0]): continue
                # Preserve multiple displayed numbers (e.g. promotion and
                # list rate), do not infer which is streaming/pre-recorded.
                value=norm(row[1])
                if not re.fullmatch(r"(?:\$\d+(?:\.\d+)?\s*/\s*min(?:\s+\$\d+(?:\.\d+)?\s*/\s*min)?|\$\d+(?:\.\d+)?\s+was\s+\$\d+(?:\.\d+)?\s*/\s*min)",value): continue
                amounts=[Decimal(v) for v in re.findall(r"\$(\d+(?:\.\d+)?)",value)]
                found.setdefault(mid,set()).add(tuple(amounts))
    out={}
    for mid,values in found.items():
        out[mid]=evidence("Pay-as-you-go displayed USD/minute; mode, promotion and effective date unresolved",{"observed_rate_sets":[list(v) for v in sorted(values)]},status="conditional_rates_review_required")
    require(bool(out),"No exact speech price rows")
    return out

def byteplus_card(page):
    # Source explicitly states token prices are USD per million tokens.
    # Preserve the exact model and resolution prices, but do not assume the
    # currently displayed table belongs to either video-input tab.
    text=clean_cell(" ".join(page.text))
    require("Input without video" in text and "Input with video" in text and "Video pricing is determined by both the token rate and token consumption." in text,"Video input billing scope missing")
    require(re.search(r"\b(?:USD\s*/\s*M tokens|Token prices are USD per million tokens\.)",text,re.I) is not None,"USD per million unit not established")
    values=[]
    combined=["480p and 720p","1080p","4K"]
    separated=["480p","720p","1080p","4K"]
    for raw_table in page.tables:
        table=[[clean_cell(c) for c in r] for r in raw_table]
        if len(table)<2:
            continue
        # The provider's rendered merged header can expose additional
        # hidden placeholders. Remove only those exact header placeholders;
        # never remove a price-cell placeholder or shift a data row.
        header=[x for x in table[0] if x!="[unavailable cell]"]
        sub=[x for x in table[1] if x not in ("","[unavailable cell]")]
        if sub and sub[0]=="Model":
            sub=sub[1:]
        if sub and sub[-1]=="Offline inference":
            sub=sub[:-1]
        if sub not in (combined,separated) or header!=["Model"]+["Online inference"]*len(sub)+["Offline inference"]:
            continue
        for row in table[2:]:
            if len(row)==len(header) and row[0]=="dreamina-seedance-2-0-260128":
                require(row[-1]=="Not supported","Seedance offline billing scope changed")
                rates=tuple(decimal(v) for v in row[1:-1])
                if sub==combined:
                    rates=(rates[0],*rates)
                values.append(rates)
    require(bool(values),"Exact Seedance resolution table missing")
    if all(rates[0]==rates[1] for rates in values):
        keys=("480p_720p","1080p","4K")
        values=[rates[1:] for rates in values]
    else:
        keys=("480p","720p","1080p","4K")
    return {"dreamina-seedance-2-0-260128":evidence("Exact model, displayed online USD per million tokens by resolution; video-input tab association requires review",{"resolution_rate_sets":[dict(zip(keys,v)) for v in sorted(set(values))]},status="conditional_rates_review_required")}


def minimax_observed_table(page):
    # Header and row forms from the 2026-12-01 live CI diagnostic.
    header=["Model","Input $ / M tokens","Output $ / M tokens","Prompt caching Read $ / M tokens"]
    candidates=[t for t in page.tables if t and t[0]==header and any(r and re.match(r"^MiniMax-M3\s",r[0]) for r in t[1:])]
    table=only(candidates,"MiniMax M3 rate table missing or duplicated")
    bands={}
    for band,label in (("up_to_512K","MiniMax-M3 ≤ 512k input tokens Permanent 50% off"),("over_512K","MiniMax-M3 > 512k input tokens* Permanent 50% off")):
        row=only([r for r in table[1:] if len(r)==4 and r[0]==label],"MiniMax exact context row missing or duplicated")
        rates={}
        for key,cell in zip(("input","output","cache"),row[1:]):
            m=re.fullmatch(r"\$(\d+(?:\.\d+)?)\s+\$(\d+(?:\.\d+)?)",cell)
            require(m is not None,"MiniMax USD list/discount pair missing")
            full,discount=map(Decimal,m.groups())
            require(full>0 and discount*2==full,"MiniMax displayed 50% discount inconsistent")
            rates[key+"_list"]=full
            rates[key+"_discount"]=discount
        bands[band]=rates
    return {"MiniMax-M3":evidence("Displayed context-tier USD per million tokens, list and 50% discount; priority selection and upper boundary require review",bands,status="conditional_rates_review_required")}

def cohere_policy(page):
    # The November 3 official release notes describe a new per-GPU-hour
    # policy. Do not equate it with the older per-instance pricing table.
    text=norm(" ".join(page.text))
    require("Open Models and Regional Serving in Model Vault" in text and "Model Vault is priced per GPU, per hour, for both Standard and Encrypted Vaults" in text,"Current Cohere GPU-hour policy unconfirmed")
    result={}
    for mid in ("embed-v5.0-pro","embed-v5.0-fast","parse-v5.0"):
        if re.search(r"(?<![\w.-])"+re.escape(mid)+r"(?![\w.-])",text):
            result[mid]=evidence("Official model identity and separate Vault GPU-hour policy; no per-token or per-page public rate confirmed",status="billing_policy_only")
    require(bool(result),"No exact Cohere catalog identity in release notes")
    return result

def parse(provider,page):
    text=norm(" ".join(page.text))
    out={}
    if provider=="Alibaba Cloud" and ("Billing Item" in text or "Billing item" in text):
        return qwen_card(page)
    if provider=="Moonshot AI" and "Kimi K3: Open Frontier Intelligence" in text:
        pattern=r"select\s+`?kimi-k3`?\s*\.\s+Pricing is \$(\d+(?:\.\d+)?)/MTok for cache-hit input, \$(\d+(?:\.\d+)?)/MTok for cache-miss input, and \$(\d+(?:\.\d+)?)/MTok for output\."
        v=only(re.findall(pattern,text),"Kimi launch API price sentence missing or ambiguous")
        return {"kimi-k3":evidence("Official launch announcement; current effective rate and cache-write policy require independent verification",dict(zip(("cached_input","input","output"),map(Decimal,v))),status="dated_example_only")}
    if provider=="Moonshot AI" and "Kimi K3 API pricing" in text:
        return kimi_card(page)
    if provider=="ByteDance" and "Input without video" in text:
        return byteplus_card(page)
    if provider=="Deepgram":
        return deepgram_rates(page)
    if provider=="Meta":
        for name,mid in (("Llama 4 Scout","llama-4-scout"),("Llama 4 Maverick","llama-4-maverick")):
            if name in text:
                out[mid]=evidence("Official downloadable model; not a hosted API price",status="identity_only")
    elif provider=="Z.ai":
        require("All prices are in USD." in text and "Prices per 1M tokens." in text,"USD or token unit not confirmed")
        row=only(rows(page,["Model","Input","Cached Input","Cached Input Storage","Output"],"GLM-5.3"),"GLM-5.3 exact row missing or duplicated")
        out["glm-5.3"]=evidence("Public model USD per million tokens",{"input":decimal(row[1]),"cached_input":decimal(row[2]),"output":decimal(row[4])},storage_note=row[3],status="new_observation_review_required")
    elif provider=="Cohere":
        if "Open Models and Regional Serving in Model Vault" in text:
            return cohere_policy(page)
        require("All rates are per instance." in text and "per instance, per hour." in text,"Vault billing units not confirmed")
        for label,mid in (("Embed 4","embed-v4.0"),("Rerank 4 Pro","rerank-v4.0-pro"),("Rerank 4 Fast","rerank-v4.0-fast"),("Parse 5","parse-v5.0")):
            matched=rows(page,["Model","Performance Tier","Hourly rate","Monthly rate","Annual rate"],label)
            if matched:
                require(len({r[1] for r in matched})==len(matched),"Duplicate Vault tier")
                out[mid]=evidence("Vault instance-hour, not public per-token/page/search-unit API",{"hourly_"+r[1]:decimal(r[2]) for r in matched},status="incompatible_billing_scope")
        for label,mid in (("Command A+","command-a-plus-05-2026"),("Command A Reasoning","command-a-reasoning-08-2025"),("North Mini Code","north-mini-code-1-0"),("North Small Translate","north-small-translate-1-0")):
            matched=rows(page,["Model","L Hourly rate","XL hourly rate"],label)
            if matched:
                row=only(matched,"Duplicate Vault generative row")
                out[mid]=evidence("Vault instance-hour with waitlist; not public per-token price",{"hourly_"+k:decimal(v) for k,v in zip(("L","XL"),row[1:]) if v!="—"},status="incompatible_billing_scope")
    elif provider=="Amazon":
        require("Nova 2 Lite fixed per-image pricing" in text and "For current rates" in text,"Dated example scope missing")
        header=["Component","Tokens/Page","Rate","Cost/Page"]
        i=only(rows(page,header,"Prompt tokens (estimated)"),"Prompt example ambiguous")
        o=only(rows(page,header,"Output tokens (estimated)"),"Output example ambiguous")
        out["amazon.nova-2-lite-v1:0"]=evidence("Published AWS example; not a current regional Bedrock rate card",{"input":decimal(i[2],r"\$(\d+(?:\.\d+)?)/M input"),"output":decimal(o[2],r"\$(\d+(?:\.\d+)?)/M output")},status="dated_example_only")
    elif provider=="Moonshot AI":
        require("K3 系列模型" in text and "1M = 1,000,000" in text and "5min" in text and "1h" in text,"K3 pricing policy not confirmed")
        out["kimi-k3"]=evidence("K3 token billing and separate cache-write TTL tiers; numeric/currency scope requires review",status="billing_policy_only")
    elif provider=="MiniMax":
        if any(t and t[0]==["Model","Input $ / M tokens","Output $ / M tokens","Prompt caching Read $ / M tokens"] for t in page.tables):
            return minimax_observed_table(page)
        require("Standard Priority" in text and "Input M tokens" in text and "Output M tokens" in text and "Cache read M tokens" in text,"MiniMax tier headers not confirmed")
        tiers={}
        for band,pattern in (("up_to_512K",r"Context\s*≤\s*512K"),("512K_to_1M",r"Context\s*512K\s*~\s*1M")):
            # Preserve both list and discounted values rather than choosing a
            # price or collapsing context bands into a flat token rate.
            m=re.findall(r"MiniMax-M3\s+"+pattern+r"\s+Permanent 50% off\s+"+r"\s*".join([r"\$(\d+(?:\.\d+)?)"]*6),text)
            if m:
                vals=only(m,"Ambiguous MiniMax tier")
                tiers[band]={k:Decimal(v) for k,v in zip(("input_list","input_discount","output_list","output_discount","cache_list","cache_discount"),vals)}
        require(len(tiers)==2,"MiniMax context/discount tiers incomplete")
        out["MiniMax-M3"]=evidence("Standard priority context-dependent list and discounted USD rates per million tokens",tiers,status="conditional_rates_review_required")
    elif provider=="Kling AI":
        require("Kling VIDEO 3.0 Model Pricing" in text and "charged per second" in text,"Kling billing scope missing")
        rates={}
        for name in ("3.0 Video-Native Audio","3.0 Video-No Native Audio","3.0 Video-Voice Control"):
            matched=[r for t in page.tables if t and len(t[0])==3 and t[0][1:]==["1080p","720p"] for r in t[1:] if len(r)==3 and r[0]==name]
            row=only(matched,"Kling exact credit row missing or ambiguous")
            rates[name]={res:decimal(v,r"(\d+(?:\.\d+)?) Credits/s") for res,v in zip(("1080p","720p"),row[1:])}
        out["kling-3.0"]=evidence("Video guide credits per second by audio/resolution; not USD API units",rates,status="incompatible_billing_scope")
    elif provider=="ByteDance":
        # Identical repeated cards may be responsive duplicates. Distinct
        # observations never collapse to one rate.
        matches=set()
        for t in page.tables:
            if not t or t[0]!=["Vision models","Model name","Inference"]: continue
            for r in t[1:]:
                if len(r)==3 and r[1]=="Dreamina-Seedance-2.0":
                    matches.add(tuple(re.findall(r"\$(\d+(?:\.\d+)?) USD/M tokens input without video \(480p/720p\)",r[2])))
        vals=only(list(matches),"Seedance scoped price missing or conflicting")
        value=only(list(vals),"Seedance price missing or repeated within row")
        out["dreamina-seedance-2-0-260128"]=evidence("480p/720p, no video input, USD per million metered service tokens; display-name identity requires review",{"input":Decimal(value)},status="limited_scope_observation")
    elif provider=="Alibaba Cloud":
        header=["Model ID","Deployment scope","Mode","Input tokens per request","Input price (per 1 million tokens)","Output price (per 1 million tokens) Chain of thought + answer"]
        matches=set()
        for t in page.tables:
            if not t or t[0]!=header: continue
            for r in t[1:]:
                if len(r)==6 and re.fullmatch(r"qwen3\.8-max(?: context caching discount)?",r[0]) and r[1:4]==["Global","Non-Thinking and Thinking modes","0<Token≤1M"]:
                    matches.add((decimal(r[4]),decimal(r[5])))
        if matches:
            i,o=only(list(matches),"Conflicting Alibaba Global prices")
            out["qwen3.8-max"]=evidence("Global list price, up to 1M input; cache rate not verified",{"input":i,"output":o},status="partial_fields_review_required")
        # No guesses about other model tiers or cache discount percentages.
    elif provider=="Deepgram":
        require("Speech-to-text" in text and "Pay as you go" in text,"Speech API billing scope missing")
        header=["API","Pay as you go","Growth","Enterprise"]
        for label,mid in (("Flux STT English","flux-general-en"),("Nova-3 Monolingual","nova-3")):
            matched=rows(page,header,label)
            if matched:
                row=only(matched,"Speech row ambiguous")
                out[mid]=evidence("Public Pay as you go rate; streaming/pre-recorded and promotion need independent verification",{"minute":decimal(row[1],r"\$(\d+(?:\.\d+)?) / min")},status="conditional_rates_review_required")
    elif provider=="Stability AI":
        credit=only(re.findall(r"API usage is based on credits\. 1 credit = \$(\d+(?:\.\d+)?)\.",text),"Credit conversion missing or ambiguous")
        row=only(rows(page,["Service","Description","Price (credits)"],"Stable Image Ultra"),"Stable Image Ultra row missing or ambiguous")
        value=decimal(row[2],r"(\d+(?:\.\d+)?)")*Decimal(credit)
        out["stable-image-ultra"]=evidence("Hosted generation credit price; successful-image charging policy requires independent confirmation",{"image":value},status="limited_scope_observation")
    else:
        raise ValueError("Unknown provider")
    require(bool(out),"No exact scoped observations")
    return out

def ideogram_guide(page):
    text=norm(" ".join(page.text))
    require("November 16, 2026" in text and "US dollars" in text and "Every price above is per result." in text,"Dated Ideogram API example scope not confirmed")
    header=["Request","Price in US dollars","Endpoint"]
    out={}
    for version,mid in (("3.0","ideogram-v3"),("4.0","ideogram-v4")):
        row=only(rows(page,header,"Generate an image with Ideogram "+version),"Exact dated model row missing or ambiguous")
        require(row[2]=="POST /v2/image/generate/ideogram-"+version[0],"Endpoint identity mismatch")
        rate=decimal(row[1],r"\$(\d+(?:\.\d+)?) Turbo, \$\d+(?:\.\d+)? Default, \$\d+(?:\.\d+)? Quality")
        out[mid]=evidence("Official dated Turbo per-image example; not a live rate card",{"image":rate},status="dated_example_only",source_date="2026-11-16")
    return out

def compare(catalog,provider,observed,day):
    result=[]
    for m in catalog["models"]:
        if m["provider"]!=provider: continue
        mid=m["model_id"]
        row={"model_id":mid,"status":"exact_scope_not_verified","fields":{}}
        result.append(row)
        if mid not in observed: continue
        obs=observed[mid]
        row.update(obs)
        # Keep observation fields and original billing scope. Only compare
        # like-shaped amounts as reference values, never label them confirmed.
        periods=[p for p in m["pricing"].get("standard",[]) if p["start"]<=day and (not p.get("end") or day<=p["end"])]
        if len(periods)==1:
            p=periods[0]
            row["catalog_reference"]={k:p.get("rates",{}).get(k,p.get(k)) for k in m["pricing_basis"]["dimensions"] if k in p or k in p.get("rates",{})}
        # GLM-5.3 is a single observed global token band. Keep promotional storage
        # and the raw observation separate from these three comparable dimensions.
        if provider == "Z.ai" and mid == "glm-5.3":
            snapshot = m["pricing"].get("tiered", {})
            scopes = snapshot.get("scopes", [])
            bands = scopes[0].get("tiers", []) if len(scopes)==1 and scopes[0]["scope"]=="Global" else []
            basis = m["pricing_basis"]
            if (m["pricing_status"]=="official-paid" and basis["meter"]=="tokens" and basis["quantity"]==1000000
                    and snapshot.get("source_url")==SOURCES[provider]+".md" and snapshot["verified_at"]<=day
                    and len(bands)==1 and bands[0]["min_input_tokens"]==1 and bands[0]["max_input_tokens"] is None
                    and set(obs["fields"])=={"input","cached_input","output"} and all(k in bands[0] for k in obs["fields"])):
                row["observed_fields"] = obs["fields"]
                row["fields"] = [
                    {"dimension": key, "catalog_amount": bands[0][key], "observed_usd": str(value),
                     "status": "match" if Decimal(str(bands[0][key])) == value else "difference"}
                    for key, value in obs["fields"].items()
                ]
                row["status"] = "stored_values_match" if all(f["status"]=="match" for f in row["fields"]) else "review_required"
        row["catalog_basis"]=m["pricing_basis"]
        row["catalog_status"]=m["pricing_status"]
        row["existing_rate_reviews"]=m.get("rate_reviews",[])
    return result


def bounded_diagnostics(provider,page):
    # Log public table structure only. No raw HTML, account content, tokens,
    # URL query parameters, arbitrary body text or cookie contents.
    markers={
        "Cohere":r"Embed 4|Rerank 4|Parse 5|Command A|North Mini|North Small",
        "MiniMax":r"MiniMax-M3|Input M tokens|Cache read|Standard Priority",
        "Stability AI":r"Stable Image Ultra|Price \(credits\)",
        "ByteDance":r"dreamina-seedance-2-0-260128|Online inference|480p",
        "Deepgram":r"Flux (?:STT )?English|Nova-3 Monolingual|Pay [Aa]s [Yy]ou [Gg]o",
    }
    pattern=markers.get(provider,r"(?!)")
    summary=[]
    for table in page.tables[:30]:
        if not table: continue
        summary.append({"header":[x[:100] for x in table[0][:8]],"rows":[[x[:140] for x in row[:8]] for row in table[1:] if row and re.search(pattern,row[0])][:8]})
    return summary

def browser_observe(provider,url):
    from playwright.sync_api import sync_playwright
    from verify_official_specialist_prices import RenderedPage,rendered_snapshot
    import time
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            page=browser.new_page(locale="en-US",accept_downloads=False)
            # Guard main-frame navigation before any request to a new host.
            def guard(route):
                request=route.request
                if request.is_navigation_request() and request.frame==page.main_frame and not allowed_url(provider,request.url):
                    route.abort()
                else:
                    route.continue_()
            page.route("**/*",guard)
            response=page.goto(url,wait_until="domcontentloaded",timeout=25000)
            require(response and response.ok and allowed_url(provider,page.url),"Unexpected browser source response")
            if provider=="MiniMax":
                # M3 moved into a collapsed legacy section. Never select the newer Flash model.
                legacy=page.get_by_text("Legacy Models",exact=True)
                if legacy.count() and not page.get_by_text("MiniMax-M3",exact=True).first.is_visible():
                    legacy.first.click(timeout=4000)
            end=time.monotonic()+15
            previous=None
            stable_since=None
            last_error="no stable evidence"
            last=None
            while time.monotonic()<end:
                require(allowed_url(provider,page.url),"Unexpected browser navigation")
                snap=rendered_snapshot(page)
                last=RenderedPage(snap)
                try:
                    current=parse(provider,last)
                    if current!=previous:
                        previous=current
                        stable_since=time.monotonic()
                    elif time.monotonic()-stable_since>=2:
                        return current,json.dumps(snap,ensure_ascii=False,sort_keys=True).encode(),page.url
                except ValueError as exc:
                    previous=None
                    stable_since=None
                    last_error=str(exc)
                page.wait_for_timeout(500)
            if last:
                print(provider+" public table diagnostics "+json.dumps(bounded_diagnostics(provider,last),ensure_ascii=False),flush=True)
            raise ValueError("Browser evidence unresolved: "+last_error)
        finally:
            browser.close()

def observe(catalog,provider,url,now):
    report={"provider":provider,"source":url,"observed_at":now,"state":"unavailable","publication":"evidence_only","models":compare(catalog,provider,{},now[:10]),"summary":{}}
    try:
        try:
            raw,final,chain,attempts,requested=fetch_with_recovery(provider,url)
            report["fetch_attempts"]=attempts
            report["requested_source"]=requested
            report["resolved_source"]=final
            report["redirect_chain"]=chain
            if provider=="Deepgram":
                observed=deepgram_markdown(raw.decode("utf-8"))
            elif provider=="Stability AI":
                observed=stability_markdown(raw.decode("utf-8"))
            else:
                page=Page(raw.decode("utf-8"))
                observed=ideogram_guide(page) if provider=="Ideogram" else parse(provider,page)
        except Exception as exc:
            if provider not in ("Alibaba Cloud","Cohere","MiniMax","Deepgram","ByteDance","Stability AI","Moonshot AI"):
                raise
            report["static_error"]=str(exc)[:220]
            # Do not bypass a rejected redirect. Browser navigation is also
            # bounded, but a rejected destination needs manual source review.
            if "Unapproved vendor redirect" in str(exc):
                raise
            observed,raw,final=browser_observe(provider,url)
            report["resolved_source"]=final
            report["evidence_method"]="stable_visible_browser_dom"
        report["models"]=compare(catalog,provider,observed,now[:10])
        report["source_sha256"]=hashlib.sha256(raw).hexdigest()
        report["state"]="available"
    except Exception as exc:
        report["error"]=str(exc)[:300]
    for row in report["models"]:
        s=row["status"]
        report["summary"][s]=report["summary"].get(s,0)+1
    print(json.dumps({k:report[k] for k in ("provider","state","summary","error") if k in report}),flush=True)
    return report

def main():
    catalog=json.loads((ROOT/"data/model-pricing.json").read_text())
    now=datetime.now(timezone.utc).isoformat()
    tasks=list(SOURCES.items())+[("Ideogram",IDEOGRAM_GUIDE)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        reports=list(pool.map(lambda item:observe(catalog,*item,now),tasks))
    output=Path(sys.argv[1])
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({"schema_version":"1.0","observed_at":now,"reports":reports},indent=2,default=str)+"\n")

if __name__=="__main__":
    main()
