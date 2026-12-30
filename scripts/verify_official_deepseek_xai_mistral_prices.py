#!/usr/bin/env python3
"""Read-only official rate observations. Never change catalog or review flags."""
import json
import re
import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from pricing_rate_review import latest_standard_observation
from urllib.request import Request, build_opener, HTTPRedirectHandler
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "DeepSeek": "https://api-docs.deepseek.com/quick_start/pricing/",
    "xAI": "https://docs.grok.com/developers/pricing",
    "Mistral AI": "https://docs.mistral.ai/inference/pricing",
}
KEYS = ("input", "cached_input", "output")
DEEP_IDS = ("deepseek-flash", "deepseek-v4-pro")
GROK_IDS = ("grok-4.7", "grok-4.6", "grok-4.3")
MISTRAL = {
    "Mistral 5 Nano": "mistral-5-nano",
    "Mistral 5 Flash": "mistral-5-flash",
    "Mistral Large 4": "mistral-large-4",
    "Mistral Small 4": "mistral-small-2603",
    "Ministral 3 14B": "ministral-14b-2512",
    "Ministral 3 8B": "ministral-8b-2512",
    "Ministral 3 3B": "ministral-3b-2512",
    "Codestral Embed": "codestral-embed-2505",
    "Mistral Embed": "mistral-embed-2312",
    "OCR 4.1": "mistral-ocr-4-1",
    "Voxtral Mini Transcribe 3.1": "voxtral-mini-transcribe-3-1",
    "Voxtral Mini Transcribe Realtime 3.1": "voxtral-mini-transcribe-realtime-3-1",
    "Voxtral Small Transcribe 3.1": "voxtral-small-transcribe-3-1",
    "Voxtral Mini TTS 3.1": "voxtral-mini-tts-3-1",
}
SCHEDULE = "Peak hours are 01:00–04:00 and 06:00–10:00 UTC Monday–Friday, excluding Chinese public holidays; otherwise off-peak."

def norm(s):
    return " ".join(s.split())

class Page(HTMLParser):
    """Expand actual HTML table spans; ignore script/style content."""
    def __init__(self, body):
        super().__init__(convert_charrefs=True)
        self.tables, self.text, self.selected = [], [], set()
        self.table = self.row = self.cell = self.button = None
        self.skip = 0
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "template"):
            self.skip += 1
        if self.skip:
            return
        if tag == "table":
            if self.table is not None:
                raise ValueError("Nested tables")
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            rs, cs = int(a.get("rowspan", 1)), int(a.get("colspan", 1))
            if not (1 <= rs <= 100 and 1 <= cs <= 30):
                raise ValueError("Invalid span")
            self.cell = [[], rs, cs]
        elif tag in ("button",) and (a.get("aria-selected") == "true" or a.get("aria-pressed") == "true" or a.get("data-state") == "active"):
            self.button = []
        elif tag in ("br", "p", "div", "li", "sup") and self.cell is not None:
            self.cell[0].append(" ")

    def handle_data(self, data):
        if self.skip:
            return
        self.text.append(data)
        if self.cell is not None:
            self.cell[0].append(data)
        if self.button is not None:
            self.button.append(data)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template") and self.skip:
            self.skip -= 1
            return
        if self.skip:
            return
        if tag in ("td", "th") and self.cell is not None:
            parts, rs, cs = self.cell
            self.row.append((norm("".join(parts)), rs, cs))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(expand(self.table))
            self.table = None
        elif tag == "button" and self.button is not None:
            self.selected.add(norm("".join(self.button)))
            self.button = None

def expand(rows):
    grid = {}
    out = []
    for i, row in enumerate(rows):
        j = 0
        for value, rs, cs in row:
            while (i, j) in grid:
                j += 1
            for y in range(i, i + rs):
                for x in range(j, j + cs):
                    if (y, x) in grid:
                        raise ValueError("Overlapping span")
                    grid[y, x] = value
            j += cs
        n = max((x for y, x in grid if y == i), default=-1) + 1
        out.append([grid.get((i, x), "") for x in range(n)])
    return out

