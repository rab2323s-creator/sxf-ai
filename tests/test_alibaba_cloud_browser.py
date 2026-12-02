#!/usr/bin/env python3
"""Exercise the provider route in Chromium against the checkout or production."""

from datetime import datetime, timezone
from decimal import Decimal
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/providers/alibaba-cloud/"
WIDTHS = (320, 360, 390, 430, 768, 1024, 1440, 1920)
AS_OF = datetime.now(timezone.utc)
MODELS = [model for model in json.loads((ROOT / "data/model-pricing.json").read_text())["models"]
          if model["provider"] == "Alibaba Cloud"]
REFERENCES = json.loads((ROOT / "data/provider-page-content/alibaba-cloud-evidence.json").read_text())["models"]
WEIGHT_COUNT = sum(model.get("access", {}).get("open_weight") is True
                   or bool(REFERENCES.get(model["model_id"], {}).get("weights")) for model in MODELS)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def open_filters(page):
    panel = page.locator("[data-filter-panel]")
    if panel.get_attribute("open") is None:
        panel.locator("summary").click()
    return panel.locator("[data-filters]")


def check_page(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    errors, unexpected_requests, failed_requests = [], [], []
    page.on("pageerror", lambda event: errors.append(str(event)))
    page.on("console", lambda event: errors.append(event.text) if event.type == "error" else None)
    page.on("request", lambda request: unexpected_requests.append(request.url)
            if urlsplit(request.url).netloc != urlsplit(origin).netloc else None)
    page.on("response", lambda response: failed_requests.append(response.url) if response.status >= 400 else None)
    page.clock.set_fixed_time(AS_OF)
    response = page.goto(origin + ROUTE, wait_until="networkidle")
    assert response.status == 200
    expect(page.get_by_role("heading", level=1)).to_have_count(1)
    expect(page.get_by_role("heading", name="Alibaba Cloud Qwen Models & API Pricing")).to_be_visible()
    assert page.locator("link[rel=canonical]").get_attribute("href") == "https://sxf.si" + ROUTE
    assert "noindex" not in page.locator("meta[name=robots]").get_attribute("content")
    if "x-robots-tag" in response.headers:
        assert "noindex" not in response.headers["x-robots-tag"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    expect(page.locator("[data-qwen-lab]")).to_be_visible()
    expect(page.locator('[data-coverage="tracked"]')).to_have_text(str(len(MODELS)))
    expect(page.locator('[data-coverage="weights"]')).to_have_text(str(WEIGHT_COUNT))
    expect(page.locator("[data-filter-count]")).to_have_text(f"{len(MODELS)} of {len(MODELS)} models")
    for badge in page.locator("[data-rate-check]").all():
        reviewed = badge.get_attribute("data-rate-check")
        interval = badge.get_attribute("data-interval")
        if reviewed and interval:
            age = (AS_OF.date() - datetime.fromisoformat(reviewed).date()).days
            expect(badge).to_have_text("Within review window" if 0 <= age < int(interval) else "Reverification due")
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("main")).to_be_focused()
    page.evaluate("document.activeElement.blur(); window.scrollTo(0, 0)")


    if width in (320, 390, 1440, 1920):
        axe = os.environ.get("SXF_AXE_SCRIPT")
        if axe:
            page.add_script_tag(path=axe)
            violations = page.evaluate("""async () => (await axe.run(document, {
                runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']}
            })).violations.map(({id, nodes}) => [id, nodes.map(node => node.target)])""")
            assert not violations, (width, violations)

    screenshots = os.environ.get("SXF_ALIBABA_SCREENSHOTS")
    if screenshots:
        path = Path(screenshots)
        path.mkdir(parents=True, exist_ok=True)
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=path / f"alibaba-{width}-overview.png")
        if width in (390, 1440):
            page.locator("#explorer").screenshot(path=path / f"alibaba-{width}-explorer.png")
            page.locator("#cost-lab").screenshot(path=path / f"alibaba-{width}-cost-lab.png")
    if width in (320, 390, 1440, 1920):
        filters = open_filters(page)
        query = filters.get_by_role("searchbox")
        rows = page.locator("[data-model-table] tbody tr:visible")
        searched = MODELS[0]["model_id"]
        matches = sum(searched.casefold() in " ".join((model["model"], model["model_id"], model.get("family", ""),
                      " ".join(model.get("aliases", [])), model.get("positioning", ""))).casefold() for model in MODELS)
        query.fill(searched)
        expect(rows).to_have_count(matches)
        assert "#explorer?query=" in page.url
        page.reload(wait_until="networkidle")
        expect(query).to_have_value(searched)
        expect(rows).to_have_count(matches)
        query.fill("__missing-alibaba-fixture-id__")
        expect(page.locator("[data-filter-empty]")).to_be_visible()
        filters.get_by_role("button", name="Reset filters").click()
        expect(rows).to_have_count(len(MODELS))
        if WEIGHT_COUNT:
            filters.get_by_label("Access").select_option("Downloadable weights")
            expect(rows).to_have_count(WEIGHT_COUNT)
        filters.get_by_role("button", name="Reset filters").click()
        filters.get_by_label("Sort models").select_option("context")
        largest = max(MODELS, key=lambda model: model.get("context_window") or 0)
        expect(rows.first).to_have_attribute("data-model-id", largest["model_id"])
        rows.first.get_by_text("Evidence", exact=True).click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width

        lab = page.locator("[data-qwen-lab]")
        estimate = lab.get_by_role("button", name="Estimate cost")
        date_mode = lab.get_by_label("Rate date")
        initial = date_mode.input_value()
        if initial == "current":
            expect(lab.get_by_text("Current eligible estimate", exact=False).first).to_be_visible()
        else:
            expect(date_mode).to_have_value("recorded")
        lab.get_by_role("button", name="Load recorded example").click()
        expect(date_mode).to_have_value("recorded")
        expect(lab.get_by_text("Recorded estimate", exact=False).first).to_be_visible()
        date_mode.select_option("current")
        estimate.click()
        if page.locator("[data-current-coverage]").inner_text() == "0":
            expect(lab.get_by_text("Primary estimate unavailable.")).to_be_visible()
        lab.get_by_role("button", name="Load recorded example").click()
        lab.get_by_label("Cache-hit tokens per request").fill("5000")
        estimate.click()
        expect(lab.get_by_text("Cache hits and writes must fit inside the total input.").first).to_be_visible()

        for model in MODELS:
            for scope in model.get("pricing", {}).get("tiered", {}).get("scopes", []):
                if scope["scope"] != "International" or "Singapore" not in scope["regions"]:
                    continue
                tier = next((band for band in scope["tiers"] if band["min_input_tokens"] <= 4000
                             and (band["max_input_tokens"] is None or band["max_input_tokens"] >= 4000)), None)
                if tier is None:
                    continue
                lab.get_by_role("button", name="Load recorded example").click()
                lab.get_by_label("Primary model").select_option(model["model_id"])
                if model.get("pricing", {}).get("regional"):
                    date_mode.select_option("historical")
                lab.get_by_label("Compare with").select_option("")
                lab.get_by_label("Endpoint and scope").select_option(label="International · Singapore")
                estimate.click()
                monthly = (Decimal(str(tier["input"])) * 4000 + Decimal(str(tier["output"])) * 800)
                monthly *= Decimal(10000) / Decimal(str(model["pricing_basis"]["quantity"]))
                formatted = format(monthly, ",.8f").rstrip("0")
                whole, cents = formatted.split(".")
                expect(lab.locator(".qwen-estimated-cost")).to_have_text(f"${whole}.{cents.ljust(2, '0')} USD")

    specialist = page.locator("[data-specialist]")
    expect(specialist).to_be_visible()
    for model, count, amount in (("qwen-image-2.1-pro", "1000", "$40.00"),
                                 ("qwen3-tts-flash", "100000", "$1.00"),
                                 ("qwen3-asr-flash", "3600", "$0.126")):
        specialist.get_by_label("Specialist model").select_option(model)
        specialist.get_by_label("Endpoint and scope").select_option(label="International · Singapore")
        specialist.get_by_label("Rate date").select_option("recorded")
        specialist.get_by_label("Monthly units").fill(count)
        specialist.get_by_role("button", name="Estimate specialist cost").click()
        expect(specialist.locator("[data-specialist-status]")).to_have_text(
            amount + " USD estimated per month for this dimension")
    lab = page.locator("[data-qwen-lab]")
    lab.get_by_role("button", name="Load recorded example").click()
    lab.get_by_label("Primary model").select_option("qwen3.8-27b")
    lab.get_by_label("Compare with").select_option("")
    lab.get_by_label("Endpoint and scope").select_option(label="International · Singapore")
    lab.get_by_role("button", name="Estimate cost").click()
    expect(lab.locator(".qwen-estimated-cost")).to_have_text("$44.00 USD")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width

    assert not errors, (width, errors)
    assert not unexpected_requests, (width, unexpected_requests)
    assert not failed_requests, (width, failed_requests)
    page.close()


def main():
    production = os.environ.get("SXF_ALIBABA_ORIGIN")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        origin = production or f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("SXF_CHROMIUM_PATH"))
            for width in WIDTHS:
                check_page(browser, origin, width)
            page = browser.new_page(java_script_enabled=False, viewport={"width": 390, "height": 900})
            assert page.goto(origin + ROUTE).status == 200
            expect(page.locator("[data-model-table] tbody tr:visible")).to_have_count(len(MODELS))
            expect(page.get_by_role("heading", name="Alibaba Cloud Token Plan")).to_be_visible()
            expect(page.locator("[data-filters]")).to_be_hidden()
            expect(page.locator("[data-qwen-lab]")).to_be_hidden()
            expect(page.get_by_text("Enable JavaScript to estimate costs.", exact=False)).to_be_visible()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("PASS: Alibaba Cloud Chromium at 8 widths, accessibility, filters, calculator and no-JavaScript content")


if __name__ == "__main__":
    main()
