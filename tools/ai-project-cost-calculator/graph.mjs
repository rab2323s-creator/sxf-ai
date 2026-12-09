import {edgeKinds, modelTypes, types} from "./scenario.mjs";

const sameShare = sum => Math.abs(sum - 1) <= 0.00001;

export function layout(nodes, edges) {
  const byId = new Map(nodes.map(node => [node.id, node]));
  if (byId.size !== nodes.length || byId.get("source")?.type !== "source" ||
      nodes.filter(node => node.type === "source").length !== 1) {
    throw Error("The workflow needs one incoming requests component and unique component IDs.");
  }
  const outgoing = new Map(nodes.map(node => [node.id, []]));
  const keys = new Set();
  for (const edge of edges) {
    const key = [edge.from, edge.to, edge.kind].join("/");
    const from = byId.get(edge.from);
    if (!from || !byId.has(edge.to) || edge.to === "source" || edge.from === edge.to || keys.has(key) ||
        !Object.hasOwn(edgeKinds, edge.kind)) throw Error("A connection is invalid or duplicated.");
    if (edge.kind === "failure" && from.type === "source") throw Error("Incoming requests cannot take a failure path.");
    if (edge.kind === "route" && !(edge.share > 0 && edge.share <= 1)) throw Error("Route shares must be greater than zero.");
    outgoing.get(edge.from).push(edge);
    keys.add(key);
  }

  const visiting = new Set();
  const visited = new Set();
  const order = [];
  function visit(id) {
    if (visiting.has(id)) throw Error("The workflow contains a cycle. Use bounded retries on the component.");
    if (visited.has(id)) return;
    visiting.add(id);
    for (const edge of outgoing.get(id)) visit(edge.to);
    visiting.delete(id);
    visited.add(id);
    order.push(id);
  }
  visit("source");
  if (visited.size !== nodes.length) throw Error("Every component must be reachable from incoming requests.");

  const routeTotals = new Map();
  for (const [id, links] of outgoing) {
    const routes = links.filter(edge => edge.kind === "route");
    const total = routes.reduce((sum, edge) => sum + edge.share, 0);
    if (routes.length && !sameShare(total)) {
      throw Error((byId.get(id).label || types[byId.get(id).type]) + " route shares must total 100%.");
    }
    if (routes.length) routeTotals.set(id, total);
  }
  return {byId, outgoing, routeTotals, order: order.reverse()};
}

export function retries(failure, additionalAttempts) {
  let count = 1;
  let chance = 1;
  for (let attempt = 0; attempt < additionalAttempts; attempt++) {
    chance *= failure;
    count += chance;
  }
  return {count, terminalFailure: chance * failure};
}

// Each active incoming connection invokes its target. Parallel branches both execute.
// Failures are independent per attempt. End-to-end acceptance comes from scenario inputs.
export function simulate(s, quoteNode, reviewCost) {
  const {byId, outgoing, routeTotals, order} = layout(s.nodes, s.edges);
  if (order.length === 1) throw Error("Add a model or workflow component before estimating architecture costs.");
  const arrivals = new Map([["source", {reach: 1, fallbackReach: 0}]]);
  const depth = new Map([["source", 0]]);
  const rows = [];
  for (const id of order) {
    const node = byId.get(id);
    const {reach, fallbackReach} = arrivals.get(id);
    const {count, terminalFailure} = retries(node.failure, node.retries);
    const api = Object.hasOwn(modelTypes, node.type) && reach > 0 ? quoteNode(node) : {ok: true, total: 0};
    const labor = node.type === "review" ? reviewCost(1, 1, node.minutes, node.hourly) : 0;
    const fee = node.fee + labor;
    const base = api.ok ? api.total + fee : null;
    const calls = reach * count * s.requests;
    rows.push({
      id, node, depth: depth.get(id), reach, fallbackReach, calls, terminalFailure, api, review: labor * calls, reviewInitial: labor * reach * s.requests,
      monthly: base === null ? null : base * calls,
      direct: api.ok ? api.total * reach * s.requests : null,
      overhead: fee * reach * s.requests,
      retry: base === null ? null : base * reach * (count - 1) * s.requests,
      fallback: base === null ? null : base * fallbackReach * count * s.requests
    });
    for (const edge of outgoing.get(id)) {
      const multiplier = {next: 1, route: edge.share / routeTotals.get(id), success: 1 - terminalFailure, failure: terminalFailure}[edge.kind];
      const contribution = reach * multiplier;
      const previous = arrivals.get(edge.to) || {reach: 0, fallbackReach: 0};
      arrivals.set(edge.to, {
        reach: previous.reach + contribution,
        fallbackReach: previous.fallbackReach + (edge.kind === "failure" ? contribution : fallbackReach * multiplier)
      });
      depth.set(edge.to, Math.max(depth.get(edge.to) || 0, depth.get(id) + 1));
    }
  }
  const complete = rows.every(row => row.monthly !== null);
  const knownSubtotal = rows.reduce((sum, row) => sum + (row.monthly ?? row.overhead), 0);
  return {complete, rows, knownSubtotal, variable: complete ? knownSubtotal : null,
    fallback: complete ? rows.reduce((sum, row) => sum + row.fallback, 0) : null,
    retries: complete ? rows.reduce((sum, row) => sum + row.retry, 0) : null};
}

// Success and failure are complementary. An Always or route edge can run
// alongside either conditional edge, so those combinations can add invocations.
export function overlappingPaths(graph, edges) {
  const groups = new Map();
  const byId = new Map((graph?.rows || []).map(row => [row.id, row]));
  for (const edge of edges) {
    const key = edge.from + "/" + edge.to;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(edge);
  }
  return [...groups.values()].flatMap(links => {
    if (new Set(links.map(edge => edge.kind)).size !== links.length) return [];
    const {from, to} = links[0];
    if (links.length < 2 || !links.some(edge => ["next", "route"].includes(edge.kind))) return [];
    const row = byId.get(from);
    const target = byId.get(to);
    const routes = edges.filter(edge => edge.from === from && edge.kind === "route");
    const routeTotal = routes.reduce((sum, edge) => sum + edge.share, 0);
    const weights = row ? links.map(edge => ({
      next: 1, route: edge.share / routeTotal, success: 1 - row.terminalFailure, failure: row.terminalFailure
    })[edge.kind]) : null;
    const extraArrivals = weights && row.reach > 0
      ? (weights.reduce((sum, weight) => sum + weight, 0) - Math.max(...weights)) * row.calls / retries(row.node.failure, row.node.retries).count
      : null;
    return [{from, to, kinds: links.map(edge => edgeKinds[edge.kind]),
      extraCalls: extraArrivals === null ? null : extraArrivals * retries(target.node.failure, target.node.retries).count}];
  });
}