def money(s):
    m = re.fullmatch(r"\$(\d+(?:\.\d+)?)", s)
    return Decimal(m[1]) if m else None

def only(items, error):
    if len(items) != 1:
        raise ValueError(error)
    return items[0]

def deepseek(page):
    text = norm(" ".join(page.text))
    if "Model prices are listed per 1M tokens." not in text or not re.search(
        r"Peak hours are 01:00\s*[-–]\s*04:00 and 06:00\s*[-–]\s*10:00 UTC, Monday through Friday, excluding Chinese public holidays\.", text
    ) or "Off-peak rates are half of the peak rates." not in text:
        raise ValueError("DeepSeek units or schedule unconfirmed")
    table = only([t for t in page.tables if any(r and r[0] == "MODEL" and "deepseek-v4-pro" in r and any(x.startswith("deepseek-flash") for x in r) for r in t)], "DeepSeek identity table missing or duplicated")
    header = only([r for r in table if r and r[0] == "MODEL"], "DeepSeek header ambiguous")
    idx = {i: only([j for j, s in enumerate(header) if re.fullmatch(re.escape(i) + (r"(?:\s*\(1\))?" if i == "deepseek-flash" else ""), s)], "DeepSeek identity ambiguous") for i in DEEP_IDS}
    result = {i: {} for i in DEEP_IDS}
    for key, label in (("input", "1M INPUT TOKENS (CACHE MISS)"), ("cached_input", "1M INPUT TOKENS (CACHE HIT)"), ("output", "1M OUTPUT TOKENS")):
        for period, name in (("peak", "PEAK"), ("off_peak", "OFF-PEAK")):
            matches = [r for r in table if label in r and name in r and any(x.startswith("PRICING") for x in r)]
            row = only(matches, "DeepSeek rate band missing or ambiguous")
            for i, j in idx.items():
                if j >= len(row):
                    raise ValueError("DeepSeek table misalignment")
                result[i][period + "." + key] = money(row[j])
    for rates in result.values():
        for key in KEYS:
            p, o = rates["peak." + key], rates["off_peak." + key]
            if p is None or o is None or p != 2 * o:
                raise ValueError("DeepSeek half-rate rule disagreement")
    return result

def xai(page):
    text = norm(" ".join(page.text))
    if "All prices are in USD." not in text or "Prices per 1M tokens" not in text or "bill the long context rates for all tokens in a request once its prompt reaches" not in text:
        raise ValueError("Grok unit or context policy missing")
    candidates = []
    for t in page.tables:
        if len(t) < 3:
            continue
        if t[0] == ["Model", "Context"] + ["Short context"] * 3 + ["Long context"] * 3 and t[1] == ["Model", "Context"] + ["Input", "Cached", "Output"] * 2:
            candidates.append(t)
    table = only(candidates, "Grok text API table missing or ambiguous")
    result = {}
    for row in table[2:]:
        if not row:
            continue
        for model in GROK_IDS:
            if re.fullmatch(re.escape(model) + r"\s*Long context ≥ 200k tokens", row[0]):
                if model in result or len(row) != 8:
                    raise ValueError("Grok model row ambiguous")
                result[model] = {band + "." + key: money(row[2 + j]) for j, (band, key) in enumerate((b, k) for b in ("short", "long") for k in KEYS)}
    return result

def mistral(page):
    # A default page alone does not establish USD, global, Standard.
    # Require explicit selected controls. If markup does not expose them, fail closed.
    if not {"Standard", "USD"} <= page.selected or page.selected & {"Batch", "Priority", "EUR", "Regional inference"}:
        raise ValueError("Mistral Standard USD controls unconfirmed")
    text = norm(" ".join(page.text))
    if "Prices /M Tokens" not in text or "Prices /1000 Pages" not in text:
        raise ValueError("Mistral billing units unconfirmed")
    result = {}
    for table in page.tables:
        if not table or table[0] != ["Model", "Input", "Cached input", "Output"]:
            continue
        for row in table[1:]:
            if len(row) != 4:
                continue
            label = row[0].removesuffix(" ↗").removesuffix("↗").strip()
            model = MISTRAL.get(label)
            if not model:
                continue
            if model in result:
                raise ValueError("Duplicate Mistral rate row")
            rates = {k: money(v) for k, v in zip(KEYS, row[1:])}
            if model == "mistral-ocr-4-1":
                rates = {"page": rates["input"] / 1000 if rates["input"] is not None else None}
            result[model] = rates
    return result

