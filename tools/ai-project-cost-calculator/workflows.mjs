import {localCapacityEvidence} from "./local.mjs";
import {targetPanel, comparisonPanel} from "./intelligence.mjs";
import {overlappingPaths} from "./graph.mjs";
import {screenMeasured} from "./evidence.mjs";
import {edgeKinds, makeNode, modelTypes, types, maxNodes, maxEdges, maxRetries} from "./scenario.mjs";
import {isSuitableNode, optimize, routable, sensitivity, workloadForNode} from "./economics.mjs";
import {lifecycle} from "./catalog.mjs";
import {rateFields, modelOptions, modelLabel} from "./requirements.mjs";
import {h, btn, p, title, section, details, fields, box, select, input, check, numeric, fraction, table, bars, usd, num, percent, link, notice} from "./dom.mjs";

export function componentLabel(node) {
  return node?.label || types[node?.type] || "Unknown component";
}

export function costTable(result, catalog) {
  if (!result.graph) return notice(result.error || "Enter valid workflow assumptions.");
  return table("Workflow component costs", ["Component", "Calls / month", "Monthly cost", "Rate basis"], result.graph.rows.filter(row => row.id !== "source").map(row => {
    const model = catalog.byId.get(row.node.modelId);
    return [
      [componentLabel(row.node), model ? h("small", {}, model.model_id) : null],
      num(row.calls), usd(row.monthly),
      row.api.ok ? [row.api.label || "User-supplied cost",
        row.api.checked ? h("small", {}, "Verified " + row.api.checked) : null, link("Source", row.api.sourceUrl),
        row.api.reviewRequired ? h("small", {}, "Reverification due") : null,
        row.api.priceFactor !== undefined && row.api.priceFactor !== 1 ? h("small", {}, "Scenario price multiplier ×" + row.api.priceFactor) : null]
        : row.api.message
    ];
  }));
}

export function summaryRows(s, result) {
  const {total, graph} = result;
  if (!total) return [];
  const firstReview = graph.rows.reduce((sum, row) => sum + row.reviewInitial, 0);
  return [
    ["Model inference (first attempts)", graph.rows.reduce((sum, row) => sum + row.direct, 0)],
    ["Component fees (first attempts)", graph.rows.reduce((sum, row) => sum + row.overhead, 0) - firstReview],
    ["Retry overhead excluding review labor", graph.retries - result.graphReview + firstReview],
    ["Graph human-review labor", result.graphReview], ["Project-wide review labor", result.review],
    ["Infrastructure, storage, operations and maintenance", result.fixed - result.localFixed],
    ["Local hardware, energy and operations", result.localFixed],
    ["Recurring monthly total", total.monthly], ["Annual recurring", total.annual],
    ["One-time implementation", s.economics.build], ["First-year ownership", total.firstYear]
  ];
}

function graphPreview(s, result, catalog) {
  const nodes = result.scenario?.nodes || s.nodes;
  const edges = result.scenario?.edges || s.edges;
  const estimates = new Map((result.graph?.rows || []).map(row => [row.id, row]));
  const steps = new Map();
  for (const node of nodes) {
    const step = estimates.get(node.id)?.depth ?? (node.type === "source" ? 0 : 1);
    if (!steps.has(step)) steps.set(step, []);
    steps.get(step).push(node);
  }
  return h("div", {class: "graph", role: "region", "aria-label": "Workflow diagram", tabindex: "0"},
    [...steps.entries()].sort(([a], [b]) => a - b).map(([, group]) =>
      h("div", {class: "graph-column"}, group.map(node => {
        const paths = edges.filter(edge => edge.from === node.id);
        const row = estimates.get(node.id);
        const model = catalog.byId.get(node.modelId);
        return h("article", {class: "graph-card"},
          h("strong", {}, componentLabel(node)),
          model ? h("small", {}, model.model) : null,
          row && node.type !== "source" ? h("small", {}, num(row.calls) + " calls · " + usd(row.monthly)) : null,
          paths.map(edge => h("small", {}, "→ " + componentLabel(nodes.find(item => item.id === edge.to)) +
            (edge.kind === "route" ? " · " + percent(edge.share) : edge.kind !== "next" ? " · " + edgeKinds[edge.kind] : ""))));
      }))));
}

