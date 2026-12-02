"""Render the Alibaba Cloud reference from published SXF catalogs and editorial evidence."""

import json
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from build_reverification_queue import review_interval

CONTENT = Path(__file__).resolve().parents[1] / "data/provider-page-content"
ROUTE = "/providers/alibaba-cloud/"
TITLE = "Alibaba Cloud Qwen Models: API Pricing & Comparison | SXF"
DESCRIPTION = ("Compare Alibaba Cloud Qwen models, regional API rates, context windows and Token Plan. "
               "Explore verified model records and estimate workload costs.")
SECTIONS = (
    ("ecosystem", "Ecosystem"), ("explorer", "Model explorer"), ("selection", "Model selection"),
    ("pricing", "API pricing"), ("cost-lab", "Cost Lab"), ("token-plan", "Token Plan"),
    ("quickstart", "API quickstart"), ("deployment", "Open weights"),
    ("evaluations", "Evaluations"), ("changes", "Changes"), ("method", "Sources"), ("faq", "FAQ"),
)
PRICING_LABELS = {
    "official-paid": "Official paid",
    "free-preview": "Free preview",
    "self-hosted": "Self-hosted",
    "not-published": "Pricing not published",
    "not-applicable": "Not applicable",
    "partner-priced": "Partner pricing",
}
CACHE_FIELDS = ("cached_input", "cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h")


def e(value):
    return escape(str(value), quote=True)


def link(url, label):
    return f'<a href="{e(url)}">{e(label)}</a>' if url else e(label)


def date_label(value):
    return f'<time datetime="{e(value)}">{e(value)}</time>' if value else "Unrecorded"


def count_label(value):
    if isinstance(value, int):
        return f"{value:,}"
    return "Unlimited" if value == "unlimited" else "Unpublished"


def text_list(values):
    return e(", ".join(values or []) or "Unrecorded")


def model_link(model):
    return link(model["sxf_url"], model["model"])


def settings(model):
    try:
        return review_interval(model)[1]
    except (KeyError, ValueError):
        return None


def evidence_links(model, reference):
    provenance = model.get("provenance") or {}
    fields = provenance.get("evidence") or {}
    official = model.get("official_sources") or []
    sources = {}
    for field in ("model_identity", "context_window", "max_output", "modalities", "reasoning",
                  "capabilities", "access", "lifecycle", "pricing"):
        if fields.get(field):
            sources.setdefault(fields[field], []).append(field.replace("_", " "))
    if reference.get("source"):
        sources.setdefault(reference["source"], []).append("hosted features")
    for url in official:
        sources.setdefault(url, [])
    return "".join(f'<li>{link(url, ", ".join(labels) or "Official documentation")}</li>'
                   for url, labels in sources.items())


def price_status(model):
    value = model.get("pricing_status") or ""
    return PRICING_LABELS.get(value, value.replace("-", " ").capitalize() or "Unrecorded")


def rate_rows(model, reference):
    pricing = model.get("pricing") or {}
    verified = (model.get("provenance") or {}).get("verified_at")
    evidence = (model.get("provenance") or {}).get("evidence") or {}
    scope = reference.get("standard_scope")
    tiered = pricing.get("tiered") or {}
    rows = []
    for group in tiered.get("scopes") or []:
        for band in group["tiers"]:
            limits = f'{band["min_input_tokens"]:,}'
            end = band.get("max_input_tokens")
            limits += f"–{end:,}" if end is not None else "+"
            rows.append((f'Tiered {group["scope"]}', group["regions"], limits, band,
                         tiered.get("verified_at"), "Observation only",
                         tiered.get("source_url") or evidence.get("pricing")))
    for period in pricing.get("standard") or []:
        start, end = period["start"], period.get("end")
        interval = f"{start} to {end}" if end else f"From {start} · no end recorded"
        notes = "Base rate†" if pricing.get("long_context") else "Flat"
        if period.get("rates"):
            notes = "Native billing unit"
        rows.append((f"Standard · {scope or 'scope unconfirmed'}", reference.get("standard_regions", []),
                     notes, period, verified, interval, evidence.get("pricing")))
    for tier, contract in (model.get("service_tiers") or {}).items():
        variants = [("Observation " + contract["observed_at"] +
                     (f' through {contract["valid_through"]}' if contract.get("valid_through") else ""),
                     contract.get("bands") or [])]
        if contract.get("scheduled"):
            scheduled = contract["scheduled"]
            variants.append(("Published schedule from " + scheduled["start"], scheduled["bands"]))
        for validity, bands in variants:
            for band in bands:
                end = band["max_input_tokens"]
                labels = f'{band["min_input_tokens"]:,}' + (f"–{end:,}" if end is not None else "+")
                rows.append((tier + " · Global", reference.get("standard_regions", []), labels, band["rates"],
                             contract["observed_at"], validity, contract.get("source_url")))
    return rows


