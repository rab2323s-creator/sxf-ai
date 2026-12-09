import "../../assets/project-economics.js";
import "../local-llm-vram-finder/selector.js";

export const vramFinder = globalThis.SXFLocalVRAM;
export const monthlyHours = 730;

function relevantNodes(s) {
  return s.nodes.filter(node => node.type === "local");
}

function tokenShape(w) {
  return [w.input, w.cached, w.cacheWrite, w.output];
}

const capacityFields = ["Artifact", "Screening context", "GPU memory per device", "Runtime workload",
  "Hardware and runtime identity", "Project workflow", "Evaluation concurrency", "Required capabilities",
  "Input modalities", "Output modalities", "Tokens per invocation (input/cached/cache write/output)"];

export function capacityKey(s) {
  const local = s.local;
  const shapes = relevantNodes(s).map(node => tokenShape(node.custom ? node : s.workload));
  if (!shapes.length) shapes.push(tokenShape(s.workload));
  const distinct = [...new Set(shapes.map(values => values.join("/")))].sort();
  return JSON.stringify([local.artifact, local.context, local.vram, local.workload, local.runtime, s.project, s.concurrency, [...s.required].sort(),
    [...s.inputMedia].sort(), [...s.outputMedia].sort(), distinct]);
}

export function measurementContext(s, key = capacityKey(s)) {
  const {throughput, capacityKey: saved} = s.local;
  if (throughput === null) return {state: "unavailable", throughput, fields: []};
  if (saved === key) return {state: "valid", throughput, fields: []};
  let recorded;
  try { recorded = JSON.parse(saved); } catch { recorded = null; }
  const current = JSON.parse(key);
  const fields = Array.isArray(recorded) && recorded.length === capacityFields.length ?
    capacityFields.map((label, index) => ({label, recorded: recorded[index], current: current[index],
      changed: JSON.stringify(recorded[index]) !== JSON.stringify(current[index])})) : [];
  return {state: "changed", throughput, fields};
}

export function localEstimate(s, localCatalog, invocations = s.requests, nodes = relevantNodes(s), catalog) {
  const {local} = s;
  const artifact = localCatalog?.find(row => row.id === local.artifact);
  const memory = artifact ? vramFinder.estimate(artifact, local.context, local.workload) : null;
  const selectedNodes = nodes.length ? nodes : relevantNodes(s);
  const workloads = selectedNodes.length ? selectedNodes.map(node => node.custom ? node : s.workload) : [s.workload];
  const requiredContext = Math.max(s.context, ...workloads.map(w => tokenShape(w).reduce((a,b) => a+b, 0)));
  const contextFits = local.context >= requiredContext;
  const memoryFits = memory ? local.vram > 0 && memory.total <= local.vram : null;
  const needsVision = s.inputMedia.includes("image") || s.required.includes("vision");
  const needsCoding = s.required.includes("coding");
  const unsupportedTask = s.inputMedia.some(media => media !== "text" && media !== "image") ||
    s.outputMedia.some(media => media !== "text" && media !== "code");
  const runtimeFits = Boolean(artifact?.workloads.includes(local.workload) && !unsupportedTask &&
    (!needsVision || local.workload === "vision") && (!needsCoding || artifact.workloads.includes("coding")));
  const modelFits = selectedNodes.every(node => !node.modelId || Boolean(artifact?.sxfUrl &&
    artifact.sxfUrl === catalog?.byId.get(node.modelId)?.sxf_url &&
    catalog.byId.get(node.modelId).access?.self_hostable === true));
  const compatible = Boolean(memoryFits && contextFits && runtimeFits && modelFits);
  const activeSeconds = monthlyHours * local.utilization * 3600;
  const key = capacityKey(s);
  const measurement = measurementContext(s, key);
  const measured = measurement.state === "valid" ? local.throughput : null;
  const maxInvocations = measured > 0 ? measured * local.devices * activeSeconds : null;
  const requiredRate = activeSeconds > 0 ? invocations / activeSeconds : null;
  const requiredDevices = measured > 0 && requiredRate !== null ? Math.ceil(requiredRate / measured) : null;
  const capacityFits = maxInvocations === null ? null : invocations <= maxInvocations;
  const hardware = local.devices * local.acquisition / local.months;
  const watts = local.idleWatts * (1 - local.utilization) + local.activeWatts * local.utilization;
  const energy = local.devices * monthlyHours * watts / 1000 * local.powerPrice;
  const perDeviceTotal = hardware + energy + local.devices * local.deviceHosting;
  const shared = local.hosting + local.maintenance + local.operations;
  const monthly = perDeviceTotal + shared;
  const costsDefined = local.costsConfirmed || monthly > 0;
  return {artifact, memory, memoryFits, contextFits, requiredContext, runtimeFits, modelFits, compatible, key, measurement,
    invocations, measured, requiredRate, requiredDevices, capacityFits, maxInvocations, hardware, energy,
    perDeviceTotal, shared, monthly, costsDefined, costsConfirmed: local.costsConfirmed,
    feasible: compatible && capacityFits === true && local.costsConfirmed,
    availableHours: monthlyHours * local.utilization, requiredRequestsPerSecond: requiredRate};
}

export function localCapacityEvidence(local) {
  const {measurement, capacityFits, maxInvocations, costsConfirmed} = local;
  const throughputStatus = {
    unavailable: "Throughput missing",
    changed: "Historical throughput from a different configuration",
    valid: "Entered throughput applies to this configuration"
  }[measurement.state];
  const state = capacityFits === false ? "insufficient" : !local.feasible ? "unverified" : "sufficient";
  const label = {
    insufficient: "Insufficient estimated capacity",
    unverified: "Capacity estimate unavailable for comparison",
    sufficient: "Capacity sufficient under entered assumptions"
  }[state];
  const costsStatus = costsConfirmed ? "Costs confirmed by user" : "Costs awaiting user confirmation";
  return {state, label, throughputStatus, costsStatus, costsConfirmed, maxInvocations,
    throughput: measurement.throughput, throughputSource: measurement.throughput === null ? null : "User-entered",
    applicability: measurement.state,
    detail: [label, throughputStatus, local.compatible ? null : "Artifact or workload compatibility unsupported or unknown", costsStatus]
      .filter(Boolean).join(" · ")};
}

export function equivalentComparison(s, cloud, local) {
  const cloudInference = cloud?.graph?.complete ? cloud.graph.variable : null;
  const sharedFixed = s.economics.infrastructure + s.economics.storage + s.economics.operations + s.economics.maintenance;
  const {reviewRate, reviewMinutes, reviewHourly, build} = s.economics;
  const review = globalThis.SXFProjectEconomics.reviewCost(s.requests, reviewRate, reviewMinutes, reviewHourly);
  const available = local.feasible && cloudInference !== null;
  const cloudRate = cloudInference === null ? null : cloudInference / s.requests;
  const threshold = available && cloudRate > 0 ? Math.max(1, Math.ceil(local.monthly / cloudRate)) : null;
  const breakEven = threshold !== null && threshold <= local.maxInvocations ? threshold : null;
  const crossover = !available ? null : cloudRate === 0 ? (local.monthly === 0 ? "tie" : "api-zero") :
    local.monthly === 0 && breakEven === 1 ? "local-zero" : null;
  return {cloudInference, sharedFixed, review, build, breakEven, crossover,
    cloudTotal: cloudInference === null ? null : cloudInference + sharedFixed + review,
    localTotal: available ? local.monthly + sharedFixed + review : null};
}
