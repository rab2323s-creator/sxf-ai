"""Render the reviewed Artificial Analysis reference and the SXF v4.3.2 archive."""

from collections import Counter
from datetime import date
from html import escape
import json
from pathlib import Path

from evaluation_sources import evidence_source_html
from html_shell import page_footer, page_head, page_header

FAMILY = "Artificial Analysis Intelligence Index"
HISTORICAL_ID = "aa-intelligence-index-v4.3.2"
HISTORICAL_PATH = f"/evaluations/{HISTORICAL_ID}/"
REFERENCE_PATH = "/evaluations/artificial-analysis-intelligence-index/"
REVIEW_FILE = Path(__file__).with_name("aa_intelligence_review.json")
EVIDENCE_LABELS = {
    "historical-source-unavailable": "Historical source unavailable",
    "source-changed": "Source changed",
    "pending-review": "Pending review",
}


def load_review():
    review = json.loads(REVIEW_FILE.read_text(encoding="utf-8"))
    for dataset in (review["historical"], review["current"]):
        categories = dataset["categories"]
        if sum(category["weight"] for category in categories) != 100:
            raise ValueError(f'Intelligence Index v{dataset["version"]} categories must sum to 100')
        for category in categories:
            if sum(weight for _, weight in category["components"]) != category["weight"]:
                raise ValueError(f'Intelligence Index component weights do not match {category["name"]}')
    return review


def date_label(value):
    day = date.fromisoformat(value)
    return f'<time datetime="{day}">{day.strftime("%b")} {day.day}, {day.year}</time>'


def anchor(href, label, cls=""):
    css = f' class="{cls}"' if cls else ""
    text, _, suffix = label.rpartition(" ")
    path = {"↗": "M3 9 9 3M4 3h5v5", "↓": "M6 2v8M2.5 6.5 6 10l3.5-3.5"}.get(suffix)
    icon = (f' <svg class="aa-link-icon" viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" '
            f'stroke-width="1.5" aria-hidden="true"><path d="{path}"/></svg>') if path else ""
    return f'<a{css} href="{escape(href, quote=True)}">{escape(text if path else label)}{icon}</a>'


def evidence_status(source, checks, availability):
    check = checks.get(source)
    if check and check.get("displayed_version"):
        # The historically reviewed destinations displayed a newer version. A successful response
        # establishes availability only, even when the displayed score agrees.
        return "source-changed"
    if (check and check["http_status"] in (404, 410)) or availability.get(source) == "unavailable":
        return "historical-source-unavailable"
    return "pending-review"


def archive_rows(observations, model_for, review, availability):
    rows = []
    ordered = sorted(
        (row for row in observations if row["benchmark_id"] == HISTORICAL_ID),
        key=lambda row: (-float(row["score"]), row["observation_id"]),
    )
    for observation in ordered:
        model = model_for(observation["model_id"])
        config = observation.get("model_configuration", {})
        open_weight = (model.get("access") or {}).get("open_weight")
        access = {True: "Open-weight", False: "Proprietary"}.get(open_weight, "Unspecified")
        status = evidence_status(observation["source_url"], review["historical"]["source_checks"], availability)
        rows.append({
            "observation": observation,
            "model": model,
            "status": status,
            "access": access,
            "score": float(observation["score"]),
            "effort": config.get("reasoning_effort") or "Unspecified",
            "tools": config.get("tools") or "Unspecified",
            "fallback": config.get("fallback") or "Unspecified",
            "group": observation.get("comparable_group"),
        })
    # Rank within each recorded comparable group, with competition ranking.
    groups = {}
    for row in rows:
        group = row["group"]
        if not group:
            row["rank"] = None
            continue
        count, last_score, rank = groups.get(group, (0, None, None))
        count += 1
        if row["score"] != last_score:
            rank = count
        row["rank"] = rank
        groups[group] = count, row["score"], rank
    return rows


