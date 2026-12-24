"""Model Explorer smoke tests with real HTML, UTC rollover and broken index responses."""
import json
import sys
import re
from datetime import date, datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
INDEX = json.loads((ROOT / "data/model-index.json").read_text())
MODELS = INDEX["models"]
START = date.fromisoformat(INDEX["source_verified"])


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def exercise(browser, url):
    errors = []
    for width in (320, 390, 768, 1440):
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.set_default_timeout(6000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.clock.install(time=datetime(START.year, START.month, START.day, 23, 59, 50, tzinfo=timezone.utc))
        page.goto(url)
        root = page.locator("[data-model-explorer]")
        expect(page.locator("#modelReviewSummary")).to_contain_text("Overdue")
        expect(root).to_have_attribute("data-rendered-count", "25")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), width
        mobile = width < 681
        page.locator("#modelShowMore").click()
        expect(root).to_have_attribute("data-rendered-count", "50")
        if mobile:
            trigger = page.locator("#modelMobileFilterButton")
            trigger.click()
            dialog = page.get_by_role("dialog", name="Model filters")
            expect(dialog).to_have_attribute("aria-modal", "true")
            expect(page.locator("#modelMobileFilterClose")).to_be_focused()
            assert page.locator("#modelExplorerSearch").evaluate("el => !!el.closest('[inert]')")
            page.keyboard.press("Shift+Tab")
            assert dialog.evaluate("el => el.contains(document.activeElement)")
            page.keyboard.press("Tab")
            expect(page.locator("#modelMobileFilterClose")).to_be_focused()
            page.locator('[data-model-provider="Google"]').click()
            page.keyboard.press("Escape")
            expect(trigger).to_be_focused()
            expect(root).to_have_attribute("data-match-count", str(sum(m["provider"] == "Google" for m in MODELS)))
            trigger.click()
            page.locator('[data-model-provider="all"]').click()
            page.locator("#modelMobileFilterClose").click()
            expect(trigger).to_be_focused()
        else:
            assert page.locator("#modelExplorerFacets").get_attribute("aria-modal") is None
            page.locator(".model-provider-more").click()
            page.locator("#modelProviderSearch").fill("mistral")
            page.locator('[data-provider-option="Mistral AI"]').click()
            expect(root).to_have_attribute("data-match-count", str(sum(m["provider"] == "Mistral AI" for m in MODELS)))
            page.locator('[data-model-provider="all"]').click()
            for cap in page.locator("[data-capability]").all():
                cap.click()
                key = cap.get_attribute("data-capability")
                expect(root).to_have_attribute("data-match-count", str(sum(key in m["capabilities"] for m in MODELS)))
                cap.click()
            for task in page.locator("#modelTaskFilter option").all()[1:]:
                key = task.get_attribute("value")
                page.locator("#modelTaskFilter").select_option(key)
                matches = sum(key in m["capabilities"] for m in MODELS)
                assert matches, key
                expect(root).to_have_attribute("data-match-count", str(matches))
            page.locator("#modelTaskFilter").select_option("all")
            page.locator("#modelMoreFilters").click()
            for offset in (0, 1):
                day = START + timedelta(days=offset)
                if offset:
                    page.clock.fast_forward(11000)
                expect(page.locator("#modelReviewSummary")).to_contain_text(day.isoformat())
                for days in (14, 30):
                    page.locator("#modelVerificationFilter").select_option(str(days))
                    count = sum(0 <= (day - date.fromisoformat(m["verified_at"])).days <= days for m in MODELS)
                    expect(root).to_have_attribute("data-match-count", str(count))
            page.locator("#modelVerificationFilter").select_option("all")
            rules = {
                "paid-api": lambda m: m["access"]["official_api"] and m["pricing_status"] == "official-paid",
                "free-api": lambda m: m["access"]["official_api"] and m["pricing_status"] == "free-preview",
                "self-hostable": lambda m: m["access"]["self_hostable"],
                "open-weight": lambda m: m["access"]["open_weight"],
                "calculator": lambda m: m["calculator_selectable"],
            }
            for facet, test in (("Lifecycle", lambda m, k: m["lifecycle"]["status"] == k),
                                ("Context", lambda m, k: (m["context_window"] or 0) >= int(k)),
                                ("Access", lambda m, k: rules[k](m))):
                control = page.locator("#model" + facet + "Filter")
                for option in control.locator("option").all()[1:]:
                    key = option.get_attribute("value")
                    control.select_option(key)
                    if key == "calculator":
                        assert control.bounding_box()["width"] >= 160
                        expect(page.locator(".model-mobile-active-filters")).to_be_hidden()
                    count = sum(bool(test(m, key)) for m in MODELS)
                    expect(root).to_have_attribute("data-match-count", str(count))
                control.select_option(index=0)
            page.locator("#modelFilterReset").click()
            for mode in ("input-asc", "output-asc", "context-desc"):
                page.locator("#modelExplorerSort").select_option(mode)
                field = mode.split("-")[0]
                values = page.locator("[data-model-row]").evaluate_all("(rows,k) => rows.map(r => r.dataset[k])", field)
                numbers = [float(v) for v in values if v and v != "inf"]
                assert numbers and list(map(float, values[:len(numbers)])) == sorted(numbers, reverse=field == "context")
        page.locator("#modelExplorerSearch").fill("gpt-6")
        checks = page.locator(".model-card-compare-check:visible" if mobile else ".model-compare-check:visible")
        expect(checks.first).to_have_attribute("aria-label", re.compile("Select GPT-6"))
        expected = []
        for i in range(3):
            node = checks.nth(i)
            assert node.get_attribute("aria-label").startswith("Select ")
            expected.append(node.evaluate("e=>e.closest('[data-model-card],[data-model-id]').dataset.modelId || e.closest('[data-model-card]').dataset.modelCard"))
            node.check() if i < 2 else node.click()
        target = page.locator("#modelCompareLaunch").get_attribute("href")
        assert parse_qs(urlsplit(target).query) == {"a": expected[:1], "b": expected[1:2]}, (width, expected, target)
        assert urlsplit(target).path == "/compare/"
        page.close()

    for body in (None, "{", json.dumps({**INDEX, "models": MODELS[:-1]}),
                 json.dumps({**INDEX, "source_verified": "2000-01-01"}),
                 json.dumps({**INDEX, "models": [{**MODELS[0], "model": "<img src=x>"}, *MODELS[1:]]})):
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.route("**/data/model-index.json", lambda route: route.abort() if body is None else route.fulfill(body=body))
        page.goto(url + "?task=coding&verified=14")
        expect(page.locator("#modelReviewSummary")).to_contain_text("unavailable")
        expect(page.locator("#modelTaskFilter")).to_be_disabled()
        expect(page.locator("[data-model-explorer]")).to_have_attribute("data-match-count", str(len(MODELS)))
        page.locator("#modelExplorerSearch").fill("gpt-6-astra")
        expect(page.locator("[data-model-row]:visible th a").first).to_have_text("GPT-6 Astra")
        assert not page.locator("img[src=x]").count()
        page.close()
    fallback = browser.new_page(java_script_enabled=False, viewport={"width": 320, "height": 820})
    fallback.goto(url)
    expect(fallback.locator("[data-model-row]:visible th a")).to_have_count(len(MODELS))
    assert fallback.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors, errors


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=ROOT)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            engine = sys.argv[1] if len(sys.argv) > 1 else "chromium"
            browser = getattr(pw, engine).launch()
            exercise(browser, f"http://127.0.0.1:{server.server_port}/models/")
            browser.close()
        server.shutdown()
        print("PASS", engine, "Explorer filters, rollover, mobile, comparison, fallback and static HTML")
