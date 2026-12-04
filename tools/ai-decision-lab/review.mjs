import {evaluationPlan, measured} from "./evidence.mjs";
import {presets, priorities} from "./scenario.mjs";
import {single, compute, vramFinder} from "./economics.mjs";
import {contractNotes, deploymentLabels, modelLabel} from "./requirements.mjs";
import {componentLabel, costTable, routingAlternatives, summaryRows} from "./workflows.mjs";
import {h, btn, p, title, section, details, fields, box, select, input, field, numeric, table, bars, usd, num, percent, link, notice} from "./dom.mjs";

export function deployment(ctx) {
  const {s, localCatalog, result, catalog, update, replace} = ctx;
  const setting = s.local;
  const local = result.local;
  const set = key => value => update({local: {...setting, [key]: value}});
  const quantity = (key, label, max = 1e9, step = "any") => numeric("local-" + key, label, setting[key], set(key), max, step);
  const api = ctx.found.eligible.find(row => row.quote?.ok);
  const baseline = api ? compute(single(s, api.model.model_id), catalog, ctx.today, localCatalog, ctx.found.eligible) : null;
  const cloudPerRequest = api?.quote?.total;
  const breakEven = local.costsDefined && cloudPerRequest > 0 ? local.monthly / cloudPerRequest : null;
  return [title("Cloud and local deployment", "Screen source-linked artifacts for memory fit, then estimate the economics of a local hardware pool."),
    localCatalog === null ? p(ctx.localError || "Loading the Local LLM VRAM Finder catalog…") : null,
    fields(
      select("local-artifact", "Quantized artifact", [["", "Choose artifact"], ...(localCatalog || []).map(item => [
        item.id, item.name + " · " + (item.quantization || item.tag || item.format) + " · " + num(item.sizeGb) + " GB"
      ])], setting.artifact, set("artifact")),
      quantity("vram", "GPU memory budget (decimal GB)", 256),
      select("local-context", "Screening context", Object.keys(vramFinder.ALLOWANCES).map(n => [n, num(Number(n)) + " tokens"]),
        String(setting.context), value => set("context")(Number(value))),
      select("local-workload", "Runtime workload", [["chat", "Text"], ["coding", "Coding"], ["vision", "Vision"]], setting.workload, set("workload"))),
    local.memory ? box(h("h3", {}, local.compatible ? "Fits the configured memory screen" : "Outside the configured memory screen"),
      p(num(local.artifact.sizeGb) + " GB artifact + " + num(local.memory.allowance) + " GB planning allowance = " + num(local.memory.total) + " GB."),
      p("Measure runtime, KV cache, throughput and GPU memory at the selected context and " + s.concurrency + " concurrent requests."),
      link("Artifact source ↗", local.artifact.sourceUrl), p("Source checked " + local.artifact.checkedAt + ". Quantization: " + (local.artifact.quantization || "publisher tag or undisclosed") + "."))
      : notice("Select a sourced artifact and a workload it lists for a memory estimate."),
    section("Local cost assumptions", "A month uses 730 hours. Hardware is amortized across the entered term."),
    fields(
      quantity("acquisition", "Hardware acquisition (USD)"), quantity("months", "Hardware amortization months", 120, 1),
      quantity("idleWatts", "Idle system power (W)", 100000), quantity("activeWatts", "Active system power (W)", 100000),
      quantity("powerPrice", "Electricity (USD/kWh)"),
      numeric("local-utilization", "Active utilization (%)", setting.utilization * 100, value => set("utilization")(value / 100), 100, "any"),
      quantity("hosting", "Monthly hosting (USD)"), quantity("maintenance", "Monthly maintenance (USD)"),
      quantity("operations", "Monthly operations (USD)")),
    section("Cloud versus local"),
    table("Deployment costs", ["Deployment", "Monthly", "Assumptions"], [
      ["Managed API", usd(baseline?.total?.monthly), api ? modelLabel(api.model) : "No eligible quote at current settings"],
      ["Local hardware pool", usd(local.costsDefined ? local.monthly : null), "Amortization " + usd(local.hardware) + " · electricity " + usd(local.energy)],
      ["Current workflow", usd(result.total?.monthly), "Includes explicit local and API components when configured"]
    ]),
    p("Variable API versus local fixed-cost break-even: " + (breakEven === null ? "unavailable" : num(Math.ceil(breakEven)) + " requests/month") +
      ". Required throughput during active hours: " + num(local.requiredRequestsPerSecond) + " requests/second. Verify it by measurement."),
    btn("Use local deployment in workflow", () => { replace(single(s, "", "local")); ctx.navigate("architecture"); },
      {disabled: !local.compatible || !local.costsDefined}), " ",
    link("Open Local LLM VRAM Finder ↗", "/tools/local-llm-vram-finder/")];
}

