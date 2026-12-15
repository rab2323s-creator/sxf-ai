import "../../assets/project-economics.js";
import {localCapacityEvidence, localEstimate} from "./local.mjs";
export {localEstimate, vramFinder} from "./local.mjs";
import {makeNode, modelTypes, types, validate} from "./scenario.mjs";
import {dimensions, discovery, endpointOptions, lifecycle, quote} from "./catalog.mjs";
import {simulate} from "./graph.mjs";
import {evaluationFingerprint, sampleApplicability} from "./measurements.mjs";

export const {reviewCost, summarize} = globalThis.SXFProjectEconomics;
function nodeQuote(s, node, catalog, today, local) {
  if (node.type === "local") {
    if (!local.modelFits) return {ok: false, message: "Selected artifact does not document the intended catalog model."};
    if (!local.compatible || !local.costsDefined) return {ok: false, message: "Set a matching local artifact, context, memory and cost assumptions."};
    return {ok: true, total: 0, label: "Local hardware pool charged once per month", sourceUrl: local.artifact.sourceUrl,
      checked: local.artifact.checkedAt};
  }
  const model = catalog.byId.get(node.modelId);
  if (!model || model.access?.official_api !== true) return {ok: false, message: "Select a model with documented official API access."};
  const contract = lifecycle(model, s.workload.date);
  if (contract.shutdown) return {ok: false, message: "This endpoint has shut down. Select a different model explicitly."};
  if (contract.redirected) return {ok: false, message: "This identifier redirects to " + contract.redirected.target_id + ". Choose a documented billing contract for the target."};
  if (!s.historical && ["deprecated", "redirected"].includes(contract.status)) return {ok: false, message: "Enable historical records to model this catalog entry."};
  if (!node.custom && !isSuitableNode(node.type, model, s))
    return {ok: false, message: "The catalog does not verify this model for the component task, modalities and billing. Choose a compatible model, or use a custom workload with independently verified settings."};
  const w = workloadForNode(s, node, model);
  const cost = quote(model, w, today, s.priceFactor);
  if (cost.ok && cost.reviewRequired && s.verifiedOnly) return {...cost, ok: false, message: "Pricing requires model-specific reverification."};
  return cost;
}

export function workloadForNode(s, node, model) {
  const w = {...(node.custom ? node : s.workload), date: s.workload.date};
  if (node.custom || w.dimension && model.media_billing?.dimensions?.some(item => item.id === w.dimension)) return w;
  if (node.type === "embedding" || model.capabilities?.includes("embeddings") && !model.pricing_basis?.dimensions?.includes("output")) {
    w.output = 0;
    w.cacheWrite = 0;
  }
  if (model.pricing_basis?.meter !== "tokens") {
    const sameMeter = s.meter === model.pricing_basis?.meter || s.meter === "catalog";
    w.dimension = sameMeter ? w.dimension : "";
    w.units = sameMeter ? w.units : 0;
  }
  return w;
}

export function nodeTypeFor(model) {
  if (model?.capabilities?.includes("embeddings")) return "embedding";
  return isSuitableNode("model", model) ? "model" : "specialist";
}

export function isSuitableNode(type, model, scenario) {
  if (!model) return false;
  const input = (model.modalities?.input || []).map(value => value.toLowerCase());
  const output = (model.modalities?.output || []).map(value => value.toLowerCase());
  const capabilities = model.capabilities || [];
  const basis = model.pricing_basis;
  const generation = basis?.meter === "tokens" && basis.dimensions?.includes("output") && output.includes("text");
  if (type === "embedding") return capabilities.includes("embeddings") &&
    output.some(value => value === "embedding" || value === "embeddings");
  if (type === "specialist") return Boolean(basis) &&
    (!generation || output.some(value => value !== "text") ||
      capabilities.some(value => ["ocr", "transcription", "rerank", "moderation", "speech-to-speech"].includes(value)));
  if (!Object.hasOwn(modelTypes, type) || type === "local") return true;
  if (!generation || modelTypes[type] && !capabilities.includes(modelTypes[type])) return false;
  if (type === "vision") return input.includes("image");
  if (type === "reasoning") {
    const requiredInput = scenario?.inputMedia || [];
    const requiredOutput = scenario?.outputMedia || [];
    return input.length > 0 && requiredInput.every(value => input.includes(value.toLowerCase())) &&
      requiredOutput.every(value => output.includes(value.toLowerCase()));
  }
  const requiresPdf = scenario?.project === "pdf" && scenario.inputMedia.includes("PDF");
  return requiresPdf ? input.includes("pdf") : input.some(value => ["text", "code", "pdf"].includes(value));
}