def schema_graph(base, canonical, title, description, review, historical, h1):
    org_id = "https://vivamediacreative.com/labs/#organization"
    breadcrumb_id = canonical + "#breadcrumb"
    evaluator_id = "https://artificialanalysis.ai/#organization"
    citation = [
        {"@type": "CreativeWork", "name": label, "url": review[key], "publisher": {"@id": evaluator_id}}
        for label, key in (
            ("Intelligence Benchmarking Methodology", "methodology_url"),
            (f'Intelligence Index v{review["current"]["version"]} announcement', "announcement_url"),
            ("Artificial Analysis Intelligence Index leaderboard", "leaderboard_url"),
        )
    ]
    return {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": org_id, "name": "VMC Labs",
         "url": "https://vivamediacreative.com/labs/"},
        {"@type": "Organization", "@id": evaluator_id,
         "name": "Artificial Analysis", "url": "https://artificialanalysis.ai/"},
        {"@type": "WebSite", "@id": base + "/#website", "name": "SXF / AI", "url": base + "/",
         "publisher": {"@id": org_id}},
        {"@type": "WebPage", "@id": canonical + "#webpage", "name": title, "url": canonical,
         "description": description, "inLanguage": "en", "isPartOf": {"@id": base + "/#website"},
         "dateModified": review["content_modified"], "publisher": {"@id": org_id},
         "breadcrumb": {"@id": breadcrumb_id}, "mainEntity": {"@id": canonical + "#analysis"}},
        {"@type": "TechArticle", "@id": canonical + "#analysis", "headline": h1,
         "description": description, "inLanguage": "en", "author": {"@id": org_id},
         "publisher": {"@id": org_id}, "dateModified": review["content_modified"],
         "about": {"@type": "Thing", "name": FAMILY, "sameAs": review["leaderboard_url"]},
         "citation": citation, "mainEntityOfPage": {"@id": canonical + "#webpage"}},
        {"@type": "BreadcrumbList", "@id": breadcrumb_id, "itemListElement": [
            {"@type": "ListItem", "position": position, "name": name, "item": url}
            for position, (name, url) in enumerate((
                ("SXF / AI", base + "/"), ("Evaluations", base + "/evaluations/"),
                ("Intelligence Index v4.3.2" if historical else FAMILY, canonical),
            ), start=1)
        ]},
    ]}


def stat(label, value, note):
    return f'<div class="aa-stat"><dt>{label}</dt><dd>{value}</dd><dd class="aa-stat-note">{note}</dd></div>'


def hero(review, dataset, historical, rows, h1):
    current = review["current"]
    current_version = escape(current["version"])
    version = escape(dataset["version"])
    distinct = len({row["observation"]["model_id"] for row in rows})
    introduction = (
        f"Artificial Analysis combines multiple AI evaluations into a versioned capability score. "
        f"This curated archive covers {len(rows)} October 2026 observations with tested configurations and source status."
        if historical else
        "The Intelligence Index combines model performance across knowledge work, coding, science and general capabilities. "
        "Explore the weights behind the score and see what changed between releases."
    )
    heading, subtitle = h1.split(": ", maxsplit=1)
    lead = (
        f'<div><strong>Highest archived score</strong><span>{escape(rows[0]["model"]["model"])} · {rows[0]["score"]:g} points</span></div>'
        if historical and rows else ""
    )
    status = "Historical · Review required" if historical else "Current methodology · Source checked"
    other = anchor(
        REFERENCE_PATH if historical else HISTORICAL_PATH,
        "Current Index reference" if historical else "Historical v4.3.2 results",
        "aa-button aa-button-secondary",
    )
    coverage = (
        f"{len(rows)} observations · {distinct} models"
        if historical else f'{sum(len(c["components"]) for c in dataset["categories"])} evaluations · {len(dataset["categories"])} categories'
    )
    evidence = (
        f'<strong>Result re-verification</strong><span>0 of {len(rows)} scores reconfirmed on '
        f'{date_label(dataset["source_checked_at"])}</span>'
        if historical else
        f'<strong>Leaderboard checked</strong><span>{date_label(review["reviewed_at"])} · '
        f'{current["leaderboard_models"]} models in the evaluator’s chart</span>'
    )
    return f'''<section class="aa-hero" aria-labelledby="intelligence-answer-title">
      <div class="aa-hero-copy">
        <p class="aa-kicker"><span aria-hidden="true"></span>{'Historical rankings' if historical else 'Rankings &amp; methodology'}</p>
        <h1 id="intelligence-answer-title">{escape(heading)}<span>: </span><small>{escape(subtitle)}</small></h1>
        <p id="intelligence-what-is">{introduction}</p>
        <div class="aa-actions">{anchor(review["leaderboard_url"], "Official leaderboard ↗", "aa-button aa-button-primary")}{other}</div>
      </div>
      <dl class="aa-stats">
        {stat("Official version", f"v{current_version}", "Artificial Analysis")}
        {stat("Methodology checked", date_label(review["reviewed_at"]), "SXF editorial review")}
      </dl>
      <div class="aa-status{' aa-status-archive' if historical else ''}">
        <div><span class="aa-label">Data status</span><strong class="aa-status-text"><i aria-hidden="true"></i>{status}</strong></div>
        <div><strong>{'Archive' if historical else 'Methodology'} v{version}</strong><span>{coverage}</span></div>
        <div>{evidence}</div>
        {lead}
      </div>
    </section>'''