MISTRAL_LINKS = {
    "Mistral 5 Nano": "/models/mistral-5-nano",
    "Mistral 5 Flash": "/models/mistral-5-flash",
    "Mistral Large 4": "/models/mistral-large-4-0",
    "Mistral Small 4": "/models/mistral-small-4-0-26-03",
    "Ministral 3 14B": "/models/ministral-3-14b-25-12",
    "Ministral 3 8B": "/models/ministral-3-8b-25-12",
    "Ministral 3 3B": "/models/ministral-3-3b-25-12",
    "Codestral Embed": "/models/codestral-embed-25-05",
    "Mistral Embed": "/models/mistral-embed-23-12",
    "OCR 4.1": "/models/ocr-4-1",
    "Voxtral Mini Transcribe 3.1": "/models/voxtral-mini-transcribe-3-1",
    "Voxtral Mini Transcribe Realtime 3.1": "/models/voxtral-mini-transcribe-realtime-3-1",
    "Voxtral Small Transcribe 3.1": "/models/voxtral-small-transcribe-3-1",
    "Voxtral Mini TTS 3.1": "/models/voxtral-mini-tts-3-1",
}

def mistral_snapshot_rows(snapshot):
    """Validate visible table-specific units and official versioned links."""
    result = {}
    for table in snapshot:
        if table.get("header") != ["Model", "Input", "Cached input", "Output"]:
            continue
        for row in table.get("rows", []):
            cells = row.get("cells", [])
            if len(cells) != 4:
                continue
            label = cells[0].removesuffix(" ↗").removesuffix("↗").strip()
            label=re.sub(r"^Ministral 3 \((3B|8B|14B)\)$",r"Ministral 3 \1",label)
            if label not in MISTRAL_LINKS:
                continue
            mid = MISTRAL[label]
            if mid.startswith("voxtral-"):
                suffix = " /M Chars" if "tts" in mid else " /Min"
                if (table.get("unit") != "Prices as marked" or cells[2:] != ["-", "-"] or
                    not re.fullmatch(r"\$\d+(?:\.\d+)?"+re.escape(suffix),cells[1]) or
                    row.get("links") not in ([MISTRAL_LINKS[label]], ["https://docs.mistral.ai"+MISTRAL_LINKS[label]])):
                    continue
                if mid in result: raise ValueError("Duplicate visible Mistral rate row")
                result[mid] = {"character" if "tts" in mid else "minute": money(cells[1].removesuffix(suffix))}
                continue
            unit = "Prices /1000 Pages" if mid == "mistral-ocr-4-1" else "Prices /M Tokens"
            if table.get("unit") != unit and not (mid == "mistral-ocr-4-1" and table.get("unit") == "Prices as marked" and re.fullmatch(r"\$\d+(?:\.\d+)? /1000 Pages",cells[1])):
                continue
            link = MISTRAL_LINKS[label]
            if row.get("links") not in ([link], ["https://docs.mistral.ai" + link], [link.replace("/models/", "/models/model-cards/", 1)]):
                continue
            if mid in result:
                raise ValueError("Duplicate visible Mistral rate row")
            if mid == "mistral-ocr-4-1" and table.get("unit") == "Prices as marked":
                cells=[cells[0],cells[1].removesuffix(" /1000 Pages"),cells[2],cells[3]]
            rates = {k: money(v) for k,v in zip(KEYS,cells[1:])}
            if rates["input"] is None:
                continue
            if mid == "mistral-ocr-4-1":
                rates = {"page": rates["input"] / 1000}
            result[mid] = rates
    if not result:
        raise ValueError("No versioned Mistral USD Standard rows")
    return result