TASKS = (
    ("Coding and agents", {"coding", "agents"}),
    ("Reasoning", {"reasoning"}),
    ("Vision and multimodal", {"vision", "video"}),
    ("Image generation", {"image-generation"}),
    ("Embeddings", {"embeddings"}),
    ("Speech synthesis", {"tts"}),
    ("Speech recognition", {"transcription"}),
    ("Audio generation", {"music-generation", "speech-to-speech"}),
    ("Text generation", {"general"}),
)


def has_weights(model, reference):
    access = model.get("access") or {}
    return bool(reference.get("weights") or access.get("open_weight") is True)


def review_status(checked, interval, as_of):
    if not checked or not interval:
        return "Verification date unavailable"
    days = (as_of - date.fromisoformat(checked)).days
    return "Reverification due" if days < 0 or days >= interval else "Within review window"


def model_row(model, reference, rows):
    model_id = model["model_id"]
    basis = model.get("pricing_basis") or {}
    access = model.get("access") or {}
    weights = reference.get("weights") or {}
    modalities = model.get("modalities") or {}
    reasoning = model.get("reasoning") or {}
    capabilities = set(model.get("capabilities") or [])
    tasks = [label for label, tags in TASKS if tags & capabilities]
    checked = (model.get("provenance") or {}).get("verified_at")
    source_note = reference.get("hosted_review")
    lifecycle = (model.get("lifecycle") or {}).get("status") or ""
    hosted = "Hosted API" if access.get("official_api") is True else (
        "No official API" if access.get("official_api") is False else "Access unrecorded"
    )
    access_tags = []
    if access.get("official_api") is True:
        access_tags.append("Hosted API")
    if has_weights(model, reference):
        access_tags.append("Downloadable weights")
    weights_label = link(weights["url"], weights["license"] + " weights") if weights else (
        "Open weights recorded" if access.get("open_weight") is True else "License unlisted"
    )
    tiered = (model.get("pricing") or {}).get("tiered") or {}
    scopes = dict.fromkeys(group["scope"] for group in tiered.get("scopes") or [])
    if reference.get("standard_scope"):
        scopes[reference["standard_scope"]] = None
    tools = reference.get("tool_calling")
    if tools is None and "tool-use" in capabilities:
        tools = True
    tool_label = "Documented" if tools is True else "Unsupported" if tools is False else "Unrecorded"
    coding = "Provider positions for coding" if "coding" in capabilities else "Unrecorded"
    rate_summary = link(f"#qwen-rate-{model_id}", text_list(scopes) if scopes else "Recorded rates") if rows else "No stored rate"
    available = ["Recorded rates"] if rows else ["No stored rate"]
    tags = {
        "model-id": model_id, "name": model["model"], "family": model.get("family") or "",
        "use": "|".join(tasks), "modality": "|".join(sorted(set((modalities.get("input") or []) +
                                                                      (modalities.get("output") or [])))),
        "access": "|".join(access_tags) or "Unrecorded", "lifecycle": lifecycle or "Unrecorded",
        "context": model.get("context_window") or "", "price": "|".join(available),
        "scope": "|".join(scopes) or "Unrecorded", "verified": checked or "",
        "search": " ".join((model["model"], model_id, model.get("family") or "",
                            " ".join(model.get("aliases") or []), model.get("positioning") or "")),
    }
    attrs = " ".join(f'data-{key}="{e(value)}"' for key, value in tags.items())
    evidence = evidence_links(model, reference)
    row_id = f'qwen-model-{model_id}'
    return f'''<tr id="{e(row_id)}" {attrs}>
      <th scope="row">{model_link(model)}<small><code>{e(model_id)}</code></small><small>{e(model.get("family") or "Unrecorded family")} · {e(lifecycle.capitalize() or "Unrecorded lifecycle")}</small><small>{text_list(tasks) if tasks else ""}</small></th>
      <td><small>Context</small>{count_label(model.get("context_window"))}<small>Maximum output</small>{count_label(model.get("max_output"))}</td>
      <td><small>Input</small>{text_list(modalities.get("input"))}<small>Output</small>{text_list(modalities.get("output"))}</td>
      <td><small>Reasoning</small>{e(reasoning.get("type") or "Unrecorded")}<small>Tool calling</small>{tool_label}<small>Coding</small>{coding}</td>
      <td>{hosted}<small>{weights_label}</small>{f"<small>{e(source_note)}</small>" if source_note else ""}</td>
      <td>{e(price_status(model))}<small>{rate_summary}</small><small>{e(basis.get("display_unit") or "Billing unit unrecorded")}</small></td>
      <td>{date_label(checked)}{f'<details><summary>Evidence</summary><ul>{evidence}</ul></details>' if evidence else ""}</td>
    </tr>'''


def table(title, columns, rows, css="", extra=""):
    headings = "".join(f'<th scope="col">{e(column)}</th>' for column in columns)
    return f'''<div class="qwen-table-wrap" role="region" aria-label="{e(title)}" tabindex="0">
      <table class="qwen-table {css}" {extra}><caption>{e(title)}</caption>
        <thead><tr>{headings}</tr></thead><tbody>{rows}</tbody>
      </table>
    </div>'''


