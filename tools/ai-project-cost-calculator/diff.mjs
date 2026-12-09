import {localCapacityEvidence} from "./local.mjs";
import {sampleApplicability, sampleLabels} from "./measurements.mjs";
import {edgeKinds, presets, types} from "./scenario.mjs";

const componentName = node => node?.label || types[node?.type] || "Missing component";
const fieldLabels = {
  requests: "Monthly requests", budget: "Monthly budget", project: "Project type",
  inputMedia: "Input modalities", outputMedia: "Output modalities", required: "Capabilities",
  context: "Context tokens", maxOutput: "Maximum output tokens", historical: "Include historical models",
  verifiedOnly: "Require current verification", nativeContract: "Native workload class", priceFactor: "Price multiplier",
  modelId: "Model", input: "Uncached input tokens", cached: "Cached input tokens", cacheWrite: "Cache-write tokens",
  output: "Output tokens", cacheKind: "Cache-write billing", date: "Pricing date (UTC)", tier: "Service tier",
  dimension: "Billing dimension", units: "Billed units per call", reviewRate: "Project review share",
  reviewMinutes: "Project review minutes", reviewHourly: "Reviewer hourly cost", reviewLayers: "Review scope",
  build: "One-time implementation", completion: "Completion rate", acceptance: "Conditional acceptance rate",
  value: "Value per accepted outcome", growth: "Request growth", throughput: "Recorded invocations per second",
  artifact: "Artifact", vram: "GPU memory per device", utilization: "Active time share", capacityKey: "Measured configuration",
  runtime: "Hardware and runtime identity", failure: "Failure per attempt", retries: "Extra retries",
  fee: "Fee per invocation", minutes: "Review minutes", hourly: "Reviewer hourly cost", custom: "Custom billing workload"
};
const pretty = key => fieldLabels[key] ||
  key.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/^./, c => c.toUpperCase());

function changedFields(group, a, b, omit = []) {
  return [...new Set([...Object.keys(a || {}), ...Object.keys(b || {})])].flatMap(key => {
    if (omit.includes(key)) return [];
    const before = a?.[key], after = b?.[key];
    if (JSON.stringify(before) === JSON.stringify(after)) return [];
    return [{group, key, label: pretty(key), before, after}];
  });
}

function matchComponents(before, after, lineageA, lineageB) {
  const remainsA = new Set(before.nodes);
  const remainsB = new Set(after.nodes);
  const pairs = [];
  function match(a, b, state = "Matched") {
    if (a) remainsA.delete(a);
    if (b) remainsB.delete(b);
    pairs.push({a, b, state});
  }
  for (const a of before.nodes) {
    const identity = lineageA?.get(a.id);
    if (!identity) continue;
    const b = [...remainsB].find(item => lineageB?.get(item.id) === identity);
    if (b) match(a, b);
  }
  const normalizedLabel = node => node.label.trim().toLowerCase();
  const role = node => JSON.stringify([node.type, node.modelId]);
  for (const by of [node => JSON.stringify([role(node), normalizedLabel(node)]), role]) {
    const counts = (nodes, key) => [...nodes].filter(node => by(node) === key);
    for (const a of remainsA) {
      const key = by(a);
      const candidates = counts(remainsB, key);
      if (candidates.length !== 1 || counts(remainsA, key).length !== 1) continue;
      const [b] = candidates;
      if (by === role && a.label && b.label && normalizedLabel(a) !== normalizedLabel(b)) continue;
      match(a, b);
    }
  }
  // Compute ambiguity before removing any unmatched nodes so both sides agree.
  const ambiguous = (node, across, own) => [...across].some(item => role(item) === role(node)) &&
    ([...own].filter(item => role(item) === role(node)).length > 1 ||
      [...across].filter(item => role(item) === role(node)).length > 1);
  const unmatchedA = [...remainsA].map(node => [node, ambiguous(node, remainsB, remainsA)]);
  const unmatchedB = [...remainsB].map(node => [node, ambiguous(node, remainsA, remainsB)]);
  unmatchedA.forEach(([node, uncertain]) => match(node, null, uncertain ? "Ambiguous" : "Removed"));
  unmatchedB.forEach(([node, uncertain]) => match(null, node, uncertain ? "Ambiguous" : "Added"));
  return pairs;
}

function changesInConnections(before, after, pairs) {
  const nodePairs = index => new Map(pairs.flatMap((pair, i) => pair[index] ? [[pair[index].id, i]] : []));
  const links = (scenario, ids) => new Map(scenario.edges.map(edge => [JSON.stringify([ids.get(edge.from) ?? edge.from, ids.get(edge.to) ?? edge.to, edge.kind]), edge]));
  const a = links(before, nodePairs("a"));
  const b = links(after, nodePairs("b"));
  return [...new Set([...a.keys(), ...b.keys()])].flatMap(key => {
    const old = a.get(key), next = b.get(key);
    if (old && next && (old.kind !== "route" || old.share === next.share)) return [];
    const [from, to, kind] = JSON.parse(key);
    return [{
      from: componentName(pairs[from]?.b || pairs[from]?.a), to: componentName(pairs[to]?.b || pairs[to]?.a),
      condition: edgeKinds[kind], change: !old ? "Added" : !next ? "Removed" : "Changed",
      before: old?.kind === "route" ? old.share : null, after: next?.kind === "route" ? next.share : null
    }];
  });
}

