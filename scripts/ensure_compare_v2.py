#!/usr/bin/env python3
"""Restore the Compare V2 enhancement layer after generated HTML refreshes.

scripts/update_news.py owns the generated comparison catalog and SEO markup.
This script owns only the Compare V2 progressive enhancement slots. Run it
immediately after each update_news.py call and before validation/deployment.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "compare" / "index.html"
CONTROL = '''
        <div class="compare-builder-presets" aria-label="Illustrative workload presets">
          <span>Example workloads</span>
          <button type="button" data-compare-preset="chat" aria-pressed="false">Customer support</button>
          <button type="button" data-compare-preset="coding" aria-pressed="false">Coding agent</button>
          <button type="button" data-compare-preset="research" aria-pressed="false">Long-form research</button>
          <small>Illustrative assumptions, not measured benchmarks.</small>
        </div>
'''
VOLUME = '''
        <div class="compare-builder-volume">
          <label for="compareMonthlyRequests">Monthly requests</label>
          <input id="compareMonthlyRequests" type="number" min="1" max="100000000" step="100" value="1000">
          <small>Estimates exclude taxes, tool calls and platform fees.</small>
        </div>
'''
COCKPIT = '''
        <section class="compare-decision-shell" aria-label="Decision assistant">
          <div class="compare-decision-toolbar">
            <label for="compareDecisionGoal">Your priority <select id="compareDecisionGoal"><option value="budget">Lowest direct cost</option><option value="coding">Coding &amp; agents</option><option value="research">Research &amp; science</option><option value="business">Business &amp; knowledge</option></select></label>
            <label class="compare-decision-check"><input type="checkbox" id="compareDecisionEvidenceOnly"> Only same-configuration evaluations</label>
            <button type="button" id="compareDecisionShare">Copy scenario link ↗</button>
            <span id="compareDecisionShareStatus" role="status"></span>
          </div>
          <div id="compareDecisionCockpit" class="compare-decision-cockpit" aria-live="polite"><p>Loading verified decision data…</p></div>
        </section>
'''
ERROR = '        <div id="compareBuilderError" class="compare-builder-error" role="alert" hidden></div>\n'
EVIDENCE = '        <section id="compareEvidence" class="compare-evidence" aria-live="polite"></section>\n'
REQUIRED = (
    'data-compare-builder',
    'id="compareModelA"',
    'id="compareModelB"',
    'id="compareBuilderResults"',
    'id="compareCuratedLink"',
    'id="compareBuilderError"',
    'id="compareEvidence"',
    'id="compareDecisionCockpit"',
    'id="compareDecisionGoal"',
    'id="compareDecisionEvidenceOnly"',
    'id="compareDecisionShare"',
    'id="compareMonthlyRequests"',
    'data-compare-preset="coding"',
    '/compare/compare-enhancements.css',
    '/compare/decision-engine.js',
    '/compare/decision-cockpit.js',
    '/compare/compare.js',
)

def before(html: str, identifier: str, anchor: str, insert: str) -> str:
    if identifier in html:
        return html
    if html.count(anchor) != 1:
        raise ValueError(f"Compare generator contract changed; missing/duplicated anchor: {anchor[:100]}")
    return html.replace(anchor, insert + anchor, 1)

def independent_coverage() -> int:
    """Count catalog models supported by at least one independent observation."""
    evaluations = json.loads((ROOT / "data" / "model-evaluations.json").read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / "data" / "model-pricing.json").read_text(encoding="utf-8"))
    ids = {model["model_id"] for model in catalog["models"]}
    return len({
        obs["model_id"]
        for obs in evaluations["observations"]
        if obs["evidence_type"] == "independent" and obs["model_id"] in ids
    })


def coverage_stat() -> str:
    return (f'<div><strong>{independent_coverage()}</strong>'
            '<span>independently evaluated models</span></div>')


def restore_coverage_stat(html: str) -> str:
    """Keep the curated-page count distinct from independent model coverage."""
    pattern = re.compile(
        r'<div><strong>[^<]*</strong><span>'
        r'(?:registry verified|independently evaluated models)'
        r'</span></div>'
    )
    updated, count = pattern.subn(lambda _: coverage_stat(), html)
    if count != 1:
        raise ValueError(f"Compare stats contract changed; expected one evidence metric slot, got {count}")
    return updated


def restore(html: str) -> str:
    if 'data-compare-builder' not in html:
        raise ValueError("Generated page lost the Compare builder entirely.")
    html = before(html, 'data-compare-preset="coding"',
                  '<div class="compare-builder-workload">', CONTROL,
                  )
    html = before(html, 'id="compareMonthlyRequests"',
                  '<div id="compareBuilderResults"', VOLUME)
    html = before(html, 'id="compareDecisionCockpit"',
                  '<div id="compareBuilderResults"', COCKPIT)
    html = before(html, 'id="compareBuilderError"',
                  '<div id="compareBuilderResults"', ERROR)
    html = before(html, 'id="compareEvidence"',
                  '<div id="compareCuratedLink"', EVIDENCE)
    script = '<script src="/compare/compare.js?v=20261204-source-availability" defer></script>'
    html = html.replace('/compare/compare.js?v=20261130-v1-final', '/compare/compare.js?v=20261204-source-availability')
    html = html.replace('/compare/decision-cockpit.js?v=20261130-v1-final', '/compare/decision-cockpit.js?v=20261204-source-availability')
    html = before(html, '/compare/compare-enhancements.css',
                  script, '<link rel="stylesheet" href="/compare/compare-enhancements.css">')
    html = before(html, '/compare/decision-engine.js', script,
                  '<script src="/compare/decision-engine.js?v=20261130-v1-final" defer></script>')
    html = before(html, '/compare/decision-cockpit.js', script,
                  '<script src="/compare/decision-cockpit.js?v=20261204-source-availability" defer></script>')
    html = restore_coverage_stat(html)
    validate(html)
    return html

def validate(html: str) -> None:
    metric = coverage_stat()
    if html.count(metric) != 1:
        raise ValueError(f"Compare must display the current independent benchmark coverage: {metric}")
    for marker in REQUIRED:
        if html.count(marker) != 1:
            raise ValueError(f"Compare V2 requires exactly one {marker!r}; found {html.count(marker)}")
    if html.index('/compare/decision-engine.js') > html.index('/compare/compare.js'):
        raise ValueError("Decision engine must load before compare.js.")
    for name in ("compare.js", "decision-engine.js", "decision-cockpit.js", "compare-enhancements.css"):
        if not (ROOT / "compare" / name).is_file():
            raise ValueError(f"Missing Compare V2 asset: {name}")

def main() -> None:
    source = PAGE.read_text(encoding="utf-8")
    if "--check" in sys.argv:
        validate(source)
        print("PASS: generated Compare V2 is complete")
        return
    output = restore(source)
    if output != source:
        PAGE.write_text(output, encoding="utf-8")
        print("Restored Compare V2 after page regeneration")
    else:
        print("Compare V2 already present; no changes")

if __name__ == "__main__":
    main()
