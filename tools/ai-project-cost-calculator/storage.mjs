import {baseline, decode, scenarioLimit, usePreset, validate} from "./scenario.mjs";

export const storageKey = "sxf-decision-lab-v1";
export const backupKey = "sxf-decision-lab-recovery";
const maxWorkspaceSize = 960_000;

export function restoreRecords(raw) {
  const result = {scenarios: [], active: 0, warnings: [], original: null};
  if (raw === null) return result;
  let workspace;
  try {
    if (raw.length > maxWorkspaceSize) throw Error("Saved workspace exceeds its size limit.");
    workspace = JSON.parse(raw);
    if (!Array.isArray(workspace?.scenarios) || !workspace.scenarios.length)
      throw Error("Saved workspace has no scenario list.");
  } catch {
    return {...result, original: raw, warnings: ["Saved data could not be read. Download the original payload from Recovery."]};
  }
  let skipped = 0;
  let migrated = false;
  workspace.scenarios.forEach((value, index) => {
    try {
      if (result.scenarios.length >= scenarioLimit) throw Error("Workspace limit");
      const item = decode(JSON.stringify(value));
      if (index === workspace.active) result.active = result.scenarios.length;
      result.scenarios.push(item);
      migrated ||= value.version !== item.version;
    } catch { skipped++; }
  });
  const invalidActive = !Number.isInteger(workspace.active) || workspace.active < 0 ||
    workspace.active >= workspace.scenarios.length;
  if (skipped || migrated || invalidActive) result.original = raw;
  if (skipped) result.warnings.push("Restored " + result.scenarios.length + " saved scenarios. " +
    skipped + " unreadable or excess records are in the original Recovery payload.");
  if (migrated) result.warnings.push("Older scenarios were migrated. The original workspace is available in Recovery.");
  return result;
}

export function saveRecords(storage, scenarios, active, original) {
  const encoded = JSON.stringify({active, scenarios: scenarios.map(validate)});
  if (encoded.length > maxWorkspaceSize) throw Error("This workspace is too large to save. Export scenarios individually.");
  if (original !== null) {
    const existing = storage.getItem(backupKey);
    if (existing !== null && existing !== original)
      throw Error("Recovery already holds a different original workspace. Download and clear that backup before saving.");
    storage.setItem(backupKey, original);
  }
  storage.setItem(storageKey, encoded);
}

function sorted(value) {
  if (Array.isArray(value)) return value.map(sorted);
  if (!value || typeof value !== "object") return value;
  return Object.fromEntries(Object.keys(value).sort().map(key => [key, sorted(value[key])]));
}

export function scenarioDisplayNames(scenarios) {
  const reserved = new Set(scenarios.map(scenario => scenario.name));
  const occurrences = new Map();
  return scenarios.map(({name}) => {
    const seen = occurrences.get(name) || 0;
    occurrences.set(name, seen + 1);
    if (!seen && scenarios.filter(item => item.name === name).length === 1) return name;
    let suffix = seen + 1;
    while (reserved.has(name + " (" + suffix + ")")) suffix++;
    const label = name + " (" + suffix + ")";
    reserved.add(label);
    return label;
  });
}

export function importScenario(scenarios, scenario, deduplicate = false, worksheetLink = deduplicate) {
  validate(scenario);
  if (deduplicate) {
    // Only a pristine worksheet link may reopen an existing worksheet by identity.
    // Shared or imported edits, selections and evidence must survive as distinct records.
    const canonical = JSON.stringify(sorted(scenario));
    const pristine = worksheetLink && scenario.worksheet && JSON.stringify(sorted(worksheetFromQuery(
      new URLSearchParams({v: "1", project: scenario.project, deployment: scenario.deployment, priority: scenario.priority}).toString(),
      scenario.workload.date))) === canonical;
    const existing = scenarios.findIndex(item =>
      (pristine && (item.worksheet === scenario.worksheet ||
        (!item.worksheet && item.name === scenario.name && item.project === scenario.project &&
          item.deployment === scenario.deployment && item.priority === scenario.priority))) ||
      JSON.stringify(sorted(item)) === canonical);
    if (existing >= 0) return existing;
  }
  if (scenarios.length >= scenarioLimit)
    throw Error("The workspace has 12 scenarios. Existing scenarios are available. Export or remove one before importing another.");
  scenarios.push(scenario);
  return scenarios.length - 1;
}

export function worksheetFromQuery(search, today) {
  if (search.length > 1024) return null;
  const params = new URLSearchParams(search);
  const project = params.get("project");
  if (params.get("v") !== "1" || !["general", "coding", "rag", "agent", "support", "research"].includes(project)) return null;
  const deployment = params.get("deployment") === "local" ? "local" : "api";
  const preference = params.get("priority");
  const priority = ["cost", "privacy"].includes(preference) ? preference : "evidence";
  return {...usePreset(baseline(today), project), name: "Model selection worksheet", deployment, priority,
    worksheet: [project, deployment, priority].join("/")};
}
