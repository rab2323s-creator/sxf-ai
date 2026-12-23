import {localCapacityEvidence} from "./local.mjs";
import {costDrivers} from "./targets.mjs";
import {outcomeComparison} from "./outcomes.mjs";
import {scenarioDiff} from "./diff.mjs";
import {baseline, decode, fromShare, share, validate, maxBytes, csv, makeNode, maxNodes, cleanDisplayText, modelTypes, maxRequests, scenarioLimit, emptyMeasurements, validateMeasurements, usePreset} from "./scenario.mjs";
import {indexCatalog, discovery, endpointOptions, pricing} from "./catalog.mjs";
import {evidenceIndex} from "./evidence.mjs";
import {compute, nodeTypeFor, vramFinder, single, routed, isSuitableNode} from "./economics.mjs";
import {requirements, workflowPricing} from "./requirements.mjs";
import {architecture, scenarios, routingAlternatives} from "./workflows.mjs";
import {h, num, usd} from "./dom.mjs";

import {storageKey, backupKey, restoreRecords, saveRecords, importScenario, worksheetFromQuery, scenarioDisplayNames} from "./storage.mjs";

let recoveryOriginal = null;
let today = pricing.utcToday();
const byId = id => document.getElementById(id);
const views = {requirements, architecture, scenarios, deployment: null, evidence: null, report: null};
let viewRequest = 0;
const lab = {
  view: "requirements", mode: "quick", allModels: false, scenarios: [baseline(today, "My project")], active: 0,
  pair: {a: 0, b: 1}, diff: null, outcomes: null,
  outcomeConfig: {mode: "volume", volume: null, accepted: null, measuredA: false, measuredB: false},
  routing: {premium: "", share: 0.2, failure: 0.1, retries: 0, overhead: 0},
  measuredFilter: {acceptance: null, failure: null, maxCost: null},
  sensitivity: {measure: "requests", end: {price: 2, infrastructure: 1000, failure: 0.25, cache: 1200, input: 8000, output: 2500, date: today}}
};
let starter = lab.scenarios[0];
const data = {catalog: null, localCatalog: null, evidenceData: null, evidenceRequested: false, localRequested: false};
const activeScenario = () => lab.scenarios[lab.active];
const editState = new WeakMap();
const identity = new WeakMap();

function componentIdentity(scenario) {
  if (!identity.has(scenario)) identity.set(scenario, new Map(scenario.nodes.map(node => [node.id, Symbol()])));
  return identity.get(scenario);
}

function inheritComponents(previous, next) {
  const identities = componentIdentity(previous);
  identity.set(next, new Map(next.nodes.map(node => [node.id, identities.get(node.id) || Symbol()])));
}
function activeState() {
  const scenario = activeScenario();
  if (!editState.has(scenario)) editState.set(scenario, {invalid: new Map(), apiReference: "", removed: null, locks: new Set(), targets: null});
  return editState.get(scenario);
}
const staleMessage = "Results are based on the last valid inputs. Correct the highlighted fields to recalculate.";

function showInvalidEdits(restoreFields = false) {
  const {invalid} = activeState();
  const notice = byId("invalid-edits");
  notice.hidden = !invalid.size;
  if (invalid.size) {
    notice.replaceChildren(h("strong", {}, staleMessage), h("ul", {class: "stat-list"}, [...invalid].map(([id, field]) =>
      h("li", {}, field.label + " · " + field.message + " ", h("button", {type: "button", class: "quiet", onclick: async () => {
        if (lab.view !== field.view) await navigate(field.view);
        if (lab.view !== field.view) return;
        const control = byId(id);
        if (!control) return;
        for (let parent = control.parentElement; parent; parent = parent.parentElement) {
          if (parent.tagName === "DETAILS") parent.open = true;
        }
        control.focus();
      }}, "Go to " + field.label)))),
    h("button", {id: "discard-invalid-edits", class: "quiet", type: "button", onclick: () => {
      invalid.clear();
      render();
      status("Invalid drafts discarded. The last valid inputs are active.");
      focusHeading();
    }}, "Discard invalid edits"));
  }
  if (restoreFields) {
    for (const [id, field] of invalid) {
      const control = byId(id);
      if (!control) continue;
      control.value = field.value;
      control.setCustomValidity(field.message);
      control.setAttribute("aria-invalid", "true");
      control.setAttribute("aria-describedby", "invalid-edits");
    }
  }
  for (const action of document.querySelectorAll("[data-requires-valid]")) {
    if (!action.disabled || action.dataset.staleDisabled === "true") {
      action.disabled = invalid.size > 0;
      action.dataset.staleDisabled = String(action.disabled);
    }
  }
}

