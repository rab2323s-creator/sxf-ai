import "../../assets/pricing-policy.js";
import "../../assets/pricing-media.js";
import {priorities} from "./scenario.mjs";

export const pricing = globalThis.SXFPricing;
const mediaPricing = globalThis.SXFMedia;
const unavailable = message => ({ok: false, message});
const normal = value => String(value).toLowerCase().replace(/^embeddings$/, "embedding");

export function indexCatalog(data, lifecycle = {}) {
  if (data?.currency !== "USD" || !Array.isArray(data.models) || data.models.length === 0)
    throw Error("The generated USD model catalog is unavailable.");
  const byId = new Map();
  for (const model of data.models) {
    if (typeof model.model_id !== "string" || typeof model.provider !== "string" || byId.has(model.model_id))
      throw Error("The catalog contains invalid model identities.");
    const transitions = (lifecycle.transitions || []).filter(item => item.model_id === model.model_id);
    byId.set(model.model_id, {...model, transitions});
  }
  return {byId, models: [...byId.values()], verified: data.source_verified};
}

export function endpointOptions(model, date, serviceTier = "Standard") {
  if (serviceTier !== "Standard") return [];
  return pricing.endpointGroups(model, date).flatMap(group =>
    group.regions.map(region => ({scope: group.scope, region})));
}

export function dimensions(model) {
  const basis = model?.pricing_basis;
  const regional = pricing.regionalUnit(model);
  const native = regional ? [regional.dimension] : basis && basis.meter !== "tokens" ? basis.dimensions : [];
  return [
    ...native.map(id => ({id, label: id.replaceAll("_", " ") + " · " + (regional?.display_unit || basis.display_unit)})),
    ...(model?.media_billing?.dimensions || []).map(item => ({id: item.id, label: item.label + " · " + item.unit}))
  ];
}

export function quote(model, w, today, priceFactor = 1) {
  if (!model) return unavailable("Select a model from the SXF catalog.");
  const options = {...w, today, serviceTier: w.tier, cacheWriteKind: w.cacheKind};
  if (w.scope && !endpointOptions(model, w.date, w.tier).some(endpoint =>
    endpoint.scope === w.scope && (!w.region || endpoint.region === w.region)) && w.tier === "Standard")
    return unavailable("The selected scope is undocumented for this model.");
  if (w.region && !endpointOptions(model, w.date, w.tier).some(endpoint =>
    endpoint.scope === w.scope && endpoint.region === w.region))
    return unavailable("The selected region is undocumented for this model and service tier.");
  const media = model.media_billing?.dimensions?.find(item => item.id === w.dimension);
  let result;
  if (media) {
    if (w.tier !== "Standard" || w.scope || w.region) return unavailable("This media rate is documented for Standard only, without an endpoint-specific quote.");
    if (!w.units) return unavailable("Enter the number of provider-billed media units per invocation.");
    result = mediaPricing.quote(model, options);
    if (result.ok) result = {...result, checked: model.media_billing.observed_at, sourceUrl: model.media_billing.source_url};
  } else if (model.pricing_basis?.meter === "tokens" && !w.dimension) {
    if (w.input + w.cached + w.cacheWrite + w.output === 0) return unavailable("Enter a nonzero token workload.");
    result = model.capabilities?.includes("embeddings") && !model.pricing_basis.dimensions.includes("output")
      ? pricing.inputOnlyQuote(model, options) : pricing.tokenQuote(model, options);
  } else {
    const [only, additional] = dimensions(model);
    const dimension = w.dimension || (!additional ? only?.id : "");
    if (!dimension || !w.units) return unavailable("Select a billing dimension and enter its provider-billed units.");
    if (model.pricing_basis?.meter === "images" && /first output megapixel/i.test(model.pricing_basis.display_unit))
      return unavailable("The catalog stores a starting megapixel rate. A full generation price is unavailable.");
    if (model.pricing_basis?.meter === "tokens") return unavailable("No compatible billing dimension was selected.");
    result = pricing.nativeQuote(model, {...options, dimension});
  }
  if (!result.ok) return result;
  const label = result.label || (result.period ? "Standard · " + result.period.start +
    (result.period.end ? " through " + result.period.end : " onward") : w.tier);
  return {...result, label,
    checked: result.checked || result.observed || model.provenance?.verified_at,
    priceFactor, baseTotal: result.total, total: result.total * priceFactor,
    meter: media ? media.unit : model.pricing_basis.meter,
    displayUnit: result.displayUnit || model.pricing_basis.display_unit
  };
}

export function lifecycle(model, date) {
  const transitions = model.transitions || [];
  const redirected = transitions.find(item => item.kind === "redirected" && item.effective_at <= date);
  const status = redirected ? "redirected" : model.lifecycle?.status || "unknown";
  return {status, redirected, transitions, source: model.provenance?.evidence?.lifecycle};
}

