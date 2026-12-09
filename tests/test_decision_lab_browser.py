#!/usr/bin/env python3
"""AI Project Cost Calculator browser journey. Set SXF_DECISION_LAB_ORIGIN to smoke test a deployment."""
import base64
import csv
import json
import os
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from threading import Thread
from time import perf_counter_ns, sleep
from urllib.parse import unquote, urlparse

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
ROUTE = "/tools/ai-project-cost-calculator/"
SCREENSHOTS = os.getenv("SXF_DECISION_LAB_SCREENSHOTS")
AXE = os.getenv("SXF_AXE_SCRIPT")
BASELINE = os.getenv("SXF_LAB_BASELINE_DIR")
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
    expect(page.locator("#workspace")).to_have_attribute("aria-busy", "false")
    expect(page.locator("#project")).to_be_visible()
    assert page.locator("link[rel=canonical]").get_attribute("href") == CANONICAL
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")


EDIT_BUDGET_MS = 180
WORKSPACE_KEY = "sxf-decision-lab-v1"

def edit_duration(page, requests, delay=0):
    start = perf_counter_ns()
    if delay:
        # Keep the deliberately slow control on the same host clock as the gate.
        sleep(delay / 1000)
    page.evaluate("""requests => {
      const field = document.getElementById('requests');
      field.value = requests;
      field.dispatchEvent(new Event('change'));
    }""", requests)
    return (perf_counter_ns() - start) / 1e6

def assert_edit_budget(duration):
    assert duration < EDIT_BUDGET_MS, f"Edit time {duration:.1f} ms exceeds {EDIT_BUDGET_MS} ms"

def check_modalities(browser):
    page = browser.new_page()
    load(page)
    page.locator("#deployment").select_option("local")
    page.locator("#mode-advanced").click()
    page.locator("#capabilities").select_option([])
    page.locator("#output-media").select_option([])
    change(page, "#workload-input", 0)
    change(page, "#workload-output", 0)
    catalog = page.request.get(origin + "/api/v1/models.json").json()["models"]
    transitions = page.request.get(origin + "/data/model-lifecycle.json").json()["transitions"]
    redirected = {row["model_id"] for row in transitions if row["kind"] == "redirected" and row["effective_at"] <= "2026-12-04"}
    base = [m for m in catalog if m["access"]["self_hostable"] and m["lifecycle"]["status"] != "deprecated" and m["model_id"] not in redirected]
    if page.locator("#show-models").is_visible():
        page.locator("#show-models").click()
    def eligible_ids():
        return {value.rsplit(" · ", 1)[-1] for value in page.get_by_role("region", name="Eligible models").locator("th[scope=row] small").all_text_contents()}
    for media in ("text", "audio", "image", ""):
        expected = {m["model_id"] for m in base if not media or media in m.get("modalities", {}).get("input", [])}
        page.locator("#input-mode").select_option(media)
        assert eligible_ids() == expected, (media, eligible_ids(), expected)
        page.locator("#input-media").select_option([media] if media else [])
        assert eligible_ids() == expected, media
    page.locator("#input-media").select_option(["text", "image"])
    expect(page.locator("#input-mode")).to_have_value("multiple")
    page.locator("#input-mode").select_option("")
    assert eligible_ids() == {m["model_id"] for m in base}
    page.close()

def check_recovery(browser, scenario):
    page = browser.new_page(accept_downloads=True)
    load(page)
    import_url = origin + ROUTE + "?v=1&project=rag&deployment=api"
    saved = [dict(scenario, name=f"Saved {i}") for i in range(11)]
    raw = json.dumps({"active": 10, "scenarios": saved})
    page.evaluate("([key, raw])=>localStorage.setItem(key,raw)", [WORKSPACE_KEY, raw])
    page.goto(import_url)
    expect(page.locator("#scenario-select option")).to_have_count(12)
    page.locator("#save-scenario").click()
    page.reload()
    expect(page.locator("#scenario-select option")).to_have_count(12)
    expect(page.locator("#scenario-select option:checked")).to_have_text("Model selection worksheet")
    before = page.evaluate("key=>localStorage.getItem(key)", WORKSPACE_KEY)
    page.goto(import_url.replace("rag", "coding"))
    expect(page.locator("#message")).to_contain_text("workspace has 12")
    expect(page.locator("#scenario-select option")).to_have_count(12)
    assert page.evaluate("key=>localStorage.getItem(key)", WORKSPACE_KEY) == before
    corrupt = json.dumps({"active": 2, "scenarios": [saved[0], {"version": 500}, saved[1]]})
    page.evaluate("([key, raw])=>localStorage.setItem(key,raw)", [WORKSPACE_KEY, corrupt])
    page.goto(origin + ROUTE)
    expect(page.locator("#scenario-select option:checked")).to_have_text("Saved 1")
    expect(page.locator("#scenario-select option")).to_have_count(2)
    expect(page.locator("#message")).to_contain_text("1 unreadable")
    page.locator("#save-scenario").click()
    page.reload()
    expect(page.locator("#scenario-select option")).to_have_count(2)
    page.locator("#recovery-button").click()
    with page.expect_download() as downloaded:
        page.locator("#download-recovery").click()
    assert downloaded.value.path().read_text() == corrupt
    page.locator("#restore-readable").click()
    expect(page.locator("#recovery-status")).to_contain_text("0 scenarios added")
    page.keyboard.press("Escape")
    page.locator("#save-scenario").click()
    assert page.evaluate("localStorage.getItem('sxf-decision-lab-recovery')") == corrupt
    page.close()