function removeComponent(id) {
  const s = activeScenario();
  const record = {
    node: s.nodes.find(node => node.id === id),
    identity: componentIdentity(s).get(id),
    index: s.nodes.findIndex(node => node.id === id),
    edges: s.edges.filter(edge => edge.from === id || edge.to === id)
  };
  activeState().removed = record;
  return update({nodes: s.nodes.filter(node => node.id !== id),
    edges: s.edges.filter(edge => edge.from !== id && edge.to !== id)});
}

function undoComponent() {
  const s = activeScenario();
  const state = activeState();
  const record = state.removed;
  if (!record) return;
  if (s.nodes.some(node => node.id === record.node.id)) {
    status("Undo is unavailable because another component now uses that identifier.");
    return;
  }
  if (record.edges.some(edge => [edge.from, edge.to].some(id =>
    id !== record.node.id && !s.nodes.some(node => node.id === id)))) {
    status("Undo requires the original connected components.");
    return;
  }
  const nodes = [...s.nodes];
  nodes.splice(record.index, 0, record.node);
  const error = replace({...s, nodes, edges: [...s.edges, ...record.edges]}, false);
  if (!error) {
    state.removed = null;
    componentIdentity(activeScenario()).set(record.node.id, record.identity);
    render();
    byId("node-" + record.node.id).open = true;
    byId("node-" + record.node.id).querySelector("summary").focus();
  }
}

function deploymentReference(s, result, state, eligible) {
  const id = state.apiReference || s.workload.modelId;
  const explicit = eligible.find(row => row.model.model_id === id)?.model;
  const base = {...s, deployment: "api"};
  if (id) return explicit ? {model: explicit, basis: state.apiReference ? "Comparison selection" : "Explicit workload reference",
    scenario: single(base, id, nodeTypeFor(explicit))} : {basis: "The selected reference does not have a compatible catalog contract for these requirements and workload. Choose another API reference."};
  const stages = (result.scenario?.nodes || s.nodes).filter(node => node.modelId &&
    node.type !== "local" && data.catalog.byId.get(node.modelId)?.access?.official_api);
  if (stages.length === 1 && !result.auto &&
      result.graph?.rows.some(row => row.id === stages[0].id && row.calls > 0 && row.api?.ok)) {
    const [stage] = stages;
    const scenario = single(base, stage.modelId, stage.type);
    scenario.nodes[1] = {...stage, id: "primary", fee: 0, failure: 0, retries: 0};
    return {model: data.catalog.byId.get(stage.modelId), scenario, basis: "Active workflow API component"};
  }
  if (stages.length > 1 || !result.auto && (result.scenario?.nodes || s.nodes).some(node => node.type !== "source" && node.type !== "local"))
    return {basis: "Choose an API reference for this workflow."};
  const row = eligible.find(item => item.autoEligible);
  return row ? {model: row.model, scenario: single(base, row.model.model_id, nodeTypeFor(row.model)), basis: "Automatic shortlist reference"} :
    {basis: "Choose an API reference with a documented workload quote."};
}

const endpoints = () => data.catalog.models.flatMap(model => endpointOptions(model, activeScenario().workload.date));

function status(message = "") {
  const box = byId("message");
  box.hidden = !message;
  box.textContent = message;
}
function replace(s, renderNow = true, preserveIdentity = true) {
  try {
    const previous = activeScenario();
    const state = activeState();
    lab.scenarios[lab.active] = validate(s);
    state.targets = null;
    lab.diff = null;
    lab.outcomes = null;
    if (preserveIdentity) inheritComponents(previous, s);
    else state.removed = null;
    editState.set(s, state);
    status();
    if (renderNow) render();
  } catch (error) {
    status(error.message);
    return error.message;
  }
}
function update(fields) {
  return replace({...activeScenario(), ...fields});
}
function focusHeading(block = "nearest") {
  byId("view-heading")?.focus({preventScroll: true});
  byId("active-view").scrollIntoView({block});
}
async function navigate(view, scrollBlock) {
  if (!Object.hasOwn(views, view)) return;
  const request = ++viewRequest;
  if (!views[view]) {
    try {
      const {deployment, evidence, report} = await import("./review.mjs?v=20261209-launch");
      Object.assign(views, {deployment, evidence, report});
    } catch (error) {
      if (request === viewRequest) status("This workspace view could not load. Select it again to retry.");
      console.error(error);
      return;
    }
    if (request !== viewRequest) return;
  }
  lab.view = view;
  for (const control of document.querySelectorAll(".workspace-nav [data-view]")) {
    if (control.dataset.view === view) control.setAttribute("aria-current", "page");
    else control.removeAttribute("aria-current");
  }
  render();
  focusHeading(scrollBlock);
}