function nodeEditor(ctx, node) {
  const {s, update, catalog} = ctx;
  const modelStage = Object.hasOwn(modelTypes, node.type);
  const local = node.type === "local";
  const set = values => update({nodes: s.nodes.map(item => item.id === node.id ? {...node, ...values} : item)});
  const model = catalog.byId.get(node.modelId);
  const billingDate = s.workload.date;
  const defaultWorkload = model ? workloadForNode(s, {...node, custom: false}, model) : s.workload;
  const {date: unusedDate, modelId: unusedModel, ...sharedWorkload} = defaultWorkload;
  const prefix = "node-" + node.id;
  const apiModels = catalog.models.filter(model => {
    const status = lifecycle(model, billingDate).status;
    return (!["redirected", "shutdown"].includes(status) && (s.historical || status !== "deprecated")) &&
      (local ? model.access?.self_hostable : model.access?.official_api) &&
      (node.custom || isSuitableNode(node.type, model, s));
  });
  return details(prefix, componentLabel(node) + " · " + node.id + (model ? " · " + model.model : ""),
    fields(
      input(prefix + "-label", "Component name", node.label, label => set({label}), {maxlength: 80}),
      modelStage ? select(prefix + "-model", "Catalog model", modelOptions(apiModels, local ? "Use selected local artifact" : "Choose catalog model"),
        node.modelId, modelId => {
          set({modelId, scope: "", region: "", dimension: ""});
        }) : null,
      numeric(prefix + "-fee", "Additional USD per invocation", node.fee, fee => set({fee}), 1e9, "any"),
      fraction(prefix + "-failure", "Failure per attempt (%)", node.failure, failure => set({failure})),
      numeric(prefix + "-retries", "Maximum additional retries", node.retries, retries => set({retries}), maxRetries),
      node.type === "review" ? numeric(prefix + "-minutes", "Review minutes per invocation", node.minutes, minutes => set({minutes}), 1440, "any") : null,
      node.type === "review" ? numeric(prefix + "-hourly", "Reviewer USD per hour", node.hourly, hourly => set({hourly}), 1e9, "any") : null,
      modelStage && !local ? check(prefix + "-custom", "Advanced override · show other models and edit billing", node.custom,
        custom => set(custom ? {...sharedWorkload, custom} : {custom})) : null),
    node.custom && modelStage && !local ? p("Custom workload shows models outside the component filters. Verify task fit, modalities and billing before using this estimate.") : null,
    node.custom && modelStage && !local ? rateFields(ctx, node, set, model, prefix, billingDate) : null,
    local ? p("Uses the hardware pool and quantized artifact from Deployment. Verify that the artifact matches your intended model.") : null,
    btn("Remove component", () => ctx.removeComponent(node.id), {id: prefix + "-remove"}));
}

