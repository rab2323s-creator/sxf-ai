#!/usr/bin/env python3
"""Exercise the AI Project Cost Calculator's mobile entry, workspace and report across engines."""
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def main(engine):
    root = Path(__file__).resolve().parents[1]
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=root)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as pw:
            browser = getattr(pw, engine).launch()
            page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.clock.set_fixed_time(datetime(2026, 12, 4, tzinfo=timezone.utc))
            assert page.goto(origin + "/tools/ai-project-cost-calculator/").ok
            page.get_by_role("button", name="Plan my project").click()
            expect(page.get_by_role("heading", name="Project requirements")).to_be_focused()
            expect(page.locator("#project")).to_be_in_viewport()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
            page.locator("#requests").fill("12345")
            page.locator("#requests").press("Tab")
            expect(page.locator("#requests")).to_have_value("12345")
            page.get_by_role("button", name="Use in workflow").first.click()
            expect(page.get_by_role("heading", name="Workflow architecture")).to_be_visible()
            page.locator('[data-view="scenarios"]').click()
            page.locator("#decision-targets summary").click()
            page.locator("#calculate-targets").click()
            expect(page.get_by_role("heading", name="Monthly budget targets")).to_be_visible()
            page.locator("#new-scenario").click()
            page.locator("#scenario-kind").select_option("custom")
            page.get_by_role("button", name="Create scenario").click()
            page.locator("#comparison-options summary").click()
            page.locator("#explain-difference").click()
            expect(page.get_by_role("heading", name="Scenario difference", exact=True)).to_be_visible()
            page.locator("#calculate-outcomes").click()
            expect(page.get_by_role("region", name="Outcome cost and feasibility")).to_contain_text("Missing outcome assumptions")
            page.locator("#report-button").click()
            expect(page.get_by_role("heading", name="Executive summary")).to_be_visible()
            region = page.get_by_role("region", name="Project economics at a glance")
            assert region.evaluate("element => element.scrollWidth <= element.clientWidth + 1")
            with page.expect_download() as downloaded:
                page.locator("#export-csv").click()
            assert "Estimate or status" in downloaded.value.path().read_text()
            assert not errors, errors
            browser.close()
        server.shutdown()
    print(f"PASS: {engine} mobile, keyboard, model selection, architecture, targets, differences, outcomes, report and export")


if __name__ == "__main__":
    main(sys.argv[1])