def render_rates(models, records, references, currency, as_of):
    rows = []
    for model in models:
        model_id = model["model_id"]
        reference = references.get(model_id, {})
        basis = model.get("pricing_basis") or {}
        for index, (mode, regions, limits, rates, checked, interval, source) in enumerate(records[model_id]):
            row_id = f' id="{e("qwen-rate-" + model_id)}"' if index == 0 else ""
            reviewed = {review["dimension"] for review in model.get("rate_reviews") or []}
            native = rates.get("rates") or {}
            def amount(field):
                value = rates.get(field)
                if value is None:
                    return "—"
                prefix = "$" if currency == "USD" else ""
                return f'{prefix}{value}{(" · under review" if field in reviewed else "")}'
            cache = "<br>".join(f'{e(reference.get("cache_read", "Cached input") if field == "cached_input" else field.replace("_", " "))} {amount(field)}'
                                for field in CACHE_FIELDS if rates.get(field) is not None) or "—"
            native_rates = "<br>".join(f'{e(key.replace("_", " "))} {e(currency or "")} {e(value)}'
                                       for key, value in native.items())
            age = settings(model)
            due = f'<small data-rate-check="{e(checked or "")}" data-interval="{age or ""}">{review_status(checked, age, as_of)}</small>'
            rows.append(f'''<tr{row_id} data-rate-model="{e(model_id)}">
              <th scope="row">{e(model["model"])}</th><td>{e(mode)}<small>{text_list(regions)}</small></td>
              <td>{e(limits)}</td><td>{amount("input")}</td><td>{amount("output")}</td><td>{cache}</td>
              <td>{e(currency or "Currency unrecorded")} · {e(basis.get("display_unit") or "Unit unrecorded")}{f"<small>{native_rates}</small>" if native_rates else ""}</td>
              <td>{date_label(checked)}{due}<small>{e(interval)}</small>{link(source, "Rate source")}</td>
            </tr>''')
    return table("Recorded catalog rate dimensions",
                 ("Model", "Mode and scope", "Request band or meter", "Input", "Output", "Cache", "Billing unit", "Evidence and validity"),
                 "".join(rows), "qwen-rate-table") if rows else "<p>The catalog has no stored rate dimensions for this provider.</p>"


def render_source_observations(models):
    """Display dated official evidence without changing canonical quote contracts."""
    data = json.loads((CONTENT / "alibaba-cloud-rate-observations.json").read_text(encoding="utf-8"))
    by_id = {model["model_id"]: model for model in models}
    rows = []
    for observation in data["observations"]:
        model = by_id.get(observation["model_id"])
        if model is None:
            continue
        for contract in observation["contracts"]:
            source = link(contract.get("source_url", observation["source_url"]), "Official model price source")
            if observation.get("tier_definition_source"):
                source += " · " + link(observation["tier_definition_source"], "Official tier definition")
            prices = "<br>".join(
                f'{e(label)}: {e(observation["currency"])} {e(amount)} {e(unit)}'
                for label, (amount, unit) in contract["rates"].items()
            )
            rows.append(
                f'<tr><th scope="row">{model_link(model)}</th>'
                f'<td>{e(contract["scope"])}<small>{text_list(contract["regions"])}</small></td>'
                f'<td>{e(contract.get("request_band") or "Listed rate")}</td>'
                f'<td>{prices}</td><td>{date_label(observation["reviewed_on"])}<small>{source}</small></td></tr>'
            )
    if not rows:
        return ""
    return (
        '<h3>Additional official price observations</h3>'
        '<p class="qwen-note">These dated provider list prices support the separate regional observation estimate, not approved catalog rate contracts or cross-provider calculator inputs. '
        'Effective start dates are unconfirmed. The Hero count excludes these observations. '
        'Use the exact deployment scope, billing unit and cache type; verify the source before budgeting. '
        'The Qwen3.5 source bands below use the provider’s decimal tier definition; the historical catalog snapshot is unchanged.</p>'
        + table("Provider-listed regional prices — reference only",
                ("Model", "Deployment scope and regions", "Request band or mode", "List rates", "Observed and source"),
                "".join(rows), "qwen-rate-table", "data-source-rate-table")
    )


