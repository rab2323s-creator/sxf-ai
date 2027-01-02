"""Desktop, tablet and mobile layout smoke tests for the Research hub."""
import json
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FEATURED_RESEARCH_ROUTES = (
    "/research/organizational-agi/",
    "/research/claude-sonnet-5-6-vs-5-5-benchmark/",
    "/research/invoice-ocr-benchmark/",
    "/research/voice-agent-benchmark-analysis/",
    "/research/gemini-transcribe-benchmark/",
    "/research/speech-to-text-benchmark/",
    "/research/google-ai-mode-vs-chatgpt-search/",
    "/research/ai-search-citation-quality/",
    "/research/microsoft-mai-dxo-ai-diagnosis-science/",
    "/research/ai-agent-reliability/",
    "/research/ai-agent-memory/",
    "/research/ai-coding-agent-architecture/",
    "/research/ai-agent-payment-negotiation/",
)


def main():
    # Serve over HTTP so root-absolute image URLs behave like production.
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        test_viewports(server)
    finally:
        server.shutdown()
        server.server_close()


def test_viewports(server):
    url = f"http://127.0.0.1:{server.server_port}/research/"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width, height, name in [(360, 780, "mobile-360"), (390, 844, "mobile-390"), (768, 1024, "tablet"), (1440, 900, "desktop")]:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(url, wait_until="domcontentloaded")
            page.locator("#research-heading").wait_for()
            assert page.locator("h1").count() == 1
            assert page.locator(".research-featured-card").count() == len(FEATURED_RESEARCH_ROUTES)
            for route in FEATURED_RESEARCH_ROUTES:
                card_link = page.locator(f".research-featured-card a[href='{route}']")
                assert card_link.count() == 1, f"Missing or duplicated featured research link: {route}"
            # Exercise native lazy loading, including cards below the mobile viewport.
            featured_images = page.locator(".research-featured-image img")
            assert featured_images.count() == len(FEATURED_RESEARCH_ROUTES)
            for image in featured_images.all():
                image.scroll_into_view_if_needed()
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_function(
                """expectedCount => {
                  const images = [...document.querySelectorAll('.research-featured-image img')];
                  return images.length === expectedCount && images.every(img => img.complete);
                }""",
                arg=len(FEATURED_RESEARCH_ROUTES),
                timeout=15000,
            )
            image_status = page.locator(".research-featured-image img").evaluate_all(
                "(imgs) => imgs.map(img => ({src: img.currentSrc, naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight}))"
            )
            assert all(img["naturalWidth"] > 0 and img["naturalHeight"] > 0 for img in image_status), (
                f"Broken featured research images at {name}: {image_status}"
            )
            assert page.locator(".research-jump-links a").count() == 4
            assert page.locator(".research-faq-item").count() == 3
            metrics = page.evaluate("""() => {
              const main=document.querySelector('#research-main');
              const rect=main.getBoundingClientRect();
              const cards=[...document.querySelectorAll('.research-featured-card')].map(el=>el.getBoundingClientRect());
              const hero=document.querySelector('.research-hero').getBoundingClientRect();
              const jump=document.querySelector('.research-jump').getBoundingClientRect();
              return {scrollWidth:document.documentElement.scrollWidth,viewport:window.innerWidth,
                mainWidth:rect.width, cards:cards.map(x=>({width:x.width,left:x.left,right:x.right})),
                heroHeight:hero.height, jumpHeight:jump.height};
            }""")
            assert metrics["scrollWidth"] <= width + 2, f"Horizontal document overflow at {name}: {metrics}"
            assert all(c["width"] >= 220 and c["left"] >= -2 and c["right"] <= width+2 for c in metrics["cards"]), f"Clipped research cards at {name}: {metrics}"
            assert metrics["jumpHeight"] >= 48, f"Navigation links too small at {name}: {metrics}"
            assert metrics["heroHeight"] < (650 if width <= 390 else 830), f"Overly tall hero at {name}: {metrics}"
            page.locator(".research-faq-item").first.locator("summary").click()
            assert page.locator(".research-faq-item").first.evaluate("(el)=>el.open")
            page.locator(".research-jump-links a[href='#signals']").click()
            assert page.evaluate("location.hash") == "#signals"
            page.screenshot(path=str(ROOT / ("research-" + name + "-test.png")), full_page=True)
            print(f"PASS: {name} viewport={width} no horizontal overflow, clear cards/navigation, compact hero, working details and anchors")
            page.close()
        test_ai_search_cover(browser, server.server_port)
        test_case_studies(browser, server.server_port)
        test_organizational_agi(browser, server.server_port)
        test_monographs(browser, server.server_port, "hermoso", "hermoso-agentic-marketing",
                         (("study", "", 19), ("analysis", "analysis/", 7), ("interview", "interview/", 5)))
        test_monographs(browser, server.server_port, "emagi", "emagi-digital-employees",
                         (("study", "", 25), ("analysis", "analysis/", 9), ("interview", "interview/", 9),
                          ("evidence", "evidence/", 5)))
        browser.close()