function modelEvidence(item) {
  const row = item.row;
  const settings = Object.entries(row.model_configuration || {}).map(([key, value]) => key.replaceAll("_", " ") + ": " + (value ?? "undocumented")).join(" · ");
  return [
    item.benchmark.name + " · " + item.benchmark.version,
    row.evidence_type === "independent" ? "Independent" : "Provider-reported",
    row.observed_at,
    [settings || "Configuration unavailable", h("small", {}, item.current ? "Current registered observation" : "Historical or unavailable source"),
      item.relevant ? h("small", {}, item.relevant) : null],
    [item.sourceAvailable ? link("Observation", row.source_url) : "Source unavailable", " ", link("Methodology", item.benchmark.methodology_url)]
  ];
}

function analysisModelIds(ctx) {
  return new Set([...ctx.found.eligible.slice(0, 5).map(row => row.model.model_id),
    ...(ctx.result.scenario?.nodes || ctx.s.nodes).map(node => node.modelId).filter(Boolean)]);
}

export function evidence(ctx) {
  const {s, update, evidenceData, found, result} = ctx;
  const selected = analysisModelIds(ctx);
  const listed = found.rows.filter(row => selected.has(row.model.model_id));
  const tests = evaluationPlan(s);
  const values = s.measurements;
  const stats = measured(s);
  const set = key => value => update({measurements: {...values, [key]: value}});
  return [title("Evidence and validation", "Inspect what the catalog can support and record what your project tests actually measure."),
    !evidenceData ? p(ctx.evidenceError || "Loading SXF’s evaluation registry…") : null,
    p("Observations stay tied to their benchmark version, evaluator, tool settings, reasoning effort and fallback settings. Compare scores only under matching protocols."),
    listed.map(row => {
      const relevant = row.evidence.filter(item => item.current && item.relevant && item.row.evidence_type === "independent").length;
      return details("evidence-" + row.model.model_id, modelLabel(row.model),
        p(relevant ? relevant + " current relevant independent observations." : "No current relevant independent measurements in the registry."),
        row.evidence.length ? table("Observations for " + row.model.model, ["Benchmark", "Evidence type", "Observed", "Configuration", "Sources"],
          row.evidence.map(modelEvidence)) : p("No registered observations."),
        p("Catalog lifecycle: " + row.contract.status + "."),
        contractNotes(row).length ? h("ul", {class: "stat-list"}, contractNotes(row)) : null);
    }),
    section("Project evaluation plan"),
    h("ol", {class: "stat-list"}, tests.map(item => h("li", {}, item))),
    section("Your measured results", "Saved locally only when you save the scenario."),
    fields(
      numeric("measured-tested", "Tasks tested", values.tested, set("tested"), 1e6),
      numeric("measured-completed", "Tasks completed", values.completed, set("completed"), 1e6),
      numeric("measured-accepted", "Tasks accepted", values.accepted, set("accepted"), 1e6),
      numeric("measured-latency", "Measured p95 latency (seconds)", values.latency, set("latency"), 86400, "any"),
      numeric("measured-input", "Mean input tokens per call", values.input, set("input"), 1e7),
      numeric("measured-output", "Mean output tokens per call", values.output, set("output"), 1e7),
      numeric("measured-cost", "Measured sample cost (USD)", values.cost, set("cost"), 1e9, "any"),
      field("Evaluation notes", h("textarea", {id: "measured-notes", maxlength: 1000, onchange: e => set("notes")(e.currentTarget.value.replace(/[\u0000-\u001f\u007f]/g, " "))}, values.notes))),
    p("Measured completion " + percent(stats.completion) + " · acceptance after completion " + percent(stats.acceptance) +
      " · sample cost per accepted outcome " + usd(stats.outcomeCost) + "."),
    btn("Use measured outcome rates in scenario", () => update({
      economics: {...s.economics, completion: stats.completion, acceptance: stats.acceptance}
    }), {disabled: stats.completion === null || stats.acceptance === null}), " ",
    link("Open SXF evaluation explorer ↗", "/evaluations/explorer/"),
    result.overBudget ? notice("The current estimated workflow is over budget.") : null];
}

