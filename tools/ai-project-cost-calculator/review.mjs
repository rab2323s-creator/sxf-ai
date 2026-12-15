import {targetReportRows, targetSummary, diffReportRows, diffSummary, outcomeReportRows, outcomeSummary} from "./intelligence.mjs";
import {evaluationPlan} from "./evidence.mjs";
import {sampleApplicability} from "./measurements.mjs";
import {cleanDisplayText, presets, priorities, edgeKinds, emptyMeasurements} from "./scenario.mjs";
import {single, compute, vramFinder, workloadForNode} from "./economics.mjs";
import {equivalentComparison, localCapacityEvidence, localEstimate} from "./local.mjs";
import {contractNotes, deploymentLabels, modelLabel, modelOptions} from "./requirements.mjs";
import {componentLabel, costTable, routingOptions, summaryRows} from "./workflows.mjs";
import {h, btn, p, title, section, details, fields, box, select, input, field, numeric, table, usd, num, percent, link, notice, check} from "./dom.mjs";

export function deployment(ctx) {
  const {s, localCatalog, result, catalog, update} = ctx;
  const setting = s.local;
  const local = result.local;
  const set = key => value => update({local: {...setting, [key]: value}});
  const quantity = (key, label, max = 1e9, step = "any", min = 0) =>
    numeric("local-" + key, label, setting[key], set(key), max, step, null, false, min);
  const api = ctx.apiReference();
  const cloud = api.scenario ? compute(api.scenario, catalog, ctx.today, localCatalog, []) : null;
  const apiWorkload = api.model ? workloadForNode(api.scenario, api.scenario.nodes[1], api.model) : null;
  const localDirect = localEstimate(single(s, "", "local"), localCatalog);
  const comparison = equivalentComparison(s, cloud, localDirect);
  const measurement = local.measurement;
  const showSetting = (label, value) => {
    if (label === "Artifact") return localCatalog?.find(item => item.id === value)?.name || (value ? "Previously selected artifact" : "Unspecified");
    if (label === "Project workflow") return presets[value]?.label || "Unspecified";
    if (label === "Runtime workload") return {chat: "Text", coding: "Coding", vision: "Vision"}[value] || "Unspecified";
    return Array.isArray(value) ? value.join(", ") || "None" : String(value ?? "Unspecified") || "Unspecified";
  };
  const capacity = localCapacityEvidence(local);
  return [title("Cloud and local deployment", "Set an artifact and enter your throughput. Compare equivalent single-invocation deployments separately from your active graph."),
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
      link("Artifact metadata source", local.artifact.sourceUrl), p("Artifact source checked " + local.artifact.checkedAt + ". Quantization " + (local.artifact.quantization || "publisher tag or undisclosed") + "."))
      : notice("Select a sourced artifact and a workload it lists for a memory estimate."),
    section("Local throughput", "Enter a per-device assumption or use an end-to-end measurement for the configured workload, context and concurrency. The calculator records both as user-entered throughput."),
    fields(
      numeric("local-throughput", "Entered invocations per second per device", local.measured, value =>
        update({local: {...setting, throughput: value, capacityKey: local.key}}), 1e6, "any", "Leave blank when throughput is unknown.", true, 0.000001),
      numeric("local-utilization", "Active time per device (%)", setting.utilization * 100, value => set("utilization")(value / 100), 100, "any"),
      numeric("local-devices", "Identical devices in the pool", setting.devices, set("devices"), 100000, 1, null, false, 1),
      input("local-runtime", "Hardware and runtime identity", setting.runtime, set("runtime"), {maxlength: 160},
        "Record the actual device and runtime version. Changes here make the retained throughput historical.")),
    p(capacity.throughputStatus + (measurement.state === "changed" ? ". Previously entered " + num(measurement.throughput) +
      " invocations/second per device." : ".")),
    measurement.state === "changed" && measurement.fields.length ?
      details("local-measurement-original", "Original throughput configuration",
        table("Throughput configuration", ["Setting", "Original", "Current"], measurement.fields.map(field =>
          [field.label + (field.changed ? " · changed" : ""), showSetting(field.label, field.recorded), showSetting(field.label, field.current)]))) : null,
    measurement.state === "changed" && !measurement.fields.length ? p("The original configuration could not be decoded.") : null,
    !local.compatible ? p("Deployment compatibility unsupported or unknown. Check the artifact, workload, memory and context.") : null,
    box(h("h3", {}, capacity.label), p(capacity.costsStatus + "."), p(num(local.invocations) + " expected local invocations/month · " +
      num(local.requiredRate) + " required invocations/active second · " + num(local.requiredDevices) +
      (local.requiredDevices === 1 ? " minimum device" : " minimum devices") + " if entered throughput scales linearly."),
      local.requiredDevices > 0 && local.requiredDevices <= 100000 && local.requiredDevices !== setting.devices ?
        btn("Set pool to " + num(local.requiredDevices) + " devices", () => set("devices")(local.requiredDevices)) : null),
    section("Local cost assumptions", "A month uses 730 hours. Acquisition, energy and device hosting scale per device. Shared expenses are charged once."),
    fields(
      quantity("acquisition", "Acquisition per device (USD)"), quantity("months", "Hardware amortization months", 120, 1, 1),
      quantity("idleWatts", "Idle power per device (W)", 100000), quantity("activeWatts", "Active power per device (W)", 100000),
      quantity("powerPrice", "Electricity (USD/kWh)"), quantity("deviceHosting", "Device hosting per month (USD)"),
      quantity("hosting", "Shared hosting per month (USD)"), quantity("maintenance", "Shared maintenance per month (USD)"),
      quantity("operations", "Shared operations per month (USD)"),
      check("local-costsConfirmed", "Confirm these costs, including any explicit zeros", setting.costsConfirmed, set("costsConfirmed"))),
    section("Equivalent deployment costs", "One invocation per request in each alternative. Common infrastructure and review are charged to both."),
    select("deployment-api-reference", "API comparison reference",
      modelOptions(ctx.apiReferenceOptions(), "Use workflow or shortlist reference"),
      ctx.apiReferenceId, ctx.setApiReference, "This selection applies only to the deployment comparison during this session."),
    p(api.model ? api.basis + " · " + modelLabel(api.model) + " · " + (cloud?.graph?.rows.find(row => row.id === "primary")?.api.label || "quote unavailable") :
      api.basis),
    apiWorkload ? p("API workload at " + s.workload.date + " · " + num(apiWorkload.input) +
      " uncached, " + num(apiWorkload.cached) + " cached, " + num(apiWorkload.cacheWrite) + " cache-write and " +
      num(apiWorkload.output) + " output tokens per invocation. Billed native units when applicable: " + num(apiWorkload.units) + ".") : null,
    cloud?.error ? notice(cloud.error) : null,
    p("Includes the comparison inference or device pool, common expenses and project-wide review. Excludes active graph retries, routes, component fees and graph review. Functional suitability needs separate evidence."),
    table("Deployment costs", ["Monthly cost (USD)", "Managed API", "Local hardware pool"], [
      ["Inference", usd(comparison.cloudInference), "Included in device costs"],
      ["Device amortization", "—", usd(localDirect.costsDefined ? localDirect.hardware : null)],
      ["Device electricity", "—", usd(localDirect.costsDefined ? localDirect.energy : null)],
      ["Device hosting and shared pool expenses", "—", usd(localDirect.costsDefined ? localDirect.monthly - localDirect.hardware - localDirect.energy : null)],
      ["Common infrastructure and operations", usd(comparison.sharedFixed), usd(comparison.sharedFixed)],
      ["Project-wide review", usd(comparison.review), usd(comparison.review)],
      ["Equivalent single-invocation recurring", usd(comparison.cloudTotal), usd(comparison.localTotal)],
      ["Illustrative pool only", "—", usd(localDirect.costsDefined ? localDirect.monthly : null)],
      ["One-time implementation", usd(comparison.build), usd(comparison.build)]
    ]),
    s.budget !== null ? p("Monthly budget " + usd(s.budget) + (comparison.localTotal !== null ?
      " · local total " + (comparison.localTotal <= s.budget ? "within budget" : "over budget") : " · local cost comparison unavailable") + ".") : null,
    p(comparison.crossover === "tie" ? "Both inference costs are zero. The modeled deployments tie at every positive volume within the pool capacity." :
      comparison.crossover === "api-zero" ? "API inference is free and the pool has a positive fixed cost. There is no crossover." :
      comparison.crossover === "local-zero" ? "The zero-cost pool is less expensive from the first request within the entered capacity estimate." :
      comparison.breakEven === null ? "Break-even requires comparable quotes, costs confirmed by the user and sufficient estimated capacity." :
      "Break-even within the configured pool capacity at " + num(comparison.breakEven) +
        (comparison.breakEven === 1 ? " request/month" : " requests/month") + ", at unchanged utilization and rates."),
    p("Active workflow recurring estimate " + usd(result.total?.monthly) + (result.noCapacity ? " · illustrative local costs." : ".")),
    btn("Use local deployment in workflow", () => {
      if (ctx.replaceWorkflow(single(s, "", "local"))) ctx.navigate("architecture");
    }, {disabled: !localDirect.compatible || !localDirect.costsDefined}), " ",
    link("Open Local LLM VRAM Finder", "/tools/local-llm-vram-finder/")];
}