export function discovery(catalog, s, today, evidenceIndex = new Map()) {
  const rows = catalog.models.map(model => {
    const excluded = [], uncertain = [], warnings = [];
    const contract = lifecycle(model, today);
    if (!s.historical && ["deprecated", "redirected"].includes(contract.status)) excluded.push("Historical or rerouted identifier");
    if (s.providers.length && !s.providers.includes(model.provider)) excluded.push("Outside selected providers");
    const selfHost = model.access?.self_hostable;
    const api = model.access?.official_api;
    const access = {api, local: selfHost, either: api === true || selfHost === true ? true : api === false && selfHost === false ? false : null}[s.deployment];
    if (access === false) excluded.push("Required deployment is unavailable in the catalog");
    if (access == null) uncertain.push("Required deployment has no documented availability");
    const capabilities = model.capabilities || [];
    for (const cap of s.required) {
      if (!capabilities.includes(cap)) uncertain.push("Capability is undocumented: " + cap);
    }
    for (const [direction, required] of [["input", s.inputMedia], ["output", s.outputMedia]]) {
      const known = model.modalities?.[direction];
      for (const item of required) {
        if (!Array.isArray(known) || known.length === 0) uncertain.push("Missing " + direction + " modality evidence: " + item);
        else if (!known.some(value => normal(value) === normal(item))) excluded.push("Published " + direction + " modalities exclude " + item);
      }
    }
    const tokenModel = model.pricing_basis?.meter === "tokens";
    const neededOutput = Math.max(s.maxOutput, tokenModel ? s.workload.output : 0);
    const tokens = s.workload.input + s.workload.cached + s.workload.cacheWrite;
    const need = Math.max(s.context, tokenModel ? tokens + neededOutput : s.maxOutput);
    if (need > 0 && Number.isFinite(model.context_window) && model.context_window < need)
      excluded.push("Published context is below " + need.toLocaleString("en-US") + " tokens");
    else if (need > 0 && !Number.isFinite(model.context_window)) uncertain.push("Context limit is undocumented");
    if (neededOutput > 0 && Number.isFinite(model.max_output) && model.max_output < neededOutput)
      excluded.push("Published maximum output is too small");
    else if (neededOutput > 0 && model.max_output !== "unlimited" && !Number.isFinite(model.max_output))
      uncertain.push("Maximum output is undocumented");
    if (s.deployment !== "local" && s.meter !== "catalog" && model.pricing_basis?.meter !== s.meter)
      excluded.push("Catalog billing meter differs from the selected workload meter");
    if (contract.status !== "current") warnings.push("Lifecycle: " + contract.status);
    if (!contract.transitions.length && !contract.source) warnings.push("No official lifecycle reference in the catalog");

    let result = null;
    let monthly = null;
    if (!excluded.length && api && s.deployment !== "local") {
      const w = s.workload;
      const endpoints = endpointOptions(model, w.date, w.tier);
      if (endpoints.length && !w.scope) uncertain.push("Select a documented billing endpoint");
      result = quote(model, w, today, s.priceFactor);
      if (result.ok) {
        monthly = result.total * s.requests;
        if (s.budget !== null && monthly > s.budget) {
          if (s.deployment === "either" && selfHost) uncertain.push("API exceeds budget. Local costs require separate inputs");
          else excluded.push("Single-stage API estimate exceeds the monthly budget");
        }
        if (result.reviewRequired) (s.verifiedOnly ? uncertain : warnings).push(pricing.reviewWarning);
      } else {
        uncertain.push(result.message);
      }
    } else if (!excluded.length && selfHost) {
      warnings.push("Local runtime feasibility and deployment cost require separate verification");
    }
    if (!excluded.length && s.workload.region && s.deployment === "local")
      uncertain.push("An API region setting cannot verify a self-hosted location");
    return {model, excluded, uncertain, warnings, monthly, quote: result, contract,
      evidence: evidenceIndex.get(model.model_id) || []};
  });
  const eligible = rows.filter(row => !row.excluded.length && !row.uncertain.length);
  const pricedTokens = s.meter === "tokens";
  const evidenceCount = row => new Set(row.evidence.filter(item => item.current && item.relevant &&
    item.row.evidence_type === "independent").map(item => item.benchmark.benchmark_id)).size;
  eligible.sort((a, b) => {
    const order = {
      cost: pricedTokens ? (a.monthly ?? Infinity) - (b.monthly ?? Infinity) : 0,
      capacity: (b.model.context_window || 0) - (a.model.context_window || 0),
      evidence: evidenceCount(b) - evidenceCount(a),
      privacy: Number(b.model.access?.self_hostable) - Number(a.model.access?.self_hostable)
    };
    return order[s.priority] || a.model.model.localeCompare(b.model.model, "en") || a.model.model_id.localeCompare(b.model.model_id);
  });
  return {rows, eligible, strategy: priorities[s.priority]};
}