export function reportRows(ctx) {
  const {s, result, catalog, found} = ctx;
  const {workload: w, economics: e} = s;
  return {
    requirements: [
      ["Scenario", s.name], ["Project", presets[s.project].label], ["Priority", priorities[s.priority]],
      ["Volume", s.requests], ["Monthly budget (USD)", s.budget], ["Deployment", deploymentLabels[s.deployment]],
      ["Providers", s.providers.join(", ") || "All"], ["Required capabilities", s.required.join(", ")],
      ["Input modalities", s.inputMedia.join(", ")], ["Output modalities", s.outputMedia.join(", ")],
      ["Minimum context", s.context], ["Minimum maximum output", s.maxOutput], ["Concurrent requests", s.concurrency],
      ["Billing date (UTC)", w.date], ["Service tier", w.tier], ["Billing scope", w.scope || "Catalog default"],
      ["Billing region", w.region || "Catalog default"], ["Uncached tokens per invocation", w.input],
      ["Cached tokens per invocation", w.cached], ["Cache-write tokens per invocation", w.cacheWrite],
      ["Cache-write charge", w.cacheKind], ["Output tokens per invocation", w.output],
      ["Native billed units", w.units], ["Native billing dimension", w.dimension || "Catalog default"],
      ["Price multiplier", s.priceFactor], ["Completed fraction", e.completion], ["Accepted of completed fraction", e.acceptance],
      ["Projected value per accepted outcome (USD)", e.value]
    ],
    costs: summaryRows(s, result),
    components: (result.graph?.rows || []).filter(row => row.id !== "source").map(row => [
      componentLabel(row.node), catalog.byId.get(row.node.modelId)?.model_id, row.calls, row.monthly,
      row.api.label || row.api.message, row.api.sourceUrl, row.api.checked]),
    connections: (result.scenario?.edges || s.edges).map(edge => [edge.from, edge.to, edge.kind, edge.share]),
    candidates: found.rows.map(row => [row.model.model_id, row.model.provider,
      row.excluded.length ? "Excluded" : row.uncertain.length ? "Insufficient evidence" : "Eligible",
      [...row.excluded, ...row.uncertain, ...row.warnings].join("; "), row.monthly, row.quote?.sourceUrl,
      row.model.provenance?.evidence?.model_identity]),
    alternatives: routingAlternatives(ctx).list.map(item => [item.name, item.result.total?.monthly, item.result.total?.annual, item.reason]),
    evidence: found.rows.filter(row => analysisModelIds(ctx).has(row.model.model_id)).flatMap(row => row.evidence.map(item => ({
      model: row.model.model_id, observation: item.row.observation_id, benchmark: item.benchmark.benchmark_id,
      version: item.benchmark.version, configuration: item.row.model_configuration, measuredOn: item.row.observed_at,
      type: item.row.evidence_type, current: item.current, source: item.row.source_url
    }))),
    evaluations: evaluationPlan(s).map(item => [item])
  };
}