async function read(url) {
  const response = await fetch(url, {cache: "no-cache", credentials: "same-origin"});
  if (!response.ok) throw Error("Source data unavailable.");
  return response.json();
}
function lazy(s) {
  const wantsEvidence = ["evidence", "report"].includes(lab.view) || s.priority === "evidence";
  if (wantsEvidence && !data.evidenceRequested) {
    data.evidenceRequested = true;
    read("/data/model-evaluations.json").then(value => {
      if (!Array.isArray(value.observations) || !Array.isArray(value.benchmarks)) throw Error("Invalid evidence registry.");
      data.evidenceData = value;
      lab.diff = null;
      lab.outcomes = null;
      data.evidenceError = null;
    }).catch(() => { data.evidenceError = "The evaluation registry could not load. Catalog screening remains available."; }).finally(render);
  }
  const wantsLocal = lab.view === "deployment" ||
    (["scenarios", "report"].includes(lab.view) ? lab.scenarios : [s]).some(item =>
      item.local.artifact || item.nodes.some(node => node.type === "local"));
  if (wantsLocal && !data.localRequested) {
    data.localRequested = true;
    read("/data/local-llm-catalog.json").then(value => {
      data.localCatalog = vramFinder.validate(value);
      lab.diff = null;
      lab.outcomes = null;
      activeState().targets = null;
      data.localError = null;
    }).catch(() => { data.localError = "The Local LLM VRAM Finder catalog could not load."; }).finally(render);
  }
}
function getResult(s, found) {
  return compute(s, data.catalog, today, data.localCatalog, found.eligible);
}
function getFound(s) {
  return discovery(data.catalog, s, today, evidenceIndex(data.evidenceData, s.project));
}

let rendering = false;
let renderAgain = false;

function render() {
  if (!data.catalog) return;
  if (rendering) {
    renderAgain = true;
    return;
  }
  rendering = true;
  try {
    draw();
  } finally {
    rendering = false;
    if (renderAgain) {
      renderAgain = false;
      queueMicrotask(render);
    }
  }
}

function startPreset(project) {
  if (activeScenario() !== starter || lab.scenarios.length !== 1 || activeState().invalid.size) return;
  let next = usePreset(starter, project);
  if (project === "agent") {
    const models = getFound({...next, budget: null}).eligible.filter(row =>
      row.autoEligible && row.quote?.ok && isSuitableNode("model", row.model, next));
    if (models.length >= 2) {
      next = routed(next, models[0].model.model_id, models[1].model.model_id, .2);
      if (!replace(next, false, false)) {
        navigate("architecture", "start");
        status("Starter workflow sends 80% of traffic to the first model and 20% to the second. Add tool fees, retries and review where relevant.");
      }
      return;
    }
  }
  if (project === "local") next = {...next, deployment: "api"};
  if (!replace(next, false)) {
    navigate(project === "local" ? "deployment" : "requirements", "start");
    if (project === "agent") status("Estimates one agent model where pricing is available. Add more stages in Architecture.");
    if (project === "local") status("The API estimate uses the starter workload. Enter your own local hardware, costs and throughput to compare.");
  }
}

