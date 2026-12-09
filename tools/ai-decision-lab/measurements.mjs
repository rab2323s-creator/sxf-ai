import {modelTypes} from "./scenario.mjs";

const sorted = items => [...items].sort();
const compare = (a, b) => a < b ? -1 : a > b ? 1 : 0;
const edgeKey = ({from, to, kind}) => [from, to, kind].join("/");
export const sampleLabels = {
  none: "No recorded sample",
  unverified: "Unverified historical sample",
  unavailable: "Recorded sample · configuration unavailable",
  changed: "Historical sample · configuration changed",
  applicable: "Recorded sample applies to this configuration"
};

// The versioned canonical projection is an exact fingerprint. It avoids hashes
// with collisions and excludes display labels, fees and other financial inputs.
export function evaluationFingerprint(s, graph, modelWorkload) {
  if (!graph) return null;
  const e = s.economics;
  const routeTotals = new Map();
  const edges = [...s.edges].sort((a, b) => compare(edgeKey(a), edgeKey(b)));
  for (const {from, kind, share} of edges) {
    if (kind === "route") routeTotals.set(from, (routeTotals.get(from) || 0) + share);
  }
  const nodes = [...s.nodes].sort((a, b) => compare(a.id, b.id));
  const workloads = nodes.map(node => {
    if (node.type === "local") {
      const w = node.custom ? node : s.workload;
      return [w.input, w.cached, w.cacheWrite, w.output];
    }
    return Object.hasOwn(modelTypes, node.type) ? modelWorkload(node) : [];
  });
  if (workloads.some(w => w === null)) return null;
  const local = s.local;
  return "sxf-evaluation-v1:" + JSON.stringify([
    s.project, s.concurrency, sorted(s.inputMedia), sorted(s.outputMedia),
    e.reviewRate > 0 ? [e.reviewRate, e.reviewMinutes] : [],
    nodes.some(node => node.type === "local") ? [local.artifact, local.runtime, local.vram, local.context, local.workload, local.devices] : [],
    nodes.map((node, i) => [node.id, node.type, node.modelId, node.failure, node.retries,
      node.type === "review" ? node.minutes : null, workloads[i]]),
    edges.map(({from, to, kind, share}) => [from, to, kind, kind === "route" ? share / routeTotals.get(from) : null])
  ]);
}

export function measured(s) {
  const {tested, completed, accepted, cost} = s.measurements;
  return {completion: tested > 0 && completed !== null ? completed / tested : null,
    acceptance: completed > 0 && accepted !== null ? accepted / completed : null,
    outcomeCost: accepted > 0 && cost !== null ? cost / accepted : null};
}

export function sampleApplicability(s, fingerprint) {
  const {fingerprint: recorded, useForEstimate, tested, completed, accepted, cost, notes, ...observations} = s.measurements;
  const present = [tested, completed, accepted, cost, ...Object.values(observations)].some(value => value != null) || Boolean(notes);
  const state = !present ? "none" : !recorded ? "unverified" : !fingerprint ? "unavailable" :
    recorded === fingerprint ? "applicable" : "changed";
  return {state, label: sampleLabels[state], tested, completed, accepted, cost, notes,
    rates: state === "applicable" ? {...measured(s), endToEnd: accepted / tested} : null,
    usedForEstimate: state === "applicable" && Boolean(useForEstimate)};
}