export function report(ctx) {
  const {s, result, catalog, found, lab} = ctx;
  const r = reportRows(ctx);
  const screen = value => value === null || value === undefined || value === "" ? "Unavailable or unspecified" : String(value);
  return [title("Decision report", s.name + " · Assumptions, economics, evidence and next validation steps.",
    h("div", {class: "lab-actions"},
      btn("Print / PDF", () => window.print(), {id: "print-report"}),
      btn("Export JSON", ctx.exportJson, {id: "export-json"}),
      btn("Report JSON", () => ctx.exportReport(r), {id: "export-report-json"}),
      btn("Export CSV", () => ctx.exportCsv(r), {id: "export-csv"}),
      btn("Print / PDF", () => window.print(), {id: "print-report"}),
      btn("Share link", ctx.openShare, {id: "share-report"}))),
    result.ok ? bars("Scenario totals", [["Monthly", result.total.monthly], ["Annual", result.total.annual], ["First year", result.total.firstYear]]) : notice(result.error),
    section("Requirements and assumptions"),
    table("Project requirements", ["Assumption", "Value"], r.requirements.map(([key, value]) => [key, screen(value)])),
    section("Workflow and economics"),
    costTable(result, catalog),
    r.connections.length ? table("Workflow connections", ["From", "To", "Condition", "Share"], r.connections.map(([a, b, c, d]) => [a, b, c, percent(d)])) : null,
    r.costs.length ? table("Project costs", ["Cost", "USD"], r.costs.map(([name, value]) => [name, usd(value)])) : null,
    result.ok ? p("Cost per request " + usd(result.total.perRequest) + " · cost per completed task " + usd(result.total.costPerCompleted) +
      " · cost per accepted outcome " + usd(result.total.costPerAccepted) + " · projected monthly value " + usd(result.total.monthlyValue) + ".") : null,
    section("Shortlist and source references"),
    found.eligible.slice(0, 5).map(row => box(h("h3", {}, modelLabel(row.model)),
      p("Catalog requirements met: " + [...s.required, ...s.inputMedia, ...s.outputMedia].join(", ")),
      p("Model lifecycle: " + row.contract.status + " · verified " + (row.model.provenance?.verified_at || "unavailable")),
      h("p", {}, link("Official model source", row.model.provenance?.evidence?.model_identity), " ", link("Official pricing", row.quote?.sourceUrl)),
      h("ul", {class: "stat-list"}, row.warnings.map(value => h("li", {}, value)), contractNotes(row),
        row.evidence.filter(item => item.current && item.relevant).slice(0, 5).map(item =>
          h("li", {}, link(item.benchmark.name, item.row.source_url), " · " + item.row.evidence_type + " · " + item.row.observed_at))),
      row.evidence.some(item => item.current && item.relevant && item.row.evidence_type === "independent") ? null :
        p("No current relevant independent evidence is registered."))),
    details("report-reasons", "Complete inclusion and exclusion log",
      table("Shortlist audit", ["Model", "Provider", "Decision", "Reasons"], r.candidates.map(item => item.slice(0, 4)))),
    section("Scenario comparison"),
    table("Scenario totals", ["Scenario", "Monthly", "Annual"], lab.scenarios.map((scenario, i) => {
      const current = i === lab.active;
      const monthly = current ? result.total : ctx.evaluate(scenario).total;
      return [current ? s.name : scenario.name, usd(monthly?.monthly), usd(monthly?.annual)];
    })),
    section("Alternative architectures"),
    r.alternatives.length ? table("Alternative estimates", ["Configuration", "Monthly", "Annual", "Trade-off"], r.alternatives.map(([name, monthly, annual, why]) =>
      [name, usd(monthly), usd(annual), why])) : p("Select a comparable token workload to estimate other routing scenarios."),
    section("Evaluation plan and gaps"),
    h("ol", {class: "stat-list"}, r.evaluations.map(([item]) => h("li", {}, item))),
    p("Treat workload sizes, failure rates, review, local runtime assumptions and projected business value as scenario inputs. Record measured results independently before production selection."),
    p("Measured sample: " + num(s.measurements.tested) + " tested, " + num(s.measurements.completed) + " completed, " + num(s.measurements.accepted) + " accepted."),
    s.measurements.notes ? p(s.measurements.notes) : null];
}
