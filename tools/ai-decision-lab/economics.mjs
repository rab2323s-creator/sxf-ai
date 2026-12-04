import "../../assets/project-economics.js";
import "../local-llm-vram-finder/selector.js";
import {makeNode, modelTypes} from "./scenario.mjs";
import {lifecycle, quote} from "./catalog.mjs";
import {simulate} from "./graph.mjs";

export const {reviewCost, summarize} = globalThis.SXFProjectEconomics;
export const vramFinder = globalThis.SXFLocalVRAM;
const monthlyHours = 730;

export function localEstimate(s, localCatalog) {
  const {local} = s;
  const artifact = localCatalog?.find(row => row.id === local.artifact);
  const memory = artifact ? vramFinder.estimate(artifact, local.context, local.workload) : null;
  const modelContext = s.context || (s.meter === "tokens" ? s.workload.input + s.workload.cached + s.workload.cacheWrite + s.workload.output : 0);
  const compatible = memory && local.context >= modelContext && local.vram > 0 && memory.total <= local.vram;
  const hardware = local.acquisition / local.months;
  const watts = local.idleWatts * (1 - local.utilization) + local.activeWatts * local.utilization;
  const energy = monthlyHours * watts / 1000 * local.powerPrice;
  const monthly = hardware + energy + local.hosting + local.maintenance + local.operations;
  const costsDefined = [local.acquisition, energy, local.hosting, local.maintenance, local.operations].some(value => value > 0);
  return {artifact, memory, compatible, hardware, energy, monthly, costsDefined,
    availableHours: monthlyHours * local.utilization,
    requiredRequestsPerSecond: local.utilization > 0 ? s.requests / (monthlyHours * local.utilization * 3600) : null};
}

function nodeQuote(s, node, catalog, today, local) {
  if (node.type === "local") {
    const model = catalog.byId.get(node.modelId);
    if (model && model.access?.self_hostable !== true) return {ok: false, message: "Selected catalog model has no documented self-hosting."};
    if (!local.compatible || !local.costsDefined) return {ok: false, message: "Set a supported local artifact, memory budget and local cost assumptions."};
    return {ok: true, total: 0, label: "Local hardware pool charged once per month", sourceUrl: local.artifact.sourceUrl,
      checked: local.artifact.checkedAt};
  }
  const model = catalog.byId.get(node.modelId);
  if (!model || model.access?.official_api !== true) return {ok: false, message: "Select a model with documented official API access."};
  const contract = lifecycle(model, s.workload.date);
  if (contract.redirected) return {ok: false, message: "This identifier redirects to " + contract.redirected.target_id + ". Choose a documented billing contract for the target."};
  if (!s.historical && ["deprecated", "redirected"].includes(contract.status)) return {ok: false, message: "Enable historical records to model this catalog entry."};
  const capability = modelTypes[node.type];
  if (capability && !model.capabilities?.includes(capability)) return {ok: false, message: "Selected model has no documented " + capability + " capability."};
  const cost = quote(model, {...(node.custom ? node : s.workload), date: s.workload.date}, today, s.priceFactor);
  if (cost.ok && cost.reviewRequired && s.verifiedOnly) return {ok: false, message: "Pricing requires model-specific reverification."};
  return cost;
}

export function compute(s, catalog, today, localCatalog, shortlist) {
  const local = localEstimate(s, localCatalog);
  const auto = s.nodes.length === 1;
  let using = s;
  if (auto && s.deployment !== "local") {
    const selection = s.workload.modelId || shortlist.find(row => row.quote?.ok)?.model.model_id;
    if (selection) using = single(s, selection);
  }
  if (auto && s.deployment === "local" && local.compatible && local.costsDefined) using = single(s, "", "local");
  let graph;
  try {
    graph = simulate(using, node => nodeQuote(using, node, catalog, today, local), reviewCost);
  } catch (error) {
    return {ok: false, error: error.message, auto, local, scenario: using};
  }
  // Aggregate reviewer load only once and allocate dedicated review nodes separately.
  const e = s.economics;
  const review = reviewCost(s.requests, e.reviewRate, e.reviewMinutes, e.reviewHourly);
  const localFixed = graph.rows.some(row => row.node.type === "local" && row.reach > 0) ? local.monthly : 0;
  const fixed = e.infrastructure + e.storage + e.operations + e.maintenance + localFixed;
  const total = graph.complete ? summarize({
    requests: s.requests, variable: graph.variable + review, fixed, implementation: e.build,
    completion: e.completion, acceptance: e.acceptance, valuePerAccepted: e.value
  }) : null;
  return {ok: graph.complete, error: graph.complete ? null : "At least one component has no complete rate for its configured workload.",
    auto, scenario: using, local, graph, review, fixed, localFixed, total,
    knownMonthly: graph.knownSubtotal + review + fixed,
    overBudget: s.budget !== null && total !== null && total.monthly > s.budget};
}

const connect = (from, to, kind = "next", share = 1) => ({from, to, kind, share});
const source = () => makeNode("source", "source");
export function single(s, modelId, type = "model") {
  return {...s, nodes: [source(), makeNode("primary", type, modelId)], edges: [connect("source", "primary")]};
}