function connectionEditor(ctx) {
  const {s, update} = ctx;
  const names = s.nodes.map(componentLabel);
  const graphNodes = s.nodes.map((node, i) => [node.id, names.filter(name => name === names[i]).length > 1 ?
    names[i] + " (" + (i + 1) + ")" : names[i]]);
  const label = id => graphNodes.find(([value]) => value === id)?.[1] || "Missing component";
  if (graphNodes.length < 2) return p("Add a component to create a connection.");
  const onsubmit = event => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const kind = data.get("kind");
    update({edges: [...s.edges, {from: data.get("from"), to: data.get("to"), kind, share: kind === "route" ? Number(data.get("share")) / 100 : 1}]});
  };
  return h("form", {onsubmit, class: "box"}, h("h3", {}, "Connect components"),
    fields(
      h("label", {class: "field"}, "From", h("select", {name: "from"}, graphNodes.map(([value, name]) => h("option", {value}, name)))),
      h("label", {class: "field"}, "To", h("select", {name: "to"}, graphNodes.slice(1).map(([value, name]) => h("option", {value}, name)))),
      h("label", {class: "field"}, "Connection behavior", h("select", {name: "kind", onchange: e => {
        const field = e.currentTarget.form.elements.share;
        field.disabled = e.currentTarget.value !== "route";
      }}, Object.entries(edgeKinds).map(([value, name]) => h("option", {value}, name)))),
      h("label", {class: "field"}, "Exclusive route share (%)", h("input", {type: "number", name: "share", value: 100, min: 0.000001, max: 100, step: "any", required: true, disabled: true})),
      h("div", {class: "lab-actions"}, h("button", {type: "submit", disabled: s.edges.length >= maxEdges}, "Add connection"))),
    s.edges.map((edge, i) => h("div", {class: "edge-row"},
      h("span", {}, label(edge.from) + " → " + label(edge.to) + " · " + edgeKinds[edge.kind] + (edge.kind === "route" ? " " + percent(edge.share) : "")),
      btn("Remove", () => update({edges: s.edges.filter((_, n) => n !== i)}), {"aria-label": "Remove " + edgeKinds[edge.kind].toLowerCase() + " connection from " + label(edge.from) + " to " + label(edge.to)}))));
}

function addComponent(ctx) {
  const {s, update} = ctx;
  return h("form", {class: "lab-actions", onsubmit: event => {
    event.preventDefault();
    const value = new FormData(event.currentTarget).get("type");
    if (s.nodes.length >= maxNodes || !Object.hasOwn(types, value) || value === "source") return;
    let suffix = 1;
    while (s.nodes.some(node => node.id === "step-" + suffix)) suffix++;
    const node = makeNode("step-" + suffix, value);
    update({nodes: [...s.nodes, node]});
    document.getElementById("node-" + node.id)?.setAttribute("open", "");
    document.getElementById("node-" + node.id + "-label")?.focus();
  }},
  h("label", {class: "field"}, "Component type", h("select", {name: "type", id: "add-component-type"},
    Object.entries(types).filter(([id]) => id !== "source").map(([value, name]) => h("option", {value}, name)))),
  h("button", {type: "submit", disabled: s.nodes.length >= maxNodes}, "Add component"));
}

function documentRagStarter(ctx) {
  const {s, found} = ctx;
  const start = () => {
    const generation = s.workload.modelId || found.eligible.find(row => row.autoEligible)?.model.model_id || "";
    const stage = (id, type, label, values = {}) => ({...makeNode(id, type), label, ...values});
    const edge = (from, to, kind = "next", share = 1) => ({from, to, kind, share});
    const next = {...s, nodes: [
      makeNode("source", "source"),
      stage("query-embedding", "embedding", "Query embedding", {custom: true, input: 100}),
      stage("retrieve", "retrieval", "Vector retrieval"),
      stage("answer", "model", "Grounded generation", {modelId: generation}),
      stage("ingestion-rate", "router", "Document ingestion frequency"),
      stage("extract", "specialist", "Document extraction", {custom: true, units: 1}),
      stage("index-embedding", "embedding", "Document indexing embeddings", {custom: true, input: 1000}),
      stage("existing-index", "cache", "Use existing index")
    ], edges: [
      edge("source", "query-embedding"), edge("query-embedding", "retrieve"), edge("retrieve", "answer"),
      edge("source", "ingestion-rate"), edge("ingestion-rate", "extract", "route", .01),
      edge("ingestion-rate", "existing-index", "route", .99), edge("extract", "index-embedding")
    ]};
    ctx.replaceWorkflow(next);
  };
  return box(p("The starter assumes one page of new ingestion per 100 requests. Set the actual ingestion shares, model contracts, token use and retrieval fees before using the estimate."),
    btn("Configure Document RAG workflow", start, {id: "document-rag-starter"}));
}

