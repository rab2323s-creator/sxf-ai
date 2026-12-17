#!/usr/bin/env python3
"""Exercise the daily Brief and its latest dated archive on mobile and desktop.

Dynamic: no hard-coded issue numbers, titles or publication dates. Uses the same
local Chromium fixture approach as the other site browser tests.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"


def check_edition(page, route, width):
    response = page.goto(base + route, wait_until="domcontentloaded")
    assert response and response.ok, route
    assert page.locator("h1").count() == 1
    assert page.locator(".sxbf-full-article").count() == 5
    assert page.locator(".sxbf-grid .sxbf-story").count() == 4
    assert page.locator(".sxbf-cover").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), (route, width)
    headlines = page.locator(".sxbf-lead h2 a, .sxbf-story h3 a")
    assert headlines.count() == 5
    for i in range(1, 6):
        card = headlines.nth(i - 1)
        assert card.get_attribute("href") == f"#story-{i}"
        card.click()
        assert urlparse(page.url).fragment == f"story-{i}"
        article = page.locator(f"#story-{i}")
        assert article.is_visible()
        assert article.locator("h2").inner_text() == card.inner_text()
        assert article.locator("details").get_attribute("open") is not None
        assert article.locator(".sxbf-full-sources a[href^='https://']").count() >= 1
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), (route, width, i)
    details = page.locator("#story-5 details")
    details.locator("summary").click()
    assert details.get_attribute("open") is None
    details.locator("summary").click()
    assert details.get_attribute("open") is not None
    images = page.locator(".sxbf-story-image")
    assert images.count() == 4
    for image in images.all():
        image.scroll_into_view_if_needed()
        image.evaluate("(image) => image.decode()")
        assert image.evaluate("(image) => image.naturalWidth > 0 && image.naturalHeight > 0")
    print(f"PASS: Brief {route}, Chromium {width}px, five report anchors, four images, layout and disclosures", flush=True)


try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("SXF_CHROMIUM_PATH"),
            headless=True, args=["--no-sandbox"],
        )
        for width, height in ((375, 812), (1440, 900)):
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            # The site's static Brief must render and navigate without external services.
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
            check_edition(page, "/brief/", width)
            previous = page.locator("a.sxbf-archive-row").first.get_attribute("href")
            assert previous and previous.startswith("/brief/") and previous != "/brief/"
            check_edition(page, previous, width)
            assert not errors, (width, errors)
            page.close()
        browser.close()
finally:
    server.shutdown()