function modelEvidence(item) {
  const row = item.row;
  const settings = Object.entries(row.model_configuration || {}).map(([key, value]) => key.replaceAll("_", " ") + ": " + (value ?? "undocumented")).join(" · ");
  return [
    [item.benchmark.name, item.benchmark.version].filter(Boolean).join(" · "),
    row.evidence_type === "independent" ? "Independent" : "Provider-reported",
    row.observed_at,
    [settings || "Configuration unavailable", h("small", {}, !item.sourceAvailable ? "Observation source unavailable" : item.latestRegistered ? "Latest observation in the SXF registry" : "Earlier observation in the SXF registry"),
      h("small", {}, item.methodologyArchived ? "Benchmark methodology archived in the registry" :
        item.benchmark.status === "under-review" ? "Benchmark methodology under review" :
          "Methodology version as recorded by SXF"), item.relevant ? h("small", {}, item.relevant) : null],
    [item.sourceAvailable ? link("Observation", row.source_url) : "Source unavailable", " ", link("Methodology", item.benchmark.methodology_url)]
  ];
}

function analysisModelIds(ctx) {
  return new Set([...ctx.found.eligible.slice(0, 5).map(row => row.model.model_id),
    ...(ctx.result.scenario?.nodes || ctx.s.nodes).map(node => node.modelId).filter(Boolean)]);
}

