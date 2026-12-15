/* SXF Compare decision engine.
 * Pure shared calculations; no global winners or inferred benchmark scores.
 * Both the browser and Node tests use this implementation.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.SxfCompareEngine = api;
})(typeof window !== "undefined" ? window : (typeof globalThis !== "undefined" ? globalThis : null), function () {
  "use strict";
  const MAX_TOKENS = 10000000;
  const MAX_REQUESTS = 100000000;

  function integer(value, max, allowZero) {
    if (value === "" || value == null || typeof value === "boolean") return null;
    const n = Number(value);
    return Number.isSafeInteger(n) && n >= (allowZero ? 0 : 1) && n <= max ? n : null;
  }

  function workload(fields) {
    const input = integer(fields.input, MAX_TOKENS, true);
    const cached = integer(fields.cached, MAX_TOKENS, true);
    const output = integer(fields.output, MAX_TOKENS, true);
    const requests = integer(fields.requests, MAX_REQUESTS, false);
    if ([input, cached, output, requests].some(v => v === null)) {
      return {ok: false, error: "Enter whole, non-negative token counts (up to 10 million each) and 1–100 million monthly requests."};
    }
    if (input + cached > MAX_TOKENS) return {ok: false, error: "Total input tokens cannot exceed 10 million per request."};
    if (input + cached + output === 0) return {ok: false, error: "Add at least one input or output token."};
    return {ok: true, input, cached, output, requests};
  }

  function sharedPolicy() {
    const policy = typeof window !== "undefined"
      ? window.SXFPricing
      : (typeof module === "object" && module.exports ? require("../assets/pricing-policy.js") : null);
    if (!policy) throw new Error("Shared SXF pricing policy is not loaded");
    return policy;
  }

  function activePeriod(model, date) {
    if (!date || !model || !Array.isArray(model.pricing?.standard)) return null;
    return sharedPolicy().periodForDate(model, date);
  }

  function validRate(n) {
    return typeof n === "number" && Number.isFinite(n) && n >= 0;
  }

  function pricing(model, task, date) {
    const policy = sharedPolicy();
    if (!task?.ok || !policy.canQuoteTokens(model) || model.limited_access) {
      return {available: false, reason: "No directly comparable official Standard token pricing."};
    }
    // Compare has no region selector. Accept only one explicit Global Standard
    // endpoint, with both limits documented. Never pick among regional contracts.
    let scope;
    if (!model.calculator_eligible) {
      const groups = policy.endpointGroups(model, date);
      const tier = model.pricing?.tiered;
      if (!tier || model.pricing.regional || date < tier.verified_at ||
          !Number.isFinite(model.context_window) || !Number.isFinite(model.max_output) ||
          groups.length !== 1 || groups[0].scope !== "Global" ||
          groups[0].regions.length !== 1 || groups[0].regions[0] !== "Global Standard API") {
        return {available: false, reason: "No single comparable Global Standard workload contract."};
      }
      scope = groups[0].scope;
    }
    const quote = policy.tokenQuote(model, {
      date, input: task.input, cached: task.cached, output: task.output, scope
    });
    if (!quote.ok) return {available: false, reason: quote.message};
    return {available: true, total: quote.total, monthly: quote.total * task.requests,
      long: quote.long, reviewRequired: quote.reviewRequired,
      breakdown: {input: quote.inputCost, cached: quote.cachedCost, output: quote.outputCost},
      rates: quote.rates, snapshot: quote.snapshot, notes: quote.label};
  }

  function capacityWarnings(model, task) {
    if (!task?.ok || !model) return [];
    const warnings = [];
    const context = Number(model.context_window);
    if (model.context_window != null && Number.isFinite(context) && context > 0 &&
        task.input + task.cached > context)
      warnings.push("Input exceeds the model's published context window.");
    const output = Number(model.max_output);
    if (model.max_output != null && model.max_output !== "unlimited" &&
        Number.isFinite(output) && output > 0 && task.output > output)
      warnings.push("Output exceeds the model's published output limit.");
    return warnings;
  }

  function canonicalConfiguration(value) {
    if (Array.isArray(value)) return value.map(canonicalConfiguration);
    if (!value || typeof value !== "object") return value;
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonicalConfiguration(value[key])]));
  }

  function configurationMatches(a, b) {
    return Boolean(a.model_configuration && b.model_configuration &&
      a.evaluator === b.evaluator &&
      JSON.stringify(canonicalConfiguration(a.model_configuration)) === JSON.stringify(canonicalConfiguration(b.model_configuration)));
  }

  function benchmarkPairs(data, left, right) {
    if (!Array.isArray(data?.benchmarks) || !Array.isArray(data?.observations)) return [];
    const benchmarks = new Map(data.benchmarks.map(x => [x.benchmark_id, x]));
    const observations = data.observations.filter(x =>
      (x.model_id === left || x.model_id === right) && x.evidence_type === "independent" &&
      typeof x.benchmark_id === "string" && typeof x.comparable_group === "string" &&
      validRate(x.score) && typeof x.source_url === "string" && /^https:\/\//.test(x.source_url));
    const result = [];
    const seen = new Set();
    for (const first of observations.filter(x => x.model_id === left)) {
      const key = first.benchmark_id + "|" + first.comparable_group;
      if (seen.has(key)) continue;
      const counterpart = observations.find(x => x.model_id === right &&
        x.benchmark_id === first.benchmark_id && x.comparable_group === first.comparable_group);
      const b = benchmarks.get(first.benchmark_id);
      if (!counterpart || !b) continue;
      seen.add(key);
      result.push({benchmark: b, left: first, right: counterpart,
        configurationDiffers: !configurationMatches(first, counterpart)});
    }
    return result;
  }

  function fit(model, required) {
    const capabilities = Array.isArray(model?.capabilities) ? model.capabilities : [];
    const listed = required.filter(x => capabilities.includes(x));
    return {listed, missing: required.filter(x => !capabilities.includes(x))};
  }

  return {integer, workload, activePeriod, pricing, capacityWarnings, benchmarkPairs, configurationMatches, fit};
});