def section_head(kicker, title, title_id, description=""):
    return f'''<div class="aa-section-head"><p class="aa-label">{kicker}</p><h2 id="{title_id}">{title}</h2>
      {f"<p>{description}</p>" if description else ""}</div>'''


def ranking(review, dataset, historical, rows):
    if not historical:
        leader = dataset["reported_leader"]
        return f'''<section class="aa-panel" aria-labelledby="intelligence-rankings-title">
          {section_head("Official leaderboard", "AI model intelligence rankings", "intelligence-rankings-title",
                        f'The official score chart reported {dataset["leaderboard_models"]} models on {date_label(review["reviewed_at"])}. Its displayed selection may be smaller; results refer to the tested model configurations.')}
          <div class="aa-current-lead"><div><span class="aa-label">Reported leader at review</span>
            <strong>{escape(leader["name"])}</strong><small>{escape(leader["configuration"])} · v{escape(dataset["version"])}</small></div>
            <div class="aa-current-score"><strong>{leader["score"]}</strong><span>index points</span></div></div>
          <div class="aa-panel-footer">{anchor(review["leaderboard_url"], "See current model scores and configurations ↗", "aa-text-link")}
            <span>Source: Artificial Analysis</span></div>
        </section>'''
    group = f'artificial-analysis-v{dataset["version"]}'
    visible = [row for row in rows if row["group"] == group and row["rank"] <= 5]
    bars = "".join(
        f'''<li class="aa-bar-row">
          <span class="aa-rank" aria-label="Rank {row["rank"]}">{row["rank"]:02}</span>
          <div class="aa-bar-model">{anchor(row["model"]["sxf_url"], row["model"]["model"])}<small>{escape(row["effort"])} · {escape(row["model"]["provider"])}</small></div>
          <span class="aa-bar-track" aria-hidden="true"><span style="--score:{row["score"]:g}%"></span></span>
          <strong class="aa-score">{row["score"]:g}</strong>
        </li>'''
        for row in visible
    )
    return f'''<section class="aa-panel aa-ranking" aria-labelledby="intelligence-rankings-title">
      {section_head("October 2026 snapshot", "Model intelligence rankings", "intelligence-rankings-title",
        f'Highest stored v{escape(dataset["version"])} scores in the SXF comparison group. The original sources no longer support re-verification.')}
      {f'<div class="aa-bars"><div class="aa-bar-axis"><span>Index points</span><div><span>0</span><span>25</span><span>50</span><span>75</span><span>100</span></div></div><ol aria-label="Highest scores in the historical SXF subset">{bars}</ol></div>' if bars else '<p>No eligible observations in this comparable group.</p>'}
      <div class="aa-panel-footer">{anchor("#leaderboard", "Explore the archived leaderboard ↓", "aa-text-link")}
        <span>Curated subset · tied scores share a rank</span></div>
    </section>'''


