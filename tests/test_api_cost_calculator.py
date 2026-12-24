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
    page.goto(url.replace(ROUTE, "/models/"))
    page.click("#modelMobileFilterButton")
    page.click("#modelMoreFilters")
    page.select_option("#modelAccessFilter", "calculator")
    page.click("#modelMobileFilterClose")
    while page.is_visible("#modelShowMore"):
        page.click("#modelShowMore")
    explorer_ids = set(page.locator("[data-model-row]:not([hidden])").evaluate_all(
        "rows => rows.map(row => row.dataset.modelId)"))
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
    for field in ("costModel", "compareModel"):
        options = page.locator(f"#{field} option").evaluate_all("os => os.map(o => o.value).filter(Boolean)")
        assert set(options) == explorer_ids == set(CATALOG["calculator_policy"]["model_cost_selectable_ids"])
    assert "qwen4-max" not in explorer_ids and "claude-mythos-5-2" not in explorer_ids
    assert "gpt-rosalind-research" in explorer_ids
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    page.wait_for_url("**/#calculator")
    assert page.evaluate("document.activeElement.id === 'calculator'")
    assert page.locator("#calculator").bounding_box()["y"] >= page.locator("header").bounding_box()["height"]
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id === 'costModel'")
    for model, (last_short, low, high) in BANDS.items():
        check(model, last_short, low)
        check(model, last_short + 1, high)
    for model, rates in SINGLE.items():
        check(model, 4096, rates)
    for model in ("gemini-3.8-flash", "gemini-3.6-flash"):
        check(model, 4096, SINGLE[model], "2026-12-31")
        check(model, 4096, (1.5, .15, 7.5), "2027-01-01")

    for model, uncached, cached, output, reason in [
        ("mistral-large-4", 1000, 65, 1, "blocks of 64"),
        ("mistral-small-2603", 1000, 64, 1, "unconfirmed"),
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

    # An eligible prompt can have fewer billed reads than the minimum prefix.
    for model, minimum in {
        "gpt-6-sol": 1024, "gpt-6.2-sol": 1024, "gpt-5.6-terra": 1024,
        "claude-opus-5-6": 512, "claude-haiku-5-5": 512, "claude-fable-5-2": 512,
        "claude-sonnet-5": 1024, "claude-haiku-4-5-20251001": 4096,
        "gemini-4-neon": 4096, "gemini-3.8-flash": 4096, "qwen3.8-max": 1024,
    }.items():
        quote(model, minimum - 2, 1, 1)
        assert text("costPerRequest") == "—" and f"{minimum:,}" in text("rateProfile"), model
        quote(model, minimum - 1, 1, 1)
        assert amount("cachedCost") > 0 and "Assumes a cache hit" in text("calculatorWarning"), model
    quote("mistral-large-4", 0, 64, 1)
    assert amount("cachedCost") > 0 and "Provisional" in text("priceStatus")
    for model in ("grok-4.7", "gemini-3.5-flash-lite"):
        quote(model, 1, 1, 1)
        assert amount("cachedCost") > 0 and "No cache minimum verified" in text("calculatorWarning")
    quote("gemini-3.8-flash", 100, 1, 1, "2026-12-10")
    assert "Provisional" in text("priceStatus") and "2026-09-27" in text("priceStatus")
    assert "did not verify this earlier billing date" in text("priceStatus")
    assert "No cache minimum verified" in text("calculatorWarning")
    # The earlier snapshot contains Claude's minimum, but not the newer GPT prefix review.
    quote("gpt-6.2-sol", 100, 1, 1, "2026-12-15")
    assert amount("cachedCost") > 0 and "No cache minimum verified" in text("calculatorWarning")
    quote("claude-haiku-5-5", 100, 1, 1, "2026-12-15")
    assert text("costPerRequest") == "—" and "512" in text("rateProfile")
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
    quote("gpt-rosalind-research", 10000, 0, 10)
    assert "approval" in text("comparisonMonthlyDelta") and text("comparisonDelta") == "—"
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
    assert not page.locator("#allModelsRows tr").count()
    page.focus(".mobile-quote")
    page.keyboard.press("Enter")
    page.wait_for_url("**/#estimate")
    page.focus("#compareAllToggle")
    page.keyboard.press("Space")
    assert page.is_visible("#allModelsPanel")
    selected = page.locator("#allModelsRows tr.is-selected .all-model-price").first
    assert selected.text_content() == text("costPerRequest")
    quote("claude-haiku-5-5", 100001, 0, 500)
    assert selected.text_content() == text("costPerRequest")
    page.click("#compareAllToggle")
    quote("gpt-6.2-sol", 10000, 0, 1000)
    assert not page.locator("#allModelsRows tr").count()
    page.click("#compareAllToggle")
    assert selected.text_content() == text("costPerRequest") == "$0.03"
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
    title = "AI API Cost Calculator: Claude, Gemini & GPT | SXF / AI"
    description = ("Calculate Claude, Gemini and GPT API costs. Compare input, output "
                   "and cached token pricing per request, day or month.")
    h1 = "AI API Cost Calculator: Compare Model Pricing"
    assert static.locator("h1").all_text_contents() == [h1]
    assert static.title() == title
    assert static.locator('meta[name="description"]').get_attribute("content") == description
    for attribute, prefix in (("property", "og"), ("name", "twitter")):
        assert static.locator(f'meta[{attribute}="{prefix}:title"]').get_attribute("content") == title
        assert static.locator(f'meta[{attribute}="{prefix}:description"]').get_attribute("content") == description
    by_type = {node["@type"]: node for node in graph}
    assert by_type["WebPage"]["name"] == h1
    assert by_type["WebApplication"]["name"] == "AI API Cost Calculator"
    for node_type in ("WebPage", "WebApplication"):
        assert by_type[node_type]["description"] == description
    faq = by_type["FAQPage"]["mainEntity"]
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