export function architecture(ctx) {
  const {s, result, replace, catalog} = ctx;
  return [title("Workflow architecture", "Connect components, define conditional routing, and estimate each cost before deployment."),
    graphPreview(s, result, catalog),
    s.project === "document-rag" ? documentRagStarter(ctx) : null,
    result.auto && result.graph ? box(p("The summary uses a single catalog model. Edit this starting workflow to add routing, review or fallback stages."),
      btn("Edit this starting workflow", () => replace(result.scenario), {id: "edit-baseline"})) : null,
    result.error ? notice(result.error) : null,
    result.noCapacity ? notice("Local costs are illustrative. " + localCapacityEvidence(result.local).detail + ".") : null,
    result.overBudget ? notice("This workflow exceeds the monthly budget by " + usd(result.total.monthly - s.budget) + ".") : null,
    section("Components", s.nodes.length + " of " + maxNodes + " components"),
    p("Add components, then connect them. Always paths can run in parallel. Each active incoming connection invokes its target."),
    p("Specialist models handle dedicated tasks, such as transcription, OCR or media generation, with task-specific workloads and billing."),
    ctx.canUndoComponent ? btn("Undo component removal", ctx.undoComponent, {id: "undo-component"}) : null,
    addComponent(ctx), s.nodes.filter(node => node.id !== "source").map(node => nodeEditor(ctx, node)),
    section("Connections"),
    p("Exclusive routes total 100% per source, with up to 0.001 percentage points allowed for rounding. Success and failure paths use the probability after the final retry."),
    connectionEditor(ctx),
    overlappingPaths(result.graph, s.edges).map(item => notice(
      componentLabel(s.nodes.find(node => node.id === item.from)) + " → " +
      componentLabel(s.nodes.find(node => node.id === item.to)) + " receives additive " + item.kinds.join(" + ") +
      " paths." + (item.extraCalls === null ? "" : " Together they add " + num(item.extraCalls) +
        " expected calls per month above the largest path alone."))),
    section("Component estimates"),
    costTable(result, catalog),
    result.graph?.complete ? p("Fallback path spend: " + usd(result.graph.fallback) + ". Includes any retries on those paths and is part of the total.") : null];
}

const multiplier = new Intl.NumberFormat("en-US", {maximumFractionDigits: 6});
const sensitivityOptions = {
  requests: ["Monthly request volume", num, "Varies requests around the current volume using the request growth assumption."],
  price: ["Price multiplier (× catalog rates)", value => multiplier.format(value) + "×", "Scales catalog charges. Other expenses stay fixed."],
  date: ["Pricing date (UTC)", String, "Uses the contracts available on each date for the selected models."],
  input: ["Shared uncached input tokens per call", num, "Applies to stages that use the shared token workload."],
  output: ["Shared output tokens per call", num, "Applies to stages that use the shared token workload."],
  cache: ["Shared cached input tokens per call", num, "Trades shared uncached tokens for cached tokens at fixed total input. Values stop at the available input count."],
  acceptance: ["Conditional acceptance (% of completed tasks)", percent, "Varies the share accepted after completion. End-to-end acceptance also depends on completion."],
  review: ["Project-wide human review (% of requests)", percent, "Varies project-wide review only. Review stages in the workflow remain unchanged."],
  routing: ["Traffic to second exclusive branch (%)", percent, "The first branch receives the remaining traffic."],
  failure: ["Model failure probability per attempt (%)", percent, "Applies the same failure probability to all model stages. Retry counts stay fixed."],
  infrastructure: ["Monthly infrastructure expense (USD)", usd, "Varies the recurring infrastructure allowance only."]
};

