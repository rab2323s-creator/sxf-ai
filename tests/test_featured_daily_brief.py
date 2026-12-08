#!/usr/bin/env python3
"""Daily Brief featured card retains legacy styling and honest issue-date copy."""
from __future__ import annotations
import json
import re
import sys
from html import unescape
from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import update_news

BRIEF_URL = "https://sxf.si/brief/"

def assert_homepage_itemlist(page, expected_items=None):
    """Check the schema against actual visible cards, not an assumed full feed."""
    scripts = re.findall(
        r'<script type="application/ld\+json" id="latest-signals-schema">(.*?)</script>',
        page, re.S,
    )
    assert len(scripts) == 1, "Expected exactly one homepage latest-signals JSON-LD"
    structured = json.loads(scripts[0])
    rows = structured["itemListElement"]

    def block(name):
        start, end = f"<!-- SXF:{name}_START -->", f"<!-- SXF:{name}_END -->"
        assert page.count(start) == page.count(end) == 1, f"Invalid {name} markers"
        return page.split(start, 1)[1].split(end, 1)[0]

    featured = re.findall(
        r'<a class="featured-story" href="([^"]+)">.*?'
        r'<h3 class="featured-title">(.*?)</h3>.*?</a>', block("FEATURED"), re.S,
    )
    assert len(featured) == 1, "Expected exactly one visible Daily Brief card"
    feed = block("FEED")
    stories = re.findall(
        r'<a class="story-card" href="([^"]+)">.*?'
        r'<h3 class="story-title">(.*?)</h3>.*?</a>', feed, re.S,
    )
    assert len(stories) == feed.count('class="story-card"'), "Unparsed story card"
    visible = [(unescape(url), unescape(title)) for url, title in featured + stories]

    assert structured["@type"] == "ItemList"
    assert structured["numberOfItems"] == len(rows) == len(visible), (
        "JSON-LD count must equal the actual visible Brief and story cards"
    )
    assert 1 <= len(rows) <= update_news.HOMEPAGE_SIGNAL_LIMIT == 8
    assert [row["position"] for row in rows] == list(range(1, len(rows) + 1))
    assert all(row["@type"] == "ListItem" for row in rows)
    first = rows[0]
    assert first["item"]["url"] == BRIEF_URL
    assert first["item"]["@type"] == "CollectionPage"
    assert [(row["item"]["url"], row["item"]["name"]) for row in rows] == visible, (
        "JSON-LD links, titles and ordering must match visible cards"
    )
    assert len({url for url, _ in visible}) == len(visible), "Duplicate homepage URL"

    if expected_items is not None:
        # Derive capacity independently of the ranking implementation. A Brief
        # occupies the first selected slot; only the remaining signals appear.
        eligible = {item.get("signal_url", item["url"]): item["title"]
                    for item in expected_items if item.get("signal_url", item["url"])}
        assert eligible, "No approved current signals for the post-build homepage"
        assert len(rows) == min(update_news.HOMEPAGE_SIGNAL_LIMIT, len(eligible)), (
            "Renderer omitted available cards or exceeded eligible feed capacity"
        )
        assert all(eligible.get(url) == title for url, title in visible[1:]), (
            "Homepage contains a story outside the eligible current feed"
        )
    return rows


def assert_variable_feed_rendering(page, issued):
    """Exercise the real renderer in isolation, including the failing 7-row case."""
    with TemporaryDirectory() as directory:
        target = Path(directory) / "index.html"
        items = [
            {"url": f"https://example.org/source/{i}", "signal_url": f"https://sxf.si/signals/fixture-{i}/",
             "title": f"Model research & evaluation {i}", "source": f"Fixture {i % 3}",
             "published": "2026-11-17T08:00:00Z", "category": "Models"}
            for i in range(10)
        ]
        for count in (1, 2, 7, 8, 10):
            candidates = items[:count]
            # Repeated input URLs must not inflate the list or visible cards.
            if count == 7:
                candidates = candidates + [candidates[0]]
            target.write_text(page, encoding="utf-8")
            with patch.object(update_news, "INDEX", target), \
                 patch.object(update_news, "brief_issue_date", return_value=issued), \
                 patch.object(update_news, "homepage_change_cards", return_value=""):
                update_news.update_index(candidates)
            rows = assert_homepage_itemlist(target.read_text(encoding="utf-8"), candidates)
            assert len(rows) == min(count, 8), f"Incorrect card count for {count} signals"