function draw() {
  const s = activeScenario();
  lazy(s);
  const target = byId("active-view");
  const kept = new Set([...target.querySelectorAll("details[open]")].map(node => node.id));
  const focus = target.contains(document.activeElement) ? document.activeElement.id : "";
  const selection = byId("scenario-select");
  const found = getFound(s);
  const result = getResult(s, found);
  const paired = [lab.scenarios[lab.pair.a], lab.scenarios[lab.pair.b]];
  const labels = scenarioDisplayNames(lab.scenarios);
  const apiCandidates = lab.view === "deployment" ?
    getFound({...s, deployment: "api", budget: null}).eligible.filter(row => row.quote?.ok && row.model.access?.official_api) : [];
  const pairedResults = () => paired.map((item, index) => {
    const evaluated = item === s ? result : getResult(item, getFound(item));
    return {...evaluated, scenario: {...evaluated.scenario, name: labels[index ? lab.pair.b : lab.pair.a]}};
  });
  const pairStale = paired.some(item => editState.get(item)?.invalid.size > 0);
  const ctx = {
    ...data, s, found, result, lab, today, update, replace, navigate, endpoints: endpoints(), scenarioLabels: labels,
    evaluate: item => getResult(item, getFound(item)),
    routingCandidates: () => getFound({...s, budget: null}).eligible,
    stale: activeState().invalid.size > 0,
    startPreset: s === starter && lab.scenarios.length === 1 && !recoveryOriginal ? startPreset : null,
    measurementDraft: activeState().measurementDraft,
    editMeasurementDraft: (key, value) => {
      const state = activeState();
      const draft = state.measurementDraft || {fingerprint: result.evaluationFingerprint(), values: emptyMeasurements()};
      const values = {...draft.values, [key]: value};
      try { validateMeasurements(values); } catch (error) { return error.message; }
      state.measurementDraft = {...draft, values};
      render();
    },
    restartMeasurement: () => {
      activeState().measurementDraft = {fingerprint: result.evaluationFingerprint(), values: emptyMeasurements()};
      render();
      byId("measured-tested")?.focus();
    },
    recordMeasurement: () => {
      const state = activeState();
      const draft = state.measurementDraft;
      if (state.invalid.size || !draft?.fingerprint || draft.fingerprint !== result.evaluationFingerprint()) return;
      const error = replace({...s, measurements: {...draft.values, fingerprint: draft.fingerprint}}, false);
      if (error === undefined) {
        state.measurementDraft = null;
        render();
        status("Sample recorded for this configuration. Save to retain it in this browser.");
        byId("use-measured-estimate")?.focus();
      }
    },
    decisions: activeState(),
    pairStale,
    hasInvalid: item => editState.get(item)?.invalid.size > 0,
    diff: pairStale ? null : lab.diff,
    outcomes: pairStale ? null : lab.outcomes,
    outcomeConfig: lab.outcomeConfig,
    outcomeGoal: lab.outcomeConfig[lab.outcomeConfig.mode] ?? (lab.outcomeConfig.mode === "volume" ? paired[0]?.requests : null),
    setOutcome: (key, value) => {
      lab.outcomeConfig[key] = value;
      lab.outcomes = null;
      render();
    },
    calculateOutcomes: () => {
      if (pairStale || paired.some(item => !item) || paired[0] === paired[1]) return;
      const [a, b] = pairedResults();
      lab.outcomes = outcomeComparison(a, b, ctx.evaluateFrozen, {...lab.outcomeConfig, goal: ctx.outcomeGoal});
      render();
    },
    setPair: (key, value) => {
      lab.pair[key] = value;
      lab.diff = null;
      lab.outcomes = null;
      render();
    },
    calculateDiff: () => {
      if (pairStale || paired.some(item => !item) || paired[0] === paired[1]) return;
      const [a, b] = pairedResults();
      lab.diff = scenarioDiff(a, b, {
        lineageA: componentIdentity(paired[0]), lineageB: componentIdentity(paired[1]),
        catalogDate: data.catalog.verified
      });
      render();
    },
    setDecision: (key, value) => { activeState()[key] = value; render(); },
    evaluateFrozen: item => compute(item, data.catalog, today, data.localCatalog, []),
    tryTarget: (variant, label) => {
      if (activeState().invalid.size) return;
      try {
        const next = {...variant, worksheet: "", name: (s.name + " · " + label).slice(0, 80)};
        addScenario(next);
        inheritComponents(s, next);
        render();
        focusHeading();
        status("Created a separate scenario. Save to retain it in this browser.");
      } catch (error) { status(error.message); }
    },
    removeComponent, undoComponent, canUndoComponent: Boolean(activeState().removed),
    apiReference: () => deploymentReference(s, result, activeState(), apiCandidates),
    apiReferenceOptions: () => apiCandidates.map(row => row.model),
    apiReferenceId: activeState().apiReference,
    setApiReference: id => { activeState().apiReference = id; render(); },
    retryData: kind => { data[kind + "Requested"] = false; data[kind + "Error"] = null; render(); },
    replaceWorkflow: next => {
      if (s.nodes.length > 1 && !window.confirm("Replace the current workflow? Export a scenario copy first if you want to keep it.")) return false;
      return !replace(next, true, false);
    },
    removeScenario,
    mode: value => {
      lab.mode = value;
      if (value === "quick") byId("advanced-details")?.removeAttribute("open");
      render();
    },
    toggleModels: () => { lab.allModels = !lab.allModels; render(); },
    preference: (section, key, value) => { lab[section][key] = value; render(); },
    exportJson: () => exportJson(s),
    exportReport: rows => download("sxf-decision-report-v1.json", "application/json", JSON.stringify({
      reportVersion: 1, catalogVerifiedAt: data.catalog.verified, evaluatedOn: today, scenario: s,
      outcome: result.total, ...rows
    }, null, 2)),
    exportCsv: rows => exportCsv(s, rows),
    openShare: () => openShare(s),
    addModel: (id, type) => addModel(s, id, type)
  };
  selection.replaceChildren(...labels.map((label, i) => h("option", {value: i}, label)));
  byId("new-scenario").disabled = lab.scenarios.length >= scenarioLimit;
  byId("scenario-limit").hidden = !byId("new-scenario").disabled;
  selection.value = lab.active;
  const estimatedModel = result.auto && result.scenario?.nodes.length === 2 ?
    data.catalog.byId.get(result.scenario.nodes[1].modelId) : null;
  const quoteHint = result.noCapacity ? "Illustrative local costs · " + localCapacityEvidence(result.local).label :
    result.overBudget ? "Over budget" : result.ok ?
      estimatedModel ? "Single invocation · " + estimatedModel.model : "Recurring project cost" : "Quote unavailable";
  const summary = [
    ["Estimated monthly", usd(result.total?.monthly), quoteHint],
    ["Annual recurring", usd(result.total?.annual), "12 modeled months"],
    ["Cost / accepted", usd(result.total?.costPerAccepted), result.total?.costPerAccepted == null ? "Set outcome assumptions" : "Recurring modeled cost"],
    ["Eligible models", num(found.eligible.length), found.rows.length + " catalog models screened"]
  ];
  byId("summary").replaceChildren(...summary.map(([label, amount, hint]) =>
    h("article", {class: "kpi"}, h("span", {}, label), h("strong", {}, amount), h("small", {}, hint))));
  byId("catalog-snapshot-date").textContent = data.catalog.verified || "Unavailable";
  byId("scenario-pricing-date").textContent = s.workload.date || "Unavailable";
  const priceInfo = byId("workflow-pricing");
  priceInfo.replaceChildren(workflowPricing(ctx, Boolean(priceInfo.querySelector("details[open]"))));
  const measurement = result.local?.measurement;
  const changed = measurement?.state === "changed" && lab.view !== "deployment" ?
    h("div", {class: "notice"}, "Historical throughput from a different configuration. ",
      measurement.fields.filter(field => field.changed).map(field => field.label).join(", "),
      " ", h("button", {type: "button", class: "quiet", onclick: () => navigate("deployment")}, "View throughput")) : null;
  target.replaceChildren(...views[lab.view](ctx).flat(Infinity).filter(Boolean));
  if (changed) target.firstElementChild.after(changed);
  if (lab.view === "requirements" && result.overBudget && !ctx.stale) {
    const [dominant] = costDrivers(result);
    target.firstElementChild.after(h("div", {class: "notice"},
      "Over budget by " + usd(result.total.monthly - s.budget) + ". Largest recurring expense is " + dominant[0].toLowerCase() + ". ",
      h("button", {type: "button", class: "quiet", onclick: () => {
        navigate("scenarios");
        const block = byId("decision-targets");
        block.open = true;
        block.querySelector("summary").focus();
      }}, "Explore budget targets")));
  }
  for (const id of kept) byId(id)?.setAttribute("open", "");
  showInvalidEdits(true);
  if (focus) byId(focus)?.focus({preventScroll: true});
}

