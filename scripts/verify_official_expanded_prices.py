#!/usr/bin/env python3
"""Expanded current-rate extraction for the weekly owner review.

Reads public provider documents without inference APIs. Each result names the
existing billing contract and exact rate fields, never an effective date.
Missing/ambiguous rows are isolated per model. The review preparer is the only
writer of the canonical catalog.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, date
from decimal import Decimal
from html import unescape, escape
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from threading import BoundedSemaphore
from urllib.parse import urlsplit
from urllib.request import build_opener, Request, HTTPRedirectHandler

from verify_official_deepseek_xai_mistral_prices import Page, norm, only, deepseek, xai, mistral_browser
from verify_official_specialist_prices import runway
from verify_official_remaining_prices import deepgram_markdown

ROOT = Path(__file__).resolve().parents[1]
# Use exact public endpoints; regional cards are added from the audited list.
SOURCES = {
    "openai": ("OpenAI", "https://developers.openai.com/api/docs/pricing.md"),
    "claude": ("Anthropic", "https://platform.claude.com/docs/en/about-claude/pricing.md"),
    "google": ("Google", "https://aistudio.google.com/docs/pricing.md"),
    "googlecloud": ("Google", "https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing"),
    "mistral": ("Mistral AI", "https://docs.mistral.ai/inference/pricing"),
    "deepseek": ("DeepSeek", "https://api-docs.deepseek.com/quick_start/pricing/"),
    "xai": ("xAI", "https://docs.grok.com/developers/pricing"),
    "grok5": ("xAI", "https://docs.grok.com/developers/grok-5-beta.md"),
    "runway": ("Runway", "https://docs.dev.runwayml.com/guides/pricing/"),
    "ideogram": ("Ideogram", "https://ideogram.ai/pricing/api/"),
    "bfl": ("Black Forest Labs", "https://bfl.ai/pricing?category=flux.2"),
    "eleven": ("ElevenLabs", "https://elevenlabs.io/pricing/api"),
    "cohere50": ("Cohere", "https://docs.cohere.com/docs/deprecations"),
    "cohere51": ("Cohere", "https://docs.cohere.com/changelog/parse-v5-1"),
    "deepgram": ("Deepgram", "https://deepgram.com/pricing"),
    "zai": ("Z.ai", "https://docs.z.ai/guides/overview/pricing.md"),
    "recraft": ("Recraft", "https://www.recraft.ai/docs/api-reference/agents.md"),
    "meta": ("Meta", "https://dev.meta.ai/docs/pricing-rate-limits"),
    "kimi": ("Moonshot AI", "https://platform.kimi.ai/docs/pricing/chat"),
    "minimax": ("MiniMax", "https://platform.minimax.io/docs/pricing/overview"),
}
ALIBABA_IDS = (
    "qwen3.8-max", "qwen3.5-397b-a17b", "qwen4-max", "qwen4-35b-a3b", "qwen3.8-flash",
    "qwen3.7-plus", "qwen3.8-27b", "qwen3.6-flash", "qwen3.6-35b-a3b",
    "qwen-image-2.1-pro", "qwen3-tts-flash", "qwen3-asr-flash",
)
for mid in ALIBABA_IDS:
    SOURCES[mid] = ("Alibaba Cloud", "https://www.alibabacloud.com/help/en/model-studio/" + mid.replace(".", "-"))
TOKEN_KEYS = ("input", "output", "cached_input", "cache_write", "cache_write_12h")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def number(s, pattern=r"\$(\d+(?:\.\d+)?)"):
    m = re.fullmatch(pattern, norm(s).replace(r"\$", "$"))
    require(m is not None, "Unrecognized amount, currency or billing unit")
    return str(Decimal(m[1]))

def one_amount(text, pattern):
    return str(Decimal(only(re.findall(pattern, text), "Exact price missing or duplicated")))

def tokens(cells, keys):
    return {k: number(v) for k, v in zip(keys, cells) if v not in ("-", "—", "N/A")}

def section(text, marker, end=None):
    require(text.count(marker) == 1, "Missing or duplicate section " + marker)
    part = text.split(marker, 1)[1]
    if end:
        require(end in part, "Section boundary missing")
        part = part.split(end, 1)[0]
    return part

def markdown_rows(s):
    out = []
    for line in s.splitlines():
        line = re.sub(r"^(?:>\s*)+", "", line.strip())
        if line.startswith("|"):
            cells = [norm(c) for c in line.strip("|").split("|")]
            out.append(cells)
    return out

def exact_row(rows, label, width=None):
    return only([r for r in rows if r and r[0] == label and (width is None or len(r) == width)], "Missing/duplicate exact row: " + label)

def result(**components):
    return components

def standard(rates, meter="tokens", quantity=1_000_000, scope="Global"):
    return {"rates": rates, "meter": meter, "quantity": quantity, "scope": scope}

def band_rates(rates, minimum=1, maximum=None):
    return {"min_input_tokens": minimum, "max_input_tokens": maximum, "rates": rates}

def global_tier(bands):
    return [{"scope": "Global", "bands": bands}]

def media(rates, quantity=1_000_000, unit="tokens"):
    # Each dimension is explicit; mixed-unit components use media_entry.
    return {k: media_entry(v, quantity, unit) for k, v in rates.items()}

def media_entry(value, quantity, unit):
    return {"rate": value, "quantity": quantity, "unit": unit}

def openai(body, m, day):
    mid = m["model_id"]
    flagship = section(body, '<a id="text-tokens"></a>', '<a id="image-tokens"></a>')
    require("Prices per 1M tokens." in flagship, "Token unit missing")
    if mid.startswith(("gpt-image-", "gpt-realtime-2.")):
        marker = '<a id="image-generation"></a>' if mid.startswith("gpt-image") else '<a id="audio-tokens"></a>'
        chunk = section(body, marker)
        if mid.startswith("gpt-image"):
            chunk = chunk.split("### Grouped Pricing Table data", 2)[1]
        else:
            chunk = chunk.split("Speech and transcription", 1)[0]
        rows = markdown_rows(chunk)
        require(["Model", "Modality", "Input", "Output", "Cached input"] in rows, "Modality header missing")
        def modality(name):
            r = only([r for r in rows if len(r) == 5 and r[:2] == [mid, name]], "Exact modality rate missing")
            return tokens(r[2:], ("input", "output", "cached_input"))
        if mid.startswith("gpt-image"):
            image_rates = modality("Image")
            # Media-only contracts retain separate text and image token billing.
            # Do not relabel an image rate as a generic text price.
            if m.get("media_billing") and not m["pricing"].get("standard"):
                rates = {}
                for mode, values in (("image", image_rates), ("text", modality("Text"))):
                    for key, value in values.items():
                        rates[mode + "_" + ("cached" if key == "cached_input" else key) + "_tokens"] = value
                return result(media=media(rates))
            return result(standard=standard(image_rates, scope="Image tokens only"))
        r = modality("Text")
        other = {}
        if m.get("media_billing"):
            for mode in ("Audio", "Image"):
                for k, v in modality(mode).items():
                    other[mode.lower()+"_"+("cached" if k=="cached_input" else k)+"_tokens"] = v
        return result(standard=standard(r, scope="Text tokens only"), **({"media": media(other)} if other else {}))
    if mid in ("gpt-live-1", "gpt-live-1.2"):
        chunk = section(body, '<a id="live-session-duration"></a>', '<a id="audio-tokens"></a>')
        rows = markdown_rows(chunk)
        require(["Model", "Active audio", "Active audio and video", "Standby"] in rows and "bills sessions per second" in chunk, "Session billing scope")
        row = exact_row(rows, mid, 4)
        vals = {k:number(v, r"\$(\d+(?:\.\d+)?) / minute") for k,v in zip(("active_audio_minutes","active_audio_video_minutes","standby_audio_minutes"), row[1:]) if v != "-"}
        out = result(media=media(vals, 1, "minutes"))
        if m["pricing"].get("standard"):
            out["standard"] = standard({"minute": vals["active_audio_minutes"]}, "minutes", 1, "Active audio only")
        return out
    if m["pricing_basis"]["meter"] == "minutes":
        # Header comes after the heading; take just the first table, not a later audio token quote.
        chunk = body.split("Speech and transcription",1)[1].split("### Grouped Pricing Table data",2)[1]
        rows = markdown_rows(chunk)
        require(["Model","Use case","Audio input","Text input","Text output","Estimated cost"] in rows, "Speech unit missing")
        row = exact_row(rows, mid, 6)
        require(row[2:5] == ["-"]*3 and row[1] in ("Live translation","Live transcription","Transcription"),"Token-derived estimate is not a direct minute rate")
        return result(standard=standard({"minute":number(row[5],r"\$(\d+(?:\.\d+)?) / minute")},"minutes",1,row[1]))
    if m.get("limited_access"):
        rows = markdown_rows(body)
        require(["Category","Model","Input","Output","Cached input","30m write","12h write"] in rows, "Trusted access header missing")
        row = only([r for r in rows if len(r)==7 and r[1]==mid+" (short context)" and "Trusted Access" in r[0]], "Trusted access row missing")
        return result(standard=standard(tokens(row[2:],TOKEN_KEYS),scope="Trusted access short context"))
    text = section(flagship, "### Standard pricing data", "### Fast pricing data")
    rows = markdown_rows(text)
    header = ["Model","Short context input","Short context output","Short context cached input","Short context 30m write","Short context 12h write","Long context input","Long context output","Long context cached input","Long context 30m write","Long context 12h write"]
    require(header in rows, "Standard text header missing")
    require("up to 272,000 input tokens" in flagship and ("Long rates apply to all input and output tokens" in flagship or "Long rates apply to the entire request" in flagship), "Long-context rule not confirmed")
    # The provider publishes older flat models in a distinct 4-column
    # Standard table. Never substitute Fast/Batch or a similarly named ID.
    flat_header = ["Model", "Input", "Output", "Cached input"]
    flat_rows = [r for r in rows if len(r) == 4 and r[0] == mid]
    if flat_rows:
        require(flat_header in rows and len(flat_rows) == 1
                and not any(r[0] == mid or r[0] == mid + " (<272K context length)" for r in rows if len(r) == 11),
                "Ambiguous flat Standard rate")
        rates = tokens(flat_rows[0][1:], ("input", "output", "cached_input"))
        if m["pricing"].get("tiered"):
            return result(tiered=global_tier([band_rates(rates)]))
        return result(standard=standard(rates))
    labels = {mid}
    if mid in {"gpt-5.5", "gpt-5.5-pro", "gpt-5.4", "gpt-5.4-pro"}:
        labels.add(mid + " (<272K context length)")
    row = only([r for r in rows if len(r) == 11 and r[0] in labels], "Missing/duplicate exact Standard model row")
    short,long = tokens(row[1:6],TOKEN_KEYS),tokens(row[6:],TOKEN_KEYS)
    if m["pricing"].get("tiered"):
        return result(tiered=global_tier([band_rates(short,1,272000),band_rates(long,272001)]))
    return result(standard=standard(short),long=band_rates(long,272001))

CLAUDE_KEYS = ("input","cache_write_5m","cache_write_1h","cached_input","output")
def claude(body, m, day):
    require("All prices are in USD." in body and "**MTok:** Million tokens." in body, "Claude currency/unit missing")
    part = section(body, "## Model pricing", "## Cloud platform pricing")
    rows = markdown_rows(part)
    require(["Model","Base input tokens","5m cache writes","1h cache writes","Cache hits and refreshes","Output tokens"] in rows,"Claude Standard header missing")
    mid = m["model_id"]
    label = "Claude " + mid.removeprefix("claude-").removesuffix("-20251001").replace("-", " ",1).replace("-", ".").title()
    def band(suffix):
        target = label + suffix
        found = [r for r in rows if len(r)==6 and (r[0]==target or r[0].startswith(target+" ([limited availability]("))]
        row = only(found,"Exact Claude row missing")
        rates={}
        for k,v in zip(CLAUDE_KEYS,row[1:]):
            rates[k]=number(v,r"\$(\d+(?:\.\d+)?) / MTok(?:<sup>[123]</sup>)?")
        return rates
    if mid=="claude-haiku-5-5":
        bands=[band_rates(band(" (for prompts up to 100,000 tokens)"),1,100000),band_rates(band(" (for prompts over 100,000 tokens)"),100001)]
        require("specifying US-only inference through the `inference_geo` parameter incurs a 1.1x multiplier on all token pricing categories" in body and "On Claude Haiku 5.5, the multiplier also applies to the higher prices for prompts over 100,000 tokens" in body,"US-only tier multiplier not verified")
        us=[{**b,"rates":{k:str(Decimal(v)*Decimal("1.1")) for k,v in b["rates"].items()}} for b in bands]
        return result(tiered=[*global_tier(bands),{"scope":"US-only inference","bands":us}])
    rates=band("")
    if m["pricing"].get("tiered"):
        return result(tiered=global_tier([band_rates(rates)]))
    return result(standard=standard(rates,scope="Limited access" if m.get("limited_access") else "Global"))

def google_cells(body, mid):
    require("# Gemini Developer API pricing" in body, "Not Gemini Developer API pricing")
    sections = re.split(r"^## ",body,flags=re.M)[1:]
    candidates=[s for s in sections if "`"+mid+"`" in s.split("<table>",1)[0]]
    sec=only(candidates,"Exact Gemini section missing or ambiguous")
    prefix=sec.split("<table>",1)[0]
    require(re.search(r"\{#[-a-z0-9.]+\}",prefix.splitlines()[0]),"No model heading")
    tables=re.findall(r"^Standard\s*<table>(.*?)</table>",sec,re.M|re.S)
    if not tables:
        # Some single-scope models have just one paid table (Live, Lyria).
        tables=re.findall(r"<table>(.*?)</table>",sec,re.S)
    t=only(tables,"Unique Standard paid table missing")
    rows=[]
    for rr in re.findall(r"<tr>(.*?)</tr>",t,re.S):
        cells=[unescape(x).strip() for x in re.findall(r"<(?:th|td)>(.*?)</(?:th|td)>",rr,re.S)]
        require(len(cells)==3,"Gemini table shape changed")
        rows.append(cells)
    require(rows and rows[0][:2]==["Feature","Free Tier"],"Gemini paid table header")
    require(len({r[0] for r in rows})==len(rows),"Duplicate feature")
    return rows[0][2],{r[0]:r[2] for r in rows[1:]}

def date_amount(value, day, modality=None):
    lines=[x.strip() for x in value.splitlines() if x.strip() and not x.strip().startswith("Equivalent to")]
    # Explicit, contiguous promotion dates; select the rate on the actual run day.
    dated=[]
    for line in lines:
        match=re.fullmatch(r"\$(\d+(?:\.\d+)?)(?: \([^)]*\))? (through|starting) ([A-Za-z]+ \d{1,2}, \d{4})\.",line)
        if match:
            dated.append((match[2],datetime.strptime(match[3],"%B %d, %Y").date().isoformat(),match[1]))
    if dated:
        require(len(dated)==2 and dated[0][0]=="through" and dated[1][0]=="starting" and (date.fromisoformat(dated[1][1])-date.fromisoformat(dated[0][1])).days==1,"Ambiguous date transition")
        return dated[0][2] if day<=dated[0][1] else dated[1][2]
    if modality:
        # The first number per line is the per-token rate; per-minute or
        # per-image equivalents are explicitly separated, never used instead.
        pattern=r"^\$(\d+(?:\.\d+)?)(?: or ~?\$\d+(?:\.\d+)?/min\*?)? \("+re.escape(modality)+r"\)(?:,.*)?$"
        return one_amount("\n".join(lines),r"(?m)"+pattern)
    cleaned=[x for x in lines if "storage price" not in x and not x.startswith("Implicit caching only")]
    return number(only(cleaned,"Ambiguous flat Gemini rate"),r"\$(\d+(?:\.\d+)?)(?: \(text / image / video / audio\))?")

def google(body,m,day):
    mid=m["model_id"]
    unit,rows=google_cells(body,mid)
    if mid=="lyria-4":
        require(unit=="Paid Tier, per request in USD","Lyria billing unit")
        return result(media=media({"song_requests":number(rows["Lyria 4 (Full Song)"],r"\$(\d+(?:\.\d+)?) per song\*?")},1,"requests"))
    if mid=="lyria-3.5":
        require(unit=="Paid Tier, per request in USD","Lyria billing unit")
        return result(standard=standard({"request":number(rows["Lyria 3.5 (Full Song)"],r"\$(\d+(?:\.\d+)?) per song")},"requests",1,"Full song"))
    if mid=="gemini-live-duplex-1":
        require(unit=="Paid Tier, in USD","Duplex billing unit")
        vals={}
        for key,label in (("active_audio_minutes","Session time: audio"),("active_audio_video_minutes","Session time: audio + video (1 FPS)"),("standby_audio_minutes","Session time: standby")):
            vals[key]=media_entry(number(rows[label],r"\$(\d+(?:\.\d+)?) per minute(?:, billed per second)?(?: \([^\n]*\))?\*?"),1,"minutes")
        for key,label in (("thinking_input","Thinking input (text)"),("thinking_output","Thinking output (including thoughts and function calls)"),("thinking_cached_input","Context caching (thinking input)")):
            vals[key]=media_entry(number(rows[label],r"\$(\d+(?:\.\d+)?) per 1M tokens(?: \([^)]*\))?"),1000000,"tokens")
        return result(media=vals)
    require(unit=="Paid Tier, per 1M tokens in USD","Gemini token unit")
    ip=rows.get("Input price",rows.get("Text input price"))
    op=rows.get("Output price (including thinking tokens)",rows.get("Output price"))
    cp=rows.get("Context caching price")
    if mid in ("gemini-3.1-flash-lite","gemini-3-flash-preview","gemini-2.5-flash-lite"):
        ip=rows.get("Input price",rows.get("Input price (text, image, video)"))
        vals={"input":date_amount(ip,day,"text / image / video"),"output":date_amount(op,day),"cached_input":date_amount(cp,day,"text / image / video")}
        extra=media({"audio_input":date_amount(ip,day,"audio"),"audio_cached_input":date_amount(cp,day,"audio")})
        extra["cache_storage"]=media_entry(one_amount(cp,r"(?m)^\$(\d+(?:\.\d+)?) / 1,000,000 tokens per hour \(storage price\)\s*$"),1000000,"token-hours")
        return result(tiered=global_tier([band_rates(vals)]),media=extra)
    if mid in ("genie-4","gemini-omni-1.2-flash"):
        modal="text / reference image" if mid=="genie-4" else "text / image / video"
        video="video, audio included" if mid=="genie-4" else "video"
        i=date_amount(ip,day,modal)
        v=one_amount(op,r"(?m)^\$(\d+(?:\.\d+)?) \("+re.escape(video)+r"\)\*?\s*$")
        return result(media=media({"multimodal_input":i,"text_output":date_amount(op,day,"text"),"video_output":v}))
    if mid=="gemini-3.1-pro-preview":
        bands=[{},{}]
        for k,cell in (("input",ip),("output",op),("cached_input",cp)):
            for idx,operator in enumerate(("<=",">")):
                bands[idx][k]=one_amount(cell,r"(?m)^\$(\d+(?:\.\d+)?), prompts "+re.escape(operator)+r" 200k(?: tokens)?\s*$")
        return result(tiered=global_tier([band_rates(bands[0],1,200000),band_rates(bands[1],200001)]))
    if mid in ("gemini-live-1","gemini-4-live","gemini-3.8-live","gemini-3.8-live-extended-thinking"):
        r={"text_input":date_amount(ip,day,"text"),"audio_input":date_amount(ip,day,"audio"),"text_output":date_amount(op,day,"text"),"audio_output":date_amount(op,day,"audio")}
        visual_pattern=r"(?m)^\$(\d+(?:\.\d+)?)(?: or ~?\$\d+(?:\.\d+)?/min)? \(image/video(?: at 1 FPS)?\)\s*$"
        r["image_video_input" if mid=="gemini-4-live" else "visual_input"]=one_amount(ip,visual_pattern)
        if mid=="gemini-live-1":
            for k,modal in (("text_cached_input","text"),("audio_cached_input","audio"),("visual_cached_input","image/video")):
                r[k]=date_amount(cp,day,modal)
        if m["pricing"].get("standard"):
            out={"standard":standard({"input":r.pop("text_input"),"output":r.pop("text_output")},scope="Text tokens only")}
        else:
            out={}
        return {**out,"media":media(r)}
    if mid in ("gemini-4-live-translate","gemini-transcribe-1","gemini-transcribe-live-1","gemini-3.5-transcribe"):
        r={"audio_input":date_amount(ip,day,"audio"),"audio_output" if mid=="gemini-4-live-translate" else "text_output":date_amount(op,day,"audio" if mid=="gemini-4-live-translate" else "text")}
        if m["pricing"].get("standard"):
            return result(standard=standard({"input":r["audio_input"],"output":r["text_output"]},scope="Transcription tokens"),media=media({"transcription_input":r["audio_input"],"transcription_output":r["text_output"]}))
        return result(media=media(r))
    if mid in ("gemini-nano-banana-3","gemini-nano-banana-2.1","gemini-3-pro-image","gemini-3.1-flash-image","gemini-3.1-flash-lite-image"):
        i=one_amount(ip,r"(?m)^\$(\d+(?:\.\d+)?) \(text/image(?:/video)?\)(?:,)?\s*$")
        r={"image_output":date_amount(op,day,"images"), "text_thinking_output" if mid=="gemini-nano-banana-3" else "text_output":date_amount(op,day,"text and thinking")}
        if m["pricing"].get("standard"):
            return result(standard=standard({"input":i,"output":r["image_output"]},scope="Image generation tokens"),media=media(r))
        return result(media=media({"text_image_video_input":i,**r}))
    if mid=="gemini-embedding-2":
        dims={"image_embedding":"Image input price","audio_embedding":"Audio input price","video_embedding":"Video input price"}
        return result(standard=standard({"input":date_amount(ip,day)},scope="Text embedding"),media=media({k:number(rows[v],r"\$(\d+(?:\.\d+)?) \([^)]*\)") for k,v in dims.items()}))
    if mid in ("gemini-3.8-flash-tts","gemini-3.8-flash-lite-tts"):
        return result(standard=standard({"input":date_amount(ip,day,"text"),"output":date_amount(op,day,"audio")},scope="Text input / audio output"))
    r={"input":date_amount(ip,day)}
    if op: r["output"]=date_amount(op,day)
    if cp: r["cached_input"]=date_amount(cp,day)
    if m["pricing"].get("tiered"):
        return result(tiered=global_tier([band_rates(r)]))
    return result(standard=standard(r))

def specialists(key,body,m,day):
    mid=m["model_id"]
    basis=m["pricing_basis"]
    if key=="runway":
        if mid in ("gen4_turbo","aleph2"):
            page=Page(body);text=norm(" ".join(page.text))
            unit=only(re.findall(r"Credits can be purchased for \$(\d+(?:\.\d+)?) per credit in the developer portal for a project\.",text),"Runway credit conversion missing")
            require("Video Generation Pricing" in text,"Runway video pricing section missing")
            table=only([t for t in page.tables if t and t[0]==["Model","Pricing"] and any(r and r[0]=="gen4.5" for r in t[1:])],"Runway exact table missing")
            row=exact_row(table,mid,2)
            if mid=="aleph2":
                match=re.fullmatch(r"(\d+(?:\.\d+)?) credits per second \((\d+(?:\.\d+)?) credit minimum per generation\)",row[1])
                require(match and Decimal(match[2])==Decimal(match[1])*2,"Aleph minimum billing changed")
                rate=match[1]
            else:rate=number(row[1],r"(\d+(?:\.\d+)?) credits per second")
            return result(media=media({"generated_video_seconds":str(Decimal(rate)*Decimal(unit))},1,"seconds"))
        ob=runway(Page(body))[mid]
        return result(standard=standard({"minute":str(ob["amount"])},"minutes",1,"Hosted video generation"))
    if key=="bfl":
        text=norm(" ".join(Page(body).text))
        if mid in ("flux-3.1-image","flux-3-image","flux-3-image-klein"):
            if mid=="flux-3.1-image":
                part=section(text,"FLUX 3.1 Image Price per Image","Try now")
                rates={}
                for mode in ("Fast","Quality"):
                    pat=re.escape("FLUX 3.1 Image "+mode)+r"(?: \d+% off until \d+ [A-Za-z]+)?"
                    for res in ("1K","1.5K","2K","2.5K","3.5K","4K"):
                        pat+=r" "+re.escape(res)+r" \$(\d+(?:\.\d+)?)(?: \$\d+(?:\.\d+)?)? /img"
                    matches=only(re.findall(pat,part),"Exact FLUX 3.1 list-price tiers missing")
                    rates.update({mode.lower()+"_"+r.lower().replace(".","_"):v for r,v in zip(("1K","1.5K","2K","2.5K","3.5K","4K"),matches)})
            else:
                part=section(text,"FLUX 3 Image Price per Image","Try now")
                label="FLUX 3 Image Klein" if mid.endswith("klein") else "FLUX 3 Image"
                sizes=("768 × 768","1K","1.5K","2K","4K")
                pat=re.escape(label)+"".join(r" "+re.escape(res)+r" \$(\d+(?:\.\d+)?) /img" for res in sizes)
                matches=only(re.findall(pat,part),"Exact FLUX image resolution tiers missing")
                rates={k:v for k,v in zip(("resolution_768","resolution_1k","resolution_1_5k","resolution_2k","resolution_4k"),matches)}
            return result(media=media(rates,1,"images"))
        require("FLUX.2 Price per Megapixel" in text,"BFL per-MP heading missing")
        label={"flux-2-max":"FLUX.2 [max]","flux-2-pro":"FLUX.2 [pro]","flux-2-klein-9b":"FLUX.2 [klein] 9B"}[mid]
        row=only(re.findall(re.escape(label)+r" 1st MP \$(\d+(?:\.\d+)?) Add'l MP \$(\d+(?:\.\d+)?) Ref img \$(\d+(?:\.\d+)?)\s*/MP",text),"Exact first/additional/reference MP charges missing")
        return result(standard=standard({"image":row[0]},"images",1,"First output megapixel only"))
    if key=="eleven":
        text=norm(re.sub(r"\[([^]]+)\]\([^)]+\)",r"\1",body))
        require("ElevenAPI" in text and "per 1,000 characters" in text,"API pricing missing")
        if mid in ("eleven_v3","eleven_multilingual_v2","eleven_flash_v2_5"):
            match=only(re.findall(r"The Text to Speech API costs \$(\d+(?:\.\d+)?) per 1,000 characters on Eleven v4, v3, and Multilingual v2, and \$(\d+(?:\.\d+)?) on Eleven v4 Turbo, v3 Conversational, and Flash and Turbo models\.",text),"Exact ElevenLabs TTS API rate missing")
            require("40,000 for Flash and Turbo v2.5" in text,"Flash v2.5 identity missing")
            return result(media=media({"input_characters":match[mid=="eleven_flash_v2_5"]},1000,"characters"))
        if mid in ("eleven_v4","eleven_v4_turbo"):
            match=only(re.findall(r"The Text to Speech API costs \$(\d+(?:\.\d+)?) per 1,000 characters on Eleven v4, v3, and Multilingual v2, and \$(\d+(?:\.\d+)?) on Eleven v4 Turbo,",text),"TTS API rate missing")
            return result(standard=standard({"character":match[mid.endswith("turbo")]},"characters",1000,"Public API list price"))
        match=only(re.findall(r"Batch transcription with Scribe v3, Scribe v2 or Scribe v2 Medical costs \$(\d+(?:\.\d+)?) per hour\. Realtime with Scribe v3 Live or Scribe v2 Realtime costs \$(\d+(?:\.\d+)?) per hour\.",text),"Scribe API rate missing")
        # Scribe v3 Live is a realtime endpoint despite its distinct suffix.
        mode = {"scribe_v2": 0, "scribe_v3": 0, "scribe_v2_medical": 0,
                "scribe_v2_realtime": 1, "scribe_v3_live": 1}.get(mid)
        require(mode is not None, "Unknown Scribe billing identity")
        require("Billing is per second with no minimum." in text, "Scribe billing unit changed")
        value = match[mode]
        out = result(media=media({m["media_billing"]["dimensions"][0]["id"]: value}, 60, "audio minutes"))
        if m["pricing"].get("standard"):
            out["standard"] = standard({"minute": value}, "minutes", 60, "Realtime" if mode else "Batch")
        return out
    if key=="ideogram":
        # Markdown summary only shows lowest starting prices. Exact mode and
        # endpoint must be present in rendered rows (HTML detail table).
        ver="4" if mid=="ideogram-v4" else "3"
        from html.parser import HTMLParser
        class Text(HTMLParser):
            def __init__(self):super().__init__();self.parts=[]
            def handle_data(self,data):self.parts.append(data)
        parser=Text();parser.feed(body)
        text=norm(" ".join(parser.parts))
        require("API pricing in US dollars" in text and "per generated image" in text,"API per-image scope missing")
        value=one_amount(text,r"Ideogram "+ver+r"\.0 Turbo\s*/v2/image/generate/ideogram-"+ver+r"\s+US \$(\d+(?:\.\d+)?)")
        return result(standard=standard({"image":value},"images",1,"Turbo generation only"))
    if key=="deepgram":
        ob=deepgram_markdown(body)[mid]
        return result(standard=standard({"minute":str(ob["fields"]["minute"])},"minutes",1,"Monolingual prerecorded PAYG" if mid=="nova-3" else "English streaming PAYG"))
    if key=="cohere50":
        row=only([r for r in markdown_rows(body) if len(r)==4 and r[1]=="`parse-v5.0`"],"Parse 5.0 exact row missing")
        require(day<datetime.strptime(row[0],"%B %d, %Y").date().isoformat(),"Parse 5.0 deprecated")
        return result(media=media({"billed_pages":number(row[2],r"\$(\d+(?:\.\d+)?) / 1K pages")},1000,"pages"))
    if key=="cohere51":
        require("`parse-v5.1`" in body and "# Announcing Cohere Parse 5.1" in body,"Exact Cohere version missing")
        value=one_amount(body,r"\* \*\*Cohere API\*\*: \\?\$(\d+(?:\.\d+)?) per 1,000 pages")
        corroborates=one_amount(body,r"Parse 5\.1 costs \\?\$(\d+(?:\.\d+)?) per 1,000 pages on the Cohere API")
        require(Decimal(value)==Decimal(corroborates),"Conflicting Parse evidence")
        return result(standard=standard({"page":str(Decimal(value)/1000)},"pages",1,"Cohere API"))
    if key=="zai":
        require("All prices are in USD." in body and "Prices per 1M tokens." in body,"Z.ai token units")
        if mid=="glm-image":
            part=section(body.split("> [accordion] Other Pricing",1)[0],"### Image Generation Models","### Agents")
            require("Prices per image." in part,"Z.ai image units missing")
            rows=markdown_rows(part)
            require(["Model","Price"] in rows,"Z.ai image pricing header missing")
            return result(media=media({"generated_images":number(exact_row(rows,"GLM-Image",2)[1])},1,"images"))
        if mid in ("glm-5.2","glm-5.1","glm-5","glm-4.7"):
            part=section(body,"### Latest Models","### Built-in Tools").split("### Text Models",1)[1]
            require("Prices per 1M tokens." in part,"Z.ai text token units missing")
            rows=markdown_rows(part)
        else:rows=markdown_rows(section(body,"### Latest Models","### Text Models"))
        require(["Model","Input","Cached Input","Cached Input Storage","Output"] in rows,"Z.ai header changed")
        label = {"glm-5.3-flash": "GLM-5.3-Flash", "glm-5.3-flashx": "GLM-5.3-FlashX"}.get(mid, mid.upper())
        row=exact_row(rows,label,5)
        return result(tiered=global_tier([band_rates(tokens([row[1],row[4],row[2]],("input","output","cached_input")))]))
    if key=="recraft":
        require(mid in ("recraftv4_1_flash_v2","recraftv4_1","recraftv4_1_pro"), "Unknown Recraft billing identity")
        part=section(body,"## Models","## ")
        require("price per image" in part and "POST /v1/images/generations" in part,"Recraft billing scope missing")
        rows=markdown_rows(part)
        require(["`model`","Output","Price","Prompt limit"] in rows,"Recraft price table missing")
        label={"recraftv4_1_flash_v2":"`recraftv4_1_flash_v2` (alias `recraftv4_1_flash_v2_raster`)","recraftv4_1":"`recraftv4_1` (default)","recraftv4_1_pro":"`recraftv4_1_pro`"}[mid]
        row=exact_row(rows,label,4)
        return result(media=media({"generated_images":number(row[2],r"(\d+(?:\.\d+)?) USD")},1,"images"))
    if key=="meta":
        page=Page(body)
        text=norm(" ".join(page.text))
        if mid in ("muse-image-2.0","muse-image-1.0"):
            table=only([t for t in page.tables if t and t[0]==["Model","Usage","Price"] and any(r[0]==mid for r in t[1:])],"Exact Meta image table missing")
            row=exact_row(table,mid,3)
            require(row[1]=="Generated image","Meta image unit missing")
            return result(media=media({"generated_images":number(row[2],r"\$(\d+(?:\.\d+)?) per image")},1,"images"))
        if mid in ("muse-wonder-1.0","muse-spark-1.3"):
            identity={"muse-wonder-1.0":r"Muse Wonder Model: muse-wonder-1\.0 \.","muse-spark-1.3":r"Muse Spark Models: muse-spark-1\.3 , muse-spark-1\.2 , and muse-spark-1\.1 , in Standard mode\."}[mid]
            match=only(re.findall(identity+r" Usage Standard mode \(per 1M tokens\) Cached input (\$[\d.]+) Input (\$[\d.]+) Output (\$[\d.]+)",text),"Exact Meta model Standard rates missing")
            return result(tiered=global_tier([band_rates(tokens(match,("cached_input","input","output")))]))
        if mid=="muse-ember-1.0":
            require("Muse Ember 1.0 ( muse-ember-1.0 ) has two price tiers" in text and "more than 200K input tokens at higher long-context rates" in text,"Meta Ember tier identity missing")
            table=only([t for t in page.tables if t and t[0]==["Usage","Up to 200K input tokens (per 1M tokens)","Over 200K input tokens (per 1M tokens)"]],"Meta Ember tier table missing")
            keys={"Cached input":"cached_input","Input":"input","Output":"output"}
            require(len(table)==4 and {r[0] for r in table[1:]}==set(keys),"Meta Ember rate dimensions changed")
            return result(tiered=global_tier([band_rates({keys[r[0]]:number(r[1]) for r in table[1:]},1,200000),band_rates({keys[r[0]]:number(r[2]) for r in table[1:]},200001)]))
        require(mid=="muse-ember-1.1", "Unknown Meta billing identity")
        require("Muse Ember 1.1 has no long-context rates" in text, "Meta flat rate scope missing")
        match=only(re.findall(r"Muse Ember 1\.1 \( muse-ember-1\.1 \) rates: Usage Standard mode \(per 1M tokens\) Cached input (\$[\d.]+) Input (\$[\d.]+) Output (\$[\d.]+)",text),"Exact Meta Standard table missing or ambiguous")
        return result(tiered=global_tier([band_rates(tokens(match,("cached_input","input","output")))]))
    if key=="kimi":
        require(mid=="kimi-k3.1-pro", "Unknown Kimi billing identity")
        page=Page(body)
        text=norm(" ".join(page.text))
        require("1 MTok = 1,000,000 tokens" in text and "pay-as-you-go" in text, "Kimi API currency/unit scope missing")
        # Mintlify serves the published pricing table as a serialized MDX
        # component, without populated HTML table cells. Read only the exact
        # public K3 table payload, never execute page JavaScript.
        tables=re.findall(r"columns:\[(\{title:`Model`.*?\})\],rows:\[(.*?)\]\}\)",body,re.S)
        matches=[]
        for header,rows in tables:
            if re.findall(r"(?:title|children):`([^`]+)`",header)!=["Model","Input","Output","Cached Input","5m writes","1h writes"]:continue
            pattern=r"\[_jsx\(_components\.a,\{href:`[^`]+`,children:`"+re.escape(mid)+r"`\}\),"+",".join([r"`(\$[\d.]+ / MTok)`"]*5)+r"\]"
            matches.extend(re.findall(pattern,rows))
        row=only(matches,"Kimi exact K3 Standard pricing row missing or duplicated")
        rates={k:number(v,r"\$(\d+(?:\.\d+)?) / MTok") for k,v in zip(("input","output","cached_input","cache_write_5m","cache_write_1h"),row)}
        return result(tiered=global_tier([band_rates(rates)]))
    if key=="minimax":
        if mid in ("MiniMax-M4","MiniMax-M3.1-Flash"):
            part=section(section(body,"## LLM","## Video"),"### Official Models","### Third-Party Models")
            rows=markdown_rows(part)
            require(["**Model**","**Input** \\$ / M tokens","**Output** \\$ / M tokens","**Prompt caching Read** \\$ / M tokens"] in rows,"MiniMax M4 unit header missing")
            row=exact_row(rows,"**"+mid+"**",4)
            return result(tiered=global_tier([band_rates(tokens(row[1:],("input","output","cached_input")))]))
        require(mid=="MiniMax-M3", "Unknown MiniMax billing identity")
        sec=section(section(body,"## LLM","## Video"),"> [accordion] Legacy Models")
        part=sec.split("> > [tab] Priority",1)[0]
        require("> > [tab] Standard" in part,"MiniMax Standard tier missing")
        rows=markdown_rows(part)
        bands=[]
        for i,label in enumerate(("**MiniMax-M3** ≤ 512k input tokens Permanent 50% off","**MiniMax-M3** > 512k input tokens\\* Permanent 50% off")):
            row=exact_row(rows,label,4)
            r={}
            for k,v in zip(("input","output","cached_input"),row[1:]):
                match=re.fullmatch(r"~~\\?\$(\d+(?:\.\d+)?)~~ \\?\$(\d+(?:\.\d+)?)",v)
                require(match and Decimal(match[1])==2*Decimal(match[2]),"MiniMax price/discount ambiguous")
                r[k]=match[2]
            bands.append(band_rates(r,1 if i==0 else 512001,512000 if i==0 else None))
        # Source uses 512k and confirms input-token pricing; don't infer an
        # overall context ceiling from the open final price band.
        return result(tiered=global_tier(bands))
    raise ValueError("No matching source parser")

REGIONS={"China (Beijing)":"China (Beijing)","Singapore":"Singapore","Germany (Frankfurt)":"Germany (Frankfurt)",
         "US (Virginia)":"US (Virginia)","United States (Virginia)":"US (Virginia)",
         "Japan (Tokyo)":"Japan (Tokyo)","Hong Kong (China)":"Hong Kong (China)"}

def alibaba(body,m,day):
    # Associate each rate table with the explicit region and deployment
    # scope in its immediately preceding section. Never use row order or
    # copy one region's rates to another. Accept both official card formats.
    from html.parser import HTMLParser
    class Parts(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.sections=[]; self.text=[]; self.table=None; self.level=0
        def handle_starttag(self,tag,attrs):
            if tag=="table":
                if self.level==0:
                    self.table=["<table>"]
                    self.sections.append(("text",norm(" ".join(self.text))))
                    self.text=[]
                self.level+=1
            if self.level and tag!="table":
                self.table.append(self.get_starttag_text())
        def handle_endtag(self,tag):
            if self.level:
                self.table.append("</"+tag+">")
                if tag=="table":
                    self.level-=1
                    if not self.level:
                        self.sections.append(("table","".join(self.table)))
        def handle_data(self,data):
            if self.level:self.table.append(escape(data))
            else:self.text.append(data)
    p=Parts();p.feed(re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", "", body, flags=re.I|re.S))
    text=norm(" ".join(Page(body).text))
    mid=m["model_id"]
    require(re.search(r"(?<![\w.-])"+re.escape(mid)+r"(?![\w.-])",text) and (re.search(r"\b(?:Model Price|Model Pricing|Pricing)\b",text,re.I) is not None),"Exact Alibaba card and pricing section missing")
    region=scope=None
    observed={}
    bounds=None
    names={"Input":"input","Output":"output","Input (cache hit)":"cached_input","Input(Implicit Cache)":"cached_input","Explicit cache creation":"explicit_cache_creation","Explicit cache creation (5m)":"cache_write_5m","Explicit cache creation (1h)":"cache_write_1h","Explicit Cache Creation":"explicit_cache_creation","Explicit cache hit":"explicit_cache_read","Explicit Cache Read":"explicit_cache_read","Speech synthesis":"character","Audio Duration":"second","Image generation":"image","Image Generation":"image","Image":"image"}
    for kind,part in p.sections:
        if kind=="text":
            # Use last occurrence, before this table. Heading transitions may
            # include earlier capability or rate limit tables; only rate headers match.
            hits=[(mt.start(),REGIONS[r]) for r in REGIONS for mt in re.finditer(re.escape(r),part)]
            if hits:
                region=max(hits)[1]
                if region=="China (Beijing)":scope="China"
            scopes=re.findall(r"(?:Deployment scope|Scope)\s*:\s*(Global|International|China|United States|Virginia|EU|Hong Kong|US)(?![\w\s]*/)",part,re.I)
            if scopes: scope=scopes[-1].replace("United States","US")
            bounds=None
            # Explicit token-band wording (actual card uses 0 < ... <= 128K).
            def count(s):
                s=s.strip().lower(); multiplier=1000 if s.endswith("k") else 1000000 if s.endswith("m") else 1
                return int(Decimal(s.rstrip("km").strip())*multiplier)
            ranges=re.findall(r"(?:(\d+(?:\.\d+)?\s*[km]?)\s*<\s*)?input\s*(?:<=|≤)\s*(\d+(?:\.\d+)?\s*[km]?)",part,re.I)
            if ranges:
                a,b=ranges[-1];bounds=(count(a)+1 if a else 1,count(b))
            continue
        tables=Page(part).tables
        if not tables:continue
        table=tables[0]
        if not table:continue
        header=[x.lower() for x in table[0]]
        # Qwen4 uses a separate exact token-band table, including an explicit
        # row-level deployment scope and a version-specific model ID.
        if mid=="qwen4-max" and region and header[0]=="model id" and "input tokens per request" in header:
            try:
                i=header.index("input tokens per request")
                require(header[i+1]=="input unit price (per million tokens)" and header[i+2].startswith("output unit price (per million tokens)"),"Qwen4 token units missing")
                require(header[i-1]=="pattern" and (i==2 or i==3 and header[1]=="service deployment scope"),"Qwen4 price header mismatch")
                for row in table[1:]:
                    if len(row)<=i+2 or not re.fullmatch(r"qwen4-max(?: Cache unit price \(per million tokens\))?",row[0]):continue
                    sc=row[1] if i==3 else "China" if region=="China (Beijing)" else None
                    if not sc or row[i-1]!="Non-thinking and thinking modes":continue
                    band=re.fullmatch(r"(\d+)<Token(?:≤|<=)(\d+(?:\.\d+)?[kKmM]?)",row[i].replace(" ",""))
                    if not band:continue
                    limits=(count(band[1])+1,count(band[2]))
                    rates={"input":number(row[i+1]),"output":number(row[i+2])}
                    observed.setdefault((sc,region),[]).append((limits,rates))
            except (ValueError,IndexError):pass
            continue
        if header!=["billing item","price (usd)","unit"]:continue
        if not (region and scope):continue
        rates={}
        for row in table[1:]:
            if len(row)!=3 or row[0] not in names:continue
            k=names[row[0]];unit=row[2].lower().replace(",","")
            expected={"character":{"per 10000 characters"},"second":{"per second"},"image":{"per image"}}.get(k,{"per 1m tokens","per million tokens"})
            require(unit in expected and k not in rates,"Alibaba billing unit or duplicate dimension")
            rates[k]=number(row[1],r"(\d+(?:\.\d+)?)")
        if mid=="qwen4-35b-a3b" and rates:
            require(set(rates)=={"input","output","cached_input","cache_write_5m","cache_write_1h","explicit_cache_read"} and Decimal(rates["cached_input"])==Decimal(rates["explicit_cache_read"]),"Qwen4 cache contract changed")
        if rates: observed.setdefault((scope,region),[]).append((bounds,rates))
    require(observed,"No scoped Alibaba tables")
    out={}
    pricing=m["pricing"]
    def collect(scope,regions,bands):
        values=[]
        for b in bands:
            old_rates=b.get("rates",{k:v for k,v in b.items() if k not in ("min_input_tokens","max_input_tokens")})
            coords=(b.get("min_input_tokens"),b.get("max_input_tokens"))
            for region in regions:
                found=observed.get((scope,region),[])
                matching=[r for limits,r in found if limits==coords or len(bands)==1 and limits is None]
                unique=[]
                for r in matching:
                    require(set(old_rates)<=set(r),"Incomplete rate dimensions")
                    comparable={k:r[k] for k in old_rates}
                    if comparable not in unique:unique.append(comparable)
                r=only(unique,"Missing or conflicting exact Alibaba endpoint/band "+scope+"/"+region)
                values.append(r)
            subset=values[-len(regions):]
            require(all(r==subset[0] for r in subset),"Endpoint groups now differ; need split")
        return [values[i*len(regions)] for i in range(len(bands))]
    if "regional" in pricing:
        contracts=[]
        for c in pricing["regional"]["contracts"]:
            bands=c.get("bands")
            if bands:
                rs=collect(c["scope"],c["regions"],bands)
                contracts.append({"scope":c["scope"],"regions":c["regions"],"bands":[band_rates(r,b["min_input_tokens"],b["max_input_tokens"]) for b,r in zip(bands,rs)]})
            else:
                rs=collect(c["scope"],c["regions"],[{"rates":c["rates"]}])
                contracts.append({"scope":c["scope"],"regions":c["regions"],"rates":rs[0]})
        out["regional"]=contracts
        if pricing.get("standard"):
            global_rates=only([c["bands"][0]["rates"] if "bands" in c else c["rates"] for c in contracts if c["scope"]=="Global"],"Missing Global Standard rates")
            out["standard"]=standard(global_rates)
    if "tiered" in pricing and "regional" not in pricing:
        scopes=[]
        for s in pricing["tiered"]["scopes"]:
            rs=collect(s["scope"],s["regions"],s["tiers"])
            scopes.append({"scope":s["scope"],"bands":[band_rates(r,b["min_input_tokens"],b["max_input_tokens"]) for b,r in zip(s["tiers"],rs)]})
        out["tiered"]=scopes
    return out

def googlecloud(body,m,day):
    require(m["model_id"]=="gemini-3.8-flash-cyber","Wrong Google Cloud model")
    # Google Cloud has a separate deployment and promotional contract. No
    # use of Gemini Developer API rates for the cyber model.
    page=Page(body)
    candidates=[]
    for t in page.tables:
        if not t or t[0]!=["Model","Token Type","Model Price /1M tokens (USD)","CodeMender Price /1M tokens (USD)"]:continue
        vals={}
        for r in t[1:]:
            if len(r)==4 and "Gemini 3.8 Flash Cyber" in r[0]:
                k={"Input":"input","Cache tokens":"cached_input","Output":"output"}.get(r[1])
                if k: vals[k]=number(r[2])
        if set(vals)=={"input","cached_input","output"}:candidates.append(vals)
    # This is explicitly the CodeMender table and may include a time-bound
    # promotion. Preserve that evidence without equating it to a different API.
    require(False,"Google Cloud CodeMender promotion is not a verified current direct endpoint contract")

def grok5(body, m):
    """The beta guide explicitly labels list vs temporary prices and the full-request band."""
    require(m["model_id"] == "grok-5-beta", "Wrong Grok beta identity")
    rows = markdown_rows(body)
    exact_row(rows, "Model name", 2)
    require(exact_row(rows, "Model name", 2)[1] == "`grok-5-beta`"
            and "https://api.grok.com/v1" in body
            and "Long-context rates apply to all tokens in a request once its prompt reaches 256k tokens." in body,
            "Grok 5 identity, Global API or threshold policy missing")
    require(rows.count(["Prompt tokens", "Input", "Cached input", "Output"]) == 1,
            "Grok 5 billing header missing or ambiguous")
    cells = [exact_row(rows, label, 4)[1:] for label in ("< 256k", "≥ 256k")]
    list_rows, promotion_rows = [], []
    promo = re.search(r"Promotional pricing: (\d+(?:\.\d+)?)% off list price during the beta; discounted rates shown\.", body)
    for row in cells:
        listed, discounted = {}, {}
        for dimension, cell in zip(("input", "cached_input", "output"), row):
            if promo:
                match = re.fullmatch(r"\$(\d+(?:\.\d+)?) \(list price \$(\d+(?:\.\d+)?)\) / 1M", cell)
                require(match, "Missing explicit list and beta token rates")
                beta, price = map(Decimal, match.groups())
                require(beta == price * (1 - Decimal(promo[1]) / 100), "Inconsistent beta discount")
                listed[dimension], discounted[dimension] = str(price), str(beta)
            else:
                match = re.fullmatch(r"\$(\d+(?:\.\d+)?) / 1M", cell)
                require(match and "beta price" not in body.lower() and "discounted rates" not in body.lower(),
                        "Ambiguous non-promotional Grok 5 rates")
                listed[dimension] = match[1]
        list_rows.append(listed)
        promotion_rows.append(discounted)
    contracts = result(standard=standard(list_rows[0]), long=band_rates(list_rows[1], 256000))
    # Retain promotion in the run artifact, never confuse it with the list rate.
    if promo:
        contracts["beta_promotion_evidence"] = {"discount_percent": promo[1],
                                                "short": promotion_rows[0], "long": promotion_rows[1]}
    return contracts


def parse(key,body,m,day,verified_mistral=None):
    if key=="grok5":return grok5(body,m)
    if key=="openai":return openai(body,m,day)
    if key=="claude":return claude(body,m,day)
    if key=="google":return google(body,m,day)
    if key=="googlecloud":return googlecloud(body,m,day)
    if key in ALIBABA_IDS:return alibaba(body,m,day)
    if key=="mistral":
        rates=verified_mistral[m["model_id"]]
        b=m["pricing_basis"]
        if m["pricing"].get("tiered"):
            return result(tiered=global_tier([band_rates({k:str(v) for k,v in rates.items() if v is not None})]))
        return result(standard=standard({k:str(v) for k,v in rates.items() if v is not None},b["meter"],b["quantity"]))
    if key in ("deepseek","xai"):
        rates=(deepseek if key=="deepseek" else xai)(Page(body))[m["model_id"]]
        require(all(v is not None for v in rates.values()),"Incomplete exact token band")
        bands={band:{k.split(".")[1]:str(v) for k,v in rates.items() if k.startswith(band+".")} for band in ("peak","off_peak") if key=="deepseek"} if key=="deepseek" else None
        if key=="deepseek":return result(variable=bands)
        return result(standard=standard({k.split(".")[1]:str(v) for k,v in rates.items() if k.startswith("short.")}),long=band_rates({k.split(".")[1]:str(v) for k,v in rates.items() if k.startswith("long.")},200000))
    return specialists(key,body,m,day)

class VendorRedirect(HTTPRedirectHandler):
    def __init__(self,hosts):
        self.hosts=hosts
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=urlsplit(newurl)
        require(p.scheme=="https" and p.hostname in self.hosts and p.port in (None,443) and p.username is None and p.password is None,"Unapproved vendor redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(key,url):
    provider=SOURCES[key][0]
    hosts={urlsplit(url).hostname}
    if provider=="Alibaba Cloud":hosts.add("docs.modelstudio.console.alibabacloud.com")
    if provider=="Google":hosts.update(("cloud.google.com","aistudio.google.com","ai.google.dev"))
    if provider=="Cohere":hosts.add("docs.cohere.com")
    accept="text/html" if key in ("bfl","googlecloud","deepseek","xai","runway","ideogram","meta","kimi") or key in ALIBABA_IDS else "text/markdown,text/plain,text/html"
    with build_opener(VendorRedirect(hosts)).open(Request(url,headers={"Accept":accept,"User-Agent":"SXF-Price-Verification/1.0"}),timeout=30) as resp:
        require(resp.headers.get_content_type() in ("text/html","text/markdown","text/plain","application/octet-stream"),"Unexpected public document type")
        raw=resp.read(8*1024*1024+1)
        require(len(raw)<=8*1024*1024,"Document too large")
        return raw

def applicable(key,m):
    mid=m["model_id"]
    if m["provider"]!=SOURCES[key][0] or m["pricing_status"]!="official-paid" or m["lifecycle"]["status"]=="deprecated":return False
    if key=="grok5":return mid=="grok-5-beta"
    if key=="xai" and mid=="grok-5-beta":return False
    if key=="meta":return mid in ("muse-ember-1.1","muse-ember-1.0","muse-wonder-1.0","muse-spark-1.3","muse-image-2.0","muse-image-1.0")
    if key=="recraft":return mid in ("recraftv4_1_flash_v2","recraftv4_1","recraftv4_1_pro")
    if key=="kimi":return mid=="kimi-k3.1-pro"
    if key=="minimax":return mid in ("MiniMax-M3","MiniMax-M4","MiniMax-M3.1-Flash")
    if key in ALIBABA_IDS:return mid==key
    if key in ("cohere50","cohere51"):return mid=="parse-v5."+key[-1]
    if key in ("google","googlecloud"):return (mid=="gemini-3.8-flash-cyber")== (key=="googlecloud")
    if mid in ("codestral-2508","grok-voice-think-fast-2.0"):return False
    return True

BROWSER_LIMIT = BoundedSemaphore(2)

def alibaba_visible(url, models, day, key):
    """Reuse the pinned Chromium browser for client-rendered model cards.
    Keep visible headings and their adjacent price rows in DOM order."""
    from playwright.sync_api import sync_playwright
    from html import escape
    import os
    hosts={"www.alibabacloud.com","docs.modelstudio.console.alibabacloud.com"}
    def allowed(u):
        p=urlsplit(u)
        return p.scheme=="https" and p.hostname in hosts and p.port in (None,443) and p.path.rstrip("/").endswith("/"+key.replace(".","-"))
    with BROWSER_LIMIT, sync_playwright() as pw:
        exe=os.environ.get("SXF_CHROMIUM_EXECUTABLE")
        browser=pw.chromium.launch(headless=True, **({"executable_path":exe} if exe else {}))
        try:
            page=browser.new_page(locale="en-US", accept_downloads=False)
            def guard(route):
                request=route.request
                if request.is_navigation_request() and request.frame==page.main_frame and not allowed(request.url):route.abort()
                else:route.continue_()
            page.route("**/*",guard)
            response=page.goto(url,wait_until="domcontentloaded",timeout=25000)
            require(response and response.ok and allowed(page.url),"Unexpected Alibaba browser source")
            previous=None;stable=0
            end=time.monotonic()+15
            while time.monotonic()<end:
                require(allowed(page.url),"Unexpected Alibaba navigation")
                # DOM order; skip hidden nodes and preserve table spans, headings
                # and paragraph/list captions rather than guessing table order.
                html=page.evaluate("""() => {
                  const nodes=[...document.querySelectorAll('h1,h2,h3,h4,h5,p,li,table')];
                  return nodes.filter(e=>e.getClientRects().length && !e.parentElement.closest('table') && !e.parentElement.closest('li')).map(e=>e.tagName==='TABLE'?e.outerHTML:'<p>'+e.innerText.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')+'</p>').join('');
                }""")
                try:
                    parsed=[alibaba(html,m,day) for m in models]
                    require(all(parsed),"No scoped rates")
                    if parsed==previous and time.monotonic()-stable>=2:return html.encode()
                    if parsed!=previous:previous=parsed;stable=time.monotonic()
                except (ValueError,TypeError,KeyError):previous=None
                page.wait_for_timeout(500)
            raise ValueError("No stable, complete Alibaba endpoint tables")
        finally:browser.close()

def observe(key,catalog,now,fetcher=fetch):
    provider,url=SOURCES[key]
    r={"provider":provider,"source":url,"observed_at":now,"state":"unavailable","models":[]}
    models=[m for m in catalog["models"] if applicable(key,m)]
    if not models:return r
    try:
        extra=None
        if key=="mistral":extra,raw=mistral_browser()
        else:
            try:raw=fetcher(key,url)
            except Exception:
                if key not in ALIBABA_IDS:raise
                try:raw=fetcher(key,url.replace("www.alibabacloud.com/help/en","docs.modelstudio.console.alibabacloud.com/en"))
                except Exception:raw=alibaba_visible(url,models,now[:10],key)
        body=raw.decode("utf-8")
        if key in ALIBABA_IDS:
            try: require(all(alibaba(body,m,now[:10]) for m in models),"No scoped Alibaba rows")
            except (ValueError,KeyError,TypeError):
                raw=alibaba_visible(url,models,now[:10],key); body=raw.decode("utf-8")
        r.update(state="available",source_sha256=hashlib.sha256(raw).hexdigest())
        for m in models:
            row={"model_id":m["model_id"]}
            try:row["contracts"]=parse(key,body,m,now[:10],extra)
            except (ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:row["reason"]=str(exc)[:180]
            r["models"].append(row)
    except Exception as exc:
        r["error"]=str(exc)[:300]
    print(key,r["state"],sum("contracts" in x for x in r["models"]),"/",len(models),r.get("error",""),flush=True)
    return r

def main():
    catalog=json.loads((ROOT/"data/model-pricing.json").read_text())
    now=datetime.now(timezone.utc).isoformat()
    with ThreadPoolExecutor(max_workers=8) as pool:
        reports=list(pool.map(lambda key:observe(key,catalog,now),SOURCES))
    target=Path(sys.argv[1]);target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps({"schema_version":"1.0","reports":reports},indent=2)+"\n")

if __name__=="__main__":main()
