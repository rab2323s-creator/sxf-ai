#!/usr/bin/env python3
"""Responsive and functional regression for the public pricing route."""
import csv
import json
import os
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
MODEL_COUNT=len(json.loads((ROOT / "data/model-pricing.json").read_text())["models"])
# Preserve the 100-model budget and cap each added model's uncompressed HTML and JSON.
INITIAL_BYTES_LIMIT=(800 + max(0, MODEL_COUNT - 100) * 6) * 1024
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(ROOT)))
Thread(target=server.serve_forever,daemon=True).start()
preview = os.environ.get("SXF_PRICING_PREVIEW_ORIGIN", "").rstrip("/")
origin = preview or f"http://127.0.0.1:{server.server_port}"
url = origin + "/models/pricing/"
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("SXF_CHROMIUM_PATH"))
        if preview:
            context = browser.new_context()
            api = context.request.get(origin + "/api/v1/models.json", headers={"Origin": "https://example.com"})
            assert api.status == 200 and api.body() == (ROOT / "data/model-pricing.json").read_bytes()
            assert [h["value"] for h in api.headers_array if h["name"].lower() == "access-control-allow-origin"] == ["*"]
            assert context.request.get(origin + "/data/model-candidates/queue.json").status == 404
            context.close()
        for width in (320,390,768,1024,1440,1920):
            page=browser.new_page(viewport={"width":width,"height":900})
            errors=[]
            history_requests = []
            initial_requests = []
            page.on("requestfinished", lambda request: initial_requests.append(request))
            page.on("request", lambda r: history_requests.append(r.url) if r.url.endswith("/data/model-history.json") else None)
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.clock.set_fixed_time(datetime(2026, 12, 1, tzinfo=timezone.utc))
            page.goto(url,wait_until="load")
            page.locator("#pricingModel option").first.wait_for(state="attached")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"), width
            assert page.get_by_role("button", name="All", exact=True).get_attribute("aria-pressed") == "true"
            assert page.locator('#pricingSearch').evaluate('el => Boolean(el.labels.length)')
            assert page.locator("main").count() == 1
            expired = page.locator("[data-pricing-row]").filter(has=page.get_by_text("gpt-5.6-sol", exact=True))
            assert all(text in ("—", "Not published") for text in expired.locator(".price").all_text_contents())
            assert not history_requests, "History must not load before the user approaches its section"
            assert any(r.url.endswith("/data/model-pricing.json") for r in initial_requests)
            initial_bytes = sum(r.sizes()["responseBodySize"] for r in initial_requests)
            assert 0 < initial_bytes < INITIAL_BYTES_LIMIT, (width, initial_bytes)
            if width in (320, 1440) and os.environ.get("SXF_AXE_SCRIPT"):
                page.add_script_tag(path=os.environ["SXF_AXE_SCRIPT"])
                violations=page.evaluate("""async () => (await axe.run('#pricing-main', {
                    runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}
                })).violations.map(({id, nodes}) => [id, nodes.map(node => node.target)])""")
                assert not violations, (width, violations)
            assert page.locator(".pricing-table-wrap").evaluate("n => n.scrollWidth <= n.clientWidth + 1"), width
            assert page.locator("[data-pricing-row]:visible").count() == 10
            if width in (390, 1024, 1440):
                page.screenshot(path=f"compare-pricing-{width}-test.png")
            if width == 1440:
                with page.expect_download() as exported:
                    page.locator("#pricingExport").click()
                with exported.value.path().open(newline="") as stream:
                    all_rows = list(csv.reader(stream))
                assert len(all_rows) == MODEL_COUNT + 1
                assert all(len(row) == len(all_rows[0]) for row in all_rows)
                assert any(row[:3] == ["GPT-6 Astra", "OpenAI", "1,050,000 tokens"] for row in all_rows)
            page.locator('[data-category-filter="rerank"]').click()
            assert page.locator('[data-pricing-row]:visible').count() > 0
            assert not page.locator('[data-pricing-row]:visible:not([data-category="rerank"])').count()
            assert "category=rerank" in page.url
            page.locator("#resetFilters").click()
            page.locator(".pick:visible").first.check()
            page.locator("#nextPage").click()
            page.locator(".pick:visible").first.check()
            page.locator("#comparePicks").click()
            assert page.locator("#pickedModels article").count() == 2
            assert page.locator("#compareDialog").evaluate("n => n.scrollWidth <= n.clientWidth + 1"), width
            page.keyboard.press("Escape")
            page.locator("#clearPicks").click()
            page.locator("#previousPage").click()
            page.locator('[data-model-id="gpt-6-astra"] .use-model').click()
            assert page.locator("#pricingModel").input_value() == "gpt-6-astra"
            assert page.locator("#costBar span").count() == 4
            if width == 390:
                page.screenshot(path="compare-pricing-calculator-test.png")
            page.locator("#pricingSearch").fill("claude haiku")
            assert page.locator("[data-pricing-row]:visible").count()>0
            assert page.locator("[data-pricing-row]:visible").count()<10
            page.locator("[data-pricing-row]:visible details summary").first.click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"), ("details",width)
            if width in (320, 1440):
                with page.expect_download() as exported:
                    page.locator("#pricingExportJSON").click()
                records=json.loads(exported.value.path().read_text())["models"]
                assert 0 < len(records) < 10 and all("haiku" in model["model_id"] for model in records)
                with page.expect_download() as exported:
                    page.locator("#pricingExport").click()
                csv_rows = list(csv.reader(exported.value.path().read_text().splitlines()))
                assert len(csv_rows) == len(records) + 1, (csv_rows, records)
            page.locator("#pricingSearch").fill("")
            page.locator("#moreFilters").click()
            page.locator("#pricingMeter").select_option("tokens")
            assert page.locator('[data-pricing-row]:visible:not([data-meter="tokens"])').count()==0
            page.locator("#pricingMeter").select_option("all")
            page.locator("#pricingModel").select_option("gpt-5.6-sol")
            page.locator("#pricingDate").fill("2026-11-30")
            page.locator("#pricingInput").fill("100000")
            page.locator("#pricingCacheFields summary").click()
            page.locator("#pricingCached").fill("0")
            page.locator("#pricingOutput").fill("10000")
            page.locator("#pricingRequests").fill("1000")
            assert page.locator("#pricingTotal").inner_text()=="$0.6"
            assert page.locator("#pricingMonthly").inner_text()=="$600"
            page.locator("#pricingCacheWrite").fill("10000")
            assert page.locator("#pricingTotal").inner_text()=="$0.65"
            assert page.locator("#pricingCacheWriteCost").inner_text()=="$0.05"
            page.locator("#pricingCacheWriteKind").select_option("cache_write_5m")
            assert page.locator("#pricingTotal").inner_text()=="—"
            page.locator("#pricingCacheWrite").fill("0")
            page.locator("#pricingDate").fill("2026-12-01")
            assert page.locator("#pricingTotal").inner_text()=="—"
            assert page.locator("#pricingMonthly").inner_text()=="—"
            page.locator("#pricingDate").fill("2026-12-08")
            assert page.locator("#pricingTotal").inner_text()=="$0.8"
            assert page.locator("#pricingMonthly").inner_text()=="$800"
            page.locator("#pricingCached").fill("10000")
            page.locator("#pricingCacheWrite").fill("10000")
            page.locator("#pricingCacheWriteKind").select_option("cache_write_12h")
            assert page.locator("#pricingTotal").inner_text()=="$0.93"
            assert page.locator("#pricingCacheWriteCost").inner_text()=="$0.125"
            page.locator("#pricingCached").fill("0")
            page.locator("#pricingCacheWrite").fill("0")
            page.locator("#pricingModel").select_option("qwen3.5-397b-a17b")
            page.locator("#pricingDate").fill("2026-10-09")
            page.locator("#pricingScope").select_option("International")
            assert page.locator("#pricingTotal").inner_text()=="$0.096"
            page.locator("#pricingDate").fill("2026-11-29")
            assert page.locator("#pricingTotal").inner_text()=="—"
            page.locator("#pricingDate").fill("2026-11-30")
            page.locator("#pricingNativeModel").select_option("scribe_v2")
            page.locator("#pricingNativeUnits").fill("120")
            assert page.locator("#pricingNativeTotal").inner_text()=="$0.4"
            page.locator("#pricingDate").fill("2026-11-16")
            assert page.locator("#pricingNativeTotal").inner_text()=="$0.44"
            page.locator("#pricingDate").fill("2026-11-17")
            assert page.locator("#pricingNativeTotal").inner_text()=="$0.4"
            page.locator("#pricingDate").fill("2026-11-30")
            page.locator("#pricingNativeDimension").select_option("observed_audio_minutes")
            assert page.locator("#pricingNativeTotal").inner_text()=="$0.4"
            assert "observed 2026-11-30" in page.locator("#pricingNativeNote").inner_text()
            page.locator("#pricingModel").select_option("gpt-6-astra")
            page.locator("#pricingServiceTier").select_option("Batch")
            assert page.locator("#pricingTotal").inner_text()=="$0.75"
            page.locator("#pricingDate").fill("2026-11-29")
            assert page.locator("#pricingTotal").inner_text()=="—"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"), ("native",width)
            if width in (320, 1440):
                page.locator("#pricingHistory").scroll_into_view_if_needed()
                page.locator("#pricingHistory article").first.wait_for()
                assert len(history_requests) == 1
            assert not errors, (width,errors)
            page.close()
        page = browser.new_page()
        page.clock.set_fixed_time(datetime(2027, 1, 1, tzinfo=timezone.utc))
        page.goto(url, wait_until="domcontentloaded")
        page.locator("#pricingModel option").first.wait_for(state="attached")
        transitioned = page.locator('[data-model-id="gemini-3.8-flash"]')
        assert transitioned.locator(".price").all_text_contents() == ["$1.50", "$0.15", "$7.50"]
        page.close()
        page = browser.new_page()
        page.clock.set_fixed_time(datetime(2026, 12, 2, tzinfo=timezone.utc))
        page.goto(url, wait_until="domcontentloaded")
        page.locator("#pricingModel option").first.wait_for(state="attached")
        page.locator("#pricingModel").select_option("qwen3.8-max")
        page.locator("#pricingInput").fill("3000")
        page.locator("#pricingCacheFields summary").click()
        page.locator("#pricingCached").fill("1000")
        page.locator("#pricingOutput").fill("800")
        page.locator("#pricingRequests").fill("10000")
        page.locator("#pricingScope").select_option("US")
        page.locator("#pricingRegion").select_option("US (Virginia)")
        page.locator("#pricingCacheMode").select_option("explicit")
        assert page.locator("#pricingMonthly").inner_text()=="$109.7"
        page.locator("#pricingScope").select_option("Global")
        page.locator("#pricingRegion").select_option("US (Virginia)")
        assert page.locator("#pricingMonthly").inner_text()=="$90.478"
        page.locator("#pricingNativeModel").select_option("qwen3-asr-flash")
        page.locator("#pricingNativeEndpoint").select_option(label="International · Singapore")
        page.locator("#pricingNativeUnits").fill("3600")
        assert page.locator("#pricingNativeTotal").inner_text()=="$0.126"
        page.clock.set_fixed_time(datetime(2026, 12, 15, tzinfo=timezone.utc))
        page.locator("#pricingDate").fill("2026-12-15")
        page.locator("#pricingNativeModel").select_option("amazon.nova-2-multimodal-embeddings-v1:0")
        assert page.locator("#pricingNativeEndpoint option").all_text_contents() == ["In-Region · us-east-1"]
        page.locator("#pricingNativeDimension").select_option("document_image_input")
        page.locator("#pricingNativeUnits").fill("1000")
        assert page.locator("#pricingNativeTotal").inner_text()=="$0.6"
        page.locator("#pricingNativeDimension").select_option("standard_image_input")
        assert page.locator("#pricingNativeTotal").inner_text()=="$0.06"
        page.locator("#pricingNativeModel").select_option("gemini-4-live")
        assert page.locator("#pricingNativeEndpointField").is_hidden()
        page.locator("#pricingNativeDimension").select_option("audio_input")
        assert page.locator("#pricingNativeTotal").inner_text()=="$0.003"
        page.close()
        page = browser.new_page(java_script_enabled=False)
        page.goto(url, wait_until="domcontentloaded")
        assert page.get_by_role("table").count() == 1
        assert page.locator("[data-pricing-row]").count() == MODEL_COUNT
        assert page.locator('link[rel="canonical"]').get_attribute("href") == "https://sxf.si/models/pricing/"
        page = browser.new_page()
        page.clock.set_fixed_time(datetime(2026, 11, 30, tzinfo=timezone.utc))
        catalog = json.loads((ROOT / "data/model-pricing.json").read_text())
        fixtures = []
        for model_id, name, checked, rate in (
            ("gpt-6-sol", "Cheaper stale rate", "2026-10-31", 1),
            ("gpt-6-astra", "Fresh rate", "2026-11-30", 2),
        ):
            model = next(m for m in catalog["models"] if m["model_id"] == model_id)
            model["model"], model["provenance"]["verified_at"] = name, checked
            model["pricing"]["standard"] = [{"start": "2026-01-01", "end": None, "input": rate, "output": rate}]
            fixtures.append(model)
        catalog["models"] = fixtures
        page.route("**/data/model-pricing.json", lambda route: route.fulfill(json=catalog))
        page.goto(origin + "/tools/ai-model-cost-calculator/", wait_until="domcontentloaded")
        page.locator("#costModel option").first.wait_for(state="attached")
        page.locator("#costModel").select_option("gpt-6-sol")
        page.locator("#compareModel").select_option("gpt-6-astra")
        assert "Reverification required" in page.locator("#calculatorWarning").inner_text()
        assert page.locator("#comparisonPrimaryCost").inner_text() == "$0.11"
        assert page.locator("#comparisonDelta").inner_text() == "—"
        assert page.locator("#allModelsRows tr").count() == 0
        page.locator("#compareAllToggle").click()
        assert page.locator("#lowestCostModel").inner_text() == "Fresh rate"
        assert "Fresh rate" in page.locator("#allModelsRows tr").first.inner_text()
        assert "Reverification required" in page.locator("#allModelsRows tr").last.inner_text()
        page.locator("#billingDate").fill("2026-06-01")
        assert page.locator("#comparisonPrimaryCost").inner_text() == "$0.11"
        page.clock.set_fixed_time(datetime(2026, 12, 30, tzinfo=timezone.utc))
        page.locator("#billingDate").fill("2026-06-02")
        assert page.locator("#lowestCostModel").inner_text() == "No confirmed comparable model"
        page.close()
        browser.close()
finally:
    server.shutdown()
print("PASS: six widths, accessible controls, exports, dated totals, scheduled transition, lazy history and no-JS table")
