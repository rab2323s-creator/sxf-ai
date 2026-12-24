#!/usr/bin/env python3
"""Desktop/mobile Chromium tests for the local-model selector and static fallback."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        partial(SimpleHTTPRequestHandler, directory=str(ROOT)),
    )
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/tools/local-llm-vram-finder/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.getenv("SXF_CHROMIUM_PATH"))
            for width, height in ((360, 780), (390, 844), (768, 1024), (1440, 900)):
                page = browser.new_page(viewport={"width": width, "height": height})
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                response = page.goto(url, wait_until="domcontentloaded")
                assert response and response.status == 200
                page.locator(".vram-result").first.wait_for(timeout=15000)
                assert page.locator("h1").count() == 1
                assert page.locator("#comparison .vram-table:not(.vram-examples) tbody tr").count() == 13
                assert "model famil" in page.locator("#vram-count").inner_text()
                assert page.locator("#vram-capacity").is_visible()
                assert page.locator("#vram-capacity-field").is_visible()
                assert not page.locator("#vram-finder").evaluate("(el) => el.classList.contains('vram-reverse-mode')")
                assert page.locator(".vram-decision").count() >= 1
                assert 1 <= page.locator(".vram-result").count() <= 8
                if page.locator("#vram-show-more").is_visible():
                    page.locator("#vram-show-more").click()
                    assert page.locator(".vram-result").count() > 8

                page.locator("#vram-search").fill("")
                page.locator("#vram-capacity").select_option("8")
                assert "model famil" in page.locator("#vram-count").inner_text()
                assert page.locator(".vram-result").count() >= 1

                page.locator("#vram-capacity").select_option("24")
                page.locator("#vram-workload").select_option("vision")
                page.locator("#vram-context").select_option("4096")
                assert "1 GB image + 1 GB GGUF vision assets" in page.locator("#vram-results").inner_text()
                assert page.locator(".vram-result").count() >= 2
                assert page.locator("#vram-reviewed-evidence").is_hidden()
                page.locator("#vram-search").fill("qwen3-vl")
                page.locator("#vram-reviewed-evidence").wait_for(state="visible", timeout=10000)
                case_text = page.locator("#vram-reviewed-evidence").inner_text()
                assert "64.23" in case_text and "qwen3-vl:4b-instruct" in case_text
                assert "not model-only VRAM" in case_text
                page.locator("#vram-context").select_option("8192")
                assert "Different context selected" in page.locator("#vram-reviewed-evidence").inner_text()
                page.locator("#vram-search").fill("qwen3-vl:4b")
                assert page.locator("#vram-reviewed-evidence").is_hidden()
                page.locator("#vram-search").fill("qwen3-vl:8b")
                assert page.locator("#vram-reviewed-evidence").is_hidden()
                page.locator("#vram-search").fill("gemma")
                assert "Gemma" in page.locator("#vram-results").inner_text()

                page.locator("#vram-capacity").select_option("8")
                page.locator("#vram-context").select_option("32768")
                page.locator("#vram-search").fill("model-that-does-not-exist")
                assert page.locator(".vram-result").count() == 0
                assert "No matching models" in page.locator("#vram-results").inner_text()

                page.locator("#vram-mode").select_option("model")
                assert page.locator("#vram-capacity-field").is_hidden()
                assert page.locator("#vram-capacity").is_hidden()
                assert page.locator("#vram-search").is_visible()
                assert page.locator("#vram-finder").evaluate("(el) => el.classList.contains('vram-reverse-mode')")
                assert page.locator("#vram-context").is_visible()
                assert page.locator("#vram-workload").is_visible()
                assert page.locator("#vram-capacity").input_value() == "8"  # hidden value is preserved
                cols = page.locator("#vram-finder").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
                assert cols == (1 if width <= 650 else 2), (width, cols)
                page.locator("#vram-workload").select_option("chat")
                page.locator("#vram-search").fill("qwen")
                assert "model famil" in page.locator("#vram-count").inner_text()
                assert "Nearest listed GPU tier" in page.locator("#vram-results").inner_text()
                page.locator("#vram-search").fill("model-that-does-not-exist")
                assert "No matching models" in page.locator("#vram-results").inner_text()

                assert "in the index" in page.locator("#vram-results").inner_text()
                page.fill("#vram-search", "Llama")
                assert page.locator(".vram-family h4").all_text_contents() == ["Llama 3.2 3B Instruct"]
                assert "over budget" not in page.locator("#vram-results").inner_text()
                assert page.locator(".vram-variants").count() == 1
                page.locator("#vram-mode").select_option("gpu")
                assert page.locator("#vram-capacity").is_visible()
                assert page.locator("#vram-capacity-field").is_visible()
                assert page.locator("#vram-capacity").input_value() == "8"
                assert not page.locator("#vram-finder").evaluate("(el) => el.classList.contains('vram-reverse-mode')")
                cols = page.locator("#vram-finder").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length")
                assert cols == (1 if width <= 650 else 3), (width, cols)
                results = page.locator("#vram-results")
                assert "1.02 GB over budget" in results.inner_text()
                page.select_option("#vram-capacity", "4")
                assert "Over budget" in results.inner_text()
                assert page.eval_on_selector("#vram-capacity", "el=>Array.from(el.options,o=>+o.value)") == page.evaluate("SXFLocalVRAM.CAPACITIES")
                page.select_option("#vram-context", "8192")
                assert "1 matching variant" in results.inner_text() and "over budget" in results.inner_text()
                page.select_option("#vram-capacity", "6")
                assert "Near limit" in results.inner_text()
                assert page.locator(".vram-variant-list").is_visible()
                page.focus(".vram-variants summary")
                page.keyboard.press("Enter")
                assert page.locator(".vram-variant-list").is_hidden()
                page.keyboard.press("Enter")
                assert page.locator(".vram-variant-list li").count() == 2
                assert page.locator(".vram-variant-list").is_visible()
                page.fill("#vram-search", "Phi-3")
                assert "4096 tokens" in results.inner_text()
                page.click(".vram-empty button")
                assert page.input_value("#vram-context") == "4096"
                assert page.evaluate("document.activeElement.id") == "vram-context"
                assert "Publisher GGUF" in results.inner_text()
                page.select_option("#vram-workload", "coding")
                assert "unavailable for this task" in results.inner_text()
                page.locator(".vram-pick").first.click()
                assert page.input_value("#vram-workload") == "chat"
                assert page.input_value("#vram-search") == ""
                assert page.input_value("#vram-capacity") == "8"
                page.locator("#vram-workload").select_option("coding")
                page.locator("#vram-context").select_option("8192")
                page.locator("#vram-capacity").select_option("16")
                page.locator("#vram-search").fill("")
                assert "conditional: aggressive quantization" in page.locator("#vram-results").inner_text().lower()
                assert "Why shown:" in page.locator("#vram-results").inner_text()
                # Input changes should not trigger JS errors or viewport-wide scrolling.
                assert not errors, (width, errors)
                extent = page.evaluate("({ width: innerWidth, document: document.documentElement.scrollWidth })")
                assert extent["document"] <= width + 2, (width, extent)
                page.screenshot(path=str(ROOT / f"local-vram-{width}-test.png"), full_page=True)
                print(f"PASS: local LLM selector mobile/desktop {width}px", flush=True)
                page.close()

            without_js = browser.new_page(java_script_enabled=False)
            response = without_js.goto(url, wait_until="domcontentloaded")
            assert response and response.status == 200
            assert without_js.locator("#comparison .vram-table:not(.vram-examples) tbody tr").count() == 13
            assert without_js.locator("#quick-picks .vram-pick").count() == 5
            assert without_js.locator("#vram-capacity").is_visible()
            assert without_js.locator("#vram-workload").is_visible()
            assert without_js.locator("#vram-context").is_visible()
            assert without_js.locator("h1").inner_text() == "LLM VRAM Calculator: How Much VRAM Do You Need?"
            examples = without_js.locator(".vram-examples")
            assert examples.locator("tbody tr").count() == 4
            assert examples.locator("a").count() == 8
            for name in ("Llama", "DeepSeek", "Mistral", "Phi-3"):
                assert name in examples.inner_text()
            print("PASS: local LLM guide has indexable static fallback without JavaScript")
            without_js.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    run()