def render_selection(models, comparisons):
    uses = (
        ("Coding agents", "coding", "Check repository context and function calling. Test multi-file edits and tool reliability on your own repository."),
        ("Reasoning", "reasoning", "Include thinking tokens in the output budget when the provider bills them."),
        ("General chat", "general", "Test the quality and latency you need on representative conversations before paying for longer context."),
        ("Documents and multimodal work", "vision", "Check input formats, then test on your own images, pages or video frames. Visual understanding differs from media generation."),
        ("Long context", "long-context", "Keep room for generated output and check per-model request limits before quoting a workload."),
        ("Embeddings", "embeddings", "Evaluate retrieval quality, vector size and indexing cost together."),
        ("Image generation", "image-generation", "Compare generation or editing features and the billed number of images."),
        ("Speech synthesis", "tts", "Match voices, languages and character billing to your application."),
        ("Speech recognition", "transcription", "Compare supported formats and audio-duration billing."),
    )
    rows = []
    for label, capability, guidance in uses:
        fits = ", ".join(model_link(model) for model in models if capability in (model.get("capabilities") or []))
        if not fits and capability in {"embeddings", "image-generation", "tts", "transcription"}:
            continue
        rows.append(f'<div><dt>{e(label)}</dt><dd>{e(guidance)}'
                    + (f'<small>Catalog shortlist · {fits}</small>' if fits else "") + "</dd></div>")
    chat_models = [model for model in models if "text" in (model.get("modalities") or {}).get("output", [])
                   and "text" in (model.get("modalities") or {}).get("input", [])
                   and (model.get("pricing_basis") or {}).get("meter") == "tokens"]
    pair = urlencode(dict(zip(("a", "b"), [model["model_id"] for model in chat_models[:2]])))
    related = [entry for entry in comparisons if entry.get("indexable") is True
               and any(model["model_id"] in entry.get("model_ids", []) for model in models)]
    curated = "".join(f'<li>{link("/compare/" + entry["slug"] + "/", entry["title"])}</li>' for entry in related[:6])
    return f'''<section id="selection" class="qwen-section" data-provider-comparisons="alibaba-cloud">
      <h2>Which Qwen model fits your workload?</h2>
      <p>SXF’s shortlist uses published capabilities and limits. For multilingual documents, compare accuracy and structured output in your target languages. For local inference, start with a <a href="#deployment">downloadable checkpoint</a>.</p>
      <dl class="qwen-paths">{"".join(rows)}</dl>
      <p>{link("/compare/?" + pair if pair else "/compare/", "Compare Qwen models in the SXF Compare Engine")}</p>
{f"<ul>{curated}</ul>" if curated else ""}
    </section>'''


def render_evaluations(models, data):
    benchmarks = {row["benchmark_id"]: row for row in data["benchmarks"]}
    observations = [row for row in data["observations"] if row.get("score") is not None]
    rows = []
    for model in models:
        matching = [row for row in observations if row["model_id"] == model["model_id"]]
        for row in sorted(matching, key=lambda row: row["observed_at"], reverse=True)[:3]:
            bench = benchmarks.get(row["benchmark_id"], {})
            config = row.get("model_configuration") or {}
            context = ", ".join(f'{key.replace("_", " ")}: {value}' for key, value in config.items() if value is not None)
            label = " ".join(str(part) for part in (bench.get("name", row["benchmark_id"]), bench.get("version")) if part)
            rows.append(f'''<tr><th scope="row">{model_link(model)}</th><td>{link(bench.get("methodology_url"), label)}</td>
              <td>{e(row["score"])} {e(bench.get("unit") or "")}</td><td>{e(context or "Unrecorded")}</td>
              <td>{date_label(row["observed_at"])}<small>{link(row["source_url"], row["evaluator"])}</small></td></tr>''')
    no_results = [model["model"] for model in models if not any(row["model_id"] == model["model_id"] for row in observations)]
    return f'''<section id="evaluations" class="qwen-section">
      <h2>Independent evaluations and evidence</h2>
      <p>These are configuration-specific observations from the SXF evaluation catalog. Compare scores only where the benchmark version, methodology and model configuration align.</p>
{f'<p>Published comparable scores are missing from the catalog for {e(", ".join(no_results))}.</p>' if no_results else ""}
      {table("Selected published benchmark observations", ("Model", "Benchmark and methodology", "Score", "Configuration", "Observation and source"), "".join(rows)) if rows else '<p>No scored evaluation is available for this portfolio.</p>'}
      <p><a href="/evaluations/explorer/">Explore benchmark evidence</a> · <a href="/guides/ai-model-benchmarks-explained/">How to interpret AI benchmarks</a></p>
    </section>'''