function sensitivityPanel(ctx) {
  const {s, result, lab, evaluateFrozen} = ctx;
  const metric = lab.sensitivity.measure;
  const end = lab.sensitivity.end[metric];
  const setEnd = value => ctx.preference("sensitivity", "end", {...lab.sensitivity.end, [metric]: value});
  const [label, format, note] = sensitivityOptions[metric];
  const chartsAccepted = metric === "acceptance";
  const chartLabel = chartsAccepted ? "Cost per accepted outcome (USD)" : "Monthly cost (USD)";
  const cases = sensitivity(s, result, metric, end, evaluateFrozen);
  const points = cases.map(point => ({
    ...point,
    label: point.value == null ? "Unavailable" : format(point.value),
    monthlyText: point.monthly == null ? "Unavailable" : usd(point.monthly),
    annualText: point.annual == null ? "Unavailable" : usd(point.annual),
    acceptedText: point.accepted == null ? "Unavailable" : usd(point.accepted)
  }));
  const edges = result.scenario?.edges.filter(edge => edge.kind === "route") || [];
  const destination = edges.length === 2 && edges[0].from === edges[1].from && edges[0].to !== edges[1].to ?
    result.scenario.nodes.find(node => node.id === edges[1].to) : null;
  const routeLabel = metric === "routing" && destination ?
    "Traffic to " + componentLabel(destination) +
      (ctx.catalog.byId.get(destination.modelId)?.model ? " · " + ctx.catalog.byId.get(destination.modelId).model : "") + " (%)" : label;
  const endControl = metric === "date" ? input("sens-end", "End date (UTC)", end, setEnd, {type: "date", required: true}) :
    metric === "failure" ? fraction("sens-end", "End failure probability per attempt (%)", end, setEnd) :
      end === undefined ? null : numeric("sens-end", "End value · " + label, end, setEnd,
        {price: 100, input: 10_000_000, output: 10_000_000, cache: 10_000_000, infrastructure: 1e9}[metric],
        ["input", "output", "cache"].includes(metric) ? 1 : "any", null, false, metric === "price" ? 0.000001 : 0);
  return [section("Sensitivity analysis", "Hypothetical scenarios for the active workflow. Each point varies the selected assumption."),
    fields(select("sensitivity", "Assumption to vary", Object.entries(sensitivityOptions).map(([id, [name]]) => [id, name]),
      metric, value => ctx.preference("sensitivity", "measure", value)), endControl),
    p(metric === "routing" ? routeLabel + ". " + note : note),
    h("h4", {}, chartLabel),
    bars(chartLabel + " by " + routeLabel, points.map(point => [point.label,
      chartsAccepted ? point.accepted : point.monthly, chartsAccepted ? point.acceptedText : point.monthlyText])),
    table("Sensitivity estimates", [routeLabel, "Monthly cost (USD)", "Annual cost (USD)", "Cost per accepted outcome (USD)", "Status"],
      points.map(point => [point.label, point.monthlyText, point.annualText, point.acceptedText,
        point.error || (chartsAccepted && point.accepted == null ? "Cost per accepted outcome unavailable" : "Hypothetical estimate")]))];
}

function economicsFields(ctx) {
  const e = ctx.s.economics;
  const set = key => value => ctx.update({
    economics: {...e, [key]: value},
    ...(["completion", "acceptance"].includes(key) && ctx.s.measurements.useForEstimate ?
      {measurements: {...ctx.s.measurements, useForEstimate: false}} : {})
  });
  const expense = (key, label) => numeric("econ-" + key, label, e[key], set(key), 1e9, "any");
  const {result} = ctx;
  const block = details("economics-fields", "Enterprise costs and outcome assumptions",
    ctx.s.measurements.useForEstimate ? p("Estimates use the recorded rates while the sample applies. Editing completion or acceptance switches to scenario assumptions.") : null,
    fields(
      fraction("econ-completion", "Completed requests (%)", e.completion, set("completion"), result.modeledCompletion === null ? "Leave blank when unknown." : "Modeled single-stage completion " + percent(result.modeledCompletion) + ".", true),
      fraction("econ-acceptance", "Accepted after completion (%)", e.acceptance, set("acceptance"), "Leave blank when unknown.", true),
      numeric("econ-value", "Business value per accepted outcome (USD)", e.value, set("value"), 1e9, "any", null, true),
      fraction("econ-reviewRate", "Project-wide review (%)", e.reviewRate, set("reviewRate")),
      numeric("econ-reviewMinutes", "Review minutes per task", e.reviewMinutes, set("reviewMinutes"), 1440, "any"),
      expense("reviewHourly", "Loaded reviewer pay (USD/hour)"),
      select("review-layers", "Review cost scope", [
        ["unconfirmed", "Confirm if both are active"], ["graph", "Graph review only"], ["project", "Project-wide review only"], ["both", "Intentionally charge both"]
      ], e.reviewLayers, set("reviewLayers")),
      p("Graph review " + usd(result.graphReview) + " · configured project-wide review " + usd(result.projectReview)),
      expense("infrastructure", "Monthly infrastructure (USD)"), expense("storage", "Monthly storage (USD)"),
      expense("operations", "Monthly operations (USD)"), expense("maintenance", "Monthly maintenance (USD)"),
      expense("build", "One-time implementation (USD)"),
      numeric("econ-growth", "Request volume growth assumption (%)", e.growth * 100, value => set("growth")(value / 100), 10000, "any")),
    result.reviewConflict ? notice(result.error) : null,
    result.completionMismatch ? notice("Your completion assumption differs from modeled single-stage success. Keep it only if it represents independently measured business completion.") : null);
  if (result.reviewConflict) block.open = true;
  return block;
}