def composition(review, dataset, historical):
    categories = dataset["categories"]
    count = sum(len(c["components"]) for c in categories)
    offset = 0
    arcs, legend = [], []
    for index, category in enumerate(categories, start=1):
        weight = category["weight"]
        arcs.append(f'<circle cx="90" cy="90" r="71" pathLength="100" stroke-dasharray="{weight} {100-weight}" stroke-dashoffset="{-offset}" class="aa-segment-{index}"/>')
        offset += weight
        components = " · ".join(f"{escape(name)} {weight}%" for name, weight in category["components"])
        legend.append(f'''<li><i class="aa-segment-{index}" aria-hidden="true"></i><div><strong>{escape(category["name"])}</strong>
          <small>{components}</small></div><b>{weight}%</b></li>''')
    note = (
        "Historical category totals are reconstructed from the published v4.3 weights and the v4.3.1–v4.3.2 change notes."
        if historical else
        "AA-Omniscience’s 15% combines accuracy (10%) and non-hallucination (5%)."
    )
    return f'''<section class="aa-panel aa-composition" aria-labelledby="intelligence-components-title">
      {section_head(f'v{escape(dataset["version"])} methodology', "Intelligence Index composition", "intelligence-components-title",
                    f'{count} evaluations contribute to this version’s composite score.')}
      <figure class="aa-composition-grid">
        <svg viewBox="0 0 180 180" width="180" height="180" role="img" aria-labelledby="aa-donut-title aa-donut-desc">
          <title id="aa-donut-title">Version {escape(dataset["version"])} benchmark category weights</title>
          <desc id="aa-donut-desc">{", ".join(f'{escape(c["name"])} {c["weight"]}%' for c in categories)}.</desc>
          <g fill="none" stroke-width="23" transform="rotate(-90 90 90)">{"".join(arcs)}</g>
          <circle cx="90" cy="90" r="49" class="aa-donut-inner"/>
          <text x="90" y="89" text-anchor="middle" class="aa-donut-total">{count}</text>
          <text x="90" y="108" text-anchor="middle" class="aa-donut-label">EVALUATIONS</text>
        </svg>
        <figcaption><ul class="aa-legend">{"".join(legend)}</ul></figcaption>
      </figure>
      <div class="aa-panel-footer">{anchor(review["methodology_url"], "Official benchmark methodology ↗", "aa-text-link")}<span>{note}</span></div>
    </section>'''


def jump_cards(historical):
    cards = (
        ("#leaderboard" if historical else HISTORICAL_PATH + "#leaderboard", "Compare results", "Inspect archived scores and configurations.", "M4 5h16M4 12h12M4 19h8"),
        ("#version-history", "Version history", "Trace changes from v4.3.2 to the current version.", "M12 3v18M6 7h12M6 17h12"),
        ("#cost", "Cost vs. intelligence", "Check pricing and evidence requirements.", "M4 3v17h17M8 15l4-4 3 2 5-6"),
        ("#intelligence-sources-title", "Data & sources", "Review coverage, citations and reuse terms.", "M6 3h8l4 4v14H6zM9 11h6M9 15h6"),
    )
    return '<nav class="aa-jump" aria-label="Research tools">' + "".join(
        f'''<a href="{href}"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="{path}"/></svg>
        <span><strong>{escape(title)}</strong><small>{escape(text)}</small></span><svg class="aa-link-icon" viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M3 9 9 3M4 3h5v5"/></svg></a>'''
        for href, title, text, path in cards
    ) + "</nav>"


def select(name, label, options):
    return f'<label>{label}<select name="{name}">' + "".join(
        f'<option value="{escape(value, quote=True)}">{escape(text)}</option>' for value, text in options
    ) + "</select></label>"