def check_blur_during_render(browser):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    load(page)
    page.evaluate("""() => {
      const field = document.getElementById('requests');
      field.focus();
      field.value = '12000';
      const view = document.getElementById('active-view');
      const replace = view.replaceChildren;
      // Model Chromium committing a focused input while replacing the view.
      view.replaceChildren = function (...children) {
        delete view.replaceChildren;
        field.dispatchEvent(new Event('change'));
        return replace.apply(view, children);
      };
      const priority = document.getElementById('priority');
      priority.value = 'evidence';
      priority.dispatchEvent(new Event('change'));
    }""")
    expect(page.locator("#requests")).to_have_value("12000")
    expect(page.locator("#priority")).to_have_value("evidence")
    page.locator("#save-scenario").click()
    assert page.evaluate("JSON.parse(localStorage.getItem('sxf-decision-lab-v1')).scenarios[0].requests") == 12000
    assert not errors, errors
    page.close()

def check_workflow_protections(browser):
    page = browser.new_page()
    load(page)
    route(page, "architecture", "Workflow architecture")
    page.locator("#edit-baseline").click()
    page.locator("#add-component-type").select_option("review")
    page.get_by_role("button", name="Add component", exact=True).click()
    change(page, "#node-step-1-minutes", 1)
    change(page, "#node-step-1-hourly", 60)
    page.locator("[name=from]").select_option("primary")
    page.locator("[name=to]").select_option("step-1")
    page.get_by_role("button", name="Add connection", exact=True).click()
    original = page.locator("#summary .kpi strong").first.inner_text()
    route(page, "scenarios", "Scenario economics")
    page.locator("#economics-fields summary").click()
    change(page, "#econ-reviewRate", 100)
    change(page, "#econ-reviewMinutes", 1)
    change(page, "#econ-reviewHourly", 60)
    expect(page.locator("#active-view")).to_contain_text("Graph and project-wide review are both active")
    page.locator("#review-layers").select_option("graph")
    expect(page.locator("#summary .kpi strong").first).to_have_text(original)
    page.locator("#new-scenario").click()
    page.locator("#scenario-kind").select_option("reliable")
    page.get_by_role("button", name="Create scenario").click()
    route(page, "architecture", "Workflow architecture")
    page.locator("#node-step-1 summary").click()
    expect(page.locator("#node-step-1-failure")).to_have_value("0")
    expect(page.locator("#node-step-1-retries")).to_have_value("0")
    page.locator("#node-primary summary").click()
    expect(page.locator("#node-primary-retries")).to_have_value("1")
    route(page, "scenarios", "Scenario economics")
    page.locator("#opt-premium").select_option("gpt-6-astra")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.get_by_role("button", name="Apply One model").click()
    expect(page.locator("#view-heading")).to_have_text("Scenario economics")

    failed_once = []
    def fetch_artifacts(network_route):
        if not failed_once:
            failed_once.append(True)
            network_route.abort()
        else:
            network_route.fallback()
    page.route("**/data/local-llm-catalog.json", fetch_artifacts)
    route(page, "deployment", "Cloud and local deployment")
    page.get_by_role("button", name="Retry artifact catalog").click()
    expect(page.locator("#local-artifact option").nth(1)).to_be_attached()
    page.close()

