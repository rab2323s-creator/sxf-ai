import "../../assets/pricing-policy.js?v=20261209-intelligence";
import "../../assets/pricing-media.js";
import {priorities} from "./scenario.mjs";
import {comparisonKey, nativeProfile, nativeProfiles} from "./native.mjs";

export const pricing = globalThis.SXFPricing;
const mediaPricing = globalThis.SXFMedia;
const unavailable = message => ({ok: false, message});
const normal = value => String(value).toLowerCase().replace(/^embeddings$/, "embedding");

export function indexCatalog(data, lifecycle = {}) {
  if (data?.currency !== "USD" || !Array.isArray(data.models) || data.models.length === 0)
    throw Error("The generated USD model catalog is unavailable.");
  if (data.schema_version && data.schema_version !== "1.6") throw Error("Unsupported model catalog.");
  const byId = new Map();
  for (const model of data.models) {
    if (typeof model.model_id !== "string" || !model.model_id.trim() ||
        typeof model.provider !== "string" || !model.provider.trim() || byId.has(model.model_id))
      throw Error("The catalog contains invalid model identities.");
    const transitions = (lifecycle.transitions || []).filter(item => item.model_id === model.model_id);
    byId.set(model.model_id, {...model, transitions});
  }
  for (const transition of lifecycle.transitions || []) {
    const dated = ["redirected", "announced-shutdown"].includes(transition.kind);
    const date = transition.effective_at;
    if (!byId.has(transition.model_id) || !["redirected", "announced-shutdown", "earliest-retirement", "successor"].includes(transition.kind) ||
        ((dated || date != null) && (!Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date)))
      throw Error("Invalid lifecycle entry.");
  }
  return {byId, models: [...byId.values()], verified: data.source_verified};
}

export function endpointOptions(model, date, serviceTier = "Standard") {
  if (serviceTier !== "Standard") return [];
  if (model.media_billing?.region) return [{scope: "In-Region", region: model.media_billing.region}];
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
  const contract = lifecycle(model, w.date);
  if (contract.redirected || contract.shutdown) return unavailable("This endpoint is no longer available on the billing date.");
  if (!(Number.isFinite(priceFactor) && priceFactor > 0)) return unavailable("Enter a positive price multiplier.");
  const endpoints = endpointOptions(model, w.date, w.tier);
  const matches = endpoints.filter(endpoint => (!w.scope || endpoint.scope === w.scope) &&
    (!w.region || endpoint.region === w.region));
  if (endpoints.length && matches.length !== 1)
    return unavailable(matches.length ? "Select one of the documented billing endpoints." :
      "The selected endpoint does not have a documented quote.");
  if (!endpoints.length && (w.region || w.scope && (w.tier === "Standard" || w.scope !== "Global")))
    return unavailable("The selected endpoint does not have a documented quote.");
  const options = {...w, ...matches[0], today, serviceTier: w.tier, cacheWriteKind: w.cacheKind};
  const media = model.media_billing?.dimensions?.find(item => item.id === w.dimension);
  let result;
  let dimension = w.dimension;
  if (media) {
    if (w.tier !== "Standard" || (!model.media_billing.region && (w.scope || w.region)))
      return unavailable("This media rate is documented for Standard only, without an endpoint-specific quote.");
    if (!w.units) return unavailable("Enter the number of provider-billed media units per invocation.");
    result = mediaPricing.quote(model, options);
    if (result.ok) result = {...result, checked: model.media_billing.observed_at, sourceUrl: model.media_billing.source_url};
  } else if (model.pricing_basis?.meter === "tokens" && !w.dimension) {
    if (w.input + w.cached + w.cacheWrite + w.output === 0) return unavailable("Enter a nonzero token workload.");
    result = model.capabilities?.includes("embeddings") && !model.pricing_basis.dimensions.includes("output")
      ? pricing.inputOnlyQuote(model, options) : pricing.tokenQuote(model, options);
  } else {
    const regionalDimension = pricing.regionalUnit(model)?.dimension;
    const nativeDimensions = model.pricing_basis?.dimensions || [];
    dimension = w.dimension || regionalDimension || (nativeDimensions.length === 1 ? nativeDimensions[0] : "");
    if (!dimension || !w.units) return unavailable("Select a billing dimension and enter its provider-billed units.");
    if (model.pricing_basis?.meter === "images" && /first output (?:megapixel|MP\b)/i.test(model.pricing_basis.display_unit))
      return unavailable("The catalog stores a starting megapixel rate. A full generation price is unavailable.");
    if (model.pricing_basis?.meter === "tokens") return unavailable("No compatible billing dimension was selected.");
    result = pricing.nativeQuote(model, {...options, dimension});
  }
  if (!result.ok) return result;
  if (!Number.isFinite(result.total) || result.total < 0 || !Number.isFinite(result.total * priceFactor))
    return unavailable("No finite charge for the requested workload.");
  const label = result.label || (result.period ? "Standard · " + result.period.start +
    (result.period.end ? " through " + result.period.end : " onward") : w.tier);
  return {...result, label,
    checked: result.checked || result.observed || model.provenance?.verified_at,
    effectivePeriod: result.effectivePeriod || (result.period ? {start: result.period.start, end: result.period.end} : null),
    priceObserved: result.observed || (result.snapshot || media ? result.checked : null) || null,
    priceFactor, baseTotal: result.total, total: result.total * priceFactor,
    meter: media ? media.unit : model.pricing_basis.meter, media: Boolean(media), dimension,
    endpoint: matches[0] || null,
    displayUnit: result.displayUnit || model.pricing_basis.display_unit
  };
}