function measuredWorkload(s, node, catalog) {
  const model = catalog.byId.get(node.modelId);
  if (!model?.access?.official_api || lifecycle(model, s.workload.date).redirected) return null;
  const w = workloadForNode(s, node, model);
  const endpoints = endpointOptions(model, w.date, w.tier).filter(endpoint =>
    (!w.scope || endpoint.scope === w.scope) && (!w.region || endpoint.region === w.region));
  const scope = endpoints.length === 1 ? endpoints[0] : w;
  const available = dimensions(model);
  const dimension = w.dimension || (available.length === 1 ? available[0].id : "");
  const tokens = model.pricing_basis?.meter === "tokens" && !w.dimension;
  return [w.tier, scope.scope, scope.region, ...(tokens ? [w.input, w.cached, w.cacheWrite,
    w.cacheWrite ? w.cacheKind : "", w.output] : [model.pricing_basis?.meter, dimension, w.units])];
}

export function compute(s, catalog, today, localCatalog, shortlist) {
  let local = localEstimate(s, localCatalog, s.requests, undefined, catalog);
  const auto = s.nodes.length === 1;
  let using = s;
  if (auto && s.deployment !== "local") {
    const selection = s.workload.modelId || shortlist.find(row => row.quote?.ok && row.autoEligible !== false)?.model.model_id;
    if (selection) using = single(s, selection, nodeTypeFor(catalog.byId.get(selection)));
    // A reference can exceed budget, but a saved ID never overrides hard requirements.
    // Recheck only that ID, retaining it in the scenario even when it cannot be quoted.
    if (s.workload.modelId && catalog.byId.has(selection)) {
      const explicit = discovery({models: [catalog.byId.get(selection)]}, {...s, budget: null}, today).rows[0];
      if (explicit.excluded.length || explicit.uncertain.length) {
        return {ok: false, error: selection + " · " + [...explicit.excluded, ...explicit.uncertain].join(" · "),
          auto, local, scenario: using, evaluationFingerprint: () => null};
      }
    }
  }
  if (auto && s.deployment === "local" && local.feasible) using = single(s, "", "local");
  const e = s.economics;
  const projectReview = reviewCost(s.requests, e.reviewRate, e.reviewMinutes, e.reviewHourly);
  let graph;
  try {
    graph = simulate(using, node => nodeQuote(using, node, catalog, today, node.type === "local" ?
      localEstimate(using, localCatalog, 0, [node], catalog) : local), e.reviewLayers === "project" ? () => 0 : reviewCost);
    const localRows = graph.rows.filter(row => row.node.type === "local" && row.calls > 0);
    if (localRows.length) local = localEstimate(using, localCatalog,
      localRows.reduce((total, row) => total + row.calls, 0), localRows.map(row => row.node), catalog);
  } catch (error) {
    return {ok: false, error: error.message, auto, local, scenario: using, evaluationFingerprint: () => null};
  }
  const graphReview = graph.rows.reduce((total, row) => total + row.review, 0);
  const reviewConflict = projectReview > 0 && graphReview > 0 && e.reviewLayers === "unconfirmed";
  const review = e.reviewLayers === "graph" ? 0 : projectReview;
  const hasLocal = graph.rows.some(row => row.node.type === "local" && row.calls > 0);
  const localFixed = hasLocal ? local.monthly : 0;
  const fixed = e.infrastructure + e.storage + e.operations + e.maintenance + localFixed;
  const only = graph.rows.length === 2 ? graph.rows.find(row => row.id !== "source" && row.reach === 1) : null;
  const modeledCompletion = only && Object.hasOwn(modelTypes, only.node.type) ?
    1 - only.terminalFailure : null;
  const fingerprint = () => evaluationFingerprint(using, graph, node => measuredWorkload(using, node, catalog));
  const sample = s.measurements.useForEstimate ? sampleApplicability(s, fingerprint()) : null;
  const completion = sample?.usedForEstimate ? sample.rates.completion : e.completion ?? modeledCompletion;
  const acceptance = sample?.usedForEstimate ? sample.rates.acceptance : e.acceptance;
  const completionMismatch = !sample?.usedForEstimate && e.completion !== null && modeledCompletion !== null &&
    Math.abs(e.completion - modeledCompletion) > 0.0001;
  const failures = graph.rows.filter(row => !row.api.ok).map(row =>
    (row.node.label || types[row.node.type]) + " [" + row.id + "]" +
    (row.node.modelId ? " · " + row.node.modelId : "") + ": " + row.api.message);
  if (hasLocal && !local.compatible && !failures.length) failures.push("The active local stages do not fit the configured deployment.");
  if (hasLocal && local.capacityFits === false) failures.push("Insufficient estimated capacity for the modeled invocations. Review the device count and throughput input.");
  if (reviewConflict) failures.push("Graph and project-wide review are both active. Choose which review layers to charge in Scenarios.");
  const total = graph.complete && !failures.length ? summarize({
    requests: s.requests, variable: graph.variable + review, fixed, implementation: e.build,
    completion, acceptance, valuePerAccepted: hasLocal && !local.feasible ? null : e.value
  }) : null;
  return {ok: total !== null, error: failures.length ? failures.join(" ") : null,
    auto, scenario: using, evaluationFingerprint: fingerprint, local, hasLocal, noCapacity: hasLocal && !local.feasible,
    reviewConflict, graph, review, graphReview, projectReview, modeledCompletion, completionMismatch, fixed, localFixed, total,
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

export function routable(row, s) {
  return row.quote?.ok && !row.quote.media && row.quote.meter === "tokens" &&
    !row.excluded?.length && !row.uncertain?.length && isSuitableNode("model", row.model, s);
}

export function optimize(s, shortlist, catalog, today, localCatalog, settings) {
  const candidates = shortlist.filter(row => routable(row, s))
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
    ["hybrid", "Local + cloud escalation", "Uses local inference first and escalates after terminal failure. Test local quality, throughput and privacy."],
    ["sequential", "Multi-stage workflow", "The reference model runs after each primary success. Validate whether a second stage improves acceptance."]
  ]) {
    if (["economy", "classified"].includes(kind) && !(settings.share > 0 && settings.share < 1)) continue;
    if (settings.share > 0 && ["fallback", "hybrid", "sequential"].includes(kind)) {
      const expectedShare = kind === "sequential" ? 1 - settings.failure ** (settings.retries + 1) : settings.failure ** (settings.retries + 1);
      if (expectedShare < settings.share) continue;
    }
    results.push(evaluate(name, reason, alternative(s, kind, economy, control, settings.share, settings.failure, settings.overhead, settings.retries)));
  }
  return results;
}