function costBridge(a, b, pairs, monthly) {
  const index = result => new Map(result.graph.rows.map(row => [row.id, row]));
  const rowsA = index(a), rowsB = index(b);
  const bridge = pairs.flatMap(({a: nodeA, b: nodeB, state}) => {
    const x = rowsA.get(nodeA?.id), y = rowsB.get(nodeB?.id);
    const delta = (y?.monthly || 0) - (x?.monthly || 0);
    if (!delta && (!x || !y || x.calls === y.calls)) return [];
    const label = componentName(nodeB || nodeA);
    if (!x || !y) return [{label, delta, state}];
    const qa = x.calls, qb = y.calls;
    // A dormant stage has no quote. Its zero spend is known, but its unit
    // cost is not. Preserve the observed difference without inventing a rate.
    const priced = qa > 0 && qb > 0;
    const ua = priced ? x.monthly / qa : null, ub = priced ? y.monthly / qb : null;
    return [{label, state, delta, quantity: priced ? (qb - qa) * (ua + ub) / 2 : null,
      unitCost: priced ? (ub - ua) * (qa + qb) / 2 : null}];
  });
  for (const [label, delta] of [
    ["Project-wide review", b.review - a.review], ["Local hardware pool", b.localFixed - a.localFixed],
    ...["infrastructure", "storage", "operations", "maintenance"].map(key =>
      [pretty(key), b.scenario.economics[key] - a.scenario.economics[key]])
  ]) if (delta) bridge.push({label, delta, state: "Expense"});
  return {rows: bridge, display: roundedBridge(bridge, monthly)};
}

// Symmetric cent rounding plus a visible residual keeps displayed rows additive.
const cents = value => Math.sign(value) * Math.round(Math.abs(value) * 100) || 0;
export const roundBridgeAmount = value => cents(value) / 100;

export function roundedBridge(rows, total) {
  const rounded = rows.map(row => ({...row, displayDelta: cents(row.delta) / 100}));
  const adjustment = cents(total) - rows.reduce((sum, row) => sum + cents(row.delta), 0);
  if (adjustment) rounded.push({label: "Display rounding", state: "Rounding", displayDelta: adjustment / 100});
  return rounded;
}

export function scenarioDiff(a, b, {lineageA, lineageB, catalogDate} = {}) {
  const before = a.scenario, after = b.scenario;
  if (before === after) lineageA = lineageB = new Map(before.nodes.map(node => [node.id, node]));
  const pairs = matchComponents(before, after, lineageA, lineageB);
  const assumptions = [
    ...changedFields("Project", before, after, ["version", "name", "worksheet", "workload", "economics", "nodes", "edges", "local", "measurements"]),
    ...changedFields("Billing workload", before.workload, after.workload),
    ...changedFields("Economics and outcomes", before.economics, after.economics),
    ...changedFields("Local deployment", before.local, after.local, ["capacityKey"]),
    ...changedFields("Measured outcomes", before.measurements, after.measurements, ["fingerprint", "useForEstimate"])
  ].map(row => row.key === "project" ? {...row, before: presets[row.before]?.label, after: presets[row.after]?.label} : row);
  const components = pairs.flatMap(({a: x, b: y, state}) => {
    const label = componentName(y || x);
    const changes = x && y ? changedFields(label, x, y, ["id"]) : [];
    return !x || !y || changes.length ? [{label, from: x?.id, to: y?.id,
      state: state === "Matched" ? "Modified" : state, changes}] : [];
  });
  const sides = [a, b].map(result => {
    const sample = sampleApplicability(result.scenario, result.evaluationFingerprint?.());
    const capacity = result.hasLocal ? localCapacityEvidence(result.local) : null;
    return {
      name: result.scenario.name, pricingDate: result.scenario.workload.date, catalogDate,
      localState: capacity?.throughputStatus || "No active local stage",
      sampleState: sampleLabels[sample.state],
      localFeasibility: capacity ? capacity.label + " · " + capacity.costsStatus : "No active local stage",
      localCapacity: capacity,
      completion: sample.usedForEstimate ? sample.rates.completion : result.scenario.economics.completion ?? result.modeledCompletion,
      conditionalAcceptance: sample.usedForEstimate ? sample.rates.acceptance : result.scenario.economics.acceptance
    };
  });
  const warnings = ["Both scenarios are recalculated using available catalog records and their configured pricing dates."];
  if (sides[0].pricingDate !== sides[1].pricingDate) warnings.push("The pricing dates differ.");
  if (a.noCapacity || b.noCapacity) warnings.push("Local pool costs are illustrative where the cost comparison is unavailable.");
  if (components.some(row => row.state === "Ambiguous")) warnings.push("Repeated components could not be matched reliably.");
  if (sides.some(side => side.completion == null || side.conditionalAcceptance == null))
    warnings.push("At least one scenario lacks complete outcome assumptions.");
  const output = {sides, warnings, assumptions, components, connections: changesInConnections(before, after, pairs)};
  if (!a.ok || !b.ok) return {...output, error: "A complete quote is required for both sides. " + [a.error, b.error].filter(Boolean).join(" ")};
  const monthly = b.total.monthly - a.total.monthly;
  const implementation = after.economics.build - before.economics.build;
  return {...output, monthly, annual: b.total.annual - a.total.annual, implementation,
    firstYear: b.total.firstYear - a.total.firstYear, bridge: costBridge(a, b, pairs, monthly)};
}