const measurementNotes = text => cleanDisplayText(text.replace(/[\u0000-\u001f\u007f]/g, " "));

export function evidence(ctx) {
  const {s, update, evidenceData, found, result} = ctx;
  const selected = analysisModelIds(ctx);
  const listed = found.rows.filter(row => selected.has(row.model.model_id));
  const tests = evaluationPlan(s);
  const fingerprint = result.evaluationFingerprint();
  const sample = sampleApplicability(s, fingerprint);
  const draft = ctx.measurementDraft;
  const values = draft?.values || emptyMeasurements();
  const set = key => value => ctx.editMeasurementDraft(key, value);
  const needsRestart = draft && draft.fingerprint !== fingerprint;
  const showDraft = draft || sample.state === "none";
  const canRecord = fingerprint && draft && !needsRestart && values.tested > 0 &&
    values.completed !== null && values.accepted !== null;
  return [title("Evidence and validation", "Inspect what the catalog can support and record what your project tests actually measure."),
    !evidenceData ? p(ctx.evidenceError || "Loading SXF’s evaluation registry…") : null,
    ctx.evidenceError ? btn("Retry evaluation registry", () => ctx.retryData("evidence")) : null,
    p("Observations stay tied to their benchmark version, evaluator, tool settings, reasoning effort and fallback settings. Compare scores only under matching protocols."),
    listed.map(row => {
      const relevant = row.evidence.filter(item => item.current && item.relevant && item.row.evidence_type === "independent").length;
      return details("evidence-" + row.model.model_id, modelLabel(row.model),
        p(relevant ? relevant + " latest relevant independent observations in the registry." : "No relevant independent observations from active registry methodologies."),
        row.evidence.length ? table("Observations for " + row.model.model, ["Benchmark", "Evidence type", "Observed", "Configuration", "Sources"],
          row.evidence.map(modelEvidence)) : p("No registered observations."),
        p("Catalog lifecycle: " + row.contract.status + "."),
        contractNotes(row).length ? h("ul", {class: "stat-list"}, contractNotes(row)) : null);
    }),
    section("Project evaluation plan"),
    h("ol", {class: "stat-list"}, tests.map(item => h("li", {}, item))),
    result.hasLocal ? p("Local throughput comes from the deployment input. " + localCapacityEvidence(result.local).detail + ".") : null,
    section("Your measured results", "Recorded samples stay in this browser when you save the scenario."),
    sample.state !== "none" ? box(
      p(sample.label + "."),
      p("Sample counts: " + num(sample.tested) + " tested, " + num(sample.completed) + " completed, " + num(sample.accepted) + " accepted."),
      sample.rates ? p("Measured completion " + percent(sample.rates.completion) + " · acceptance after completion " +
        percent(sample.rates.acceptance) + " · end-to-end acceptance " + percent(sample.rates.endToEnd) +
        " · sample cost per accepted outcome " + usd(sample.rates.outcomeCost) + ".") :
        p("The counts are retained for reference. Record a fresh sample for the current workflow."),
      field("Recorded sample notes", h("textarea", {id: "recorded-sample-notes", maxlength: 1000, onchange: e => update({
        measurements: {...s.measurements, notes: measurementNotes(e.currentTarget.value)}
      })}, sample.notes)),
      btn(sample.usedForEstimate ? "Use scenario assumptions in estimates" : "Use measured outcome rates in scenario", () =>
        update({measurements: {...s.measurements, useForEstimate: !sample.usedForEstimate}}),
        {id: "use-measured-estimate", disabled: sample.state !== "applicable" || ctx.stale, "data-requires-valid": true})
    ) : null,
    !fingerprint ? p("Configure an evaluated workflow with resolved model identities before recording a sample.") : null,
    !showDraft || needsRestart ? h("div", {class: "lab-actions"},
      btn("Start a fresh sample", ctx.restartMeasurement, {id: "restart-measurement", disabled: !fingerprint})) : null,
    needsRestart ? p("The workflow changed while this sample was being entered. Start a fresh sample for the current configuration.") : null,
    showDraft && !needsRestart ? box(
      p("Enter results from a new test of this workflow. Recording replaces the stored sample after you confirm the new counts."),
      fields(
      numeric("measured-tested", "Tasks tested", values.tested, set("tested"), 1e6, 1, null, true),
      numeric("measured-completed", "Tasks completed", values.completed, set("completed"), 1e6, 1, null, true),
      numeric("measured-accepted", "Tasks accepted", values.accepted, set("accepted"), 1e6, 1, null, true),
      numeric("measured-latency", "Measured p95 latency (seconds)", values.latency, set("latency"), 86400, "any", null, true),
      numeric("measured-input", "Mean input tokens per call", values.input, set("input"), 1e7, 1, null, true),
      numeric("measured-output", "Mean output tokens per call", values.output, set("output"), 1e7, 1, null, true),
      numeric("measured-cost", "Measured sample cost (USD)", values.cost, set("cost"), 1e9, "any", null, true),
      field("Evaluation notes", h("textarea", {id: "measured-notes", maxlength: 1000, onchange: e => set("notes")(measurementNotes(e.currentTarget.value))}, values.notes))),
      btn("Record sample for this configuration", ctx.recordMeasurement,
        {id: "record-measurement", disabled: !canRecord || ctx.stale, "data-requires-valid": true})
    ) : null,
    link("Open SXF evaluation explorer", "/evaluations/explorer/"),
    result.overBudget ? notice("The current estimated workflow is over budget.") : null];
}