def render_changes(models, history, signals, is_approved):
    by_id = {model["model_id"]: model for model in models}
    changes = []
    for event in reversed(history["events"]):
        model = by_id.get(event["model_id"])
        if model is None:
            continue
        additions = event.get("evidence") or {}
        fields = event.get("changes") or []
        text = "Added to the SXF catalog" if event["type"] == "model_added" else (
            "Catalog updated · " + ", ".join(field["field"].replace("_", " ") for field in fields)
        )
        sources = list(dict.fromkeys(url for url in (
            [field.get("source_url") for field in fields] or [additions.get("model")]
        ) if url))
        changes.append(f'<li>{date_label(event.get("verified_at"))} · {model_link(model)} · {e(text)}'
                       + "".join(f' · {link(url, "Source")}' for url in sources) + "</li>")
        if len(changes) == 6:
            break
    verified = [item for item in signals if is_approved(item) and
                any(term in f'{item.get("source", "")} {item.get("title", "")}'.casefold()
                    for term in ("alibaba", "qwen"))][:4]
    signal_links = "".join(f'<li>{link(item.get("signal_url") or item["url"], item["title"])}</li>'
                           for item in verified)
    coverage = ("Qwen4 Max is outside SXF’s approved model and calculator coverage while its record is under review."
                if "qwen4-max" not in by_id else "")
    return f'''<section id="changes" class="qwen-section qwen-prose">
      <h2>Qwen releases and catalog changes</h2>
      <p>Alibaba lists Qwen4 Max as a stable model and says <code>qwen4-max-preview</code> was retired on November 25, 2026. Calls to the old ID route to the stable model at its standard rate. {coverage} <a href="https://www.alibabacloud.com/help/en/model-studio/newly-released-models">Alibaba model release notes</a> · <a href="https://www.alibabacloud.com/help/en/model-studio/qwen4-max">Qwen4 Max documentation</a></p>
      <h3>SXF catalog history</h3>
      {"<ul>" + "".join(changes) + "</ul>" if changes else "<p>No tracked catalog changes are available.</p>"}
      <p><a href="/data/model-history.json">Open the SXF change ledger</a></p>
{f"<h3>Verified Signals</h3><ul>{signal_links}</ul>" if signal_links else ""}
    </section>'''


def render_lab(models, records):
    text_models = [model for model in models if (model.get("pricing_basis") or {}).get("meter") == "tokens"
                   and "text" in (model.get("modalities") or {}).get("output", [])
                   and "text" in (model.get("modalities") or {}).get("input", [])]
    options = "".join(f'<option value="{e(model["model_id"])}">{e(model["model"])}</option>'
                      for model in text_models if records[model["model_id"]])
    native_options = "".join(f'<option value="{e(model["model_id"])}">{e(model["model"])}</option>'
                             for model in models if records[model["model_id"]] and
                             (model.get("pricing_basis") or {}).get("meter") not in {None, "tokens"})
    specialist = f'''<form class="qwen-workload qwen-specialist" data-specialist hidden>
      <h3>Specialist workload costs</h3>
      <p>Estimate one approved billing dimension, such as generated images or billed audio duration.</p>
      <div class="qwen-fields">
        <label>Specialist model<select name="model">{native_options}</select></label>
        <label>Endpoint and scope<select name="region"></select></label>
        <label>Billable dimension<select name="dimension"></select></label>
        <label>Rate date<select name="dateMode"><option value="current">Current eligible rates</option><option value="recorded">Recorded observation</option></select></label>
        <label>Monthly units <span data-specialist-unit></span><input name="units" type="number" min="0" step="any" value="100" required></label>
      </div>
      <button type="submit" class="qwen-button qwen-primary">Estimate specialist cost</button>
      <p data-specialist-status role="status"></p>
      <p data-specialist-source></p>
    </form>''' if native_options else ""
    return f'''<section id="cost-lab" class="qwen-section">
      <h2>Qwen API Workload Cost Lab</h2>
      <p>Price a single request shape at your monthly volume. Run separate estimates for short and long requests when their input lengths cross a tier boundary. Estimates describe the listed usage charges.</p>
      <p data-lab-fallback>Enable JavaScript to estimate costs. The <a href="#pricing">recorded rate table</a> is available above.</p>
      <div class="qwen-lab" data-qwen-lab hidden>
        <form class="qwen-workload" data-workload>
          <div class="qwen-fields">
            <label>Primary model<select name="model">{options}</select></label>
            <label>Compare with<select name="compare"><option value="">None</option>{options}</select></label>
            <label>Endpoint and scope<select name="region"></select></label>
            <label>Billing mode<select name="mode"></select></label>
            <label>Rate date<select name="dateMode"><option value="current">Current eligible rates</option><option value="recorded">Recorded observation</option></select></label>
            <label>Monthly requests<input name="requests" type="number" min="0" step="1" value="10000" required></label>
            <label>Input tokens per request<input name="input" type="number" min="0" step="1" value="4000" required aria-describedby="cache-help"></label>
            <label>Output tokens per request<input name="output" type="number" min="0" step="1" value="800" required></label>
            <label>Cache-hit tokens per request<input name="cached" type="number" min="0" step="1" value="0" required aria-describedby="cache-help"></label>
            <label data-write hidden>Cache-write tokens per request<input name="cacheWrite" type="number" min="0" step="1" value="0" required aria-describedby="cache-help"></label>
            <label data-write-kind hidden>Cache-write dimension<select name="cacheWriteKind"></select></label>
            <label>Monthly budget <span data-currency></span><input name="budget" type="number" min="0" step="0.01" placeholder="Optional"></label>
          </div>
          <p id="cache-help">Input is the total prompt length, including any cache hits or writes. Output includes billable thinking tokens where applicable.</p>
          <div class="qwen-actions">
            <button type="submit" class="qwen-button qwen-primary">Estimate cost</button>
            <button type="button" class="qwen-button" data-worked-example>Load recorded example</button>
          </div>
        </form>
        <div class="qwen-results">
          <h3>Workload estimate</h3>
          <p role="status" data-quote-status></p>
          <div data-quote-results></div>
          <button type="button" class="qwen-button" data-copy-summary hidden>Copy workload summary</button>
        </div>
      </div>
{specialist}
      <form class="qwen-workload qwen-specialist" data-regional-observation-lab hidden>
      <h3>Regional and specialist list-price estimate</h3>
      <p>Estimate from the dated provider observations above. These estimates are separate from approved catalog contracts. No effective start date, discounts, quota, tax or invoice rounding is inferred.</p>
      <div class="qwen-fields">
        <label>Observed model<select name="model"></select></label>
        <label>Observed region and scope<select name="endpoint"></select></label>
        <label>Observation mode<select name="freshness"><option value="recorded">Recorded list rate</option><option value="current">Within review window</option></select></label>
      </div>
      <div class="qwen-fields" data-observed-tokens>
        <label>Monthly requests<input name="requests" type="number" min="0" step="1" value="10000" required></label>
        <label>Total billable input tokens per request<input name="input" type="number" min="1" step="1" value="4000" required></label>
        <label>Billable output tokens per request (including thinking)<input name="output" type="number" min="0" step="1" value="800" required></label>
        <label>Cache billing mode<select name="cacheMode"><option value="none">Uncached</option><option value="implicit">Implicit cache</option><option value="explicit">Explicit cache</option></select></label>
        <label>Cache read tokens per request<input name="read" type="number" min="0" step="1" value="0" required></label>
        <label>Explicit cache creation tokens per request<input name="write" type="number" min="0" step="1" value="0" required></label>
      </div>
      <div class="qwen-fields" data-observed-native hidden>
        <label>Monthly billed units <span data-observed-unit></span><input name="units" type="number" min="0" step="1" value="100" required></label>
      </div>
      <p data-observed-help></p>
      <button type="submit" class="qwen-button qwen-primary">Estimate observed cost</button>
      <p role="status" data-observed-result></p>
      <p data-observed-source></p>
    </form>
      <p class="qwen-note">Compare the flat and tiered rates using the recorded example. Daily cost divides the monthly estimate by 30. Annual cost assumes 12 months at the same usage and rates. These estimates are independent of Alibaba’s quotes, taxes, quota and discounts.</p>
    </section>'''