export function routed(s, economy, premium, premiumShare, economyType = "model", using = "router", overhead = 0) {
  if (premiumShare <= 0) return single(s, economy, economyType);
  if (premiumShare >= 1) return single(s, premium);
  return {
    ...s,
    nodes: [source(), {...makeNode("route", using), fee: overhead}, makeNode("economy", economyType, economy), makeNode("premium", "model", premium)],
    edges: [connect("source", "route"), connect("route", "economy", "route", 1 - premiumShare),
      connect("route", "premium", "route", premiumShare)]
  };
}

export function alternative(s, kind, economy, premium, share, failure, overhead, retryCount = 0) {
  if (kind === "single") return single(s, premium);
  if (kind === "economy") return routed(s, economy, premium, share, "model", "router", overhead);
  if (kind === "classified") return routed(s, economy, premium, share, "model", "classifier", overhead);
  if (kind === "hybrid") {
    const base = alternative(s, "fallback", economy, premium, share, failure, overhead, retryCount);
    return {...base, nodes: base.nodes.map(node => node.id === "primary" ? {...node, type: "local", modelId: ""} : node)};
  }
  const base = single(s, economy);
  return {...base, nodes: [source(), {...base.nodes[1], failure, retries: retryCount, fee: overhead},
    makeNode("secondary", kind === "fallback" ? "fallback" : "model", premium)],
    edges: [...base.edges, connect("primary", "secondary", kind === "fallback" ? "failure" : "success")]};
}

export function optimize(s, shortlist, catalog, today, localCatalog, settings) {
  const candidates = shortlist.filter(row => row.quote?.ok && row.quote.meter === "tokens")
    .sort((a, b) => a.quote.total - b.quote.total);
  const premium = candidates.find(row => row.model.model_id === settings.premium);
  if (!premium) return [];
  const evaluate = (name, reason, scenario) => ({
    name, reason, scenario, result: compute(scenario, catalog, today, localCatalog, shortlist)
  });
  const control = premium.model.model_id;
  const results = [evaluate("One model", "Every request goes to the reference model.", single(s, control))];
  const economy = candidates.find(row => row.model.model_id !== control && row.quote.total < premium.quote.total)?.model.model_id;
  if (!economy) return results;
  for (const [kind, name, reason] of [
    ["economy", "Economy + premium", "Applies the minimum reference-model share. Validate the tasks sent to the lower-cost model."],
    ["classified", "Task-specific routing", "Assumes a classifier and known traffic mix. Measure classification errors and their downstream cost."],
    ["fallback", "Primary + fallback", "Uses the reference model only after the primary exhausts its retries."],
    ["hybrid", "Local + cloud escalation", "Uses local inference first and escalates after terminal failure. Verify local quality, throughput and privacy."],
    ["sequential", "Multi-stage workflow", "The reference model runs after each primary success. Validate whether a second stage improves acceptance."]
  ]) {
    if (settings.share > 0 && ["fallback", "hybrid", "sequential"].includes(kind)) {
      const expectedShare = kind === "sequential" ? 1 - settings.failure ** (settings.retries + 1) : settings.failure ** (settings.retries + 1);
      if (expectedShare < settings.share) continue;
    }
    results.push(evaluate(name, reason, alternative(s, kind, economy, control, settings.share, settings.failure, settings.overhead, settings.retries)));
  }
  return results;
}

export function sensitivity(s, result, measure, end, computeVariant) {
  return Array.from({length: 5}, (_, i) => {
    const weight = i / 4;
    const variant = structuredClone(result.scenario || s);
    let value;
    if (measure === "requests") {
      value = Math.max(1, Math.round(s.requests * (1 - s.economics.growth + (2 * s.economics.growth) * weight)));
      variant.requests = Math.min(100_000_000, value);
      value = variant.requests;
    } else if (measure === "date") {
      const first = Date.parse(s.workload.date), last = Date.parse(end);
      if (!Number.isFinite(last)) return {value: "—", error: "Select a valid comparison date."};
      value = new Date(first + (last - first) * weight).toISOString().slice(0, 10);
      variant.workload.date = value;
    } else if (measure === "acceptance") {
      value = weight;
      variant.economics.acceptance = weight;
    } else if (measure === "price") {
      value = 1 + (end - 1) * weight;
      variant.priceFactor = value;
    } else if (measure === "review") {
      value = weight;
      variant.economics.reviewRate = weight;
    } else if (measure === "routing") {
      const split = variant.edges.filter(edge => edge.kind === "route");
      if (split.length !== 2 || split[0].from !== split[1].from) return {value: weight, error: "Use one router with two exclusive branches."};
      value = (i + 1) / 6;
      split[0].share = 1 - value;
      split[1].share = value;
    } else if (measure === "failure") {
      value = end * weight;
      variant.nodes.filter(node => Object.hasOwn(modelTypes, node.type)).forEach(node => { node.failure = value; });
    } else if (measure === "infrastructure") {
      value = s.economics.infrastructure * (1 - weight) + end * weight;
      variant.economics.infrastructure = value;
    } else {
      const key = measure === "cache" ? "cached" : measure;
      const workload = variant.workload;
      value = Math.round(workload[key] * (1 - weight) + end * weight);
      if (measure === "cache") {
        value = Math.min(workload.input + workload.cached, value);
        workload.input += workload.cached - value;
      }
      workload[key] = value;
    }
    const estimate = computeVariant(variant);
    return {value, monthly: estimate.total?.monthly ?? null, annual: estimate.total?.annual ?? null,
      accepted: estimate.total?.costPerAccepted ?? null, error: estimate.error};
  });
}