def verify_mistral_transitions(batch, standard, euro, restored, regional, global_again):
    # Prove the controls actually affect the rendered tables, and that restoring
    # Standard/USD/global reproduces the same data. Never assume a default.
    if not all(isinstance(x,list) and x for x in (batch,standard,euro,restored,regional,global_again)):
        raise ValueError("Mistral pricing state missing")
    if standard != restored or restored != global_again or batch == standard or euro == restored or regional == global_again:
        raise ValueError("Mistral tier/currency/region transition unconfirmed")
    if not any("€" in cell for table in euro for row in table.get("rows",[]) for cell in row.get("cells",[])[1:]):
        raise ValueError("EUR control did not expose euro amounts")
    if any("€" in cell for table in global_again for row in table.get("rows",[]) for cell in row.get("cells",[])[1:]):
        raise ValueError("USD control still exposes euro amounts")
    base=mistral_snapshot_rows(global_again)
    uplift=mistral_snapshot_rows(regional)
    if not any(mid!="mistral-ocr-4-1" and rates.get("input") is not None
               and rates["input"]>0 and uplift.get(mid,{}).get("input") is not None
               and abs(uplift[mid]["input"]-rates["input"]*Decimal("1.1"))<=Decimal("0.005")
               for mid,rates in base.items()):
        raise ValueError("Mistral regional token uplift unconfirmed")
    return base


def mistral_regional_controls(page):
    """Find real checkbox/switch controls associated with the regional label."""
    controls = page.locator('input[type="checkbox"], [role="checkbox"], [role="switch"]')
    candidates = controls.evaluate_all(r"""els => els.flatMap((e,i)=>{
      const norm=s=>(s||'').replace(/\s+/g,' ').trim();
      const match=s=>/^Regional inference(?:\s*(?:\(\+10%\)|\+10%))?$/i.test(norm(s));
      const labels=[e.getAttribute('aria-label'),...Array.from(e.labels||[],l=>l.innerText)];
      const ids=(e.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean);
      labels.push(...ids.map(id=>document.getElementById(id)?.innerText));
      let found=labels.some(match);
      for(let p=e.parentElement,depth=0;!found&&p&&depth<4;p=p.parentElement,depth++){
        if(p.querySelectorAll('input[type="checkbox"], [role="checkbox"], [role="switch"]').length!==1)break;
        found=[p.innerText,...Array.from(p.querySelectorAll('label,span'),x=>x.innerText)].some(match);
      }
      if(!found || (!e.getClientRects().length && !e.parentElement?.getClientRects().length))return [];
      return [i];
    })""")
    if not candidates or len(candidates)>20:
        raise ValueError("Mistral regional controls missing or excessive")
    return [controls.nth(i) for i in candidates]

def set_mistral_region(page,on):
    # Re-discover after every change, because controls may synchronize/re-render.
    for _ in range(25):
        controls=mistral_regional_controls(page)
        pending=[c for c in controls if c.is_checked()!=on]
        if not pending:
            return len(controls)
        c=pending[0]
        if not c.is_enabled():
            raise ValueError("Mistral regional control disabled")
        if c.is_visible():
            c.click()
        else:
            # Activate a styled checkbox's real click handler; never assign checked.
            c.evaluate("(el) => el.click()")
        page.wait_for_timeout(150)
    raise ValueError("Mistral regional controls did not reach requested state")

def mistral_button_pattern(name):
    if name in ("USD","EUR"):
        return re.compile(r"^"+name+r"(?:\s*(?:\([$\u20ac]\)|[$\u20ac]))?$", re.I)
    if name in ("Standard","Batch","Priority"):
        return re.compile(r"^"+name+r"(?:\s*[iⓘ])?$", re.I)
    raise ValueError("Unknown Mistral pricing control")

