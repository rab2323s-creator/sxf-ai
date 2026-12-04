import {evaluationPlan, measured} from "./evidence.mjs";
import {cleanDisplayText, presets, priorities} from "./scenario.mjs";
import {single, compute, nodeTypeFor, vramFinder} from "./economics.mjs";
import {equivalentComparison, localEstimate} from "./local.mjs";
import {contractNotes, deploymentLabels, modelLabel} from "./requirements.mjs";
import {componentLabel, costTable, routingAlternatives, summaryRows} from "./workflows.mjs";
import {h, btn, p, title, section, details, fields, box, select, input, field, numeric, table, usd, num, percent, link, notice, check} from "./dom.mjs";

export function deployment(ctx) {
  const {s, localCatalog, result, catalog, update} = ctx;
  const setting = s.local;
  const local = result.local;
  const set = key => value => update({local: {...setting, [key]: value}});
  const quantity = (key, label, max = 1e9, step = "any") => numeric("local-" + key, label, setting[key], set(key), max, step);
  const api = ctx.apiReference();
  const cloud = api ? compute(single({...s, deployment: "api"}, api.model.model_id, nodeTypeFor(api.model)), catalog, ctx.today, localCatalog, [api]) : null;
  const localDirect = localEstimate(single(s, "", "local"), localCatalog);
  const comparison = equivalentComparison(s, cloud, localDirect);
  const capacityLabel = local.capacityFits === null ? "Capacity unverified" : local.capacityFits ? "Measured pool capacity meets this volume" : "Measured pool capacity is insufficient";
  return [title("Cloud and local deployment", "Set an artifact and its measured capacity. Compare equivalent single-invocation deployments separately from your active graph."),
    localCatalog === null ? p(ctx.localError || "Loading the Local LLM VRAM Finder catalog…") : null,
    ctx.localError ? btn("Retry artifact catalog", () => ctx.retryData("local")) : null,
    fields(
      select("local-artifact", "Quantized artifact", [["", "Choose artifact"], ...(localCatalog || []).map(item => [
        item.id, item.name + " · " + (item.quantization || item.tag || item.format) + " · " + num(item.sizeGb) + " GB"
      ])], setting.artifact, set("artifact")),
      quantity("vram", "GPU memory per device (decimal GB)", 256),
      select("local-context", "Screening context", Object.keys(vramFinder.ALLOWANCES).map(n => [n, num(Number(n)) + " tokens"]),
        String(setting.context), value => set("context")(Number(value))),
      select("local-workload", "Runtime workload", [["chat", "Text"], ["coding", "Coding"], ["vision", "Vision"]], setting.workload, set("workload"))),
    local.memory ? box(h("h3", {}, local.memoryFits ? "Fits the configured memory screen" : "Outside the configured memory screen"),
      p(num(local.artifact.sizeGb) + " GB artifact + " + num(local.memory.allowance) + " GB planning allowance = " + num(local.memory.total) + " GB."),
      p("Context requirement " + num(local.requiredContext) + " tokens · " + (local.contextFits ? "fits" : "exceeds configured context") +
        ". Runtime workload " + (local.runtimeFits ? "listed for the artifact" : "unsupported or undocumented") +
        ". " + (local.modelFits ? "Check runtime compatibility on the intended device." : "The artifact does not document the model selected in the graph.")),
      link("Artifact source", local.artifact.sourceUrl), p("Source checked " + local.artifact.checkedAt + ". Quantization " + (local.artifact.quantization || "publisher tag or undisclosed") + "."))
      : notice("Select a sourced artifact and a workload it lists for a memory estimate."),
    section("Measured capacity", "Use an end-to-end capacity measurement per identical device at the configured workload, context and concurrency."),
    fields(
      numeric("local-throughput", "Measured invocations per second per device", local.measured, value =>
        update({local: {...setting, throughput: value, capacityKey: local.key}}), 1e6, "any", "Leave blank if unmeasured.", true, 0.000001),
      numeric("local-utilization", "Active time per device (%)", setting.utilization * 100, value => set("utilization")(value / 100), 100, "any"),
      numeric("local-devices", "Identical devices in the pool", setting.devices, set("devices"), 100000, 1, null, false, 1),
      input("local-runtime", "Device and runtime label", setting.runtime, set("runtime"), {maxlength: 160},
        "Optional. Use the same hardware and runtime as the measurement.")),
    box(h("h3", {}, capacityLabel), p(num(local.invocations) + " expected local invocations/month · " +
      num(local.requiredRate) + " required invocations/active second · " + num(local.requiredDevices) +
      " minimum devices if measured throughput scales linearly."),
      local.requiredDevices > 0 && local.requiredDevices <= 100000 && local.requiredDevices !== setting.devices ?
        btn("Set pool to " + num(local.requiredDevices) + " devices", () => set("devices")(local.requiredDevices)) : null),
    section("Local cost assumptions", "A month uses 730 hours. Acquisition, energy and device hosting scale per device. Shared expenses are charged once."),
    fields(
      quantity("acquisition", "Acquisition per device (USD)"), quantity("months", "Hardware amortization months", 120, 1),
      quantity("idleWatts", "Idle power per device (W)", 100000), quantity("activeWatts", "Active power per device (W)", 100000),
      quantity("powerPrice", "Electricity (USD/kWh)"), quantity("deviceHosting", "Device hosting per month (USD)"),
      quantity("hosting", "Shared hosting per month (USD)"), quantity("maintenance", "Shared maintenance per month (USD)"),
      quantity("operations", "Shared operations per month (USD)"),
      check("local-costsConfirmed", "Confirm these costs, including any explicit zeros", setting.costsConfirmed, set("costsConfirmed"))),
    section("Equivalent deployment costs", "One invocation per request in each alternative. Common infrastructure and review are charged to both."),
    table("Deployment costs", ["Monthly cost (USD)", "Managed API", "Local hardware pool"], [
      ["Inference", usd(comparison.cloudInference), "Included in device costs"],
      ["Device amortization", "—", usd(localDirect.costsDefined ? localDirect.hardware : null)],
      ["Device electricity", "—", usd(localDirect.costsDefined ? localDirect.energy : null)],
      ["Device hosting and shared pool expenses", "—", usd(localDirect.costsDefined ? localDirect.monthly - localDirect.hardware - localDirect.energy : null)],
      ["Common infrastructure and operations", usd(comparison.sharedFixed), usd(comparison.sharedFixed)],
      ["Project-wide review", usd(comparison.review), usd(comparison.review)],
      ["All-in recurring", usd(comparison.cloudTotal), usd(comparison.localTotal)],
      ["Illustrative pool only", "—", usd(localDirect.costsDefined ? localDirect.monthly : null)],
      ["One-time implementation", usd(comparison.build), usd(comparison.build)]
    ]),
    p(api ? "API reference " + modelLabel(api.model) + "." : "Select or confirm an eligible API reference under Requirements."),
    s.budget !== null ? p("Monthly budget " + usd(s.budget) + (comparison.localTotal !== null ?
      " · local total " + (comparison.localTotal <= s.budget ? "within budget" : "over budget") : " · local financial feasibility unverified") + ".") : null,
    p(comparison.breakEven === null ? "Break-even unavailable without comparable quotes, confirmed costs and sufficient measured capacity." :
      "Break-even within the configured pool capacity at " + num(comparison.breakEven) + " requests/month, at unchanged utilization and rates."),
    p("Active workflow recurring estimate " + usd(result.total?.monthly) + (result.noCapacity ? " · illustrative local capacity." : ".")),
    btn("Use local deployment in workflow", () => {
      if (ctx.replaceWorkflow(single(s, "", "local"))) ctx.navigate("architecture");
    }, {disabled: !localDirect.compatible || !localDirect.costsDefined}), " ",
    link("Open Local LLM VRAM Finder", "/tools/local-llm-vram-finder/")];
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
    ctx.evidenceError ? btn("Retry evaluation registry", () => ctx.retryData("evidence")) : null,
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
      numeric("measured-tested", "Tasks tested", values.tested, set("tested"), 1e6, 1, null, true),
      numeric("measured-completed", "Tasks completed", values.completed, set("completed"), 1e6, 1, null, true),
      numeric("measured-accepted", "Tasks accepted", values.accepted, set("accepted"), 1e6, 1, null, true),
      numeric("measured-latency", "Measured p95 latency (seconds)", values.latency, set("latency"), 86400, "any", null, true),
      numeric("measured-input", "Mean input tokens per call", values.input, set("input"), 1e7, 1, null, true),
      numeric("measured-output", "Mean output tokens per call", values.output, set("output"), 1e7, 1, null, true),
      numeric("measured-cost", "Measured sample cost (USD)", values.cost, set("cost"), 1e9, "any", null, true),
      field("Evaluation notes", h("textarea", {id: "measured-notes", maxlength: 1000, onchange: e => set("notes")(cleanDisplayText(e.currentTarget.value.replace(/[\u0000-\u001f\u007f]/g, " ")))}, values.notes))),
    p("Measured completion " + percent(stats.completion) + " · acceptance after completion " + percent(stats.acceptance) +
      " · sample cost per accepted outcome " + usd(stats.outcomeCost) + "."),
    btn("Use measured outcome rates in scenario", () => update({
      economics: {...s.economics, completion: stats.completion, acceptance: stats.acceptance}
    }), {disabled: stats.completion === null || stats.acceptance === null}), " ",
    link("Open SXF evaluation explorer", "/evaluations/explorer/"),
    result.overBudget ? notice("The current estimated workflow is over budget.") : null];
}

