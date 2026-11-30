#!/usr/bin/env python3
"""Responsive and functional regression for the public pricing route."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(ROOT)))
Thread(target=server.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{server.server_port}/models/pricing/"
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for width in (320,390,768,1024,1440,1920):
            page=browser.new_page(viewport={"width":width,"height":900})
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(url,wait_until="networkidle")
            page.wait_for_function("document.querySelector('#pricingModel').options.length > 0")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"), width
            page.locator("#pricingSearch").fill("claude haiku")
            assert page.locator("[data-pricing-row]:visible").count()>0
            assert page.locator("[data-pricing-row]:visible").count()<10
            page.locator("[data-pricing-row]:visible details summary").first.click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"), ("details",width)
            page.locator("#pricingSearch").fill("")
            page.locator("#pricingMeter").select_option("tokens")
            assert page.locator('[data-pricing-row]:visible:not([data-meter="tokens"])').count()==0
            page.locator("#pricingMeter").select_option("all")
            page.locator("#pricingModel").select_option("gpt-5.6-sol")
            page.locator("#pricingDate").fill("2026-11-30")
            page.locator("#pricingInput").fill("100000")
            page.locator("#pricingCached").fill("0")
            page.locator("#pricingOutput").fill("10000")
            page.locator("#pricingRequests").fill("1000")
            assert page.locator("#pricingTotal").inner_text()=="$0.6"
            assert page.locator("#pricingMonthly").inner_text()=="$600"
            page.locator("#pricingDate").fill("2026-12-01")
            assert page.locator("#pricingTotal").inner_text()=="—"
            assert page.locator("#pricingMonthly").inner_text()=="—"
            page.locator("#pricingModel").select_option("qwen3.5-397b-a17b")
            page.locator("#pricingDate").fill("2026-10-09")
            page.locator("#pricingScope").select_option("International")
            assert page.locator("#pricingTotal").inner_text()=="$0.096"
            page.locator("#pricingDate").fill("2026-11-29")
            assert page.locator("#pricingTotal").inner_text()=="—"
            page.locator("#pricingDate").fill("2026-11-30")
            page.locator("#pricingNativeModel").select_option("scribe_v2")
            page.locator("#pricingNativeUnits").fill("120")
            assert page.locator("#pricingNativeTotal").inner_text()=="$0.44"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"), ("native",width)
            assert not errors, (width,errors)
            page.close()
        browser.close()
finally:
    server.shutdown()
print("PASS: six screen widths, expanded details, search, filters and dated monthly cost")