function alternativeTable(ctx, list) {
  if (!list.length) return p("Choose an eligible reference model with a comparable token quote for this workload.");
  const feasible = list.filter(item => item.result.ok && !item.result.overBudget && !item.result.noCapacity).sort((a, b) => a.result.total.monthly - b.result.total.monthly);
  const best = feasible[0];
  return [
    best ? p("Lowest modeled monthly cost inside the budget: " + best.name + " · " + usd(best.result.total.monthly) + ".") : notice("No modeled configuration meets the cost and budget criteria."),
    table("Alternative workflow estimates", ["Configuration", "Monthly", "Annual", "Budget status", "Trade-off", "Action"], list.map(item => [
      item.name, usd(item.result.total?.monthly), usd(item.result.total?.annual),
      item.result.ok ? item.result.noCapacity ? localCapacityEvidence(item.result.local).detail : item.result.overBudget ? "Over budget" : "Within modeled constraints" : item.result.error,
      item.reason, btn("Apply", () => { if (ctx.replaceWorkflow(item.scenario)) ctx.navigate("architecture"); }, {"aria-label": "Apply " + item.name})
    ]))
  ];
}

export function routingOptions(ctx) {
  const settings = ctx.lab.routing;
  const eligible = ctx.routingCandidates();
  const candidates = eligible.filter(row => routable(row, ctx.s));
  const premium = settings.premium || ctx.s.workload.modelId || "";
  const list = optimize(ctx.s, eligible, ctx.catalog, ctx.today, ctx.localCatalog, {...settings, premium});
  return {list, premium, candidates};
}

export function routingAlternatives(ctx) {
  const {list, premium, candidates} = routingOptions(ctx);
  const settings = ctx.lab.routing;
  const set = key => value => ctx.preference("routing", key, value);
  const terminal = settings.failure ** (settings.retries + 1);
  const reasons = premium ? [
    list.length === 1 ? "No lower-cost eligible model has this reference’s token workload." : null,
    settings.share === 0 || settings.share === 1 ? "A split requires a reference share strictly between 0% and 100%." : null,
    terminal < settings.share ? "Fallback and local escalation miss the minimum reference share after retries." : null,
    1 - terminal < settings.share ? "The sequential path misses the minimum reference share after retries." : null
  ].filter(Boolean) : [];
  return {list, premium, reasons, controls: fields(
    select("opt-premium", "Reference or premium model", modelOptions(candidates.map(row => row.model)), premium, set("premium")),
    fraction("opt-share", "Minimum reference share (%)", settings.share, set("share")),
    fraction("opt-failure", "Primary failure per attempt (%)", settings.failure, set("failure")),
    numeric("opt-retries", "Maximum additional retries", settings.retries, set("retries"), 8),
    numeric("opt-overhead", "Additional routing or primary fee (USD)", settings.overhead, set("overhead"), 1e9, "any"))};
}

