#!/usr/bin/env python3
"""Exercise the calculator's Global Standard contract with fixed-date browser quotes."""
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/tools/ai-model-cost-calculator/"
CATALOG = json.loads((ROOT / "data/model-pricing.json").read_text())
# Provider Standard tables checked 2026-12-24. Each tuple is input, cache read, output per million.
BANDS = {
    "gpt-6.1-terra": (272000, (1, .05, 5), (2, .10, 7.5)),
    "gpt-6.2-sol": (272000, (2, .10, 10), (4, .20, 15)),
    "gpt-6.2-astra": (272000, (8, .40, 40), (16, .80, 60)),
    "gpt-6.3-astra": (272000, (8, .40, 40), (16, .80, 60)),
    "claude-haiku-5-5": (100000, (.10, .01, .50), (.50, .05, 2.50)),
    "gemini-3.1-pro-preview": (200000, (2, .20, 12), (4, .40, 18)),
    "grok-4.6": (199999, (2, .50, 6), (4, 1, 12)),
    "grok-4.7": (199999, (2, .50, 6), (4, 1, 12)),
}
SINGLE = {
    "claude-fable-5-2": (8, .20, 40),
    "gemini-4-neon": (3, .15, 15),
    "gemini-4-hydrogen": (1.50, .075, 7.50),
    "gemini-3.8-flash": (.75, .075, 3.75),
    "gemini-3.6-flash": (.75, .075, 3.75),
}


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def exercise(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.clock.set_fixed_time(datetime(2026, 12, 24, tzinfo=timezone.utc))
    page.goto(url)
    page.wait_for_selector("#costModel option", state="attached")

    def text(node):
        return page.locator("#" + node).text_content()

    def amount(node):
        return Decimal(text(node).replace("$", "").replace(",", ""))

    def quote(model, uncached, cached, output, date="2026-12-24"):
        page.evaluate("""values => {
          for (const [id, value] of Object.entries(values)) document.getElementById(id).value = value;
          document.getElementById('inputTokens').dispatchEvent(new Event('input'));
        }""", dict(costModel=model, inputTokens=uncached, cachedTokens=cached, outputTokens=output, billingDate=date))
        assert page.input_value("#costModel") == model

    def check(model, total_input, rates, date="2026-12-24"):
        counts = (total_input - 4096, 4096, 301)
        quote(model, *counts, date)
        amounts = [n * Decimal(str(rate)) / 1_000_000 for n, rate in zip(counts, rates)]
        assert [amount(k) for k in ("inputCost", "cachedCost", "outputCost")] == amounts, model
        assert amount("costPerRequest") == sum(amounts)
        assert amount("costPerMonth") == sum(amounts) * 30000
        assert "2026-12-24" in text("priceStatus")
        assert page.get_attribute("#officialPricingLink", "href").startswith("https://")

    assert int(text("modelCount")) == page.locator("#costModel option").count()
    assert int(text("providerCount")) == page.locator("#costModel optgroup").count()
    for model, (last_short, low, high) in BANDS.items():
        check(model, last_short, low)
        check(model, last_short + 1, high)
    for model, rates in SINGLE.items():
        check(model, 4096, rates)
    for model in ("gemini-3.8-flash", "gemini-3.6-flash"):
        check(model, 4096, SINGLE[model], "2026-12-31")
        check(model, 4096, (1.5, .15, 7.5), "2027-01-01")

    for model, uncached, cached, output, reason in [
        ("claude-haiku-5-5", 100000, 511, 1, "prefix"),
        ("gpt-6.2-sol", 2000, 1023, 1, "prefix"),
        ("gemini-4-hydrogen", 0, 4095, 1, "4,096"),
        ("gemini-3.8-flash", 0, 4095, 1, "4,096"),
        ("gpt-6.2-sol", 922001, 0, 1, "maximum input"),
        ("gemini-4-neon", 10, 0, 65537, "maximum output"),
        ("claude-fable-5-2", 999999, 0, 2, "context window"),
        ("amazon.nova-2-lite-v1:0", 100, 1, 1, "cached-input rate"),
        ("codestral-2508", 10, 0, 1, "unconfirmed"),
    ]:
        quote(model, uncached, cached, output)
        assert text("costPerRequest") == "—" and reason in text("rateProfile"), (model, text("rateProfile"))

    quote("claude-haiku-5-5", 0, 512, 0)
    assert amount("costPerRequest") == Decimal("0.00000512")
    quote("gpt-6.2-sol", 0, 1024, 0)
    assert amount("costPerRequest") == Decimal("0.0001024")
    quote("gpt-6.2-sol", 1, 0, 0, "2026-12-15")
    assert amount("costPerRequest") == Decimal("0.000002")
    assert "2026-12-15" in text("priceStatus")
    for date in ("2026-12-14", "2026-12-20", "2027-01-01"):
        quote("gpt-6.2-sol", 1, 0, 0, date)
        assert text("costPerRequest") == "—" and "snapshot" in text("rateProfile")

    page.select_option("#compareModel", "gemini-4-neon")
    quote("gpt-6.2-sol", 10000, 0, 65537)
    assert "maximum output" in text("comparisonMonthlyDelta")
    assert text("comparisonDelta") == "—"
    quote("amazon.nova-2-lite-v1:0", 10000, 0, 10)
    assert "Provisional" in text("priceStatus") and text("comparisonDelta") == "—"
    quote("gpt-6-sol", 0, 0, 1)
    assert amount("costPerRequest") == Decimal("0.00001")
    for bad in ("", "word", -1, 1.5, 0, 10000000001):
        quote("gpt-6-sol", bad, 0, 0)
        assert text("costPerRequest") == "—" and not text("allModelsRows")
        assert page.get_attribute("#inputTokens", "aria-invalid") == "true"
    quote("gpt-6-sol", 1, 0, 1, "")
    assert "billing date" in text("rateProfile")
    quote("gpt-6-sol", 1, 0, 1)
    for bad in ("", "-1", "0", "1.5"):
        page.fill("#requestsPerDay", bad)
        assert text("costPerMonth") == "—" and "Requests per day" in text("rateProfile")
    page.click("#volumeMonthly")
    page.fill("#requestsPerMonth", "7")
    assert amount("costPerMonth") == Decimal("0.000084")
    assert amount("costPerDay") == Decimal("0.0000028")
    page.fill("#requestsPerMonth", "1")
    assert amount("costPerDay") == Decimal("0.0000004")
    quote("claude-haiku-5-5", 1, 0, 0)
    assert text("costPerDay") == "< $0.00000001" and amount("costPerMonth") == Decimal("0.0000001")
    page.focus(".mobile-quote")
    page.keyboard.press("Enter")
    page.wait_for_url("**/#estimate")
    page.focus("#compareAllToggle")
    page.keyboard.press("Space")
    assert page.is_visible("#allModelsPanel")
    page.select_option("#comparisonFilter", "eligible")
    assert not page.locator("#allModelsRows .is-ineligible").count()
    count = page.locator("#allModelsRows tr").count()
    page.select_option("#comparisonFilter", "excluded")
    assert page.locator("#allModelsRows .is-ineligible").count() + count == len(CATALOG["models"])
    assert "approval" in text("allModelsRows") and "Billed in" in text("allModelsRows")
    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 880})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.clock.set_fixed_time(datetime(2026, 12, 31, tzinfo=timezone.utc))
    quote("gemini-3.1-pro-preview", 10000, 0, 1, "2026-12-31")
    assert "Provisional" in text("priceStatus")
    quote("gpt-6.2-sol", 10000, 0, 1)
    assert amount("costPerRequest") == Decimal("0.02001")
    assert not errors, errors
    page.close()

    static = browser.new_page(java_script_enabled=False)
    static.goto(url)
    assert static.locator("#examples a").count() == 3 and static.locator("main noscript").is_visible()
    graph = json.loads(static.locator('script[type="application/ld+json"]').text_content())["@graph"]
    faq = next(item for item in graph if item["@type"] == "FAQPage")["mainEntity"]
    assert [q["name"] for q in faq] == static.locator("details summary").all_text_contents()
    assert [q["acceptedAnswer"]["text"] for q in faq] == static.locator("details p").all_text_contents()
    static.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(ROOT))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("SXF_CHROMIUM_PATH"))
            exercise(browser, f"http://127.0.0.1:{server.server_port}" + ROUTE)
            browser.close()
        server.shutdown()
    print("PASS: calculator tiers, precision, limits, dates, errors, mobile controls and static FAQ")
