#!/usr/bin/env python3
"""Decision Lab browser journey. Set SXF_DECISION_LAB_ORIGIN to smoke test a deployment."""
import csv
import json
import os
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from threading import Thread
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/tools/ai-decision-lab/"
SCREENSHOTS = os.getenv("SXF_DECISION_LAB_SCREENSHOTS")
AXE = os.getenv("SXF_AXE_SCRIPT")
CANONICAL = "https://sxf.si" + ROUTE
origin = os.getenv("SXF_DECISION_LAB_ORIGIN", "").rstrip("/")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


if not origin:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"


def change(page, selector, text):
    control = page.locator(selector)
    control.fill(str(text))
    control.press("Tab")


def route(page, name, heading):
    page.locator(f'[data-view="{name}"]').click()
    expect(page.locator("#view-heading")).to_have_text(heading)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), name


def capture(page, name):
    if SCREENSHOTS:
        path = Path(SCREENSHOTS)
        path.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=path / f"{name}.png", full_page=True)


def audit(page, name):
    if not AXE:
        return
    page.evaluate(Path(AXE).read_text())
    failures = page.evaluate("""async () => (await axe.run('main', {
        runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}
    })).violations.map(({id, nodes}) => [id, nodes.map(node => node.target)])""")
    assert not failures, (name, failures)


