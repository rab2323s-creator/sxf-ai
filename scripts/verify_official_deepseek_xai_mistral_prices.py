#!/usr/bin/env python3
"""Read-only official rate observations. Never change catalog or review flags."""
import json
import re
import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "DeepSeek": "https://api-docs.deepseek.com/quick_start/pricing/",
    "xAI": "https://docs.x.ai/developers/pricing",
    "Mistral AI": "https://docs.mistral.ai/inference/pricing",
}
KEYS = ("input", "cached_input", "output")
DEEP_IDS = ("deepseek-flash", "deepseek-v4-pro")
GROK_IDS = ("grok-4.7", "grok-4.6", "grok-4.3")
MISTRAL = {
    "Mistral Large 4": "mistral-large-4",
    "Mistral Small 4": "mistral-small-2603",
    "Ministral 3 14B": "ministral-14b-2512",
    "Ministral 3 8B": "ministral-8b-2512",
    "Ministral 3 3B": "ministral-3b-2512",
    "Codestral Embed": "codestral-embed-2505",
    "Mistral Embed": "mistral-embed-2312",
    "OCR 4.1": "mistral-ocr-4-1",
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
            if row[0] == model + " Long context ≥ 200k tokens":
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
    p = periods[0]
    if provider == "xAI":
        lc = pricing.get("long_context", {})
        if mid not in GROK_IDS or source not in (SOURCES[provider], "https://docs.x.ai/developers/release-notes") or basis["meter"] != "tokens" or basis["quantity"] != 1000000 or lc.get("threshold_input_tokens") != 200000 or lc.get("condition") != "total input tokens at or above 200000" or lc.get("applies_to_entire_request") is not True:
            return None
        return {**{"short." + k:p[k] for k in KEYS}, **{"long." + k:Decimal(str(p[k])) * Decimal(str(lc["multipliers"][k])) for k in KEYS}}
    if provider == "Mistral AI" and mid in MISTRAL.values() and source == SOURCES[provider]:
        if mid == "mistral-ocr-4-1" and basis["meter"] == "pages" and basis["quantity"] == 1:
            return {"page": p["rates"]["page"]}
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
            raw = fetch(source)
            rows = {"DeepSeek":deepseek,"xAI":xai,"Mistral AI":mistral}[provider](Page(raw.decode("utf-8")))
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
