#!/usr/bin/env python3
"""Guard model evaluation imports against coverage inflation and data drift."""
import json
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[1]
d=json.loads((root/"data/model-evaluations.json").read_text())
catalog=json.loads((root/"data/model-pricing.json").read_text())
ids={m["model_id"] for m in catalog["models"]}
bench={b["benchmark_id"] for b in d["benchmarks"]}
seen=set()
for o in d["observations"]:
    assert o["model_id"] in ids,o["model_id"]
    assert o["benchmark_id"] in bench,o["benchmark_id"]
    assert o["observation_id"] not in seen,o["observation_id"]
    seen.add(o["observation_id"])
    assert o["evidence_type"] in ("independent","vendor-reported")
    assert isinstance(o.get("score"),(int,float))
    assert o["source_url"].startswith("https://"),o["source_url"]
    assert o.get("observed_at") and o.get("comparable_group")
    assert all(k in o["model_configuration"] for k in ("reasoning_effort","fallback","tools"))
priority={"gpt-6-luna","gpt-5.6-sol","claude-sonnet-5-5","claude-sonnet-5","llama-4-scout","llama-4-maverick"}
covered={o["model_id"] for o in d["observations"] if o["evidence_type"]=="independent"}
assert priority <= covered,priority-covered
print("PASS: evaluation evidence schema, source URLs, IDs and priority coverage")


# The static archive must preserve the evidence in the versioned registry.
sys.path.insert(0, str(root / "scripts"))
from aa_intelligence_dashboard import HISTORICAL_ID, HISTORICAL_PATH, REFERENCE_PATH, archive_rows, date_label, load_review


class Dashboard(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.h1_count = 0
        self.links = []
        self.canonicals = []
        self.ids = []
        self.schemas = []
        self.robots = []
        self.rows = {}
        self.reading_schema = False
        self.feed((root / path.strip("/") / "index.html").read_text())

    def handle_starttag(self, tag, attrs):
        info = dict(attrs)
        if "id" in info:
            self.ids.append(info["id"])
        if tag == "h1":
            self.h1_count += 1
        if tag == "a" and "href" in info:
            self.links.append(info["href"])
        if tag == "link" and info.get("rel") == "canonical":
            self.canonicals.append(info["href"])
        if tag == "meta" and info.get("name") == "robots":
            self.robots.append(info["content"])
        if tag == "tr" and "data-score" in info:
            self.rows[info["id"]] = info
        if tag == "script":
            self.reading_schema = info.get("type") == "application/ld+json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading_schema = False

    def handle_data(self, data):
        if self.reading_schema:
            self.schemas.append(json.loads(data))


review = load_review()
model_by_id = {model["model_id"]: model for model in catalog["models"]}
historical = [row for row in d["observations"] if row["benchmark_id"] == HISTORICAL_ID]
hub = Dashboard("/evaluations/")
html = (root / "evaluations/index.html").read_text()
dataset = next(node for node in hub.schemas[0]["@graph"] if node["@type"] == "Dataset")
assert dataset["dateModified"] == d["source_verified"] == "2026-10-08"
assert f'<strong>{d["source_verified"]}</strong><span>snapshot verified</span>' in html
assert f'Historical results · v{review["historical"]["version"]}' in html
assert f'Methodology reference · v{review["current"]["version"]}' in html
assert date_label(review["reviewed_at"]) in html and date_label(review["historical"]["source_checked_at"]) in html
assert all(date_label(row["observed_at"]) in html for row in historical)
assert {row["model_configuration"]["tools"] for row in historical} == {"benchmark-defined"}
unknown = sum(row["model_configuration"]["fallback"] is None for row in historical)
assert f"Fallback was reported for {len(historical) - unknown} runs and unknown for {unknown}." in html
assert "Version unreported" in html
assert {HISTORICAL_PATH, REFERENCE_PATH, review["methodology_url"], "/evaluations/explorer/"} <= set(hub.links)
assert all(f"/evaluations/{identifier}/" in hub.links for identifier in bench)
archive = Dashboard(HISTORICAL_PATH)
reference = Dashboard(REFERENCE_PATH)
for path, page in ((HISTORICAL_PATH, archive), (REFERENCE_PATH, reference)):
    assert page.h1_count == 1
    assert page.canonicals == ["https://sxf.si" + path]
    assert len(page.robots) == 1 and page.robots[0].startswith("index,follow")
    assert len(page.ids) == len(set(page.ids))
    assert all(link[1:] in page.ids for link in page.links if link.startswith("#"))
    entities = page.schemas[0]["@graph"]
    assert {node["@type"] for node in entities} == {"WebPage", "WebSite", "TechArticle", "BreadcrumbList", "Organization"}
    assert not any(node.get("license") for node in entities)
    assert {(node.get("name"), node["@type"]) for node in entities} >= {("VMC Labs", "Organization"), ("Artificial Analysis", "Organization")}
    sitemap = ET.parse(root / "sitemap.xml")
    urls = sitemap.findall("{*}url")
    entries = [url for url in urls if url.findtext("{*}loc") == "https://sxf.si" + path]
    assert len(entries) == 1 and entries[0].findtext("{*}lastmod") == review["content_modified"]

for entry in ("/evaluations/", "/evaluations/explorer/", "/guides/ai-model-benchmarks-explained/", "/guides/ai-leaderboards-compared/"):
    assert REFERENCE_PATH in Dashboard(entry).links, entry

assert REFERENCE_PATH in archive.links and HISTORICAL_PATH in reference.links
assert not reference.rows
assert len(historical) == 32
assert archive.rows.keys() == {row["observation_id"] for row in historical}
for row in historical:
    shown = archive.rows[row["observation_id"]]
    assert float(shown["data-score"]) == row["score"]
    assert shown["data-version"] == review["historical"]["version"]
    assert shown["data-group"] == row["comparable_group"]
    if shown["data-status"] == "historical-source-unavailable":
        assert row["source_url"] not in archive.links

assert set(review["historical"]["source_checks"]) == {row["source_url"] for row in historical}
assert Counter(row["data-status"] for row in archive.rows.values()) == {
    "historical-source-unavailable": 20, "source-changed": 12,
}
render_rows = archive_rows(historical, model_by_id.__getitem__, review, d["source_availability"])
assert [row["rank"] for row in render_rows if row["score"] == 45] == [7, 7]
assert next(row["rank"] for row in render_rows if row["score"] == 44) == 9
comparison = review["historical"]["comparisons"]
assert sum(before for _, before, _, _ in comparison) == sum(after for _, _, after, _ in comparison) == 100
print("PASS: Intelligence Index canonicals, schema, links, archived score integrity, tied ranks and provenance")