def mistral_control_candidates(page,name):
    """Match real controls by their labels, not presentation-specific roles."""
    pattern=mistral_button_pattern(name)
    # A selector list deduplicates elements matching several roles.
    controls=page.locator('button, [role="button"], [role="tab"], [role="radio"], label, input[type="radio"]')
    descriptors=controls.evaluate_all(r"""els => els.map((e,i)=>{
      const norm=s=>(s||'').replace(/\s+/g,' ').trim();
      const labels=[e.getAttribute('aria-label'),...Array.from(e.labels||[],l=>l.innerText)];
      const ids=(e.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean);
      labels.push(...ids.map(id=>document.getElementById(id)?.innerText));
      labels.push(e.innerText,e.textContent);
      const visible=e.getClientRects().length>0 && getComputedStyle(e).visibility!=='hidden';
      return {i,visible,labels:labels.map(norm).filter(Boolean),nested:e.tagName==='LABEL'&&!!e.querySelector('button,[role="button"],[role="tab"],[role="radio"]'),
        associatedRadio:e.tagName==='INPUT'&&e.type==='radio'&&e.labels?.length>0};
    })""")
    matched=[d["i"] for d in descriptors if d["visible"] and not d["nested"] and not d["associatedRadio"] and any(pattern.fullmatch(x) for x in d["labels"])]
    if not matched or len(matched)>20:
        raise ValueError("Mistral "+name+" control count: "+str(len(matched)))
    return [controls.nth(i) for i in matched]

def mistral_select_buttons(page,name):
    # Re-resolve every control after a click in case a framework replaced nodes.
    count=len(mistral_control_candidates(page,name))
    for i in range(count):
        buttons=mistral_control_candidates(page,name)
        if len(buttons)!=count:
            raise ValueError("Mistral "+name+" control count changed")
        button=buttons[i]
        if not button.is_enabled():
            raise ValueError("Mistral "+name+" control disabled")
        button.click()
    return count

def mistral_diagnostics(page):
    # Only public, bounded control labels and headings; never page HTML, cookies or headers.
    return page.evaluate(r"""() => {
      const norm=s=>(s||'').replace(/\s+/g,' ').trim().slice(0,90);
      const relevant=/^(standard|batch|priority|usd|eur|regional inference)\b/i;
      const controls=[...document.querySelectorAll('button,[role="button"],[role="tab"],[role="radio"],[role="switch"],input[type="checkbox"],label')]
        .map(e=>({tag:e.tagName,role:e.getAttribute('role'),label:norm(e.getAttribute('aria-label')||e.innerText||Array.from(e.labels||[],l=>l.innerText).join(' ')),visible:!!e.getClientRects().length,checked:e.getAttribute('aria-checked')??(e.type==='checkbox'?e.checked:null)}))
        .filter(x=>relevant.test(x.label)).slice(0,40);
      return {title:document.title.slice(0,90),controls,table_count:document.querySelectorAll('table').length,
        headings:[...document.querySelectorAll('h1,h2')].map(e=>norm(e.innerText)).slice(0,15)};
    }""")