function addModel(s, modelId, type) {
  if (type !== "local") type = nodeTypeFor(data.catalog.byId.get(modelId));
  if (s.nodes.length === 1) {
    replace({...s, nodes: [...s.nodes, makeNode("primary", type, modelId)],
      edges: [{from: "source", to: "primary", kind: "next", share: 1}]});
  } else if (s.nodes.length < maxNodes) {
    let n = 1;
    while (s.nodes.some(node => node.id === "step-" + n)) n++;
    replace({...s, nodes: [...s.nodes, makeNode("step-" + n, type, modelId)]});
    navigate("architecture");
    byId("node-step-" + n)?.setAttribute("open", "");
    status("Model added. Connect it to the existing workflow to include it in estimates.");
    return;
  } else {
    status("The workflow has reached the component limit.");
    return;
  }
  navigate(type === "local" ? "deployment" : "architecture");
}

function removeScenario() {
  if (lab.scenarios.length < 2) return;
  const dialog = byId("delete-dialog");
  byId("delete-scenario-name").textContent = activeScenario().name;
  dialog.returnValue = "";
  dialog.showModal();
}

function openRecovery() {
  const button = byId("download-recovery");
  let raw = recoveryOriginal;
  try { raw ??= localStorage.getItem(backupKey); } catch { /* Storage is restricted. */ }
  button.disabled = raw === null;
  byId("restore-readable").disabled = raw === null;
  byId("restore-readable").onclick = () => restoreReadable(raw);
  button.onclick = () => download("sxf-ai-project-cost-calculator-recovery.json", "application/json", raw);
  byId("recovery-status").textContent = raw === null ? "No original recovery payload is available." :
    "The original payload is available as JSON. Valid scenarios are shown in your workspace.";
  byId("recovery-dialog").showModal();
}