def render_token_plan(section, plan, as_of):
    observed = plan["reviewed_at"]
    interval = plan["review_interval_days"]
    currency = plan["currency"]
    rates = []
    for edition in plan["editions"]:
        for tier in edition["tiers"]:
            basis = " per seat" if edition["basis"] == "seat" else ""
            rates.append(f'<tr><th scope="row">{e(edition["name"])}</th><td>{e(tier["name"])}</td>'
                         f'<td>{currency} {tier["monthly_price"]:,}{basis}</td>'
                         f'<td>{tier["monthly_credits"]:,}{basis}</td><td>{link(edition["source"], "Edition terms")}</td></tr>')
    badge = (f'<p>List terms observed {date_label(observed)} · '
             f'<span data-rate-check="{observed}" data-interval="{interval}">{review_status(observed, interval, as_of)}</span>. '
             'Confirm applicable prices and eligibility in the subscription console.</p>')
    terms = badge + table("Token Plan monthly list terms", ("Edition", "Tier", "Monthly price", "Monthly Credits", "Source"),
                          "".join(rates), "qwen-plan-table")
    example = plan["credit_example"]
    dimensions = " · ".join(f'{row["label"]}: {row["tokens"]:,} tokens for {row["credits"]} Credits'
                            for row in example["dimensions"])
    evidence = (f'<p>Alibaba’s {e(example["edition"])} example for <code>{e(example["model"])}</code> uses '
                f'{e(dimensions)}. Use your console’s measured consumption to assess your workload. '
                f'{link(example["source"], "Provider billing example")}</p>')
    return (section.replace("<!-- TOKEN_PLAN_TERMS -->", terms)
            .replace("<!-- TOKEN_PLAN_REGION -->", e(plan["region"]))
            .replace("<!-- TOKEN_PLAN_EXAMPLE -->", evidence))


def explorer_filter(key, label, options=None):
    if options:
        choices = "".join(f'<option value="{e(value)}">{e(name)}</option>' for value, name in options)
        control = f'<select name="{key}"><option value="">All</option>{choices}</select>'
    else:
        control = f'<select name="{key}"><option value="">All</option></select>'
    return f"<label>{label}{control}</label>"