def table_row(row, dataset):
    obs = row["observation"]
    model = row["model"]
    status = row["status"]
    name = model["model"]
    source = obs["source_url"]
    if status == "historical-source-unavailable":
        source_html = evidence_source_html(source, {source: "unavailable"})
        source_html = source_html.replace("Original source unavailable", EVIDENCE_LABELS[status])
    else:
        source_html = f'<span>{EVIDENCE_LABELS[status]}</span><br>{anchor(source, "Original citation ↗")}'
    notes = "".join(f"<li>{escape(note)}</li>" for note in obs.get("notes", []))
    citation = f'<code>{escape(source)}</code>' if status == "historical-source-unavailable" else ""
    details = (
        f'<details><summary>Observation details</summary>{citation}'
        + (f"<ul>{notes}</ul>" if notes else "")
        + f'<small>Observation ID <code>{escape(obs["observation_id"])}</code></small></details>'
    )
    attrs = {
        "name": name, "provider": model["provider"], "score": f'{row["score"]:g}',
        "effort": row["effort"], "access": row["access"], "status": status,
        "version": dataset["version"], "group": row["group"] or "",
        "tools": row["tools"],
    }
    attributes = " ".join(f'data-{key}="{escape(value, quote=True)}"' for key, value in attrs.items())
    pick_label = escape(f'Compare {name}, {row["effort"]}, {row["score"]:g} points', quote=True)
    return f'''<tr id="{escape(obs["observation_id"], quote=True)}" {attributes}>
      <td data-field="rank">{row["rank"] if row["rank"] is not None else "—"}</td>
      <td data-aa-pick hidden><input type="checkbox" aria-label="{pick_label}"></td>
      <th scope="row" data-field="model">{anchor(model["sxf_url"], name)}<small>{escape(model["provider"])} · {escape(row["access"])}</small></th>
      <td data-field="score"><strong>{row["score"]:g}</strong><small>v{escape(dataset["version"])}</small></td>
      <td data-field="configuration"><strong>{escape(row["effort"])}</strong><small>Tools: {escape(row["tools"])}<br>Fallback: {escape(row["fallback"])}</small></td>
      <td data-field="observed">{date_label(obs["observed_at"])}</td>
      <td data-field="evidence">{source_html}{details}</td>
    </tr>'''


def leaderboard(rows, dataset):
    options = lambda key: [("", "All")] + [(value, value) for value in sorted({row[key] for row in rows})]
    headings = "".join(f'<th scope="col">{label}</th>' for label in (
        "Model / provider", "Score", "Configuration", "Observed", "Evidence"
    ))
    return f'''<section class="aa-panel aa-leaderboard" id="leaderboard" aria-labelledby="intelligence-compare-title" data-aa-leaderboard>
      {section_head("Historical evidence", "Artificial Analysis Intelligence Index leaderboard", "intelligence-compare-title",
        "Explore the stored v4.3.2 subset by model, provider, configuration and source status. Ranks stay anchored to the archived comparison group when you filter.")}
      <form class="aa-controls" data-aa-controls hidden role="search" aria-label="Filter archived leaderboard" autocomplete="off">
        <label class="aa-search">Search models<input name="search" type="search" placeholder="Model or provider"></label>
        {select("sort", "Sort by", [("score-desc", "Highest score"), ("score-asc", "Lowest score"), ("provider", "Provider (A–Z)")])}
        {select("version", "Index version", [(dataset["version"], f'v{dataset["version"]} (archive)')])}
        {select("effort", "Reasoning effort", options("effort"))}
        {select("access", "Weight access", options("access"))}
        {select("status", "Evidence status", [("", "All statuses"), *EVIDENCE_LABELS.items()])}
        <button type="reset" class="aa-button aa-button-secondary">Reset filters</button>
      </form>
      <div class="aa-table-tools" data-aa-tools hidden>
        <p role="status" data-aa-count></p><button class="aa-button aa-button-secondary" type="button" data-aa-clear hidden>Clear selections</button>
      </div>
      <section class="aa-compare" data-aa-compare hidden aria-labelledby="aa-compare-title">
        <h3 id="aa-compare-title">Selected configurations</h3><p role="status" data-aa-selection></p>
        <div class="aa-compare-grid" data-aa-cards></div>
      </section>
      <p class="aa-empty" data-aa-empty hidden>No observations match these filters. Clear the model search or reset the filters.</p>
      <p class="aa-scroll-hint">Scroll the table for configurations, dates and sources.</p>
      <div class="aa-table-wrap" tabindex="0" role="region" aria-label="Scrollable historical rankings table">
        <table class="aa-table">
          <caption class="aa-sr-only">SXF’s archived v{escape(dataset["version"])} observations. Scores are in index points.</caption>
          <thead><tr><th scope="col">Rank</th><th scope="col" data-aa-pick hidden>Compare</th>{headings}</tr></thead>
          <tbody>{"".join(table_row(row, dataset) for row in rows)}</tbody>
        </table>
      </div>
    </section>'''