def load(page):
    page.clock.set_fixed_time(datetime(2026, 12, 4, tzinfo=timezone.utc))
    response = page.goto(origin + ROUTE)
    assert response.status == 200
    expect(page.locator("#workspace")).to_be_visible()
    assert page.locator("link[rel=canonical]").get_attribute("href") == CANONICAL
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("SXF_CHROMIUM_PATH"))
    desktop = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
    errors = []
    requests = []
    failed = []
    desktop.on("pageerror", lambda error: errors.append(str(error)))
    desktop.on("requestfinished", lambda request: requests.append(request))
    desktop.on("response", lambda response: failed.append((response.url, response.status)) if response.status >= 400 else None)
    load(desktop)
    desktop.wait_for_load_state("load")
    first = desktop.evaluate("performance.now()")
    initial_bytes = sum(item.sizes()["responseBodySize"] for item in requests)
    assert 0 < initial_bytes < 950000, initial_bytes
    assert all(urlparse(item.url).netloc == urlparse(origin).netloc for item in requests)
    assert not any(item.url.endswith(("/data/model-evaluations.json", "/data/local-llm-catalog.json")) for item in requests)

    desktop.keyboard.press("Tab")
    expect(desktop.get_by_role("link", name="Skip to Decision Lab")).to_be_focused()
    desktop.keyboard.press("Enter")
    assert desktop.evaluate("location.hash") == "#lab-main"
    desktop.evaluate("scrollTo(0, 0)")
    capture(desktop, "desktop-requirements")
    audit(desktop, "desktop requirements")

    desktop.locator("#mode-advanced").focus()
    desktop.keyboard.press("Enter")
    expect(desktop.locator("#advanced-details")).to_have_attribute("open", "")
    desktop.locator("#reference-model").select_option("gpt-6-astra")
    change(desktop, "#workload-input", 2000)
    change(desktop, "#workload-cached", 1000)
    change(desktop, "#workload-output", 800)
    change(desktop, "#requests", 1000)
    # $10 per million uncached, $1 cache read, $50 output; 1,000 invocations cost $61.
    expect(desktop.locator("#summary .kpi").first).to_contain_text("$61.00")
    calculator_url = desktop.locator("a[href*='model=gpt-6-astra']").first.get_attribute("href")
    calc = browser.new_page()
    calc.goto(origin + calculator_url)
    expect(calc.locator("#requestsPerMonth")).to_have_value("1000")
    expect(calc.locator("#inputTokens")).to_have_value("2000")
    expect(calc.locator("#cachedTokens")).to_have_value("1000")
    expect(calc.locator("#costPerMonth")).to_contain_text("$61")
    calc.close()

    start = desktop.locator("#requests")
    timings = []
    for value in (1050, 1100, 1150, 1200, 1000):
        timings.append(desktop.evaluate("""value => {
          const field = document.getElementById('requests');
          const start = performance.now();
          field.value = value;
          field.dispatchEvent(new Event('change'));
          return performance.now() - start;
        }""", value))
    assert max(timings) < 1000, timings

    route(desktop, "architecture", "Workflow architecture")
    desktop.locator("#edit-baseline").click()
    desktop.locator("#add-component-type").select_option("review")
    desktop.get_by_role("button", name="Add component", exact=True).focus()
    desktop.keyboard.press("Enter")
    expect(desktop.locator("#active-view")).to_contain_text("reachable")
    change(desktop, "#node-step-1-minutes", 3)
    change(desktop, "#node-step-1-hourly", 60)
    desktop.locator("[name=from]").select_option("primary")
    desktop.locator("[name=to]").select_option("step-1")
    desktop.get_by_role("button", name="Add connection", exact=True).click()
    # 1,000 reviews × 3 minutes × $60/hour, in addition to the model.
    expect(desktop.locator("#summary .kpi").first).to_contain_text("$3,061.00")
    expect(desktop.get_by_role("region", name="Workflow diagram")).to_contain_text("Human review")
    audit(desktop, "architecture")
    capture(desktop, "desktop-architecture")

    route(desktop, "scenarios", "Scenario economics")
    desktop.locator("#economics-fields summary").click()
    change(desktop, "#econ-completion", 80)
    change(desktop, "#econ-acceptance", 50)
    # $3,061 divided by 400 accepted outcomes, displayed to two decimals.
    expect(desktop.locator("#summary .kpi").nth(2)).to_contain_text("$7.65")
    desktop.locator("#sensitivity").select_option("price")
    expect(desktop.get_by_role("region", name="Sensitivity estimates")).to_contain_text("$3,122.00")
    desktop.locator("#new-scenario").click()
    desktop.locator("#scenario-kind").select_option("growth")
    desktop.locator("#scenario-name").fill("Growth case")
    desktop.get_by_role("button", name="Create scenario").click()
    expect(desktop.locator("#scenario-select option:checked")).to_have_text("Growth case")
    expect(desktop.get_by_role("region", name="Saved scenario comparison")).to_contain_text("1,500")
    desktop.locator("#save-scenario").click()
    expect(desktop.locator("#message")).to_have_text("Saved on this browser.")

    route(desktop, "deployment", "Cloud and local deployment")
    desktop.locator("#local-artifact").select_option("ollama:qwen3:4b")
    change(desktop, "#local-acquisition", 3600)
    expect(desktop.locator("#active-view")).to_contain_text("Fits the configured memory screen")
    expect(desktop.get_by_role("region", name="Deployment costs")).to_contain_text("$100.00")

    route(desktop, "evidence", "Evidence and validation")
    expect(desktop.locator("#active-view")).to_contain_text("Project evaluation plan")
    change(desktop, "#measured-tested", 10)
    change(desktop, "#measured-completed", 10)
    change(desktop, "#measured-accepted", 6)
    expect(desktop.locator("#active-view")).to_contain_text("acceptance after completion 60%")

    desktop.locator("#report-button").click()
    expect(desktop.locator("#view-heading")).to_have_text("Decision report")
    audit(desktop, "report")
    with desktop.expect_download() as downloaded:
        desktop.locator("#export-json").click()
    scenario_json = downloaded.value.path().read_bytes()
    scenario = json.loads(scenario_json)
    assert scenario["version"] == 1 and scenario["requests"] == 1500 and len(scenario["edges"]) == 2
    with desktop.expect_download() as downloaded:
        desktop.locator("#export-report-json").click()
    engineering_report = json.loads(downloaded.value.path().read_bytes())
    assert engineering_report["reportVersion"] == 1 and engineering_report["scenario"] == scenario
    assert engineering_report["outcome"]["monthly"] == 4591.5
    with desktop.expect_download() as downloaded:
        desktop.locator("#export-csv").click()
    csv_rows = list(csv.reader(downloaded.value.path().read_text().splitlines()))
    assert ["Monthly budget (USD)", "250"] in csv_rows
    assert any("gpt-6-astra" in row for row in csv_rows)
    assert desktop.pdf(format="A4").startswith(b"%PDF")
    desktop.locator("#share-report").click()
    expect(desktop.get_by_role("dialog", name="Share this scenario")).to_be_visible()
    shared_url = desktop.locator("#share-link").input_value()
    assert shared_url.startswith(origin + ROUTE + "#scenario=")
    desktop.keyboard.press("Escape")
    assert desktop.url.endswith("#lab-main")
    restored = browser.new_page()
    restored.goto(shared_url)
    expect(restored.locator("#scenario-select option:checked")).to_have_text("Growth case")
    expect(restored.locator("#requests")).to_have_value("1500")
    restored.locator("#import-file").set_input_files({"name": "invalid.json", "mimeType": "application/json", "buffer": b"{}"})
    expect(restored.locator("#message")).to_contain_text("Invalid")
    restored.locator("#import-file").set_input_files({"name": "scenario.json", "mimeType": "application/json", "buffer": scenario_json})
    expect(restored.locator("#message")).to_contain_text("Scenario imported")
    restored.close()
    assert not errors, errors
    assert not failed, failed

    for viewport in (320, 390, 768):
        mobile = browser.new_page(viewport={"width": viewport, "height": 844}, is_mobile=True, has_touch=True)
        mobile.on("pageerror", lambda error: errors.append(str(error)))
        load(mobile)
        audit(mobile, f"requirements {viewport}")
        if viewport == 390:
            capture(mobile, "mobile-requirements")
        route(mobile, "architecture", "Workflow architecture")
        route(mobile, "scenarios", "Scenario economics")
        route(mobile, "deployment", "Cloud and local deployment")
        route(mobile, "evidence", "Evidence and validation")
        route(mobile, "report", "Decision report")
        mobile.close()
    assert not errors, errors

    nojs = browser.new_page(java_script_enabled=False)
    nojs.goto(origin + ROUTE)
    expect(nojs.get_by_role("heading", name="How Decision Lab works")).to_be_visible()
    expect(nojs.locator("#lab-loading")).to_be_hidden()
    assert nojs.locator("link[rel=canonical]").get_attribute("href") == CANONICAL
    assert len(json.loads(nojs.locator('script[type="application/ld+json"]').text_content())["@graph"]) == 2
    hrefs = {link.get_attribute("href") for link in nojs.locator("a[href^='/']").all()}
    for href in hrefs | {"/sitemap.xml", "/api/v1/models.json", "/tools/ai-decision-lab/lab.mjs"}:
        assert nojs.request.get(origin + href).ok, href
    sitemap = nojs.request.get(origin + "/sitemap.xml").text()
    assert f"<loc>{CANONICAL}</loc>" in sitemap
    for hub in ("/tools/", "/guides/how-to-choose-ai-model/"):
        assert ROUTE in nojs.request.get(origin + hub).text(), hub
    nojs.close()
    print(f"PASS: Desktop and 320/390/768px, keyboard, report/PDF, import/export/share, separate tool pricing parity. "
          f"Initial response bodies {initial_bytes:,} bytes, ready within {first:.0f} ms, "
          f"edit median {median(timings):.1f} ms, max {max(timings):.1f} ms. "
          f"axe {'executed' if AXE else 'skipped'}.")