def render(models, *, currency, base, head, header, footer, history, evaluations, comparisons, signals, is_approved):
    canonical = base + ROUTE
    reference = json.loads((CONTENT / "alibaba-cloud-evidence.json").read_text(encoding="utf-8"))
    references = reference["models"]
    reviewed = reference["reviewed_at"]
    as_of = datetime.now(timezone.utc).date()
    plan = json.loads((CONTENT / "alibaba-cloud-token-plan.json").read_text(encoding="utf-8"))
    editorial = (CONTENT / "alibaba-cloud.html").read_text(encoding="utf-8")
    sections = {section.split('"', 1)[0]: '<section id="' + section
                for section in editorial.split('<section id="')[1:]}
    records = {model["model_id"]: rate_rows(model, references.get(model["model_id"], {})) for model in models}
    rows = "".join(model_row(model, references.get(model["model_id"], {}), records[model["model_id"]]) for model in models)
    verified = max((value for model in models if (value := (model.get("provenance") or {}).get("verified_at"))), default=None)
    payload = json.dumps({"currency": currency, "models": models, "reference": references}, ensure_ascii=False,
                         separators=(",", ":")).replace("<", "\\u003c")
    observed_payload = json.dumps(json.loads((CONTENT / "alibaba-cloud-rate-observations.json").read_text(encoding="utf-8")), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": canonical + "#page", "url": canonical,
         "name": TITLE, "description": DESCRIPTION, "about": {"@type": "Organization", "name": "Alibaba Cloud",
         "url": "https://www.alibabacloud.com/"}, "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
         "isPartOf": {"@id": base + "/#website"}, "inLanguage": "en",
         "mainEntity": {"@id": canonical + "#model-list"}, "breadcrumb": {"@id": canonical + "#breadcrumbs"}},
        {"@type": "ItemList", "@id": canonical + "#model-list", "name": "Qwen models tracked by SXF / AI",
         "numberOfItems": len(models), "itemListElement": [
             {"@type": "ListItem", "position": i, "name": model["model"], "url": base + model["sxf_url"]}
             for i, model in enumerate(models, 1)
         ]},
        {"@type": "BreadcrumbList", "@id": canonical + "#breadcrumbs", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate((("SXF", base + "/"), ("Providers", base + "/providers/"),
                                             ("Alibaba Cloud", canonical)), 1)
        ]},
    ]}
    asset_dir = CONTENT.parents[1] / ROUTE.strip("/")
    versions = {name: sha256((asset_dir / name).read_bytes()).hexdigest()[:10]
                for name in ("reference.css", "explorer.js", "cost-lab.js")}
    assets = f'''<link rel="stylesheet" href="{ROUTE}reference.css?v={versions["reference.css"]}" />
      <script src="/assets/pricing-policy.js" defer></script>
      <script src="{ROUTE}explorer.js?v={versions["explorer.js"]}" defer></script>
      <script src="{ROUTE}cost-lab.js?v={versions["cost-lab.js"]}" defer></script>
      <script src="{ROUTE}regional-observation-lab.v1.js" defer></script>'''
    page_head = head(TITLE, DESCRIPTION, canonical, schema, intelligence_css=False)
    page_head = page_head.replace("\n      \n", "\n").replace("</head>", assets + "\n</head>", 1)
    with_rates = [model for model in models if model.get("pricing_status") == "official-paid"
                  and records[model["model_id"]]]
    rate_count = len(with_rates)
    weights_count = sum(has_weights(model, references.get(model["model_id"], {})) for model in models)
    active_count = sum((model.get("lifecycle") or {}).get("status") == "current" for model in models)
    pricing_dates = [row[4] for model in with_rates for row in records[model["model_id"]] if row[4]]
    changed = max([reviewed, plan["reviewed_at"]] +
                  [event["verified_at"] for event in history["events"]
                   if event.get("model_id") in records and event.get("verified_at")])
    conflicts = []
    for model in models:
        contract = (model.get("pricing") or {}).get("tiered") or {}
        ceilings = {band.get("max_input_tokens")
                    for group in contract.get("scopes", []) for band in group["tiers"]}
        for conflict in references.get(model["model_id"], {}).get("tier_ceiling_conflicts", []):
            if conflict["recorded"] in ceilings:
                conflicts.append(f'Alibaba’s current guide defines {conflict["documented"] // 1000}K as '
                                 f'{conflict["documented"]:,} tokens. The recorded {model["model"]} '
                                 f'band ends at {conflict["recorded"]:,}.')
    filter_controls = "".join(explorer_filter(key, label) for key, label in (
        ("family", "Family"), ("use", "Use case"), ("modality", "Modality"), ("access", "Access"),
        ("lifecycle", "Lifecycle"), ("price", "Pricing status"), ("scope", "Pricing scope"),
    ))
    filter_controls += explorer_filter("context", "Minimum context", [
        ("128000", "128,000 tokens"), ("256000", "256,000 tokens"), ("1000000", "1 million tokens"),
    ])
    return f'''<!doctype html><html lang="en">{page_head}
    <body class="qwen-reference">
      <a class="qwen-skip" href="#qwen-main">Skip to content</a>{header("models", brand_aria_label=None)}
      <main id="qwen-main" class="shell qwen-main" tabindex="-1">
        <section class="qwen-hero">
          <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span aria-hidden="true">/</span><a href="/providers/">Providers</a><span aria-hidden="true">/</span><span aria-current="page">Alibaba Cloud</span></nav>
          <p class="eyebrow">Independent provider reference</p>
          <h1>Alibaba Cloud Qwen Models &amp; API Pricing</h1>
          <p>Qwen is Alibaba’s AI model family. Find the right model for coding, reasoning or multimodal work, check Model Studio regions and estimate API costs. The hub also covers Qwen Cloud, Token Plan and downloadable weights.</p>
          <div class="qwen-actions"><a class="qwen-button qwen-primary" href="#explorer">Compare models</a><a class="qwen-button" href="#cost-lab">Estimate API costs</a></div>
          <dl class="qwen-stats"><div><dt>Tracked models</dt><dd data-coverage="tracked">{len(models)}</dd></div>
            <div><dt>Models with approved rate records</dt><dd data-coverage="priced">{rate_count}</dd></div>
            <div><dt>Models with downloadable weights</dt><dd data-coverage="weights">{weights_count}</dd></div></dl>
          <p class="qwen-updated">Reference updated {date_label(changed)} · <a href="#pricing-coverage">See pricing coverage</a></p>
        </section>
        <nav class="qwen-nav" aria-label="On this page">{"".join(f'<a href="#{key}">{label}</a>' for key, label in SECTIONS)}</nav>
        {sections["ecosystem"]}
        <section id="explorer" class="qwen-section" data-qwen-explorer>
          <h2>Qwen Model Explorer</h2>
          <p>Find exact API IDs, hosted specs and licensing evidence for the models SXF tracks. See the <a href="https://www.alibabacloud.com/help/en/model-studio/models">official directory</a> for Alibaba’s wider portfolio.</p>
          <details class="qwen-filter-panel" data-filter-panel open hidden>
            <summary>Filter and sort models</summary>
          <form class="qwen-filters" data-filters hidden aria-label="Filter Qwen models">
            <label class="qwen-search">Name or API ID<input type="search" name="query" placeholder="Search models"></label>
            {filter_controls}
            <label>Sort models<select name="sort"><option value="">Catalog order</option><option value="name">Name A–Z</option><option value="context">Largest context</option><option value="verified">Newest verification</option></select></label>
            <button type="reset" class="qwen-button">Reset filters</button>
          </form></details>
          <p class="qwen-count" role="status" data-filter-count>{len(models)} tracked models</p>
          <p class="qwen-scroll-hint">Scroll the table to see all model specifications and sources.</p>
          <p data-filter-empty hidden>No models match these filters. Reset the filters to see the full catalog.</p>
          {table("Approved Qwen model records", ("Model", "Token limits", "Modalities", "Capabilities", "Access and license", "API pricing", "Verification"), rows, "qwen-model-table", "data-model-table")}
          <p><a href="/models/">Explore all AI models</a> · <a href="/models/pricing/">Compare API pricing across providers</a></p>
        </section>
        {render_selection(models, comparisons)}
        <section id="pricing" class="qwen-section">
          <h2>Alibaba Cloud Qwen API pricing</h2>
          <p>Model Studio prices can vary by endpoint, deployment scope and request length. A tier applies to the whole request. Use input and output rates from the same billing contract. <a href="https://www.alibabacloud.com/help/en/model-studio/model-pricing">Official Model Studio pricing</a></p>
          <p class="qwen-note">The table preserves recorded dates and tiers. {e(" ".join(conflicts))} The recorded example reproduces the catalog contract for comparison. Current estimates suppress stale or conflicting rates.</p>
          <dl id="pricing-coverage" class="qwen-coverage">
            <div><dt>Catalog lifecycle marked current</dt><dd data-coverage="active">{active_count}</dd></div>
            <div><dt>Newest model verification</dt><dd>{date_label(verified)}</dd></div>
            <div><dt>Newest approved rate observation</dt><dd>{date_label(max(pricing_dates, default=None))}</dd></div>
            <div hidden><dt>Models with a valid current Cost Lab estimate</dt><dd data-current-coverage></dd></div>
            <div hidden><dt>Models with overdue rate verification</dt><dd data-overdue-coverage></dd></div>
          </dl>
          {render_rates(models, records, references, currency, as_of)}
          {render_source_observations(models)}
{('<p>† The stored base rate may have a long-context adjustment. See the rate source and applicable tier in the lab.</p>' if any((model.get("pricing") or {}).get("long_context") for model in models) else '')}
        </section>
        {render_lab(models, records)}
        {render_token_plan(sections["token-plan"], plan, as_of)}{sections["quickstart"]}{sections["deployment"]}
        {render_evaluations(models, evaluations)}
        {render_changes(models, history, signals, is_approved)}
        <p class="qwen-note qwen-review">Provider documentation reviewed {date_label(reviewed)}. See each row for its approved catalog verification date.</p>
        {sections["method"]}{sections["faq"]}
      </main>{footer(contact_aria_label=None, brand_aria_label=None)}<script type="application/json" id="qwen-catalog">{payload}</script><script type="application/json" id="qwen-observed-rates">{observed_payload}</script>
    </body></html>'''