export function reportRows(ctx) {
  const {s, result, catalog, found} = ctx;
  const {workload: w, economics: e} = s;
  const {total} = result;
  const activeStages = result.graph?.rows.filter(row => row.id !== "source" && row.calls > 0) || [];
  const workflow = activeStages.map(row => catalog.byId.get(row.node.modelId)?.model || componentLabel(row.node));
  const budgetStatus = s.budget === null ? "No cap set" : !total ? "Quote unavailable" :
    result.noCapacity ? "Illustrative until local capacity is verified" : result.overBudget ? "Over budget" : "Within budget";
  return {
    overview: [
      ["Active workflow", workflow.join(" · ") || null], ["Budget status", budgetStatus],
      ["Monthly cost (USD)", total?.monthly], ["Annual recurring (USD)", total?.annual], ["First-year cost (USD)", total?.firstYear],
      ["Cost per completed task (USD)", total?.costPerCompleted], ["Cost per accepted outcome (USD)", total?.costPerAccepted],
      ["First-year ROI (%)", total?.roi], ["Simple payback (months)", total?.payback],
      ["First-year break-even (requests per month)", total?.breakEvenRequests == null ? null : Math.ceil(total.breakEvenRequests)]
    ],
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
      ["Price multiplier", s.priceFactor], ["Review cost scope", e.reviewLayers],
      ["Workflow review labor (USD/month)", result.graphReview], ["Project-wide review labor (USD/month)", result.review],
      ["Modeled single-stage completion", result.modeledCompletion], ["Explicit completed fraction", e.completion],
      ["Local invocations", result.hasLocal ? result.local.invocations : null],
      ["Local capacity and costs confirmed", result.hasLocal ? String(result.local.feasible) : null], ["Accepted of completed fraction", e.acceptance],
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
  const metric = (label, value) => {
    if (value == null) return "Unavailable";
    if (label.endsWith("(USD)")) return usd(value);
    if (label.endsWith("(%)")) return num(value) + "%";
    return typeof value === "number" ? num(value) : value;
  };
  const screen = value => value === null || value === undefined || value === "" ? "Unavailable or unspecified" : String(value);
  return [title("Decision report", s.name + " · Assumptions, economics, evidence and next validation steps.",
    h("div", {class: "lab-actions"},
      btn("Print / PDF", () => window.print(), {id: "print-report"}),
      btn("Export JSON", ctx.exportJson, {id: "export-json"}),
      btn("Report JSON", () => ctx.exportReport(r), {id: "export-report-json"}),
      btn("Export CSV", () => ctx.exportCsv(r), {id: "export-csv"}),
      btn("Share link", ctx.openShare, {id: "share-report"}))),
    result.noCapacity ? notice("Local spending is illustrative. Confirm measured capacity and expenses before comparing savings.") : null,
    result.ok ? null : notice(result.error || "Configure an architecture with a complete quote to estimate project costs."),
    section("Executive summary"),
    h("div", {class: "report-overview"}, table("Project economics at a glance", ["Decision factor", "Estimate or status"],
      r.overview.map(([label, value]) => [label, metric(label, value)]))),
    section("Requirements and assumptions"),
    table("Project requirements", ["Assumption", "Value"], r.requirements.map(([key, value]) => [key, screen(value)])),
    section("Workflow and economics"),
    costTable(result, catalog),
    r.connections.length ? table("Workflow connections", ["From", "To", "Condition", "Share"], r.connections.map(([a, b, c, d]) => [a, b, c, percent(d)])) : null,
    r.costs.length ? table("Project costs", ["Cost", "USD"], r.costs.map(([name, value]) => [name, usd(value)])) : null,
    result.ok ? p("Cost per request " + usd(result.total.perRequest) + " · projected monthly value " + usd(result.total.monthlyValue) + ".") : null,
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