function restoreReadable(raw) {
  const recovered = restoreRecords(raw);
  let added = 0;
  let capped = 0;
  for (const item of recovered.scenarios) {
    const before = lab.scenarios.length;
    try {
      lab.active = importScenario(lab.scenarios, item, true, false);
      added += lab.scenarios.length - before;
    } catch { capped++; }
  }
  render();
  byId("recovery-status").textContent = added + " scenarios added. " +
    (capped ? capped + " could not fit. " : "") + "Save to keep the restored scenarios.";
}

function save() {
  try {
    saveRecords(localStorage, lab.scenarios, lab.active, recoveryOriginal);
    recoveryOriginal = null;
    if (starter === activeScenario()) {
      starter = null;
      render();
    }
    status("Saved on this browser.");
  } catch (error) {
    status(error.name === "QuotaExceededError" ? "Browser storage is full. Existing saved data is intact. Export the current scenario or open Recovery." :
      (error.name === "SecurityError" ? "Browser storage is unavailable. Export the current scenario to keep a copy." : error.message));
  }
}

function restore() {
  const warnings = [];
  try {
    const restored = restoreRecords(localStorage.getItem(storageKey));
    if (restored.scenarios.length) {
      lab.scenarios = restored.scenarios;
      lab.active = restored.active;
    }
    recoveryOriginal = restored.original;
    warnings.push(...restored.warnings);
  } catch {
    warnings.push("Browser storage is unavailable. You can still import and export scenario files.");
  }
  try {
    const fragment = location.hash.startsWith("#scenario=") ? location.hash.slice(10) : "";
    const incoming = fragment ? fromShare(fragment) : worksheetFromQuery(location.search, today);
    if (incoming) addScenario(incoming, true, !fragment);
  } catch (error) {
    warnings.push(error.message);
  }
  if (warnings.length) status(warnings.join(" "));
}

function addScenario(s, deduplicate = false, worksheetLink = false) {
  lab.active = importScenario(lab.scenarios, s, deduplicate, worksheetLink);
  if (lab.scenarios.length === 2 && lab.pair.a === lab.pair.b) lab.pair.b = 1;
}
function namedScenario(kind, name) {
  const current = activeScenario();
  const next = structuredClone(kind === "baseline" ? baseline(today) : current);
  next.worksheet = "";
  next.name = name || ({baseline: "Baseline", custom: current.name + " copy", budget: "Budget-optimized",
    growth: "Growth", reliable: "High-reliability"}[kind]).slice(0, 80);
  if (kind === "growth") next.requests = Math.min(maxRequests, Math.round(next.requests * (1 + next.economics.growth)));
  if (kind === "reliable") {
    const result = getResult(next, getFound(next));
    next.nodes = (result.scenario?.nodes || next.nodes).map(node => !Object.hasOwn(modelTypes, node.type) ? node :
      {...node, retries: Math.max(1, node.retries), failure: node.failure || 0.05});
    next.edges = result.scenario?.edges || next.edges;
    // This is an editable what-if failure assumption, never a measured reliability gain.
  }
  if (kind === "budget") {
    const found = getFound(next);
    const result = getResult(next, found);
    const {list} = routingAlternatives({
      s: next, lab, catalog: data.catalog, today, localCatalog: data.localCatalog, found, result,
      routingCandidates: () => getFound({...next, budget: null}).eligible
    });
    const cheapest = list.filter(item => item.result.ok && !item.result.overBudget && !item.result.noCapacity)
      .sort((a, b) => a.result.total.monthly - b.result.total.monthly)[0];
    if (cheapest) return {...cheapest.scenario, name: next.name};
    status("No feasible cost alternative is available for this workload.");
  }
  return next;
}