def research(review, historical, rows, counts):
    removed = sum(before for _, before, after, _ in review["historical"]["comparisons"] if after == 0)
    current_version = escape(review["current"]["version"])
    analysis = (
        f'Among the {len(rows)} archived observations, {counts["historical-source-unavailable"]} point to an unavailable '
        f'original source and {counts["source-changed"]} point to sources that now show the newer methodology. '
        f'The unavailable share is {counts["historical-source-unavailable"] / len(rows):.1%} '
        f'({counts["historical-source-unavailable"]} ÷ {len(rows)}). Use this as a measure of traceability when citing the archive.'
        if historical and rows else
        f'The evaluations removed outright accounted for {removed}% of the v4.3.2 composite. '
        'That calculation adds the old weights for GDPval-AA, SciCode and AA-LCR. Changes to replacement tests and grading '
        'affect additional parts of the index. A score can move even if the underlying model stays fixed.'
    )
    timeline = "".join(
        f'''<li><div><strong>v{escape(version)}</strong><span>{escape(period)}</span></div><p>{escape(change)}</p></li>'''
        for version, period, change in review["history"]
    )
    differences = "".join(
        f'''<tr><th scope="row">{escape(name)}</th><td>{before}%</td><td>{after}%</td><td>{escape(change)}</td></tr>'''
        for name, before, after, change in review["historical"]["comparisons"]
    )
    return f'''<section class="aa-research" id="research" aria-labelledby="aa-research-title">
      {section_head("Research &amp; analysis", "How to read the Intelligence Index", "aa-research-title")}
      <div class="aa-research-grid">
        <article class="aa-panel" aria-labelledby="intelligence-score-title">
          <h3 id="intelligence-score-title">How is the score calculated?</h3>
          <p>Artificial Analysis combines component results using a weighted average. Some evaluations use pass@1, which averages correctness across the attempts. Others grade task completion or use normalized ratings. The published composite is reported in index points.</p>
          <p>For example, v{current_version} scales AA-Briefcase’s frozen combined Elo by subtracting 500, dividing by 2,000 and clamping to 0–1 before applying its 15% weight. Other components use their own scoring rules.</p>
        </article>
        <article class="aa-panel" aria-labelledby="intelligence-gaps-title">
          <h3 id="intelligence-gaps-title">What can score gaps tell you?</h3>
          <p>{analysis}</p>
          <p>Scores describe the tested settings. A gap in index points has no direct interpretation as a percentage difference in ability. The evaluator reports that v5.1 scores fell by about three points on average at launch, largely due to the new physics benchmark; v5.0.2 and v5.1 scores are not directly comparable. Check the component benchmarks that resemble your workload.</p>
        </article>
        <article class="aa-panel" aria-labelledby="intelligence-useful-title">
          <h3 id="intelligence-useful-title">Why keep the configuration?</h3>
          <p>Reasoning effort, evaluator tools and server-side fallback can change a result. An unspecified fallback means SXF lacks evidence about the setting. Weight availability comes from the SXF model catalog and may differ from availability at the time of the run.</p>
          <p>For v{current_version}, consult the methodology for tools by task. GDP.pdf v1.1 now lets agents inspect the original PDF with sandbox tools; FrontierPhysics and FrontierCode-AA also use agent environments. AA-Omniscience and HLE-Diamond remain tool-free. Provider-specific reasoning settings can represent different compute budgets.</p>
        </article>
        <article class="aa-panel" aria-labelledby="intelligence-limits-title">
          <h3 id="intelligence-limits-title">Where does the composite fall short?</h3>
          <p>The current suite is primarily English and text-based, with images supplied in some tasks to compatible models. Evaluate multilingual performance, latency and production reliability separately when they matter to the workload.</p>
          <p>{anchor("/guides/ai-leaderboards-compared/", "Compare evaluation platforms")} or read the {anchor("/guides/ai-model-benchmarks-explained/", "guide to benchmark scoring")}.</p>
        </article>
      </div>
    </section>
    <section class="aa-panel" id="version-history" aria-labelledby="aa-versions-title">
      {section_head("Methodology evolution", "Intelligence Index version history", "aa-versions-title",
                    "Changing evaluations, weights or grading can move rankings even when model behavior stays the same.")}
      <ol class="aa-timeline">{"".join(timeline)}</ol>
      <h3>What changed from v4.3.2 to v{current_version}?</h3>
      <div class="aa-table-wrap" tabindex="0" role="region" aria-label="Scrollable benchmark weight changes">
        <table class="aa-table aa-version-table">
          <caption class="aa-sr-only">Evaluation weights as a share of the whole score. Zero indicates the evaluation was absent.</caption>
          <thead><tr><th scope="col">Evaluation</th><th scope="col">v4.3.2</th><th scope="col">v{current_version}</th><th scope="col">Change</th></tr></thead>
          <tbody>{differences}</tbody>
        </table>
      </div>
      <p class="aa-note">Read the {anchor(review["announcement_url"], f"v{current_version} launch announcement")} and the
        {anchor(review["methodology_url"], "official version history")}. Use the
        {anchor("https://artificialanalysis.ai/methodology/progress-index", "Artificial Analysis Progress Index")}
        for capability trends measured on one scale.</p>
    </section>
    <section class="aa-panel" id="cost" aria-labelledby="aa-cost-title">
      {section_head("Workload economics", "AI model intelligence vs. API cost", "aa-cost-title",
        "A benchmark-to-price point requires the same model variant, a compatible configuration and evidence from the same time period.")}
      <div class="aa-cost-grid">
        <div><h3>Historical price matching</h3><p>SXF could not confirm contemporaneous API rates for an eligible v4.3.2 score and configuration. Benchmark-time cost comparisons here would require both a pinned score and matching dated rates.</p>
          {anchor("/models/pricing/", "Check current SXF API pricing ↗", "aa-text-link")}</div>
        <div><h3>Price a shortlisting workload</h3><p>For rates in USD per million tokens, multiply the uncached input rate by 0.1 and the output rate by 0.01 to estimate a request with 100,000 input and 10,000 output tokens. Use the applicable tier and include reasoning tokens if the provider bills them as output. This estimate excludes caching and tool fees.</p>
          {anchor("/tools/ai-model-cost-calculator/", "Estimate a model’s token cost ↗", "aa-text-link")}</div>
      </div>
    </section>
    <section class="aa-panel" aria-labelledby="intelligence-sources-title">
      {section_head("Provenance", "Data sources, verification and licensing", "intelligence-sources-title")}
      <div class="aa-source-grid">
        <div><h3>Artificial Analysis</h3><p>Artificial Analysis defined the index and ran the evaluations. The official methodology, version history and leaderboard support the details on this page.</p>
          <ul><li>{anchor(review["methodology_url"], "Intelligence Benchmarking Methodology ↗")}</li>
          <li>{anchor(review["leaderboard_url"], "Official Intelligence Index leaderboard ↗")}</li>
          <li>{anchor(review["terms_url"], "Terms of Use, section 2 ↗")}</li></ul></div>
        <div><h3>SXF editorial review</h3><p>Observation dates show when SXF recorded the measurements. The historical source checks remain dated {date_label(review["historical"]["source_checked_at"])}; they were not repeated during this methodology update. A live v{current_version} result cannot validate a v4.3.2 observation.</p>
          <p>Redistribution permission for the evaluator’s leaderboard data was not confirmed. For citations, include the evaluator, version, tested configuration, observation date and original source.</p></div>
      </div>
      <p class="aa-note">Content revised {date_label(review["content_modified"])} · Primary sources reviewed {date_label(review["reviewed_at"])}.</p>
    </section>
    <section class="aa-panel aa-faq" aria-labelledby="intelligence-faq-title">
      {section_head("", "Frequently asked questions", "intelligence-faq-title")}
      <details><summary>What is the current official Intelligence Index version?</summary><p>Artificial Analysis published v{current_version} as its current methodology when SXF checked on {date_label(review["reviewed_at"])}.</p></details>
      <details><summary>Can I compare a v4.3.2 score with a v{current_version} score?</summary><p>Use a single version for numeric comparisons. The benchmark mix and grading changed between these versions, so a score difference across them cannot isolate a change in model capability.</p></details>
      <details><summary>Does SXF run these benchmark tests?</summary><p>Artificial Analysis runs the tests. SXF maintains historical observations and publishes separate evidence and methodology analysis.</p></details>
      <details><summary>Why would the same model have multiple scores?</summary><p>The evaluator can test multiple reasoning settings, fallback modes or releases. Check the exact configuration and index version before interpreting a rank.</p></details>
    </section>
    <nav class="aa-related" aria-label="Related benchmark analysis">
      {anchor("/evaluations/explorer/", "Evaluation Explorer ↗")}
      {anchor("/evaluations/aa-briefcase-v1.1/", "AA-Briefcase evaluation ↗")}
      {anchor("/research/ai-agent-reliability/", "AI agent reliability research ↗")}
      {anchor("/compare/", "Compare AI models ↗")}
    </nav>'''