function measuredAlternatives(ctx, results) {
  const filters = ctx.lab.measuredFilter;
  const set = key => value => ctx.preference("measuredFilter", key, value);
  const items = screenMeasured(results.filter(item => item.scenario.measurements.tested > 0), filters);
  return details("measured-alternatives", "Screen measured scenario outcomes",
    p("Use equivalent tests before comparing these scenarios. Acceptance is accepted per tested request. Failure is incomplete per tested request."),
    fields(
      fraction("quality-min-acceptance", "Minimum measured acceptance (%)", filters.acceptance, set("acceptance"), "Optional", true),
      fraction("quality-max-failure", "Maximum measured failure (%)", filters.failure, set("failure"), "Optional", true),
      numeric("quality-max-cost", "Maximum measured USD per accepted outcome", filters.maxCost, set("maxCost"), 1e9, "any", "Optional", true)),
    items.length ? table("Measured scenario constraints", ["Scenario", "Sample", "Acceptance", "Failure", "Per accepted", "Result"], items.map(item => [
      item.scenario.name, num(item.tested), percent(item.acceptance), percent(item.completionFailure), usd(item.outcomeCost),
      !item.sample.rates ? item.sample.label : item.gaps.length ? "Missing measures for " + item.gaps.join(", ") :
        item.rejects.length ? "Outside " + item.rejects.join(", ") + " constraints" : "Meets entered constraints"
    ])) : p("Record a measured sample in Evidence and evaluation for each scenario you want to screen."));
}

export function scenarios(ctx) {
  const {s, result, lab, evaluate} = ctx;
  const rows = [...lab.scenarios.map((scenario, i) => [i === lab.active ? s : scenario, i === lab.active ? result : evaluate(scenario)])];
  const alt = routingAlternatives(ctx);
  return [title("Scenario economics", "Compare independent scenarios and vary the assumptions that drive cost."),
    economicsFields(ctx),
    section("Scenario comparison", "Choose New to duplicate a case or start with a preset."),
    h("div", {class: "lab-actions"},
      input("active-scenario-name", "Active scenario name", s.name, value => ctx.update({name: value.trim() || "Untitled scenario"}), {maxlength: 80}),
      btn("Remove active scenario", ctx.removeScenario, {disabled: lab.scenarios.length < 2})) ,
    table("Saved scenario comparison", ["Scenario", "Requests", "Monthly", "Annual", "First year", "Per accepted"], rows.map(([scenario, cost], i) => [
      [ctx.scenarioLabels[i], ctx.hasInvalid(scenario) ? h("small", {}, "Last valid inputs") : null,
        cost.hasLocal ? h("small", {}, localCapacityEvidence(cost.local).detail) : null], num(scenario.requests),
      usd(cost.total?.monthly), usd(cost.total?.annual), usd(cost.total?.firstYear), usd(cost.total?.costPerAccepted)])),
    comparisonPanel(ctx),
    result.total ? box(h("h3", {}, "Recurring cost breakdown"), bars("Monthly cost by category", summaryRows(s, result).slice(0, 7)),
      p("Per request " + usd(result.total.perRequest) + " · per completed task " + usd(result.total.costPerCompleted) +
        " · projected first-year ROI " + (result.total.roi === null ? "unavailable" : num(result.total.roi) + "%") +
        " · first-year break-even workload " + num(result.total.breakEvenRequests === null ? null : Math.ceil(result.total.breakEvenRequests)) + " requests/month.")) : null,
    targetPanel(ctx),
    sensitivityPanel(ctx),
    section("Routing cost alternatives"),
    p("These templates compare estimated cost. Quality and operational feasibility require workload-specific evidence."),
    alt.controls, alt.reasons.length ? h("ul", {class: "stat-list"}, alt.reasons.map(reason => h("li", {}, reason))) : null,
    alternativeTable(ctx, alt.list), measuredAlternatives(ctx, rows.map(([, evaluated], i) =>
      ({...evaluated, scenario: {...evaluated.scenario, name: ctx.scenarioLabels[i]}})))];
}
