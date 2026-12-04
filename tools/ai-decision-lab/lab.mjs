import {baseline, decode, fromShare, share, validate, maxBytes, csv, makeNode, maxNodes, cleanDisplayText, modelTypes} from "./scenario.mjs";
import {indexCatalog, discovery, endpointOptions, pricing} from "./catalog.mjs";
import {evidenceIndex} from "./evidence.mjs";
import {compute, nodeTypeFor, vramFinder} from "./economics.mjs";
import {requirements} from "./requirements.mjs";
import {architecture, scenarios, routingAlternatives} from "./workflows.mjs";
import {deployment, evidence, report} from "./review.mjs?v=20261204-product";
import {h, num, usd} from "./dom.mjs";

import {storageKey, backupKey, restoreRecords, saveRecords, importScenario, worksheetFromQuery} from "./storage.mjs";

let recoveryOriginal = null;
const today = pricing.utcToday();
const byId = id => document.getElementById(id);
const views = {requirements, architecture, scenarios, deployment, evidence, report};
const lab = {
  view: "requirements", mode: "quick", allModels: false, scenarios: [baseline(today)], active: 0,
  routing: {premium: "", share: 0.2, failure: 0.1, retries: 0, overhead: 0},
  measuredFilter: {acceptance: null, failure: null, maxCost: null},
  sensitivity: {measure: "requests", end: {price: 2, infrastructure: 1000, failure: 0.25, cache: 1200, input: 8000, output: 2500, date: today}}
};
const data = {catalog: null, localCatalog: null, evidenceData: null, evidenceRequested: false, localRequested: false};
const activeScenario = () => lab.scenarios[lab.active];
const endpoints = () => data.catalog.models.flatMap(model => endpointOptions(model, activeScenario().workload.date));

function status(message = "") {
  const box = byId("message");
  box.hidden = !message;
  box.textContent = message;
}
function replace(s, renderNow = true) {
  try {
    lab.scenarios[lab.active] = validate(s);
    status();
    if (renderNow) render();
  } catch (error) {
    status(error.message);
  }
}
function update(fields) {
  replace({...activeScenario(), ...fields});
}
function focusHeading(block = "nearest") {
  byId("view-heading")?.focus({preventScroll: true});
  byId("active-view").scrollIntoView({block});
}
function navigate(view, scrollBlock) {
  if (!Object.hasOwn(views, view)) return;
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
      data.evidenceError = null;
    }).catch(() => { data.evidenceError = "The evaluation registry could not load. Catalog screening remains available."; }).finally(render);
  }
  const wantsLocal = lab.view === "deployment" || s.local.artifact || s.nodes.some(node => node.type === "local");
  if (wantsLocal && !data.localRequested) {
    data.localRequested = true;
    read("/data/local-llm-catalog.json").then(value => {
      data.localCatalog = vramFinder.validate(value);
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

function draw() {
  const s = activeScenario();
  lazy(s);
  const target = byId("active-view");
  const kept = new Set([...target.querySelectorAll("details[open]")].map(node => node.id));
  const focus = target.contains(document.activeElement) ? document.activeElement.id : "";
  const selection = byId("scenario-select");
  const found = getFound(s);
  const result = getResult(s, found);
  const ctx = {
    ...data, s, found, result, lab, today, update, replace, navigate, endpoints: endpoints(),
    evaluate: item => getResult(item, getFound(item)),
    routingCandidates: () => getFound({...s, budget: null}).eligible,
    apiReference: () => {
      const rows = getFound({...s, deployment: "api", budget: null}).eligible;
      return rows.find(row => s.workload.modelId && row.model.model_id === s.workload.modelId) ||
        (!s.workload.modelId ? rows.find(row => row.autoEligible) : undefined);
    },
    retryData: kind => { data[kind + "Requested"] = false; data[kind + "Error"] = null; render(); },
    replaceWorkflow: next => {
      if (s.nodes.length > 1 && !window.confirm("Replace the current workflow? Export a scenario copy first if you want to keep it.")) return false;
      replace(next);
      return true;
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
  selection.replaceChildren(...lab.scenarios.map((scenario, i) => h("option", {value: i}, scenario.name)));
  selection.value = lab.active;
  const estimatedModel = result.auto && result.scenario?.nodes.length === 2 ?
    data.catalog.byId.get(result.scenario.nodes[1].modelId) : null;
  const quoteHint = result.noCapacity ? "Illustrative local pool · costs or capacity unverified" :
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
  target.replaceChildren(...views[lab.view](ctx).flat(Infinity).filter(Boolean));
  for (const id of kept) byId(id)?.setAttribute("open", "");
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
  button.onclick = () => download("sxf-decision-lab-recovery.json", "application/json", raw);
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
      lab.active = importScenario(lab.scenarios, item, true);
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
    if (incoming) addScenario(incoming, true);
  } catch (error) {
    warnings.push(error.message);
  }
  if (warnings.length) status(warnings.join(" "));
}

function addScenario(s, deduplicate = false) {
  lab.active = importScenario(lab.scenarios, s, deduplicate);
}
function namedScenario(kind, name) {
  const current = activeScenario();
  const next = structuredClone(kind === "baseline" ? baseline(today) : current);
  next.worksheet = "";
  next.name = name || ({baseline: "Baseline", custom: current.name + " copy", budget: "Budget-optimized",
    growth: "Growth", reliable: "High-reliability"}[kind]).slice(0, 80);
  if (kind === "growth") next.requests = Math.min(100_000_000, Math.round(next.requests * (1 + next.economics.growth)));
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
    ["SXF AI Decision Lab", s.name], ["Format version", s.version], [],
    ["Decision factor", "Estimate or status"], ...rows.overview, [],
    ["Requirement", "Value"], ...rows.requirements, [],
    ["Cost", "USD"], ...rows.costs, [],
    ["Component", "Model", "Calls per month", "Monthly USD", "Rate basis", "Source", "Verification date"], ...rows.components, [],
    ["From", "To", "Condition", "Share"], ...rows.connections, [],
    ["Catalog model", "Provider", "Decision", "Reasons", "Monthly USD", "Price evidence", "Model evidence"], ...rows.candidates, [],
    ["Alternative", "Monthly USD", "Annual USD", "Trade-off"], ...rows.alternatives, [],
    ["Evaluation plan"], ...rows.evaluations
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
      addScenario(namedScenario(kind, name));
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
    for (const block of document.querySelectorAll("#active-view details:not([open])")) {
      expandedForPrint.push(block);
      block.open = true;
    }
  });
  window.addEventListener("afterprint", () => expandedForPrint.splice(0).forEach(block => { block.open = false; }));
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
    byId("catalog-note").textContent = "Catalog snapshot " + (data.catalog.verified || "date unavailable") + " · verification varies by model";
    render();
    byId("workspace").setAttribute("aria-busy", "false");
    document.querySelector(".rail").inert = false;
    byId("workspace-actions").inert = false;
  } catch (error) {
    byId("workspace").setAttribute("aria-busy", "false");
    const errorPanel = loading.isConnected ? loading : byId("active-view");
    errorPanel.replaceChildren(h("p", {}, "Decision Lab could not load the model catalog. Your saved scenarios remain in this browser."),
      h("button", {type: "button", class: "quiet", onclick: () => location.reload()}, "Retry loading"));
    console.error(error);
  }
}
init();
