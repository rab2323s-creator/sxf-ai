#!/usr/bin/env python3
"""Read-only, scope-specific specialist API pricing evidence; no catalog writes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sys
from verify_official_deepseek_xai_mistral_prices import Page, fetch, norm, only, expand

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "Runway": "https://docs.dev.runwayml.com/guides/pricing/",
    "Ideogram": "https://ideogram.ai/pricing/?pricing_tab=api",
    "Black Forest Labs": "https://docs.bfl.ai/quick_start/pricing",
    "ElevenLabs": "https://elevenlabs.io/pricing/api",
}
# Exact catalog identities and basis strings. A changed scope must be reviewed.
CONTRACTS = {
    "gen4.5": ("Runway", "minutes", 1, "minute", "per generated minute (equivalent to $0.12/second; 12 credits/second)", SOURCES["Runway"]),
    "ideogram-v3": ("Ideogram", "images", 1, "image", "per image, Turbo generation only (Default/Quality higher)", "https://ideogram.ai/pricing/"),
    "ideogram-v4": ("Ideogram", "images", 1, "image", "per image, Turbo generation only (Default/Quality higher)", "https://ideogram.ai/pricing/"),
    "flux-2-klein-9b": ("Black Forest Labs", "images", 1, "image", "per first output MP (additional/reference MP extra)", "https://bfl.ai/pricing?category=flux.2"),
    "flux-2-pro": ("Black Forest Labs", "images", 1, "image", "per first output MP (additional/reference MP extra)", "https://bfl.ai/pricing?category=flux.2"),
    "flux-2-max": ("Black Forest Labs", "images", 1, "image", "per first output megapixel; additional/reference megapixels extra", "https://bfl.ai/pricing?category=flux.2"),
    "scribe_v2": ("ElevenLabs", "minutes", 60, "minute", "per 60 audio minutes (hourly API rate; add-ons extra)", "https://elevenlabs.io/docs/changelog/2026/11/17"),
    "scribe_v2_realtime": ("ElevenLabs", "minutes", 60, "minute", "per 60 audio minutes (realtime WebSocket hourly API rate)", "https://elevenlabs.io/docs/changelog/2026/11/17"),
    "eleven_v4": ("ElevenLabs", "characters", 1000, "character", "per 1,000 input characters (published API rate)", SOURCES["ElevenLabs"]),
    "eleven_v4_turbo": ("ElevenLabs", "characters", 1000, "character", "per 1,000 input characters (published API rate)", SOURCES["ElevenLabs"]),
}

def amount(value, pattern):
    m = re.fullmatch(pattern, value)
    if not m:
        raise ValueError("Unrecognized amount or billing scope")
    return Decimal(m[1])

def observation(value, kind, scope, unit, quantity):
    return {"amount": value, "kind":kind, "scope":scope, "unit":unit, "quantity":quantity}

def runway(page):
    text=norm(" ".join(page.text))
    unit=only(re.findall(r"Credits can be purchased for \$(\d+(?:\.\d+)?) per credit in the developer portal for a project\.",text), "Runway credit conversion missing or ambiguous")
    if "Video Generation Pricing" not in text:
        raise ValueError("Runway video pricing section missing")
    tables=[t for t in page.tables if t and t[0]==["Model","Pricing"] and any(r and r[0]=="gen4.5" for r in t[1:])]
    table=only(tables,"Runway exact model table missing or duplicated")
    row=only([r for r in table[1:] if r and r[0]=="gen4.5"],"Runway exact row missing or duplicated")
    if len(row)!=2:
        raise ValueError("Runway row width changed")
    credits=amount(row[1],r"(\d+(?:\.\d+)?) credits per second")
    return {"gen4.5":observation(credits*Decimal(unit)*60,"exact","Runway hosted API video generation","minute",1)}

def ideogram(page):
    text=norm(" ".join(page.text))
    old_scope=("API Pricing" in text and "Priced per output image." in text
               and "Generate, Remix, Edit, Reframe & Replace Background" in text)
    new_scope=(re.search(r"\bAPI pricing\b",text,re.I) is not None
               and "Billed per generated image." in text
               and "Generate, remix, edit, reframe and replace-background endpoints share the model rate." in text)
    if not (old_scope or new_scope):
        raise ValueError("Ideogram generation API scope missing")
    # Only ordinary generation rows: never match transparent, custom,
    # character-reference, upscale, or legacy endpoint prices.
    required={v+" "+mode for v in ("3.0","4.0") for mode in ("Turbo","Default","Quality")}
    candidates=[]
    for table in page.tables:
        if not table:
            continue
        if old_scope and table[0]==["Ideogram Model","Price per image"]:
            prefix,width="",2
        elif new_scope and table[0]==["Model / endpoint","Details","Price"]:
            prefix,width="Ideogram ",3
        elif new_scope and len(table[0])==4 and table[0][0] in ("","[unavailable cell]") and table[0][1:]==["Model / endpoint","Details","Price"]:
            # The live API table has a leading layout/group column. Strip it
            # only for this exact header, not arbitrary four-column tables.
            table=[row[1:] for row in table if len(row)==4]
            prefix,width="Ideogram ",3
        else:
            continue
        if {prefix+x for x in required}<={r[0] for r in table[1:] if len(r)==width}:
            candidates.append((table,prefix,width))
    table,prefix,width=only(candidates,"Ideogram ordinary output-image table missing or ambiguous")
    result={}
    for v,mid in (("3.0","ideogram-v3"),("4.0","ideogram-v4")):
        row=only([r for r in table[1:] if r and r[0]==prefix+v+" Turbo"],"Ideogram Turbo row missing or duplicated")
        if len(row)!=width or (width==3 and row[1] not in ("—","–","-","")):
            raise ValueError("Ideogram row width or billing qualifier changed")
        result[mid]=observation(amount(row[-1],r"US\s*\$\s*(\d+(?:\.\d+)?)"),"exact","Turbo generation per output image; excludes references and add-ons","image",1)
    return result

def bfl_starting_amount(value):
    # The source can capitalize 'From', place line breaks between spans,
    # or explicitly use a trailing plus. A bare amount is NOT enough.
    text=norm(value)
    match=re.fullmatch(r"(?:from|starting at)\s*\$\s*(\d+(?:\.\d+)?)",text,re.I)
    if not match:
        match=re.fullmatch(r"\$\s*(\d+(?:\.\d+)?)\s*\+",text)
    if not match:
        raise ValueError("Unrecognized FLUX.2 starting-price notation: "+repr(text[:90]))
    return Decimal(match[1])

def bfl(page):
    text=norm(" ".join(page.text))
    if "FLUX.2 uses megapixel-based pricing" not in text or "1 credit equals $0.01 USD" not in text:
        raise ValueError("FLUX.2 billing scope/currency missing")
    table=only([t for t in page.tables if t and t[0]==["Model","Text-to-Image","Image Editing","Best For"] and any(r and r[0]=="FLUX.2 [klein] 9B" for r in t[1:])],"FLUX.2 base model table missing or ambiguous")
    result={}
    for label,mid in (("FLUX.2 [klein] 9B","flux-2-klein-9b"),("FLUX.2 [pro]","flux-2-pro"),("FLUX.2 [max]","flux-2-max")):
        row=only([r for r in table[1:] if r and r[0]==label],"FLUX.2 exact row missing or duplicated")
        if len(row)!=4:
            raise ValueError("FLUX.2 row width changed")
        try:
            base=bfl_starting_amount(row[1])
        except ValueError as exc:
            raise ValueError(label+": "+str(exc)) from exc
        result[mid]=observation(base,"starting_price_only","Text-to-image starting price; not a full megapixel or editing quote","image",1)
    return result

def elevenlabs(page):
    text=norm(" ".join(page.text))
    if "ElevenAPI API" not in text or "Flexible pricing for your needs" not in text:
        raise ValueError("ElevenLabs API pricing scope missing")
    result={}
    # Match the full model label + product + displayed unit, never an arbitrary
    # nearby price or a different plan column. Exact cards may be absent.
    cards=[
        ("Scribe v2","Speech to Text","hour","scribe_v2","minute",60),
        ("Scribe v2 Realtime","Speech to Text","hour","scribe_v2_realtime","minute",60),
        ("v4","Text to Speech","1K characters","eleven_v4","character",1000),
        ("v4 Turbo","Text to Speech","1K characters","eleven_v4_turbo","character",1000),
    ]
    for label,product,unit,mid,dimension,quantity in cards:
        pattern=r"(?<![\w.-])"+re.escape(label)+r" "+re.escape(product)+r"(?: New)? \$(\d+(?:\.\d+)?) Price per "+re.escape(unit)+r"(?= |$)"
        matches=re.findall(pattern,text)
        if len(matches)>1:
            raise ValueError("Duplicate ElevenLabs API card: "+label)
        if matches:
            result[mid]=observation(Decimal(matches[0]),"rate_card_observation","Public API card; not evidence of effective date or plan-wide entitlement",dimension,quantity)
    return result

PARSERS={"Runway":runway,"Ideogram":ideogram,"Black Forest Labs":bfl,"ElevenLabs":elevenlabs}

def compare(catalog,provider,observed,day):
    rows=[]
    for model in catalog["models"]:
        if model["provider"]!=provider:
            continue
        mid=model["model_id"]
        row={"model_id":mid,"status":"unsupported","fields":[]}
        rows.append(row)
        if mid not in CONTRACTS or model["lifecycle"]["status"]=="deprecated":
            continue
        vendor,meter,quantity,key,label,original_source=CONTRACTS[mid]
        basis=model["pricing_basis"]
        if (vendor!=provider or basis["meter"]!=meter or basis["quantity"]!=quantity or basis["dimensions"]!=[key] or basis["display_unit"]!=label or model["provenance"]["evidence"]["pricing"]!=original_source):
            row["status"]="catalog_scope_changed"
            continue
        if mid not in observed:
            row["status"]="exact_row_missing_or_unrecognized"
            continue
        v=observed[mid]
        if v["unit"]!=key:
            row["status"]="unit_mismatch"
            continue
        field={"dimension":key,"observed_usd":str(v["amount"]),"observed_quantity":v["quantity"],"scope":v["scope"],"evidence_kind":v["kind"]}
        row["fields"].append(field)
        pricing=model["pricing"]
        periods=[p for p in pricing.get("standard",[]) if p["start"]<=day and (not p.get("end") or day<=p["end"])]
        if len(periods)!=1 or model["pricing_status"]!="official-paid" or pricing.get("variable") or pricing.get("tiered"):
            row["status"]="new_observation_review_required" if not periods else "review_required"
            field["status"]="not_comparable"
            continue
        stored=periods[0].get("rates",{}).get(key)
        if stored is None or v["quantity"]!=quantity:
            row["status"]="review_required"
            field["status"]="not_comparable"
            continue
        stored=Decimal(str(stored))
        field["catalog_amount"]=str(stored)
        field["catalog_quantity"]=quantity
        blocked=any(x["dimension"]==key and x["observed_at"]<=day for x in model.get("rate_reviews",[]))
        field["numeric_match"]=stored==v["amount"]
        if blocked:
            row["status"]="review_required"
            field["status"]="existing_rate_review"
        elif v["kind"]!="exact":
            # A starting price/card observation is intentionally NOT equivalent
            # to a confirmed effective Standard price interval.
            row["status"]="limited_scope_observation" if stored==v["amount"] else "review_required"
            field["status"]="limited_scope" if stored==v["amount"] else "difference"
        elif stored==v["amount"]:
            row["status"]="stored_values_match"
            field["status"]="match"
        else:
            row["status"]="review_required"
            field["status"]="difference"
    return rows


class RenderedPage:
    """Visible browser DOM, using actual table row/cell ownership."""
    def __init__(self, snapshot):
        self.text=[snapshot["text"]]
        self.tables=[]
        for table in snapshot["tables"]:
            rows=[]
            for row in table:
                cells=[]
                for cell in row:
                    rs,cs=cell["rowspan"],cell["colspan"]
                    if not (1<=rs<=100 and 1<=cs<=30):
                        raise ValueError("Invalid rendered span")
                    cells.append((norm(cell["text"]),rs,cs))
                rows.append(cells)
            self.tables.append(expand(rows))

def rendered_snapshot(page):
    # Read only actual visible DOM text; no hidden plan tables, script data
    # or values copied from neighboring rows. Nested tables own their rows.
    return page.evaluate(r"""() => {
      const visible=e=>e.getClientRects().length>0 &&
        getComputedStyle(e).visibility==='visible' &&
        !e.closest('[hidden],[aria-hidden="true"]');
      const text=e=>(e.innerText||'').replace(/\s+/g,' ').trim();
      return {text:document.body.innerText, tables:[...document.querySelectorAll('table')].filter(visible).map(t=>
        [...t.rows].filter(r=>r.closest('table')===t&&visible(r)).map(r=>
          [...r.cells].map(c=>({
            text:!visible(c)||c.querySelector('table')?'[unavailable cell]':text(c),
            // HTML rowspan=0 spans the remaining rows of this row group,
            // not the rest of the table or a guessed single row.
            rowspan:c.rowSpan===0?Array.from(r.parentElement.children).slice(Array.from(r.parentElement.children).indexOf(r)).filter(x=>x.tagName==='TR'&&x.closest('table')===t&&visible(x)).length:c.rowSpan,
            colspan:c.colSpan
          }))
        )
      )};
    }""")

def wait_rendered_prices(page,provider,timeout=20):
    import time
    deadline=time.monotonic()+timeout
    previous=None
    stable_since=None
    last_error="no stable table"
    last_snapshot=None
    while time.monotonic()<deadline:
        snap=rendered_snapshot(page)
        last_snapshot=snap
        try:
            rows=PARSERS[provider](RenderedPage(snap))
            if not rows:
                raise ValueError("No exact rendered rows")
            # Verify the same parsed rates persist through hydration, not just
            # one partial server-rendered observation.
            if rows!=previous:
                previous=rows
                stable_since=time.monotonic()
            elif time.monotonic()-stable_since>=2:
                return rows,snap
        except ValueError as exc:
            last_error=str(exc)
            previous=None
            stable_since=None
        page.wait_for_timeout(500)
    # Bounded diagnostic of public relevant table cells only, never raw page
    # HTML, cookies, headers, or unrelated input fields.
    relevant=[]
    if last_snapshot:
        for table in RenderedPage(last_snapshot).tables:
            if table:
                relevant.append(["HEADER"]+[cell[:90] for cell in table[0][:5]])
            for row in table:
                if row and re.search(r"(?:FLUX\.2|(?:Ideogram\s*)?[34]\.0\s+(?:Turbo|Default|Quality))",row[0],re.I):
                    relevant.append([cell[:120] for cell in row[:4]])
    print(provider+" rendered diagnostics "+json.dumps(relevant[:25],ensure_ascii=False),flush=True)
    raise ValueError("Rendered pricing not verified: "+last_error)

def browser_prices(provider,url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            page=browser.new_page(locale="en-US",accept_downloads=False)
            response=page.goto(url,wait_until="domcontentloaded",timeout=25000)
            if not response or not response.ok or page.url.rstrip("/")!=url.rstrip("/"):
                raise ValueError("Unexpected official pricing page")
            rows,snap=wait_rendered_prices(page,provider)
            if page.url.rstrip("/")!=url.rstrip("/"):
                raise ValueError("Unexpected official pricing navigation")
            return rows,json.dumps(snap,sort_keys=True,ensure_ascii=False).encode("utf-8")
        finally:
            browser.close()

def main():
    catalog=json.loads((ROOT/"data/model-pricing.json").read_text())
    now=datetime.now(timezone.utc).isoformat()
    def observe(item):
        provider,url=item
        report={"provider":provider,"source":url,"observed_at":now,"state":"unavailable","publication":"evidence_only","models":[],"summary":{}}
        try:
            if provider in ("Ideogram","Black Forest Labs"):
                observed,raw=browser_prices(provider,url)
                report["evidence_method"]="stable_visible_browser_dom"
            else:
                raw=fetch(url)
                observed=PARSERS[provider](Page(raw.decode("utf-8")))
            if not observed:
                raise ValueError("No exact specialist observations")
            report["models"]=compare(catalog,provider,observed,now[:10])
            report["source_sha256"]=hashlib.sha256(raw).hexdigest()
            report["state"]="available"
            for row in report["models"]:
                state=row["status"]
                report["summary"][state]=report["summary"].get(state,0)+1
        except Exception as exc:
            report["error"]=str(exc)[:300]
        print(json.dumps({k:report[k] for k in ("provider","state","summary","error") if k in report}),flush=True)
        return report
    with ThreadPoolExecutor(max_workers=4) as pool:
        reports=list(pool.map(observe,SOURCES.items()))
    output=Path(sys.argv[1])
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({"schema_version":"1.0","observed_at":now,"reports":reports},indent=2)+"\n")

if __name__=="__main__":
    main()
