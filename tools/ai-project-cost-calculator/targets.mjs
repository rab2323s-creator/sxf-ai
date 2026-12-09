import {localCapacityEvidence} from "./local.mjs";
import {maxRequests, modelTypes, types, validate} from "./scenario.mjs";

export const targetStates = {
  within: "Already within target",
  reachable: "Reachable under stated assumptions",
  unreachable: "Not reachable through this lever alone",
  skipped: "Not evaluated",
  unknown: "Insufficient evidence",
  invalid: "Invalid scenario"
};

export function costDrivers(result) {
  if (!result.total) return [];
  const {graph, localFixed, review, graphReview, fixed} = result;
  return [
    ["Human review", graphReview + review],
    ["Workflow inference and component fees", Math.max(0, graph.variable - graphReview)],
    ["Local hardware pool", localFixed],
    ["Common fixed expenses", fixed - localFixed]
  ].sort((a, b) => b[1] - a[1]);
}

export function targetLevers(result) {
  const {scenario: s} = result;
  const levers = [{
    id: "requests", label: "Monthly requests", kind: "requests", current: s.requests,
    min: 1, max: maxRequests, scale: 1, direction: -1,
    set: (item, value) => { item.requests = value; }
  }];
  if (result.review > 0) levers.push({
    id: "project-review", label: "Project-wide review duration", kind: "minutes", current: s.economics.reviewMinutes,
    min: 0, max: 144000, scale: 100, direction: -1,
    set: (item, value) => { item.economics.reviewMinutes = value; }
  });
  const label = node => node.label || types[node.type];
  for (const [index, node] of s.nodes.entries()) {
    const row = result.graph?.rows.find(item => item.id === node.id);
    if (node.type === "review" && row?.review > 0) levers.push({
      id: "minutes-" + node.id, label: label(node) + " duration", kind: "minutes", current: node.minutes,
      min: 0, max: 144000, scale: 100, direction: -1,
      set: (item, value) => { item.nodes[index].minutes = value; }
    });
    if (!Object.hasOwn(modelTypes, node.type) || !(row?.calls > 0)) continue;
    const mayLoseMonotonicity = node.retries > 0 &&
      s.edges.some(edge => edge.from === node.id && edge.kind === "success");
    levers.push({
      id: "failure-" + node.id, label: label(node) + " failure probability", kind: "rate", current: node.failure,
      min: 0, max: 10000, scale: 10000, direction: 0,
      unsupported: mayLoseMonotonicity ? "Retries plus a success path can make cost nonmonotonic." :
        result.hasLocal ? "Changing execution paths can change the active local pool or invalidate feasibility." : null,
      set: (item, value) => { item.nodes[index].failure = value; }
    });
  }
  for (const node of s.nodes) {
    const split = s.edges.map((edge, index) => ({edge, index}))
      .filter(({edge}) => edge.kind === "route" && edge.from === node.id);
    if (split.length !== 2 || split[0].edge.to === split[1].edge.to) continue;
    const [a, b] = split;
    const target = s.nodes.find(item => item.id === b.edge.to);
    levers.push({
      id: "route-" + node.id, label: label(node) + " share to " + label(target), kind: "rate",
      current: b.edge.share / (a.edge.share + b.edge.share),
      min: 1, max: 9999, scale: 10000, direction: 0,
      limits: "Each branch retains a positive share. Quality and operating capacity require separate validation.",
      unsupported: result.hasLocal ? "Changing execution paths can change the active local pool or invalidate feasibility." : null,
      set: (item, value) => {
        item.edges[a.index].share = 1 - value;
        item.edges[b.index].share = value;
      }
    });
  }
  return levers;
}

