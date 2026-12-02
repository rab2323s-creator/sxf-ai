#!/usr/bin/env python3
"""Exercise the provider route in Chromium against the checkout or production."""

from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/providers/alibaba-cloud/"
WIDTHS = (320, 360, 390, 430, 768, 1024, 1440, 1920)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def check_page(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    errors, unexpected_requests, failed_requests = [], [], []
    page.on("pageerror", lambda event: errors.append(str(event)))
    page.on("console", lambda event: errors.append(event.text) if event.type == "error" else None)
    page.on("request", lambda request: unexpected_requests.append(request.url)
            if urlsplit(request.url).netloc != urlsplit(origin).netloc else None)
    page.on("response", lambda response: failed_requests.append(response.url) if response.status >= 400 else None)
    page.clock.set_fixed_time(datetime(2026, 12, 2, tzinfo=timezone.utc))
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
    expect(page.locator(".qwen-estimated-cost")).to_have_text(["$15.136 USD", "$105.608 USD"])
    expect(page.locator("[data-rate-check]").first).to_have_text("Reverification due")
    expect(page.locator("[data-filter-count]")).to_have_text("3 of 3 models")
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
        filters = page.locator("[data-filters]")
        query = filters.get_by_role("searchbox")
        rows = page.locator("[data-model-table] tbody tr:visible")
        query.fill("coder-next")
        expect(rows).to_have_count(1)
        assert "#explorer?query=coder-next" in page.url
        page.reload(wait_until="networkidle")
        expect(query).to_have_value("coder-next")
        expect(rows).to_have_count(1)
        query.fill("unavailable")
        expect(page.locator("[data-filter-empty]")).to_be_visible()
        filters.get_by_role("button", name="Reset filters").click()
        expect(rows).to_have_count(3)
        filters.get_by_label("Access").select_option("Downloadable weights")
        expect(rows).to_have_count(2)
        filters.get_by_role("button", name="Reset filters").click()
        filters.get_by_label("Sort models").select_option("context")
        expect(rows.first).to_have_attribute("data-model-id", "qwen3.8-max")
        rows.first.get_by_text("Evidence", exact=True).click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width

        lab = page.locator("[data-qwen-lab]")
        estimate = lab.get_by_role("button", name="Estimate cost")
        lab.get_by_label("Rate date").select_option("current")
        estimate.click()
        expect(lab.get_by_text("Primary estimate unavailable.")).to_be_visible()
        expect(lab.get_by_text("Current estimate withheld.", exact=False).first).to_be_visible()
        lab.get_by_role("button", name="Load recorded example").click()
        lab.get_by_label("Endpoint and scope").select_option(label="International · Singapore")
        estimate.click()
        expect(lab.locator(".qwen-estimated-cost")).to_have_text(["$52.80 USD"])
        expect(lab.get_by_text("This endpoint and scope have no approved contract for the model.")).to_be_visible()
        lab.get_by_label("Cache-hit tokens per request").fill("5000")
        estimate.click()
        expect(lab.get_by_text("Cache hits and writes must fit inside the total input.").first).to_be_visible()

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
            expect(page.locator("[data-model-table] tbody tr:visible")).to_have_count(3)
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