export function lifecycle(model, date) {
  const transitions = model.transitions || [];
  const redirected = transitions.find(item => item.kind === "redirected" && item.effective_at <= date);
  const shutdown = transitions.find(item => item.kind === "announced-shutdown" && item.effective_at <= date);
  const status = shutdown ? "shutdown" : redirected ? "redirected" : model.lifecycle?.status || "unknown";
  return {status, redirected, shutdown, transitions, source: model.provenance?.evidence?.lifecycle};
}

export function discovery(catalog, s, today, evidenceIndex = new Map()) {
  const rows = catalog.models.map(model => {
    const excluded = [], uncertain = [], warnings = [];
    const contract = lifecycle(model, s.workload.date);
    if (contract.shutdown || contract.redirected || (!s.historical && contract.status === "deprecated"))
      excluded.push("Historical or rerouted identifier unavailable on the billing date");
    if (model.limited_access) uncertain.push("Provider approval is required for this restricted model");
    if (contract.status === "unknown") uncertain.push("Lifecycle status is undocumented");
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
        const supported = Array.isArray(known) && known.some(value => normal(value) === normal(item));
        if (supported) continue;
        if (item === "PDF") uncertain.push("PDF " + direction + " support has not been verified in this catalog");
        else if (!Array.isArray(known) || known.length === 0) uncertain.push("Missing " + direction + " modality evidence: " + item);
        else excluded.push("Published " + direction + " modalities exclude " + item);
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
    const profile = nativeProfile(model);
    if (s.nativeContract && s.meter !== "tokens" && s.deployment !== "local" && profile !== s.nativeContract) {
      if (profile) excluded.push("Billing contract belongs to a different workload class");
      else uncertain.push("No verified comparison contract for the chosen workload class");
    }
    if (contract.status !== "current") warnings.push("Lifecycle: " + contract.status);
    if (!contract.transitions.length && !contract.source) warnings.push("No official lifecycle reference in the catalog");

    let result = null;
    let monthly = null;
    if (!excluded.length && api === true && s.deployment !== "local") {
      const w = s.workload;

      result = quote(model, w, today, s.priceFactor);
      if (result.ok) {
        monthly = result.total * s.requests;
        if (!Number.isFinite(monthly)) {
          monthly = null;
          uncertain.push("Monthly cost exceeds numeric limits");
        }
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
      priceGroup: comparisonKey(model, result, s.workload), priceProfile: nativeProfiles[profile] || null,
      evidence: evidenceIndex.get(model.model_id) || []};
  });
  const eligible = rows.filter(row => !row.excluded.length && !row.uncertain.length);
  const priced = eligible.filter(row => row.quote?.ok);
  const groups = new Set(priced.map(row => row.priceGroup));
  const comparable = groups.size === 1 && !groups.has(null);
  for (const row of eligible) row.autoEligible = row.quote?.ok && comparable;
  const evidenceCount = row => new Set(row.evidence.filter(item => item.current && item.relevant &&
    item.row.evidence_type === "independent").map(item => item.benchmark.benchmark_id)).size;
  eligible.sort((a, b) => {
    if (s.priority === "cost" && a.priceGroup !== b.priceGroup)
      return (a.priceGroup || "~").localeCompare(b.priceGroup || "~", "en");
    const order = {
      cost: a.priceGroup && a.priceGroup === b.priceGroup ?
        a.monthly - b.monthly || Number(a.quote.reviewRequired) - Number(b.quote.reviewRequired) : 0,
      capacity: (b.model.context_window || 0) - (a.model.context_window || 0),
      evidence: evidenceCount(b) - evidenceCount(a),
      privacy: Number(b.model.access?.self_hostable) - Number(a.model.access?.self_hostable)
    };
    return order[s.priority] || a.model.model.localeCompare(b.model.model, "en") || a.model.model_id.localeCompare(b.model.model_id);
  });
  return {rows, eligible, comparable, strategy: priorities[s.priority]};
}