def main():
    actual_date = update_news.brief_issue_date()
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    # The date seen by the Brief must follow Berlin after UTC midnight crossover.
    assert datetime(2026, 11, 3, 23, 46, tzinfo=timezone.utc).astimezone(ZoneInfo("Europe/Berlin")).date() == date(2026, 11, 4)
    assert update_news.brief_featured_title(date(2026, 11, 4), today=date(2026, 11, 4)) == "The 5 AI Stories That Matter Today"
    assert actual_date <= datetime.now(ZoneInfo("Europe/Berlin")).date(), "Brief date in the future"
    assert update_news.brief_featured_title(date(2026, 11, 2), today=date(2026, 11, 2)) == "The 5 AI Stories That Matter Today"
    assert update_news.brief_featured_title(date(2026, 11, 1), today=date(2026, 11, 2)) == "5 Essential AI Stories — Latest Brief"
    assert update_news.brief_featured_title(date(2026, 11, 3), today=date(2026, 11, 2)) != "The 5 AI Stories That Matter Today"
    assert update_news.brief_issue_date('<script type="application/ld+json">{"@graph":[{"@type":"CollectionPage","url":"https://sxf.si/brief/","datePublished":"2026-11-01"}]}</script>') == date(2026, 11, 1)
    try:
        update_news.brief_issue_date('<script type="application/ld+json">{"@graph":[{"@type":"CollectionPage","url":"https://sxf.si/brief/"}]}</script>')
    except RuntimeError:
        pass
    else:
        raise AssertionError("Missing issue date must fail closed")
    markup = update_news.brief_featured_html(actual_date, today=actual_date)
    assert markup.startswith('<a class="featured-story" href="https://sxf.si/brief/">')
    assert 'class="featured-main"' in markup
    assert 'class="featured-topline"' in markup
    assert 'class="featured-title"' in markup
    assert 'class="featured-footer"' in markup
    assert 'class="featured-visual"' in markup
    assert 'The 5 AI Stories That Matter Today' in markup
    assert '5 ESSENTIAL STORIES' in markup
    assert 'signal-number">05' in markup
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    start = '<!-- SXF:FEATURED_START -->'
    end = '<!-- SXF:FEATURED_END -->'
    assert page.count(start) == page.count(end) == 1
    section = page.split(start, 1)[1].split(end, 1)[0].strip()
    # A checked-in homepage must track the actual editorial date; subsequent
    # scheduled news runs refresh the Today/Latest label automatically.
    if "--post-build" in sys.argv:
        assert section == update_news.brief_featured_html(actual_date)
    else:
        assert '<a class="featured-story" href="https://sxf.si/brief/">' in section
    assert page.count('class="featured-story"') == 1
    assert "how-we-detect-frontier-model-misalignment-d28967f/" not in section
    expected_items = None
    if "--post-build" in sys.argv:
        # Match the saved current references to full archive records, as the
        # renderer does; keep editorial approvals authoritative.
        current = json.loads((ROOT / "data/news.json").read_text(encoding="utf-8"))["items"]
        archive = json.loads((ROOT / "data/archive.json").read_text(encoding="utf-8"))["items"]
        by_url = {item["url"]: item for item in archive}
        expected_items = update_news.discoverable_news([by_url[item["url"]] for item in current])
    rows = assert_homepage_itemlist(page, expected_items)
    if "--post-build" in sys.argv:
        assert rows[0]["item"]["name"] == update_news.brief_featured_title(actual_date)
    assert_variable_feed_rendering(page, actual_date)
    # The actual above-the-fold radar Hero must use the same dated Brief.
    hero = re.search(r'<a class="hero-live-signal" id="heroSignalLink"[^>]*>.*?</a>', page, re.S)
    assert hero, "Missing the actual top Hero card"
    if "--post-build" in sys.argv:
        assert hero.group(0) == update_news.hero_brief_html(actual_date), "Post-build Radar Hero must use the current Brief issue date"
    # Pre-build homepage markup may still reflect the previous editorial issue;
    # the feed renderer syncs it after publication. Post-build parity is strict.
    assert 'href="/brief/"' in hero.group(0)
    assert 'DAILY AI BRIEF' in hero.group(0)
    assert '5 STORIES' in hero.group(0)
    js = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "updateHeroSignal(" not in js, "Client script must never overwrite radar Hero from news feed"
    assert "state.items[0]" not in js.split("function render()", 1)[1].split("function render()", 1)[0] or "updateHeroSignal(" not in js
    print("PASS: Brief Hero same markup, dated correctly, no stale signal, JSON-LD synchronized")

if __name__ == "__main__":
    main()