def render_dashboard(base, observations, model_for, availability, *, historical):
    review = load_review()
    dataset = review["historical" if historical else "current"]
    path = HISTORICAL_PATH if historical else REFERENCE_PATH
    rows = archive_rows(observations, model_for, review, availability) if historical else []
    counts = Counter(row["status"] for row in rows)
    canonical = base + path
    if historical:
        title = f"{FAMILY} v{dataset['version']} – Historical Rankings"
        h1 = f"{FAMILY} v{dataset['version']}: Historical AI Model Rankings"
        description = (f"Explore {len(rows)} October 2026 AI model observations from Artificial Analysis Intelligence Index "
                       f"v{dataset['version']}, with historical scores, configurations and source verification.")
        scope = f"v{dataset['version']} historical rankings"
        og_image = "aa-intelligence-index-archive.webp"
    else:
        title = f"{FAMILY}: AI Model Rankings"
        h1 = f"{FAMILY}: AI Model Rankings & Methodology"
        description = ("Explore the Artificial Analysis Intelligence Index, official AI model rankings, benchmark weights, "
                       "scoring methodology and changes across versions.")
        scope = "AI model rankings and methodology"
        og_image = "aa-intelligence-index.webp"
    schema = schema_graph(base, canonical, title, description, review, historical, h1)
    head = page_head(title, description, canonical, schema,
        social_image=(base + f"/assets/og/{og_image}",
                      f"SXF / AI {FAMILY} — {scope} with an abstract benchmark chart", 1200, 630),
        intelligence_css=False)
    head = head.replace("\n      \n", "\n").replace("</head>", '<link rel="stylesheet" href="/assets/aa-intelligence/dashboard.css" />\n    </head>')
    header = page_header().replace('<span class="pulse-dot"></span>LIVE', 'BENCHMARK INTELLIGENCE')
    crumb = f"Intelligence Index v{dataset['version']}" if historical else "Intelligence Index"
    table = leaderboard(rows, dataset) if historical else ""
    script = '<script src="/assets/aa-intelligence/leaderboard.js" defer></script>' if historical else ""
    html = f'''<!doctype html>
<html lang="en">{head}
<body class="aa-dashboard">
  <a class="aa-skip" href="#main-content">Skip to content</a>
  {header}
  <main class="aa-shell" id="main-content">
    <nav class="aa-breadcrumb" aria-label="Breadcrumb"><ol>
      <li><a href="/">SXF / AI</a></li><li><a href="/evaluations/">Evaluations</a></li><li aria-current="page">{escape(crumb)}</li>
    </ol></nav>
    {hero(review, dataset, historical, rows, h1)}
    <nav class="aa-toc" aria-label="On this page">
      {anchor("#intelligence-rankings-title", "Rankings")}
      {anchor("#intelligence-components-title", "Benchmark weights")}
      {anchor("#research", "Research")}
      {anchor("#version-history", "Version history")}
      {anchor("#intelligence-sources-title", "Sources")}
    </nav>
    {ranking(review, dataset, historical, rows)}
    {composition(review, dataset, historical)}
    {jump_cards(historical)}
    {table}
    {research(review, historical, rows, counts)}
  </main>
  {page_footer()}
  {script}
</body>
</html>
'''
    return "\n".join(line.rstrip() for line in html.splitlines()) + "\n"