def check_intelligence(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    load(page)
    expect(page.locator("#scenario-select option").first).to_have_text("My project")
    page.locator("#mode-advanced").click()
    page.locator("#reference-model").select_option("gpt-6-astra")
    change(page, "#workload-input", 2000)
    change(page, "#workload-output", 800)
    change(page, "#requests", 1000)
    expect(page.locator("#summary .kpi strong").first).to_have_text("$60.00")
    change(page, "#requests", 0)
    change(page, "#budget", -1)
    expect(page.locator("#requests")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#budget")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#summary .kpi strong").first).to_have_text("$60.00")
    route(page, "report", "Decision report")
    expect(page.locator("#invalid-edits")).to_contain_text("Results are based on the last valid inputs.")
    expect(page.locator("#export-report-json")).to_be_disabled()
    expect(page.locator("#export-csv")).to_be_disabled()
    expect(page.locator("#print-report")).to_be_disabled()
    page.get_by_role("button", name="Go to Requests per month").click()
    expect(page.locator("#requests")).to_have_value("0")
    expect(page.locator("#requests")).to_be_focused()
    change(page, "#requests", 1000)
    expect(page.locator("#invalid-edits")).to_be_visible()
    change(page, "#budget", 50)
    expect(page.locator("#invalid-edits")).to_be_hidden()
    change(page, "#requests", -1)
    page.locator("#discard-invalid-edits").click()
    expect(page.locator("#requests")).to_have_value("1000")
    expect(page.locator("#invalid-edits")).to_be_hidden()
    page.get_by_role("button", name="Explore budget targets").click()
    expect(page.locator("#decision-targets")).to_have_attribute("open", "")
    started = perf_counter_ns()
    page.locator("#calculate-targets").click()
    budget_row = page.get_by_role("row", name="Monthly requests", exact=False)
    expect(budget_row).to_contain_text("833")
    expect(budget_row).to_contain_text("$49.98")
    target_ms = (perf_counter_ns() - started) / 1e6
    capture(page, "desktop-budget-targets")
    if SCREENSHOTS:
        page.locator("#decision-targets").screenshot(path=Path(SCREENSHOTS) / "desktop-target-panel.png")
    audit(page, "budget targets")
    page.locator("#try-requests").click()
    expect(page.locator("#scenario-select option").nth(1)).to_contain_text("Monthly requests")
    page.locator("#comparison-options summary").click()
    started = perf_counter_ns()
    page.locator("#explain-difference").click()
    expect(page.get_by_role("region", name="Recurring cost bridge")).to_contain_text("-$10.02")
    diff_ms = (perf_counter_ns() - started) / 1e6

    # Each scenario supplies its own completion and acceptance.
    page.locator("#economics-fields summary").click()
    change(page, "#econ-completion", 85)
    change(page, "#econ-acceptance", 80)
    page.locator("#scenario-select").select_option("0")
    change(page, "#econ-completion", 95)
    change(page, "#econ-acceptance", 90)
    page.locator("#outcome-mode").select_option("accepted")
    change(page, "#outcome-goal", 855)
    started = perf_counter_ns()
    page.locator("#calculate-outcomes").click()
    outcome = page.get_by_role("region", name="Outcome cost and feasibility")
    expect(outcome).to_contain_text("1,258")
    expect(outcome).to_contain_text("$75.48")
    expect(outcome).to_contain_text("85.5%")
    expect(outcome).to_contain_text("68%")
    outcome_ms = (perf_counter_ns() - started) / 1e6
    expect(page.get_by_text("Higher estimated cost under stated assumptions", exact=False)).to_be_visible()
    page.locator("#explain-difference").click()
    capture(page, "desktop-scenario-outcomes")
    audit(page, "scenario difference and outcomes")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
    outcome.scroll_into_view_if_needed()
    assert outcome.evaluate("element => element.scrollWidth <= element.clientWidth + 1")
    audit(page, "mobile outcome comparison")
    capture(page, "mobile-outcome-comparison")
    if SCREENSHOTS:
        outcome.screenshot(path=Path(SCREENSHOTS) / "mobile-outcome-table.png")
    route(page, "report", "Decision report")
    with page.expect_download() as downloaded:
        page.locator("#export-report-json").click()
    report = json.loads(downloaded.value.path().read_text())
    assert report["workflowModels"][0]["modelId"] == "gpt-6-astra"
    print(f"Decision actions to visible result: targets {target_ms:.1f} ms, diff {diff_ms:.1f} ms, outcomes {outcome_ms:.1f} ms.")
    assert report["outcomeComparison"]["sides"][1]["requests"] == 1258
    assert abs(report["scenarioDiff"]["monthly"] + 10.02) < 1e-8
    with page.expect_download() as downloaded:
        page.locator("#export-csv").click()
    assert ["Projected monthly requests", "1000", "1258"] in list(csv.reader(downloaded.value.path().open()))
    assert page.pdf(format="A4").startswith(b"%PDF")
    assert not errors, errors
    page.close()



def check_measurement_applicability(browser):
    page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
    load(page)
    page.locator("#mode-advanced").click()
    page.locator("#reference-model").select_option("claude-opus-5-5")
    change(page, "#requests", 1000)
    change(page, "#budget", 500)
    route(page, "scenarios", "Scenario economics")
    page.locator("#economics-fields summary").click()
    change(page, "#econ-reviewRate", 100)
    change(page, "#econ-reviewMinutes", 3)
    change(page, "#econ-reviewHourly", 60)
    route(page, "evidence", "Evidence and validation")
    for field, counts in [("tested", 200), ("completed", 190), ("accepted", 171)]:
        change(page, f"#measured-{field}", counts)
    page.locator("#record-measurement").click()
    expect(page.get_by_text("Recorded sample applies to this configuration.", exact=True)).to_be_visible()
    expect(page.get_by_text("end-to-end acceptance 85.5%", exact=False)).to_be_visible()
    page.locator("#use-measured-estimate").click()

    def review_duration(minutes):
        route(page, "scenarios", "Scenario economics")
        page.locator("#economics-fields summary").click()
        change(page, "#econ-reviewMinutes", minutes)

    review_duration(1.98)
    route(page, "evidence", "Evidence and validation")
    expect(page.get_by_text("Historical sample · configuration changed.")).to_be_visible()
    expect(page.get_by_text("Sample counts: 200 tested, 190 completed, 171 accepted.")).to_be_visible()
    expect(page.locator("#use-measured-estimate")).to_be_disabled()
    change(page, "#recorded-sample-notes", "Historical test notes")
    expect(page.locator("#use-measured-estimate")).to_be_disabled()
    capture(page, "release-historical-sample-mobile")
    audit(page, "historical measurement")

    review_duration(3)
    route(page, "evidence", "Evidence and validation")
    expect(page.get_by_text("Recorded sample applies to this configuration.", exact=True)).to_be_visible()
    route(page, "scenarios", "Scenario economics")
    page.locator("#decision-targets summary").click()
    page.locator("#calculate-targets").click()
    page.locator("#try-project-review").click()
    page.locator("#comparison-options summary").click()
    page.locator("#outcome-measured-a").check()
    page.locator("#outcome-measured-b").check()
    page.locator("#calculate-outcomes").click()
    comparison = page.get_by_role("region", name="Outcome cost and feasibility")
    expect(comparison).to_contain_text("85.5%")
    expect(comparison).to_contain_text("79.95% to 89.71%")
    expect(comparison).to_contain_text("Unverified historical sample")
    expect(comparison).to_contain_text("Missing outcome assumptions")
    assert comparison.evaluate("element => element.scrollWidth <= element.clientWidth + 1")

    route(page, "report", "Decision report")
    with page.expect_download() as downloaded:
        page.locator("#export-report-json").click()
    report = json.loads(downloaded.value.path().read_text())
    assert report["measuredSample"]["state"] == "unverified"
    assert report["measuredSample"]["rates"] is None
    assert report["outcomeComparison"]["sides"][1]["assumed"]["interval"] is None
    capture(page, "release-historical-report-mobile")
    with page.expect_download() as downloaded:
        page.locator("#export-csv").click()
    with downloaded.value.path().open() as exported:
        assert ["Sample applicability", "Unverified historical sample"] in list(csv.reader(exported))

    route(page, "evidence", "Evidence and validation")
    page.locator("#restart-measurement").click()
    expect(page.locator("#measured-tested")).to_have_value("")
    for field, counts in [("tested", 100), ("completed", 96), ("accepted", 90)]:
        change(page, f"#measured-{field}", counts)
    page.locator("#record-measurement").click()
    expect(page.get_by_text("end-to-end acceptance 90%", exact=False)).to_be_visible()
    page.locator("#save-scenario").click()
    load(page)
    route(page, "evidence", "Evidence and validation")
    expect(page.get_by_text("end-to-end acceptance 90%", exact=False)).to_be_visible()
    page.close()

def check_document_and_deployment(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    load(page)
    page.locator("#project").select_option("pdf")
    expect(page.locator("#input-mode")).to_have_value("PDF")
    expect(page.get_by_text("Estimate provider-metered PDF tokens", exact=False)).to_be_visible()
    page.locator("#project").select_option("documents")
    expect(page.locator("#input-mode")).to_have_value("document")
    expect(page.get_by_text("Use the provider’s billed pages", exact=False)).to_be_visible()
    page.locator("#project").select_option("document-rag")
    route(page, "architecture", "Workflow architecture")
    page.locator("#document-rag-starter").click()
    expect(page.locator("#node-extract summary")).to_be_visible()
    expect(page.locator("#node-index-embedding summary")).to_be_visible()
    page.locator("#node-extract summary").click()
    change(page, "#node-extract-units", 2)
    page.locator("#node-extract-remove").click()
    expect(page.locator("#node-extract")).to_have_count(0)
    page.locator("#undo-component").click()
    expect(page.locator("#node-extract-units")).to_have_value("2")
    expect(page.get_by_text("Document extraction", exact=False).first).to_be_visible()
    route(page, "deployment", "Cloud and local deployment")
    page.locator("#deployment-api-reference").select_option("gpt-6-astra")
    expect(page.get_by_text("Comparison selection · GPT-6 Astra", exact=False)).to_be_visible()
    expect(page.locator("#local-artifact option").nth(1)).to_be_attached()
    page.locator("#local-artifact").select_option(index=1)
    change(page, "#local-throughput", 1)
    expect(page.get_by_text("Entered throughput applies to this configuration.")).to_be_visible()
    change(page, "#local-vram", 32)
    expect(page.get_by_text("Historical throughput from a different configuration. Previously entered", exact=False)).to_be_visible()
    page.locator("#local-measurement-original summary").click()
    expect(page.get_by_role("region", name="Throughput configuration")).to_contain_text("GPU memory per device · changed")
    route(page, "requirements", "Project requirements")
    expect(page.get_by_text("Historical throughput from a different configuration.", exact=False)).to_be_visible()
    route(page, "deployment", "Cloud and local deployment")
    change(page, "#local-vram", 24)
    expect(page.get_by_text("Entered throughput applies to this configuration.")).to_be_visible()
    capture(page, "desktop-deployment-reference")
    assert not errors, errors
    page.close()



def check_starters(browser):
    for label, preset, heading in [
        ("Documents or RAG", "document-rag", "Project requirements"),
        ("Multi-model AI agent", "agent", "Workflow architecture"),
        ("Cloud versus local", "local", "Cloud and local deployment"),
    ]:
        page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
        load(page)
        page.get_by_role("button", name=label, exact=True).focus()
        page.keyboard.press("Enter")
        expect(page.locator("#view-heading")).to_have_text(heading)
        expect(page.locator("#view-heading")).to_be_focused()
        expect(page.locator("#summary .kpi strong").first).not_to_have_text("—")
        expect(page.locator("#scenario-select option")).to_have_count(1)
        if preset == "document-rag":
            expect(page.locator("#project")).to_have_value(preset)
        elif preset == "agent":
            expect(page.get_by_role("region", name="Workflow diagram")).to_contain_text("80%")
            expect(page.get_by_role("region", name="Workflow diagram")).to_contain_text("20%")
        else:
            expect(page.locator("#local-throughput")).to_have_value("")
            expect(page.get_by_text("Throughput missing.", exact=True)).to_be_visible()
            expect(page.get_by_text("Costs awaiting user confirmation.", exact=True)).to_be_visible()
            page.locator("#local-artifact").select_option("ollama:qwen3:4b")
            change(page, "#local-utilization", 25)
            change(page, "#local-throughput", 0.000001)
            expect(page.get_by_role("heading", name="Insufficient estimated capacity")).to_be_visible()
            change(page, "#local-throughput", 10)
            expect(page.get_by_text("Entered throughput applies to this configuration.")).to_be_visible()
            page.locator("#local-costsConfirmed").check()
            expect(page.get_by_role("heading", name="Capacity sufficient under entered assumptions")).to_be_visible()
            capture(page, "mobile-entered-capacity")
            page.get_by_role("button", name="Use local deployment in workflow").click()
            route(page, "report", "Decision report")
            with page.expect_download() as downloaded:
                page.locator("#export-report-json").click()
            report = json.loads(downloaded.value.path().read_bytes())
            assert report["localCapacity"]["state"] == "sufficient"
            assert report["localCapacity"]["throughputSource"] == "User-entered"
            assert report["localCapacity"]["costsConfirmed"] is True
            with page.expect_download() as downloaded:
                page.locator("#export-csv").click()
            assert ["Local throughput source", "User-entered"] in list(csv.reader(downloaded.value.path().read_text().splitlines()))
            page.emulate_media(media="print")
            expect(page.get_by_text("Capacity sufficient under entered assumptions", exact=False).last).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), label
        page.close()


def check_project_privacy(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
    records, sockets = [], []
    phase = "initial load"
    context.on("request", lambda request: records.append((phase, request)))
    page = context.new_page()
    page.on("websocket", lambda socket: sockets.append(socket.url))
    load(page)
    expect(page.get_by_text("Calculations and saved scenarios stay in this browser.", exact=False)).to_be_visible()
    assert {urlparse(request.url).path for _, request in records} >= {"/api/v1/models.json", "/data/model-lifecycle.json"}

    phase = "onboarding and project creation"
    starter = page.get_by_role("button", name="Chatbot or customer support")
    expect(starter).to_be_visible()
    starter.click()
    expect(page.locator("#project")).to_have_value("support")
    expect(page.locator("#summary .kpi strong").first).not_to_have_text("—")
    page.locator("#new-scenario").click()
    project_name = "PrivacyProbeProjectZx42"
    page.locator("#scenario-name").fill(project_name)
    page.get_by_role("button", name="Create scenario").click()
    expect(page.locator("#scenario-select option:checked")).to_have_text(project_name)

    phase = "editing"
    change(page, "#requests", 9281743)
    page.locator("#mode-advanced").click()
    change(page, "#workload-input", 1837264)
    phase = "saving"
    page.locator("#save-scenario").click()
    expect(page.locator("#message")).to_have_text("Saved on this browser.")

    phase = "scenario JSON"
    route(page, "report", "Decision report")
    with page.expect_download() as downloaded:
        page.locator("#export-json").click()
    payload = json.loads(downloaded.value.path().read_bytes())
    assert payload["name"] == project_name
    assert payload["requests"] == 9281743, payload["requests"]
    assert payload["workload"]["input"] == 1837264, payload["workload"]["input"]
    payload["name"] = "PrivacyProbeImportQv93"
    payload["measurements"]["notes"] = "PrivacyProbeNotesKm17"
    phase = "JSON import"
    page.locator("#import-file").set_input_files({
        "name": "privacy-fixture.json", "mimeType": "application/json", "buffer": json.dumps(payload).encode()
    })
    expect(page.locator("#scenario-select option:checked")).to_have_text(payload["name"])
    expect(page.locator("#active-view")).to_contain_text(payload["measurements"]["notes"])

    phase = "share link generation"
    page.locator("#share-report").click()
    share_url = page.locator("#share-link").input_value()
    fragment = urlparse(share_url).fragment.removeprefix("scenario=")
    assert json.loads(base64.urlsafe_b64decode(fragment + "=" * (-len(fragment) % 4))) == payload
    page.keyboard.press("Escape")
    assert urlparse(page.url).fragment == ""

    phase = "report JSON and CSV"
    for selector in ("#export-report-json", "#export-csv"):
        with page.expect_download() as downloaded:
            page.locator(selector).click()
        assert payload["name"].encode() in downloaded.value.path().read_bytes()
    phase = "print and PDF"
    assert page.pdf(format="A4").startswith(b"%PDF")
    phase = "opening the share link"
    shared = context.new_page()
    shared.on("websocket", lambda socket: sockets.append(socket.url))
    shared.goto(share_url)
    expect(shared.locator("#scenario-select option:checked")).to_have_text(payload["name"])
    expect(shared.locator("#quick-start")).to_have_count(0)

    markers = (project_name, payload["name"], payload["measurements"]["notes"], "9281743", "1837264", fragment)
    reference_data = {"/api/v1/models.json", "/data/model-lifecycle.json", "/data/model-evaluations.json", "/data/local-llm-catalog.json"}
    for stage, request in records:
        url = urlparse(request.url)
        assert url.netloc == urlparse(origin).netloc, (stage, request.url)
        assert request.method in {"GET", "HEAD"} and request.post_data is None, (stage, request.url)
        assert not url.fragment, (stage, request.url)
        if request.resource_type in {"fetch", "xhr"}:
            assert url.path in reference_data and not url.query, (stage, request.url)
        headers = request.all_headers()
        transmitted = unquote(request.url + " " + json.dumps(headers))
        assert not any(marker in transmitted for marker in markers), stage
    assert not sockets, sockets
    print(f"PASS: privacy audit inspected {len(records)} requests including URLs, headers, methods and bodies. "
          "The project name, notes, workload, and share payload never appeared in a network request.")
    context.close()

def measure_layout(browser, target=origin, before=False):
    scores = {}
    monitor = """window.sxfShifts = [];
      new PerformanceObserver(list => {
        for (const entry of list.getEntries()) if (!entry.hadRecentInput)
          window.sxfShifts.push([entry.startTime, entry.value]);
      }).observe({type:'layout-shift', buffered:true});"""
    for width in (320, 390, 768, 1440):
        scores[width] = []
        for attempt in range(5 if width in (390, 1440) else 1):
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.add_init_script(monitor)
            if before:
                page.goto(target + (ROUTE if (Path(BASELINE) / ROUTE.lstrip("/") / "index.html").is_file() else "/tools/ai-decision-lab/"))
                expect(page.locator("#project")).to_be_visible()
            else:
                load(page)
            # Let the layout observer deliver the frame containing the ready workspace.
            page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            score = page.evaluate("""() => {
              let max=0, total=0, start=-1, previous=-1;
              for (const [time,value] of window.sxfShifts) {
                if (start<0 || time-previous>1000 || time-start>5000) { start=time; total=0; }
                previous=time; total+=value; max=Math.max(max,total);
              }
              return max;
            }""")
            scores[width].append(round(score, 4))
            if attempt == 0:
                capture(page, f"{'before' if before else 'after'}-{width}")
            page.close()
        if not before:
            assert max(scores[width]) < 0.1, (width, scores[width])
    return scores


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("SXF_CHROMIUM_PATH"))
    desktop = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
    errors = []
    requests = []
    failed = []
    desktop.on("pageerror", lambda error: errors.append(str(error)))
    desktop.on("requestfinished", lambda request: requests.append(request))
    desktop.on("response", lambda response: failed.append((response.url, response.status)) if response.status >= 400 else None)
    start = perf_counter_ns()
    desktop.add_init_script("""new PerformanceObserver(list => {
      window.sxfLcp = list.getEntries().at(-1).startTime;
    }).observe({type:'largest-contentful-paint', buffered:true});""")
    load(desktop)
    desktop.wait_for_load_state("load")
    first = (perf_counter_ns() - start) / 1e6
    desktop.wait_for_function("window.sxfLcp > 0")
    lcp = desktop.evaluate("window.sxfLcp")
    if not os.getenv("SXF_DECISION_LAB_ORIGIN"):
        assert lcp < 2500, lcp
    initial_bytes = sum(item.sizes()["responseBodySize"] for item in requests)
    assert 0 < initial_bytes < 950000, initial_bytes
    assert all(urlparse(item.url).netloc == urlparse(origin).netloc for item in requests)
    assert not any(item.url.endswith(("/data/model-evaluations.json", "/data/local-llm-catalog.json")) for item in requests)

    desktop.keyboard.press("Tab")
    expect(desktop.get_by_role("link", name="Skip to AI Project Cost Calculator")).to_be_focused()
    desktop.keyboard.press("Enter")
    assert desktop.evaluate("location.hash") == "#lab-main"
    desktop.evaluate("scrollTo(0, 0)")
    capture(desktop, "desktop-requirements")
    audit(desktop, "desktop requirements")
    expect(desktop.locator("#excluded-candidates tbody")).to_have_count(0)
    desktop.locator("#excluded-candidates summary").click()
    expect(desktop.locator("#excluded-candidates tbody tr").first).to_be_visible()
    desktop.locator("#excluded-candidates summary").click()


    desktop.locator("#mode-advanced").focus()
    desktop.keyboard.press("Enter")
    expect(desktop.locator("#advanced-details")).to_have_attribute("open", "")
    desktop.locator("#reference-model").select_option("gpt-6-astra")
    freshness = desktop.get_by_role("region", name="Pricing freshness")
    catalog = json.loads((ROOT / "api/v1/models.json").read_text())
    astra = next(model for model in catalog["models"] if model["model_id"] == "gpt-6-astra")
    expect(freshness.locator("#catalog-snapshot-date")).to_have_text(catalog["source_verified"])
    expect(freshness.locator("#scenario-pricing-date")).to_have_text("2026-12-04")
    expect(freshness).to_contain_text("GPT-6 Astra")
    expect(freshness.locator("#workflow-pricing time")).to_have_text(astra["provenance"]["verified_at"])
    change(desktop, "#billing-date", "2026-12-03")
    expect(freshness.locator("#scenario-pricing-date")).to_have_text("2026-12-03")
    change(desktop, "#billing-date", "2026-12-04")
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

    timings = [edit_duration(desktop, value) for value in (1050, 1100, 1150, 1200, 1000)]
    assert_edit_budget(max(timings))
    delayed = edit_duration(desktop, 1000, delay=200)
    try:
        assert_edit_budget(delayed)
    except AssertionError:
        pass
    else:
        raise AssertionError(f"Timing gate accepted a deliberate 200 ms delay ({delayed:.1f} ms)")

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
    sensitivity_table = desktop.get_by_role("region", name="Sensitivity estimates")
    expect(sensitivity_table).to_contain_text("$3,122.00")
    expect(sensitivity_table).to_contain_text("2×")
    price_chart = desktop.get_by_role("list", name="Monthly cost (USD) by Price multiplier", exact=False)
    assert price_chart.locator(".chart-row strong").all_text_contents() == sensitivity_table.locator("tbody tr td:nth-child(2)").all_text_contents()
    desktop.locator("#sensitivity").select_option("acceptance")
    expect(sensitivity_table.get_by_role("columnheader").first).to_have_text("Conditional acceptance (% of completed tasks)")
    acceptance_chart = desktop.get_by_role("list", name="Cost per accepted outcome (USD) by Conditional acceptance", exact=False)
    assert acceptance_chart.locator(".chart-row strong").all_text_contents() == sensitivity_table.locator("tbody tr td:nth-child(4)").all_text_contents()
    expect(acceptance_chart.get_by_role("listitem").first).to_contain_text("Unavailable")
    expect(acceptance_chart.get_by_role("listitem").first.locator(".chart-track i")).to_have_count(0)
    capture(desktop, "desktop-sensitivity-acceptance")
    desktop.locator("#sensitivity").select_option("failure")
    expect(desktop.locator("#sens-end")).to_have_value("25")
    expect(sensitivity_table.locator("tbody tr").last).to_contain_text("25%")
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
    expect(desktop.locator("#active-view")).to_contain_text("Capacity estimate unavailable for comparison")
    change(desktop, "#local-utilization", 25)
    change(desktop, "#local-utilization", "")
    expect(desktop.locator("#local-utilization")).to_have_attribute("aria-invalid", "true")
    expect(desktop.locator("#invalid-edits")).to_be_visible()
    change(desktop, "#local-utilization", 25)
    expect(desktop.locator("#invalid-edits")).to_be_hidden()
    change(desktop, "#local-throughput", 10)
    desktop.locator("#local-costsConfirmed").check()
    expect(desktop.locator("#active-view")).to_contain_text("Capacity sufficient under entered assumptions")

    route(desktop, "evidence", "Evidence and validation")
    expect(desktop.locator("#active-view")).to_contain_text("Project evaluation plan")
    change(desktop, "#measured-accepted", 6)
    change(desktop, "#measured-completed", 10)
    change(desktop, "#measured-tested", 10)
    desktop.locator("#record-measurement").click()
    expect(desktop.locator("#active-view")).to_contain_text("acceptance after completion 60%")

    desktop.locator("#report-button").click()
    expect(desktop.locator("#view-heading")).to_have_text("Decision report")
    expect(desktop.get_by_role("region", name="Project economics at a glance")).to_contain_text("Over budget")
    capture(desktop, "desktop-report")
    audit(desktop, "report")
    with desktop.expect_download() as downloaded:
        desktop.locator("#export-json").click()
    scenario_json = downloaded.value.path().read_bytes()
    scenario = json.loads(scenario_json)
    assert scenario["version"] == 2 and scenario["requests"] == 1500 and len(scenario["edges"]) == 2
    with desktop.expect_download() as downloaded:
        desktop.locator("#export-report-json").click()
    engineering_report = json.loads(downloaded.value.path().read_bytes())
    assert engineering_report["reportVersion"] == 1 and engineering_report["scenario"] == scenario
    assert engineering_report["outcome"]["monthly"] == 4591.5
    assert dict(engineering_report["overview"])["Monthly cost (USD)"] == 4591.5
    with desktop.expect_download() as downloaded:
        desktop.locator("#export-csv").click()
    csv_rows = list(csv.reader(downloaded.value.path().read_text().splitlines()))
    assert ["Monthly budget (USD)", "250"] in csv_rows
    assert ["Budget status", "Over budget"] in csv_rows
    assert any("gpt-6-astra" in row for row in csv_rows)
    expect(desktop.locator("#print-report")).to_have_count(1)
    assert desktop.evaluate("new Set([...document.querySelectorAll('[id]')].map(e=>e.id)).size === document.querySelectorAll('[id]').length")
    desktop.evaluate("dispatchEvent(new Event('beforeprint'))")
    expect(desktop.locator("#report-reasons")).to_have_attribute("open", "")
    desktop.evaluate("dispatchEvent(new Event('afterprint'))")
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
    expect(restored.locator("#message")).to_contain_text("already exists")
    expect(restored.locator("#scenario-select option")).to_have_count(2)
    restored.close()
    assert not errors, errors
    assert not failed, failed

    for viewport in (320, 390, 430, 768, 1024, 1920):
        mobile = browser.new_page(viewport={"width": viewport, "height": 844}, is_mobile=True, has_touch=True)
        mobile.on("pageerror", lambda error: errors.append(str(error)))
        load(mobile)
        audit(mobile, f"requirements {viewport}")
        mobile.get_by_role("button", name="Plan my project").click()
        expect(mobile.get_by_role("heading", name="Project requirements")).to_be_focused()
        expect(mobile.locator("#project")).to_be_in_viewport()
        action = mobile.get_by_role("button", name="Use in workflow").first.bounding_box()
        assert action and action["x"] >= 0 and action["x"] + action["width"] <= viewport and action["height"] >= 44, action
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
    for label in ("How the AI Project Cost Calculator Works", "AI Project Cost Calculation Examples", "Pricing Sources and Calculation Methodology"):
        expect(nojs.get_by_role("heading", name=label)).to_be_visible()
    expect(nojs.locator("#roi-example")).to_contain_text("60% first-year ROI")
    nojs.get_by_text("Is AI Project Cost Calculator free?").click()
    expect(nojs.get_by_text("Yes. The tool is free", exact=False)).to_be_visible()
    expect(nojs.locator("#lab-loading")).to_be_hidden()
    assert nojs.locator("link[rel=canonical]").get_attribute("href") == CANONICAL
    structured = json.loads(nojs.locator('script[type="application/ld+json"]').text_content())["@graph"]
    assert {node["@type"] for node in structured} == {"WebApplication", "BreadcrumbList", "WebPage", "FAQPage"}
    faq_schema = next(node for node in structured if node["@type"] == "FAQPage")
    assert len(faq_schema["mainEntity"]) == nojs.locator("#faq details").count() == 18
    question = "How do I calculate the total cost of an AI system including API calls?"
    nojs.get_by_text(question, exact=True).click()
    expect(nojs.locator("#faq details").filter(has_text=question).locator("p")).to_be_visible()
    for width in (320, 390, 1440):
        nojs.set_viewport_size({"width": width, "height": 900})
        assert nojs.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), width
    hrefs = {link.get_attribute("href") for link in nojs.locator("a[href^='/']").all()}
    for href in hrefs | {"/sitemap.xml", "/api/v1/models.json", "/tools/ai-project-cost-calculator/lab.mjs"}:
        assert nojs.request.get(origin + href).ok, href
    sitemap = nojs.request.get(origin + "/sitemap.xml").text()
    assert f"<loc>{CANONICAL}</loc>" in sitemap
    for hub in ("/tools/", "/guides/how-to-choose-ai-model/"):
        assert ROUTE in nojs.request.get(origin + hub).text(), hub
    nojs.close()
    check_modalities(browser)
    check_recovery(browser, scenario)
    check_workflow_protections(browser)
    check_blur_during_render(browser)
    check_intelligence(browser)
    check_measurement_applicability(browser)
    check_document_and_deployment(browser)
    check_starters(browser)
    check_project_privacy(browser)
    if BASELINE:
        baseline_server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=BASELINE))
        Thread(target=baseline_server.serve_forever, daemon=True).start()
        print(f"Baseline layout shift cold-load samples {measure_layout(browser, f'http://127.0.0.1:{baseline_server.server_port}', before=True)}.")
        baseline_server.shutdown()
    cls = measure_layout(browser)
    print(f"Layout shift cold-load samples {cls}. Deliberate 200 ms edit measured {delayed:.1f} ms and failed the timing gate.")
    print(f"PASS: 320/390/430/768/1024/1440/1920px, keyboard, report/PDF, import/export/share, separate tool pricing parity. "
          f"Initial response bodies {initial_bytes:,} bytes, ready within {first:.0f} ms, desktop lab LCP {lcp:.0f} ms, "
          f"edit median {median(timings):.1f} ms, max {max(timings):.1f} ms. "
          f"axe {'executed' if AXE else 'skipped'}.")