def mistral_browser():
    from playwright.sync_api import sync_playwright
    import time
    url = SOURCES["Mistral AI"]
    with sync_playwright() as pw:
        import os
        executable = os.environ.get("SXF_CHROMIUM_EXECUTABLE")
        browser = pw.chromium.launch(headless=True, **({"executable_path": executable} if executable else {}))
        try:
            page = browser.new_page(locale="en-US", accept_downloads=False)
            page.set_default_timeout(10000)
            response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
            if not response or not response.ok or page.url.rstrip("/") != url:
                raise ValueError("Unexpected Mistral page")
            def capture():
                # No mutation or injected prices: read visible cells, links and nearby unit labels.
                tables = page.evaluate("""() => [...document.querySelectorAll('table')].filter(t=>t.getClientRects().length).map(t=>{
                  const norm=s=>s.replace(/\\s+/g,' ').trim();
                  const txt=e=>norm(e.innerText||'');
                  const rows=[...t.rows].filter(r=>r.getClientRects().length);
                  const units=['Prices /M Tokens','Prices /1000 Pages','Prices as marked'];
                  let unit=null, p=t;
                  for(let i=0;i<8 && p;i++,p=p.parentElement){
                    const hits=units.filter(u=>txt(p).includes(u));
                    if(hits.length===1){unit=hits[0];break;}
                    if(hits.length>1)break;
                  }
                  return {header:rows.length?[...rows[0].cells].map(txt):[],unit,
                    rows:rows.slice(1).map(r=>({cells:[...r.cells].map(txt),links:[...(r.cells[0]?.querySelectorAll('a[href]')||[])].map(a=>a.getAttribute('href'))}))};
                })""")
                if page.url.rstrip("/") != url:
                    raise ValueError("Unexpected Mistral navigation")
                return tables
            def stable(previous=None):
                last=None
                count=0
                until=time.monotonic()+10
                while time.monotonic()<until:
                    current=capture()
                    if current and current!=previous and current==last:
                        count+=1
                        if count>=2:
                            return current
                    else:
                        count=0
                    last=current
                    page.wait_for_timeout(250)
                raise ValueError("Mistral tables did not settle or change")
            def select(name,previous=None):
                mistral_select_buttons(page,name)
                return stable(previous)
            page.wait_for_function("() => document.querySelectorAll('table').length > 0",timeout=20000)
            # Controls may hydrate after the tables. Wait for actual supported
            # candidates rather than one specific ARIA role.
            deadline=time.monotonic()+15
            while True:
                try:
                    mistral_control_candidates(page,"Standard")
                    break
                except ValueError:
                    if time.monotonic()>=deadline:
                        raise
                    page.wait_for_timeout(250)
            select("Standard")
            set_mistral_region(page,False)
            select("USD")
            batch=select("Batch")
            standard=select("Standard",batch)
            set_mistral_region(page,False)
            if stable()!=standard:
                raise ValueError("Mistral Standard scope changed unexpectedly")
            euro=select("EUR",standard)
            restored=select("USD",euro)
            set_mistral_region(page,True)
            regional=stable(restored)
            region_count=set_mistral_region(page,False)
            global_again=stable(regional)
            if any(c.is_checked() for c in mistral_regional_controls(page)):
                raise ValueError("Mistral global scope not restored")
            rows=verify_mistral_transitions(batch,standard,euro,restored,regional,global_again)
            evidence=json.dumps({"tier":"Standard","currency":"USD","regional":False,"regional_controls":region_count,"tables":global_again},sort_keys=True,ensure_ascii=False).encode()
            return rows,evidence
        except Exception:
            try:
                print("MISTRAL CONTROL DIAGNOSTICS "+json.dumps(mistral_diagnostics(page),ensure_ascii=False),flush=True)
            except Exception:
                pass
            raise
        finally:
            browser.close()


def expected(m, day):
    if m["pricing_status"] != "official-paid" or m["lifecycle"]["status"] == "deprecated":
        return None
    provider, mid = m["provider"], m["model_id"]
    basis, pricing = m["pricing_basis"], m["pricing"]
    source = m["provenance"]["evidence"]["pricing"]
    if provider == "DeepSeek":
        v = pricing.get("variable", {})
        if mid not in DEEP_IDS or source != SOURCES[provider] or basis["meter"] != "tokens" or basis["quantity"] != 1000000 or v.get("currency") != "USD" or v.get("unit") != "per 1 million tokens" or v.get("schedule") != SCHEDULE or not v.get("start") or v["start"] > day:
            return None
        return {band + "." + k: v[band][k] for band in ("peak", "off_peak") for k in KEYS}
    periods = [p for p in pricing.get("standard", []) if p["start"] <= day and (not p.get("end") or day <= p["end"])]
    if len(periods) != 1 or pricing.get("tiered") or pricing.get("variable"):
        return None
    snapshot = latest_standard_observation(m, day)
    p = snapshot["rates"] if snapshot else periods[0]
    if provider == "xAI":
        lc = pricing.get("long_context", {})
        if mid not in GROK_IDS or source not in (SOURCES[provider], "https://docs.x.ai/developers/pricing", "https://docs.x.ai/developers/release-notes") or basis["meter"] != "tokens" or basis["quantity"] != 1000000 or lc.get("threshold_input_tokens") != 200000 or lc.get("condition") != "total input tokens at or above 200000" or lc.get("applies_to_entire_request") is not True:
            return None
        return {**{"short." + k:p[k] for k in KEYS}, **{"long." + k:Decimal(str(p[k])) * Decimal(str(lc["multipliers"][k])) for k in KEYS}}
    if provider == "Mistral AI" and mid in MISTRAL.values() and source == SOURCES[provider]:
        if mid == "mistral-ocr-4-1" and basis["meter"] == "pages" and basis["quantity"] == 1:
            return {"page": p.get("rates", p)["page"]}
        if mid.startswith("voxtral-"):
            key = "character" if "tts" in mid else "minute"
            if basis["meter"] == ("characters" if key=="character" else "minutes") and basis["quantity"] == (1000000 if key=="character" else 1):
                return {key:p.get("rates",p)[key]}
        if basis["meter"] == "tokens" and basis["quantity"] == 1000000 and not pricing.get("long_context"):
            return {k:p[k] for k in KEYS if k in p} if "input" in p else None
    return None