export function reportRows(ctx) {
  const {s, result, catalog, found} = ctx;
  const {workload: w, economics: e} = s;
  const {total} = result;
  const sample = sampleApplicability(s, result.evaluationFingerprint());
  const localCapacity = result.hasLocal ? localCapacityEvidence(result.local) : null;
  const activeStages = result.graph?.rows.filter(row => row.id !== "source" && row.calls > 0) || [];
  const workflow = activeStages.map(row => catalog.byId.get(row.node.modelId)?.model || row.node.modelId || componentLabel(row.node));
  const budgetStatus = s.budget === null ? "No cap set" : !total ? "Quote unavailable" :
    result.noCapacity ? "Illustrative local costs · " + localCapacity.label : result.overBudget ? "Over budget" : "Within budget";
  return {
    overview: [
      ["Active workflow", workflow.join(" · ") || null], ["Budget status", budgetStatus],
      ["Monthly cost (USD)", total?.monthly], ["Annual recurring (USD)", total?.annual], ["First-year cost (USD)", total?.firstYear],
      ["Cost per completed task (USD)", total?.costPerCompleted], ["Cost per accepted outcome (USD)", total?.costPerAccepted],
      ["First-year ROI (%)", total?.roi], ["Simple payback (months)", total?.payback],
      ["First-year break-even (requests per month)", total?.breakEvenRequests == null ? null : Math.ceil(total.breakEvenRequests)]
    ],
    requirements: [
      ["Scenario", s.name], ["Reference model", w.modelId || "Automatic"], ["Project", presets[s.project].label], ["Priority", priorities[s.priority]],
      ["Volume", s.requests], ["Monthly budget (USD)", s.budget], ["Deployment", deploymentLabels[s.deployment]],
      ["Providers", s.providers.join(", ") || "All"], ["Required capabilities", s.required.join(", ")],
      ["Input modalities", s.inputMedia.join(", ")], ["Output modalities", s.outputMedia.join(", ")],
      ["Minimum context", s.context], ["Minimum maximum output", s.maxOutput], ["Concurrent requests", s.concurrency],
      ["Billing date (UTC)", w.date], ["Service tier", w.tier], ["Billing scope", w.scope || "Catalog default"],
      ["Billing region", w.region || "Catalog default"], ["Uncached tokens per invocation", w.input],
      ["Cached tokens per invocation", w.cached], ["Cache-write tokens per invocation", w.cacheWrite],
      ["Cache-write charge", w.cacheKind.replaceAll("_", " ")], ["Output tokens per invocation", w.output],
      ["Native billed units", w.units], ["Native billing dimension", w.dimension || "Catalog default"],
      ["Price multiplier", s.priceFactor], ["Review cost scope", ({unconfirmed: "Awaiting scope selection", both: "Graph and project-wide", graph: "Graph review only", project: "Project-wide review only"})[e.reviewLayers]],
      ["Workflow review labor (USD/month)", result.graphReview], ["Project-wide review labor (USD/month)", result.review],
      ["Modeled single-stage completion", result.modeledCompletion], ["Explicit completed fraction", e.completion],
      ["Local invocations", result.hasLocal ? result.local.invocations : null],
      ["Local capacity", localCapacity?.label], ["Local throughput source", localCapacity?.throughputSource],
      ["Local throughput applicability", localCapacity?.throughputStatus], ["Local costs", localCapacity?.costsStatus], ["Accepted of completed fraction", e.acceptance],
      ["Outcome estimate basis", sample.usedForEstimate ? "Applicable measured sample" : e.acceptance === null || e.completion === null && result.modeledCompletion === null ? "Unknown" :
        e.completion === null ? "Modelled completion and user-assumed conditional acceptance" : "User-assumed"],
      ["End-to-end acceptance probability", total?.accepted == null ? null : total.accepted / s.requests],
      ["Projected value per accepted outcome (USD)", e.value]
    ],
    costs: summaryRows(s, result),
    components: (result.graph?.rows || []).filter(row => row.id !== "source").map(row => [
      componentLabel(row.node), row.node.modelId || null, row.calls, row.monthly,
      row.api.label || row.api.message, row.api.sourceUrl, row.api.checked]),
    localStages: activeStages.filter(row => row.node.type === "local").map(row => ({
      component: componentLabel(row.node), componentId: row.id, modelId: row.node.modelId || null,
      artifact: result.local.artifact?.name, source: result.local.artifact?.sourceUrl,
      checked: result.local.artifact?.checkedAt, capacity: localCapacity.label
    })),
    localCapacity,
    workflowModels: activeStages.flatMap(row => {
      const model = catalog.byId.get(row.node.modelId);
      if (!model || row.node.type === "local") return [];
      const screened = found.rows.find(item => item.model.model_id === model.model_id);
      return [{componentId: row.id, component: componentLabel(row.node), modelId: model.model_id, model: model.model,
        lifecycle: screened.contract.status, verifiedAt: model.provenance?.verified_at, pricingObservedAt: row.api.priceObserved,
        pricingBasis: row.api.label, effectivePeriod: row.api.effectivePeriod, billingDate: w.date, pricingSource: row.api.sourceUrl,
        modelSource: model.provenance?.evidence?.model_identity, lifecycleSource: screened.contract.source,
        reverificationDue: row.api.reviewRequired, screeningGaps: [...screened.excluded, ...screened.uncertain]}];
    }),
    connections: (result.scenario?.edges || s.edges).map(edge => [edge.from, edge.to, edge.kind, edge.share]),
    connectionLabels: (result.scenario?.edges || s.edges).map(edge => {
      const nodes = result.scenario?.nodes || s.nodes;
      return [componentLabel(nodes.find(node => node.id === edge.from)), componentLabel(nodes.find(node => node.id === edge.to)),
        edgeKinds[edge.kind], edge.kind === "route" ? edge.share : null];
    }),
    candidates: found.rows.map(row => [row.model.model_id, row.model.provider,
      row.excluded.length ? "Excluded" : row.uncertain.length ? "Insufficient evidence" : "Eligible",
      [...row.excluded, ...row.uncertain, ...row.warnings].join("; "), row.monthly, row.quote?.sourceUrl,
      row.model.provenance?.evidence?.model_identity]),
    alternatives: routingOptions(ctx).list.map(item => [item.name, item.result.total?.monthly, item.result.total?.annual, item.reason]),
    evidence: found.rows.filter(row => analysisModelIds(ctx).has(row.model.model_id)).flatMap(row => row.evidence.map(item => ({
      model: row.model.model_id, observation: item.row.observation_id, benchmark: item.benchmark.benchmark_id,
      version: item.benchmark.version, configuration: item.row.model_configuration, measuredOn: item.row.observed_at,
      type: item.row.evidence_type, current: item.current, latestRegistered: item.latestRegistered,
      methodologyStatus: item.benchmark.status, source: item.row.source_url
    }))),
    measuredSample: sample,
    outcomeComparison: ctx.outcomes,
    outcomeComparisonRows: outcomeReportRows(ctx.outcomes),
    scenarioDiff: ctx.diff,
    scenarioDiffRows: diffReportRows(ctx.diff),
    budgetTargetRows: targetReportRows(ctx.decisions.targets),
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
  const guarded = {"data-requires-valid": true, disabled: ctx.stale};
  return [title("Decision report", s.name + " · Assumptions, economics, evidence and next validation steps.",
    h("div", {class: "lab-actions"},
      btn("Print / PDF", () => window.print(), {id: "print-report", ...guarded}),
      btn("Export JSON", ctx.exportJson, {id: "export-json"}),
      btn("Report JSON", () => ctx.exportReport(r), {id: "export-report-json", ...guarded}),
      btn("Export CSV", () => ctx.exportCsv(r), {id: "export-csv", ...guarded}),
      btn("Share link", ctx.openShare, {id: "share-report"}))),
    result.noCapacity ? notice("Local costs are illustrative. " + r.localCapacity.detail + ".") : null,
    result.ok ? null : notice(result.error || "Configure an architecture with a complete quote to estimate project costs."),
    section("Executive summary"),
    h("div", {class: "report-overview"}, table("Project economics at a glance", ["Decision factor", "Estimate or status"],
      r.overview.map(([label, value]) => [label, metric(label, value)]))),
    section("Requirements and assumptions"),
    table("Project requirements", ["Assumption", "Value"], r.requirements.map(([key, value]) => [key, screen(value)])),
    section("Workflow and economics"),
    costTable(result, catalog),
    r.connectionLabels.length ? table("Workflow connections", ["From", "To", "Condition", "Share"],
      r.connectionLabels.map(([a, b, c, d]) => [a, b, c, d === null ? "—" : percent(d)])) : null,
    r.costs.length ? table("Project costs", ["Cost", "USD"], r.costs.map(([name, value]) => [name, usd(value)])) : null,
    result.ok ? p("Cost per request " + usd(result.total.perRequest) + " · projected monthly value " + usd(result.total.monthlyValue) + ".") : null,
    section("Models used in your workflow"),
    r.workflowModels.map(row => box(h("h3", {}, row.model), p(row.component + " · " + row.lifecycle +
      " · model verified " + (row.verifiedAt || "unavailable")),
      p("Pricing basis " + (row.pricingBasis || "unavailable") + " · pricing observed " + (row.pricingObservedAt || "date unavailable") +
        (row.reverificationDue ? " · reverification due" : "")),
      h("p", {}, link("Official model source", row.modelSource), " ", link("Official pricing", row.pricingSource), " ",
        link("Lifecycle source", row.lifecycleSource)),
      row.screeningGaps.length ? p("Selected workflow stage has shortlist gaps: " + row.screeningGaps.join(" · ")) : null,
      details("workflow-evidence-" + row.componentId, "Registered evaluation evidence",
        ...(found.rows.find(item => item.model.model_id === row.modelId).evidence.length ?
          [table("Observations for " + row.model, ["Benchmark", "Evidence type", "Observed", "Configuration", "Sources"],
            found.rows.find(item => item.model.model_id === row.modelId).evidence.map(modelEvidence))] : [p("No registered observations.")])))),
    r.localStages.map(row => box(h("h3", {}, row.component),
      p((row.artifact || "Artifact unspecified") + " · artifact source checked " + (row.checked || "date unavailable")), link("Local artifact source", row.source))),
    !r.workflowModels.length && !r.localStages.length ? p("There is no active cost-bearing model stage.") : null,
    p(result.hasLocal ? "The active workflow includes local inference using " + (result.local.artifact?.name || "an unspecified artifact") + ". " +
      r.localCapacity.detail + "." :
      "Deployment comparison settings are separate from active workflow cost."),
    section("Shortlist and alternative models"),
    found.eligible.slice(0, 5).map(row => box(h("h3", {}, modelLabel(row.model)),
      p("Catalog requirements met: " + [...s.required, ...s.inputMedia, ...s.outputMedia].join(", ")),
      p("Model lifecycle: " + row.contract.status + " · verified " + (row.model.provenance?.verified_at || "unavailable")),
      h("p", {}, link("Official model source", row.model.provenance?.evidence?.model_identity), " ", link("Official pricing", row.quote?.sourceUrl)),
      h("ul", {class: "stat-list"}, row.warnings.map(value => h("li", {}, value)), contractNotes(row),
        row.evidence.filter(item => item.current && item.relevant).slice(0, 5).map(item =>
          h("li", {}, link(item.benchmark.name, item.row.source_url), " · " + item.row.evidence_type + " · " + item.row.observed_at))),
      row.evidence.some(item => item.current && item.relevant && item.row.evidence_type === "independent") ? null :
        p("No relevant independent observations from active registry methodologies are recorded."))),
    details("report-reasons", "Complete inclusion and exclusion log",
      table("Shortlist audit", ["Model", "Provider", "Decision", "Reasons"], r.candidates.map(item => item.slice(0, 4)))),
    targetSummary(ctx.decisions.targets),
    section("Scenario comparison"),
    table("Scenario totals", ["Scenario", "Monthly", "Annual"], lab.scenarios.map((scenario, i) => {
      const current = i === lab.active;
      const monthly = current ? result.total : ctx.evaluate(scenario).total;
      return [[ctx.scenarioLabels[i], ctx.hasInvalid(scenario) ? h("small", {}, "Last valid inputs") : null],
        usd(monthly?.monthly), usd(monthly?.annual)];
    })),
    diffSummary(ctx.diff),
    outcomeSummary(ctx.outcomes),
    section("Alternative architectures"),
    r.alternatives.length ? table("Alternative estimates", ["Configuration", "Monthly", "Annual", "Trade-off"], r.alternatives.map(([name, monthly, annual, why]) =>
      [name, usd(monthly), usd(annual), why])) : p("Select a comparable token workload to estimate other routing scenarios."),
    section("Evaluation plan and gaps"),
    h("ol", {class: "stat-list"}, r.evaluations.map(([item]) => h("li", {}, item))),
    p("Treat workload sizes, failure rates, review, local runtime assumptions and projected business value as scenario inputs. Record measured results independently before production selection."),
    p(r.measuredSample.label + "."),
    r.measuredSample.state !== "none" ? p("Sample counts: " + num(s.measurements.tested) + " tested, " +
      num(s.measurements.completed) + " completed, " + num(s.measurements.accepted) + " accepted.") : null,
    r.measuredSample.rates ? p("Applicable end-to-end acceptance " + percent(r.measuredSample.rates.endToEnd) + ".") : null,
    s.measurements.notes ? p(s.measurements.notes) : null];
}