export function sensitivity(s, result, measure, end, computeVariant) {
  const unavailable = (value, error) => ({value, monthly: null, annual: null, accepted: null, error});
  const sample = measure === "acceptance" && s.measurements.useForEstimate ?
    sampleApplicability(s, result.evaluationFingerprint?.()) : null;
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
      if (!Number.isFinite(last)) return unavailable(null, "Select a valid comparison date.");
      value = new Date(first + (last - first) * weight).toISOString().slice(0, 10);
      variant.workload.date = value;
    } else if (measure === "acceptance") {
      value = weight;
      if (sample?.usedForEstimate) {
        variant.measurements.useForEstimate = false;
        variant.economics.completion = sample.rates.completion;
      }
      variant.economics.acceptance = weight;
    } else if (measure === "price") {
      value = 1 + (end - 1) * weight;
      variant.priceFactor = value;
    } else if (measure === "review") {
      value = weight;
      variant.economics.reviewRate = weight;
    } else if (measure === "routing") {
      const split = variant.edges.filter(edge => edge.kind === "route");
      if (split.length !== 2 || split[0].from !== split[1].from || split[0].to === split[1].to)
        return unavailable(null, "Use one router with two distinct exclusive branches.");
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
    try { validate(variant); } catch (error) { return unavailable(value, error.message); }
    const estimate = computeVariant(variant);
    if (!estimate.ok || estimate.noCapacity) return unavailable(value, estimate.error ||
      (estimate.noCapacity ? localCapacityEvidence(estimate.local).detail : "Cost estimate unavailable."));
    return {value, monthly: estimate.total?.monthly ?? null, annual: estimate.total?.annual ?? null,
      accepted: estimate.total?.costPerAccepted ?? null, error: estimate.error};
  });
}