def compare(catalog, provider, observed, day):
    result = []
    for m in catalog["models"]:
        if m["provider"] != provider:
            continue
        mid = m["model_id"]
        row = {"model_id":mid, "status":"unsupported", "fields":[]}
        result.append(row)
        values = expected(m, day)
        if not values:
            continue
        if mid not in observed:
            row["status"] = "exact_row_missing_or_unrecognized"
            continue
        blocked = {r["dimension"] for r in m.get("rate_reviews", []) if r.get("observed_at", "9999") <= day}
        for k, v in values.items():
            actual = observed[mid].get(k)
            amount = Decimal(str(v))
            state = "existing_rate_review" if k.split(".")[-1] in blocked else "unconfirmed" if actual is None else "match" if amount == actual else "difference"
            row["fields"].append({"dimension":k,"catalog_amount":str(amount),"observed_usd":str(actual) if actual is not None else None,"status":state})
        row["additional_published_fields"] = [{"dimension": k, "observed_usd": str(v)}
            for k, v in observed[mid].items() if k not in values and v is not None]
        row["status"] = "stored_values_match" if all(f["status"] == "match" for f in row["fields"]) else "review_required"
    return result

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def fetch(url):
    with build_opener(NoRedirect()).open(Request(url, headers={"User-Agent":"SXF-Price-Verification/1.0", "Accept":"text/html"}), timeout=25) as response:
        if response.headers.get_content_type() != "text/html":
            raise ValueError("Unexpected content type")
        raw = response.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("Response too large")
        return raw

def main():
    from concurrent.futures import ThreadPoolExecutor
    catalog = json.loads((ROOT / "data/model-pricing.json").read_text())
    now = datetime.now(timezone.utc).isoformat()
    def observe(item):
        provider, source = item
        report = {"provider":provider,"source":source,"observed_at":now,"state":"unavailable","publication":"evidence_only","models":[],"summary":{}}
        try:
            if provider == "Mistral AI":
                rows, raw = mistral_browser()
                report["evidence_method"] = "browser_verified_standard_usd_global"
            else:
                raw = fetch(source)
                rows = {"DeepSeek":deepseek,"xAI":xai}[provider](Page(raw.decode("utf-8")))
            if not rows:
                raise ValueError("No exact rate rows")
            report["models"] = compare(catalog,provider,rows,now[:10])
            report["source_sha256"] = hashlib.sha256(raw).hexdigest()
            report["state"] = "available"
            for row in report["models"]:
                s = row["status"]
                report["summary"][s] = report["summary"].get(s,0)+1
        except Exception as exc:
            report["error"] = str(exc)[:300]
        print(json.dumps({k:report[k] for k in ("provider","state","summary","error") if k in report}))
        return report
    with ThreadPoolExecutor(max_workers=3) as pool:
        reports = list(pool.map(observe,SOURCES.items()))
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({"schema_version":"1.0","observed_at":now,"reports":reports},indent=2)+"\n")

if __name__ == "__main__":
    main()