function download(name, mime, content) {
  const object = URL.createObjectURL(new Blob([content], {type: mime}));
  const anchor = h("a", {href: object, download: name});
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(object), 1000);
}
function exportJson(s) {
  download("sxf-decision-scenario-v2.json", "application/json", JSON.stringify(validate(s), null, 2));
}
function exportCsv(s, rows) {
  download("sxf-decision-report.csv", "text/csv;charset=utf-8", csv([
    ["SXF AI Project Cost Calculator", s.name], ["Format version", s.version], [],
    ["Decision factor", "Estimate or status"], ...rows.overview, [],
    ["Requirement", "Value"], ...rows.requirements, [],
    ["Cost", "USD"], ...rows.costs, [],
    ["Component", "Model", "Calls per month", "Monthly USD", "Rate basis", "Source", "Verification date"], ...rows.components, [],
    ["From", "To", "Condition", "Share"], ...rows.connectionLabels, [],
    ["Local stage", "Artifact", "Source", "Source checked", "Capacity"],
    ...rows.localStages.map(row => [row.component, row.artifact, row.source, row.checked, row.capacity]), [],
    ["Workflow component", "Model", "Lifecycle", "Model verified", "Pricing observed", "Price contract", "Pricing source", "Model source", "Screening gaps"],
    ...rows.workflowModels.map(row => [row.component, row.model, row.lifecycle, row.verifiedAt, row.pricingObservedAt,
      row.pricingBasis, row.pricingSource, row.modelSource, row.screeningGaps.join(" · ")]), [],
    ["Catalog model", "Provider", "Decision", "Reasons", "Monthly USD", "Price evidence", "Model evidence"], ...rows.candidates, [],
    ["Alternative", "Monthly USD", "Annual USD", "Trade-off"], ...rows.alternatives, [],
    ["Sample applicability", rows.measuredSample.label],
    ["Sample tested", rows.measuredSample.tested], ["Sample completed", rows.measuredSample.completed],
    ["Sample accepted", rows.measuredSample.accepted],
    ["Applicable end-to-end acceptance", rows.measuredSample.rates?.endToEnd],
    ["Sample used for estimate", rows.measuredSample.usedForEstimate ? "Yes" : "No"], [],
    ["Evaluation plan"], ...rows.evaluations, [], ...rows.budgetTargetRows, [], ...rows.scenarioDiffRows, [], ...rows.outcomeComparisonRows
  ]));
}
function openShare(s) {
  const dialog = byId("share-dialog");
  try {
    const url = new URL(location.pathname, location.origin);
    url.hash = "scenario=" + share(s);
    byId("share-link").value = url.href;
    byId("copy-status").textContent = "";
    dialog.showModal();
  } catch (error) { status(error.message); }
}