// All levers hold price date, per-invocation workloads and the resolved graph fixed.
// Demand and review duration are affine. A split is affine in a DAG. Failure with
// zero retries is affine; with retries and no success edges, every affected
// arrival/attempt term has a nonnegative coefficient, so cost is nondecreasing.
export function budgetTargets(result, evaluate, locks = new Set()) {
  const {scenario, total} = result;
  const budget = scenario.budget;
  const answer = (state, reason, extra = {}) => ({state, reason, budget, ...extra});
  if (budget === null) return answer("skipped", "Enter a monthly budget.");
  if (!result.ok || !total || !Number.isFinite(total.monthly))
    return answer("invalid", result.error || "A complete workflow quote is required.");
  if (result.noCapacity) return answer("unknown", localCapacityEvidence(result.local).detail);
  if (total.monthly <= budget) return answer("within", null);
  const rows = targetLevers(result).map(lever => {
    const {id, label, kind, current, min, max, scale, direction, unsupported, limits} = lever;
    const output = (state, reason, extra = {}) => ({id, label, kind, current, state, reason, ...extra});
    if (locks.has(id)) return output("skipped", "Locked");
    if (result.fixed > budget) return output("unreachable", "Fixed recurring expenses already exceed the budget.");
    if (unsupported) return output("unknown", unsupported);
    const candidates = new Map();
    function probe(tick) {
      if (candidates.has(tick)) return candidates.get(tick);
      const variant = structuredClone(scenario);
      // Keep inherited observations visible without accrediting the alternative.
      delete variant.measurements.fingerprint;
      delete variant.measurements.useForEstimate;
      lever.set(variant, tick / scale);
      validate(variant);
      const estimate = evaluate(variant);
      const value = estimate.ok && !estimate.noCapacity && Number.isFinite(estimate.total?.monthly) ?
        {monthly: estimate.total.monthly, variant} : null;
      candidates.set(tick, value);
      return value;
    }
    const ends = direction === -1 ? [min] : [min, max];
    const endpoints = ends.map(tick => [tick, probe(tick)]);
    // One invalid endpoint means the cost relationship is unverified over the
    // interval (for example a dormant stage becomes active without a quote).
    if (endpoints.some(([, entry]) => !entry))
      return output("unknown", "A boundary configuration has an incomplete quote or fails the local cost and capacity checks.");
    const feasible = endpoints.filter(([, entry]) => entry.monthly <= budget)
      .sort(([a], [b]) => Math.abs(a / scale - current) - Math.abs(b / scale - current));
    if (!feasible.length) return output("unreachable", limits || "Even the lowest supported cost exceeds the budget.");
    let [[good]] = feasible;
    const step = good === min ? 1 : -1;
    let bad = step === 1 ? Math.min(max + 1, Math.ceil(current * scale)) :
      Math.max(min - 1, Math.floor(current * scale));
    if (bad >= min && bad <= max) {
      const bound = probe(bad);
      if (!bound) return output("unknown", "The current bound has an incomplete quote.");
      if (bound.monthly <= budget)
        return output("unknown", "Cost at the current bound does not establish a safe direction.");
    }
    while (Math.abs(bad - good) > 1) {
      const mid = Math.floor((good + bad) / 2);
      const estimate = probe(mid);
      if (!estimate) return output("unknown", "An intermediate quote or capacity check was incomplete.");
      if (estimate.monthly <= budget) good = mid;
      else bad = mid;
    }
    const confirmed = evaluate(probe(good).variant);
    if (!confirmed.ok || confirmed.noCapacity || !Number.isFinite(confirmed.total?.monthly) || confirmed.total.monthly > budget)
      return output("unknown", "The rounded recommendation could not be verified.");
    const target = good / scale;
    return output("reachable", limits || (kind === "requests" ?
      "Models a change in demand. It leaves efficiency and rates unchanged." : "Quality and operational impact are unknown."), {
      target, change: target - current, relative: current === 0 ? null : (target - current) / current,
      monthly: confirmed.total.monthly, savings: total.monthly - confirmed.total.monthly, scenario: confirmed.scenario
    });
  });
  return answer(rows.some(row => row.state === "reachable") ? "reachable" :
    rows.every(row => row.state === "unreachable") ? "unreachable" : "skipped", null, {
    excess: total.monthly - budget, rows
  });
}