def test_ai_search_cover(browser, port):
    """Ensure the benchmark cover is fully visible and matches sharing metadata."""
    route = "/research/google-ai-mode-vs-chatgpt-search/"
    image_path = "/assets/research/google-ai-mode-vs-chatgpt-search.webp"
    canonical = "https://sxf.si" + route
    image_url = "https://sxf.si" + image_path
    for width, height in ((320, 780), (390, 844), (768, 1024), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        try:
            assert page.goto(f"http://127.0.0.1:{port}" + route).ok
            cover = page.locator(".benchmark-cover img")
            assert cover.count() == 1
            assert cover.get_attribute("src") == image_path
            assert cover.get_attribute("alt")
            cover.scroll_into_view_if_needed()
            cover.evaluate("(img) => img.decode()")
            metrics = cover.evaluate("""img => {
                const b = img.getBoundingClientRect();
                const hero = img.closest('.hero').getBoundingClientRect();
                return {width: b.width, height: b.height, left: b.left, right: b.right,
                        heroLeft: hero.left, heroRight: hero.right,
                        naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight,
                        objectFit: getComputedStyle(img).objectFit};
            }""")
            assert (metrics["naturalWidth"], metrics["naturalHeight"]) == (1200, 624), metrics
            assert metrics["width"] > 0 and abs(metrics["height"] - metrics["width"] * 624 / 1200) < 2, metrics
            assert metrics["left"] >= -1 and metrics["right"] <= width + 1, metrics
            assert metrics["left"] >= metrics["heroLeft"] - 1 and metrics["right"] <= metrics["heroRight"] + 1, metrics
            assert page.locator('link[rel="canonical"]').get_attribute("href") == canonical
            for key, value in (("og:image", image_url), ("og:image:width", "1200"), ("og:image:height", "624"), ("og:image:type", "image/webp")):
                assert page.locator(f'meta[property="{key}"]').get_attribute("content") == value
            assert page.locator('meta[name="twitter:image"]').get_attribute("content") == image_url
            schemas = [json.loads(node.text_content()) for node in page.locator('script[type="application/ld+json"]').all()]
            article = next(node for schema in schemas for node in schema.get("@graph", [schema]) if node.get("@type") == "ScholarlyArticle")
            assert article["image"]["url"] == image_url
            assert (article["image"]["width"], article["image"]["height"]) == (1200, 624)
            if width in (390, 1440):
                page.locator(".benchmark-cover").screenshot(path=str(ROOT / f"research-ai-search-cover-{width}-test.png"))
            print(f"PASS: AI search cover at {width}px, native 1200x624, no clipping, metadata matches")
        finally:
            page.close()

def test_organizational_agi(browser, port):
    url = f"http://127.0.0.1:{port}/research/organizational-agi/"
    for width in (320, 768, 1440):
        page = browser.new_page(viewport={"width": width, "height": 900}, java_script_enabled=False,
                                reduced_motion="reduce")
        assert page.goto(url).ok
        assert page.locator("h1").count() == 1
        assert page.locator(".paper-table table").count() == 17
        assert page.locator(".paper-reference-list li").count() == 34
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        toc = page.locator(".paper-desktop-toc")
        if width <= 880:
            toc = page.locator(".paper-mobile-toc")
            toc.locator("summary").click()
        toc.get_by_role("link", name="7.3 The eight transfer conditions", exact=True).click()
        assert page.evaluate("location.hash === '#73-the-eight-transfer-conditions'")
        conditions = page.get_by_role("region", name="7.3 The eight transfer conditions", exact=True)
        assert conditions.locator("tbody tr").count() == 8
        citation = page.locator('.paper-cite[href="#ref-34"]')
        citation.click()
        assert page.evaluate("location.hash === '#ref-34'")
        assert page.locator("#ref-34 a").get_attribute("href") == "https://www.rfc-editor.org/rfc/rfc8785.html"
        if width == 1440:
            page.emulate_media(media="print")
            assert page.locator(".skip-link").is_hidden()
            assert page.locator("#ref-34").is_visible()
        page.close()
    print("PASS: Organizational AGI article, contents and citations work without JavaScript at all widths")


def test_case_studies(browser, port):
    url = f"http://127.0.0.1:{port}/research/case-studies/"
    for width, height, name in [(320, 780, "narrow"), (390, 844, "mobile"),
                                (768, 1024, "tablet"), (1440, 1000, "desktop")]:
        page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
        page.goto(url)
        assert page.title() == "AI Case Studies, Agentic AI & Technical Research | SXF / AI"
        assert page.locator("h1").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#case-static-library h3").count() > 0
        for image in page.locator("main img").all():
            image.scroll_into_view_if_needed()
            assert image.evaluate("(img) => img.decode().then(() => img.naturalWidth > 0)")
        page.evaluate("scrollTo(0, 0)")
        if name in {"mobile", "desktop"}:
            page.screenshot(path=str(ROOT / f"research-case-studies-{name}-test.png"), full_page=True)
        page.keyboard.press("Tab")
        assert page.evaluate('document.activeElement.classList.contains("skip-link")')
        page.keyboard.press("Enter")
        assert page.evaluate('document.activeElement.id === "case-main"')
        page.get_by_role("link", name="Browse publications", exact=True).click()
        assert page.evaluate('location.hash === "#latest"')
        if name in {"mobile", "desktop"}:
            verify_discovery_controls(page)
        page.close()
        print(f"PASS: case studies {name} has no horizontal overflow, loads imagery and supports keyboard navigation")


    no_js = browser.new_page(java_script_enabled=False)
    no_js.goto(url)
    assert no_js.locator("#case-search").is_hidden()
    links = no_js.locator("#latest h3 a, #featured h3 a").evaluate_all("(nodes) => nodes.map(node => node.href)")
    assert links and len(set(links)) == len(links)
    no_js.close()


def test_monographs(browser, port, key, slug, publications):
    for name, suffix, chapters in publications:
        url = f"http://127.0.0.1:{port}/research/case-studies/{slug}/{suffix}"
        for device, width, height in (("desktop", 1440, 1000), ("tablet", 768, 1024),
                                      ("mobile", 390, 844), ("narrow", 320, 780)):
            page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
            page.goto(url)
            assert page.locator("h1").count() == 1
            assert page.locator(".paper-chapter").count() == chapters
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if device in {"desktop", "mobile"}:
                page.screenshot(path=str(ROOT / f"research-{key}-{name}-{device}-test.png"))
            if key == "emagi":
                assert page.locator(".paper-series a").count() == 4
                assert page.locator(".paper-download").is_visible()
            drawer = page.locator(".paper-mobile-toc")
            if drawer.is_visible():
                drawer.locator("summary").click()
                contents = drawer
            else:
                contents = page.locator(".paper-desktop-toc")
            target = contents.locator("a").nth(1)
            chapter = target.get_attribute("href")
            target.click()
            page.wait_for_function(
                "(anchor) => location.hash === anchor && !!document.querySelector('.paper-rail a[aria-current=location]')",
                arg=chapter,
            )
            link = page.locator(".paper-figure-link").first
            if link.count():
                link.click()
                assert page.get_by_role("dialog").is_visible()
                page.keyboard.press("Escape")
                assert not page.get_by_role("dialog").is_visible()
                assert link.evaluate("(el) => el === document.activeElement")
            page.close()
        page = browser.new_page(java_script_enabled=False)
        page.goto(url)
        assert page.locator(".paper-chapter").count() == chapters
        assert page.locator("#paper-cite-text").is_visible()
        page.close()


def verify_discovery_controls(page):
    index = json.loads(page.locator("#case-publications").text_content())
    records = index["records"] if "records" in index else page.request.get(page.url.split("/research/")[0] + index["url"]).json()
    search = page.get_by_role("searchbox", name="Search publications")
    search.wait_for()
    status = page.locator("#case-results-status")
    assert str(len(records)) in status.inner_text()
    sort = page.get_by_role("combobox", name="Sort publications")
    sort.select_option("featured")
    expected = min(records, key=lambda record: record["featured"] or float("inf"))
    shown = page.locator("#case-results h3")
    assert shown.first.inner_text() == expected["title"]
    assert page.locator("#featured").is_hidden()
    page.get_by_role("button", name="List", exact=True).click()
    assert page.locator(".case-library").get_attribute("data-view") == "list"
    page.get_by_role("button", name="Grid", exact=True).click()
    assert page.locator(".case-library").get_attribute("data-view") == "grid"

    sort.select_option("oldest")
    assert shown.first.inner_text() == min(records, key=lambda record: record["date"])["title"]
    kind = records[0]["type"]
    area = records[0]["categories"][0]
    page.get_by_role("combobox", name="Publication type").select_option(kind)
    page.locator(f'input[name=category][value="{area}"] + span').click()
    matches = [record["title"] for record in records if record["type"] == kind and area in record["categories"]]
    assert set(shown.all_text_contents()).issubset(matches)
    assert str(len(matches)) in status.inner_text()
    search.fill("test-no-publication-matches")
    assert status.inner_text() == "0 publications"
    page.get_by_role("button", name="Clear filters").click()
    assert page.get_by_role("searchbox").evaluate("(el) => el === document.activeElement")
    if any(record["featured"] for record in records):
        assert page.locator("#featured").is_visible()
    assert page.url.endswith("#latest")
    print("PASS: live search, catalog counts, filters, sorting, view switching and reset")


if __name__ == "__main__":
    main()