function wire() {
  byId("active-view").addEventListener("sxf-field-validity", event => {
    const {id, value, invalid, message} = event.detail;
    const target = event.target;
    const edits = activeState().invalid;
    if (invalid) {
      target.setAttribute("aria-describedby", "invalid-edits");
      edits.set(id, {value, message, view: lab.view, label: target.labels[0]?.firstChild.textContent || id});
    } else {
      target.removeAttribute("aria-describedby");
      edits.delete(id);
    }
    showInvalidEdits();
  });
  for (const control of document.querySelectorAll(".workspace-nav [data-view]")) {
    control.addEventListener("click", () => navigate(control.dataset.view));
  }
  byId("scenario-select").addEventListener("change", event => {
    lab.active = Number(event.currentTarget.value);
    status();
    render();
  });
  const scenarioDialog = byId("scenario-dialog");
  byId("new-scenario").addEventListener("click", () => {
    byId("scenario-name").value = "";
    scenarioDialog.returnValue = "";
    scenarioDialog.showModal();
  });
  scenarioDialog.addEventListener("close", () => {
    if (scenarioDialog.returnValue !== "create") return;
    try {
      const kind = byId("scenario-kind").value;
      const name = cleanDisplayText(byId("scenario-name").value.trim());
      const previous = activeScenario();
      const next = namedScenario(kind, name);
      addScenario(next);
      if (kind === "custom" || kind === "growth" || kind === "reliable") inheritComponents(previous, next);
      render();
    } catch (error) { status(error.message); }
  });
  byId("save-scenario").addEventListener("click", save);
  byId("recovery-button").addEventListener("click", openRecovery);
  for (const id of ["clear-local-data", "clear-recovery-backup"]) {
    byId(id).addEventListener("click", () => {
      const dialog = byId("clear-local-dialog");
      dialog.returnValue = "";
      dialog.dataset.scope = id === "clear-local-data" ? "all" : "backup";
      byId("clear-local-note").textContent = dialog.dataset.scope === "all" ?
        "This clears saved scenarios and recovery backups from this browser. You can export your work first." :
        "This clears the stored recovery backup. Download it first to keep its original contents.";
      dialog.showModal();
    });
  }
  byId("clear-local-dialog").addEventListener("close", event => {
    if (event.currentTarget.returnValue === "clear") {
      try {
        if (event.currentTarget.dataset.scope === "all") {
          localStorage.removeItem(storageKey);
          recoveryOriginal = null;
        }
        localStorage.removeItem(backupKey);
        byId("download-recovery").disabled = recoveryOriginal === null;
        byId("restore-readable").disabled = recoveryOriginal === null;
        byId("recovery-status").textContent = "The selected local data was cleared. The current session is still open.";
      } catch {
        byId("recovery-status").textContent = "Browser storage could not be cleared.";
      }
    }
  });
  byId("delete-dialog").addEventListener("close", event => {
    if (event.currentTarget.returnValue !== "delete" || lab.scenarios.length < 2) return;
    lab.scenarios.splice(lab.active, 1);
    lab.pair = {a: 0, b: Math.min(1, lab.scenarios.length - 1)};
    lab.diff = null;
    lab.outcomes = null;
    lab.active = Math.min(lab.active, lab.scenarios.length - 1);
    render();
    status("Scenario removed from the workspace. Save to persist this change.");
  });
  byId("start-planning").addEventListener("click", () => navigate("requirements", "start"));
  byId("report-button").addEventListener("click", () => navigate("report"));
  byId("import-button").addEventListener("click", () => byId("import-file").click());
  byId("import-file").addEventListener("change", async event => {
    const target = event.currentTarget;
    const file = target.files[0];
    if (!file) return;
    try {
      if (file.size > maxBytes) throw Error("Scenario exceeds the 48 KB import limit.");
      const before = lab.scenarios.length;
      addScenario(decode(await file.text()), true);
      status(lab.scenarios.length === before ? "This scenario already exists in this workspace." :
        "Scenario imported. Select Save to keep it on this browser.");
      render();
    } catch (error) { status(error.message); }
    finally { target.value = ""; }
  });
  const expandedForPrint = [];
  window.addEventListener("beforeprint", () => {
    if (lab.view !== "report") return;
    if (activeState().invalid.size) { document.body.classList.add("invalid-report-print"); return; }
    for (const block of document.querySelectorAll("#active-view details:not([open])")) {
      expandedForPrint.push(block);
      block.open = true;
    }
  });
  window.addEventListener("afterprint", () => {
    document.body.classList.remove("invalid-report-print");
    expandedForPrint.splice(0).forEach(block => { block.open = false; });
  });
  byId("copy-share").addEventListener("click", async () => {
    const input = byId("share-link");
    try {
      await navigator.clipboard.writeText(input.value);
      byId("copy-status").textContent = "Scenario link copied.";
    } catch {
      input.focus();
      input.select();
      byId("copy-status").textContent = "Use your system copy command to copy the selected link.";
    }
  });
}

async function init() {
  const loading = byId("lab-loading");
  try {
    const [catalog, lifecycle] = await Promise.all([read("/api/v1/models.json"), read("/data/model-lifecycle.json")]);
    if (lifecycle.schema_version !== 1 || !Array.isArray(lifecycle.transitions)) throw Error("Lifecycle data unavailable.");
    data.catalog = indexCatalog(catalog, lifecycle);
    restore();
    wire();
    // Refresh verification status without moving the saved scenario billing date.
    const checkDay = () => {
      const now = pricing.utcToday();
      if (today === now) return;
      today = now;
      lab.diff = lab.outcomes = null;
      render();
    };
    document.addEventListener("visibilitychange", checkDay);
    window.addEventListener("pageshow", checkDay);
    window.setInterval(checkDay, 60_000);
    render();
    byId("workspace").setAttribute("aria-busy", "false");
    document.querySelector(".rail").inert = false;
    byId("workspace-actions").inert = false;
  } catch (error) {
    byId("workspace").setAttribute("aria-busy", "false");
    const errorPanel = loading.isConnected ? loading : byId("active-view");
    errorPanel.replaceChildren(h("p", {}, "AI Project Cost Calculator could not load the model catalog. Your saved scenarios remain in this browser."),
      h("button", {type: "button", class: "quiet", onclick: () => location.reload()}, "Retry loading"));
    console.error(error);
  }
}
init();
