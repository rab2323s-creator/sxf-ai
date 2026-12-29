/* SXF Standard API pricing: date-policy implementation for browser consumers.
   Source of amounts: /data/model-pricing.json. Dates are inclusive UTC calendar days.
   Keep parity with scripts/update_news.py:active_standard_price; tested in CI. */
(function (root) {
  "use strict";
  const utcToday = () => new Date().toISOString().slice(0, 10);
  const isoDate = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value)) && new Date(value).toISOString().slice(0,10) === value;
  const rateReview = (model, dimension, date) => model?.rate_reviews?.find(review =>
    review.dimension === dimension && review.observed_at <= date) || null;
  const reviewedRates = (model, rates, date) => {
    const reviews = model?.rate_reviews?.filter(review => review.observed_at <= date);
    if (!rates || !reviews?.length) return rates;
    const verified = {...rates};
    if (rates.rates) verified.rates = {...rates.rates};
    for (const {dimension} of reviews) {
      delete verified[dimension];
      if (verified.rates) delete verified.rates[dimension];
    }
    return verified;
  };
  const observationPeriod = (pricing, period, date, today=utcToday()) => {
    const rows=pricing?.standard_observations||[];
    if(!rows.length) return period;
    const observed=(row,checkedAt=row.observed_at)=>({...((Object.hasOwn(row.rates,"input") && Object.hasOwn(row.rates,"output")) ? row.rates : {rates:row.rates}), observed_at:row.observed_at,
      checked_at:checkedAt,effective_from:null,source_url:row.source_url});
    const exact=[...rows].reverse().find(row=>date===row.observed_at);
    if(exact) return observed(exact);
    if(date<=rows[0].previous_verified_at) return period;
    for(let i=0;i<rows.length;i++){
      if(date===rows[i].observed_at) return observed(rows[i]);
      if(i && date===rows[i].previous_verified_at) return observed(rows[i-1],date);
    }
    const latest=rows.at(-1);
    return date===today && date>=latest.observed_at ? observed(latest) : null;
  };
  const periodForDate = (model, date, today=utcToday()) => {
    if (!isoDate(date)) throw new Error("Effective pricing date must be YYYY-MM-DD");
    const ordered = [...(model?.pricing?.standard || [])].sort((a, b) => a.start.localeCompare(b.start));
    let previousEnd = null;
    ordered.forEach((period, index) => {
      if (!isoDate(period.start) || (period.end != null && !isoDate(period.end))) {
        throw new Error("Malformed pricing period for " + (model?.model_id || "unknown"));
      }
      if (period.end != null && period.end < period.start) {
        throw new Error("Reversed pricing period for " + (model?.model_id || "unknown"));
      }
      if (index && (previousEnd === null || period.start <= previousEnd)) {
        throw new Error("Overlapping pricing periods for " + (model?.model_id || "unknown"));
      }
      previousEnd = period.end ?? null;
    });
    const active = observationPeriod(model?.pricing, ordered.find(period => date >= period.start && (!period.end || date <= period.end)) || null, date, today);
    if (active && date < model.pricing.cache_write_12h_observed_at) {
      const {cache_write_12h, ...historical} = active;
      return reviewedRates(model, historical, date);
    }
    return reviewedRates(model, active || null, date);
  };
  const cacheWriteKinds = Object.freeze(["cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h"]);
  const effectiveRates = (model, date, totalInput, today=utcToday()) => {
    const period = periodForDate(model, date, today);
    if (!period) return null;
    const rates = {...period};
    const longRule = model?.pricing?.long_context;
    const long = Boolean(longRule && (totalInput > Number(longRule.threshold_input_tokens) || (totalInput === Number(longRule.threshold_input_tokens) && (longRule.condition || "").includes("at or above"))));
    if (long) {
      for (const field of ["input", "cached_input", ...cacheWriteKinds, "output"]) {
        if (!Object.hasOwn(rates, field)) continue;
        const multiplier = longRule.multipliers?.[field];
        if (validRate(rates[field]) && validRate(multiplier)) rates[field] *= multiplier;
        else delete rates[field];
      }
    }
    return {rates, long, longRule, reviewRequired: reviewDue(model)};
  };
  const formatRate = value => {
    if (value == null || value === "") return "—";
    const n = Number(value);
    if (!Number.isFinite(n) || n < 0) return "—";
    return "$" + n.toLocaleString("en-US", {
      minimumFractionDigits: 2, maximumFractionDigits: 8
    });
  };
  // A dated Standard period and an undated tier snapshot are distinct contracts.
  const tieredFor = (model, date) => {
    const {tiered, previous_tiered, tiered_history=[]} = model?.pricing || {};
    if(!date || !tiered || date>=tiered.verified_at) return tiered;
    return [...tiered_history,previous_tiered].filter(Boolean).reverse().find(row=>date>=row.verified_at) || previous_tiered || tiered;
  };
  const scopesFor = (model, date) => tieredFor(model, date)?.scopes || [];
  const regionalFor = (model,date) => {
    const {regional,regional_history=[]}=model?.pricing||{};
    return date && regional && date<regional.observed_at ? [...regional_history].reverse().find(row=>date===row.observed_at)||regional : regional;
  };
  const regionalUnit = model => regionalFor(model)?.native_unit;
  const endpointGroups = (model, date) => {
    const regional = regionalFor(model,date);
    if (!regional) return scopesFor(model,date);
    if (!date || date >= regional.observed_at) return regional.contracts;
    return regional.legacy_standard ? [regional.legacy_standard] : scopesFor(model,date);
  };
  const error = message => ({ok:false,message});
  const validRate = value => typeof value === "number" && Number.isFinite(value) && value >= 0;
  const validCount = value => Number.isSafeInteger(value) && value >= 0;

  function regionalContract(model, {date, today, scope, region}) {
    const snapshot = regionalFor(model,date);
    const observed = snapshot.observed_at;
    if (!isoDate(date) || !isoDate(today) || observed > today ||
        (date !== observed && date !== today))
      return error("Choose the recorded observation date or today's date for this regional rate.");
    if (date !== observed && (reviewDue(model, today, observed) || model.lifecycle?.status !== "current"))
      return error("Reverification is due. Use the recorded observation date.");
    const contract = snapshot.contracts.find(entry => entry.scope === scope && entry.regions.includes(region));
    if (!contract) return error("Select a documented endpoint and deployment scope.");
    return {ok:true, contract, observed, sourceUrl:contract.source_url,
      label:scope+" · "+region+" · observed "+observed};
  }

  const serviceTiersFor = model => ["Standard", ...Object.keys(model?.service_tiers || {})];
  const canQuoteTokens = model => model?.pricing_status === "official-paid" &&
    model?.pricing_basis?.meter === "tokens" && (model.calculator_eligible === true || scopesFor(model).length > 0 || Boolean(regionalFor(model)));
  const reviewInterval = model => ({
    preview: 7, current: model?.pricing_status === "official-paid" ? 30 : 45, legacy: 90, deprecated: 180
  })[model?.lifecycle?.status];
  const reviewDue = (model, today=utcToday(), checked=model?.provenance?.verified_at) => {
    const days=reviewInterval(model);
    return !isoDate(today) || !isoDate(checked) || !days || checked>today ||
      Date.parse(today)-Date.parse(checked)>=days*86400000;
  };
  const reviewWarning = "Reverification required. Treat this as a provisional estimate.";
  const tokenQuote = (model, options) => {
    const {date, input, cached=0, cacheWrite=0, cacheWriteKind="cache_write", output, scope, region, cacheMode, serviceTier="Standard", today=utcToday()}=options;
    const standard = serviceTier === "Standard";
    const service = Object.hasOwn(model?.service_tiers || {}, serviceTier) ? model.service_tiers[serviceTier] : null;
    if (!standard && !service) return error("No cataloged rate for the selected service tier.");
    if (!canQuoteTokens(model)) return error("No compatible published token rate.");
    if(!isoDate(date) || !isoDate(today)) return error("Select a valid UTC billing date.");
    if(![input,cached,cacheWrite,output].every(n=>Number.isSafeInteger(n)&&n>=0) ||
       !Number.isSafeInteger(input+cached+cacheWrite+output)) return error("Enter non-negative whole token counts.");
    const quantity=model.pricing_basis.quantity;
    if(!Number.isFinite(quantity)||quantity<=0) return error("Unknown billing quantity.");
    const totalInput=input+cached+cacheWrite;
    if(totalInput > model.max_input_tokens) return error("Input exceeds the published maximum input.");
    if((cached || cacheWrite) && totalInput < model.pricing?.cache_min_input_tokens)
      return error("Cache estimate requires at least " + model.pricing.cache_min_input_tokens.toLocaleString("en-US") + " input tokens.");
    if(Number.isFinite(model.context_window) && totalInput+output>model.context_window)
      return error("Input plus output exceeds the published context window.");
    if(Number.isFinite(model.max_output) && output>model.max_output)
      return error("Output exceeds the published maximum output.");
    let rates, label, long=false, longRule=null, snapshot=false, sourceUrl, observed, effectivePeriod;
    let readDimension="cached_input", writeDimension=cacheWriteKind;
    const tiered=tieredFor(model,date);
    const regional=regionalFor(model,date);
    const useRegional=standard && regional && date>=regional.observed_at;
    if (standard && regional && !useRegional && (scope || region) &&
        !endpointGroups(model,date).some(group=>group.scope===scope && (!region || group.regions.includes(region))))
      return error("This endpoint and scope have no historical contract.");
    if (useRegional) {
      const match=regionalContract(model,{date,today,scope,region});
      if(!match.ok) return match;
      if(totalInput>regional.max_input_tokens) return error("Input exceeds the documented thinking-mode input limit.");
      const pricingBand=match.contract.bands.find(band =>
        totalInput>=band.min_input_tokens && totalInput<=band.max_input_tokens);
      if(!pricingBand) return error("No published tier covers this request's input length.");
      rates=reviewedRates(model,pricingBand.rates,date);
      const mode=cacheMode ?? (cacheWriteKind==="explicit_cache_creation" && cacheWrite ? "explicit" : cached ? "implicit" : "none");
      if(!["none","implicit","explicit"].includes(mode) || (mode==="none" && (cached || cacheWrite)) ||
         (mode==="implicit" && cacheWrite))
        return error("Cache counts do not match the selected cache mode.");
      if ((cached || cacheWrite) && totalInput < (regional.cache_min_input_tokens ?? 1))
        return error("Cache estimate requires at least "+regional.cache_min_input_tokens.toLocaleString("en-US")+" input tokens.");
      if(mode==="explicit"){
        readDimension="explicit_cache_read";
        writeDimension="explicit_cache_creation";
        if (!validRate(rates[readDimension]) || !validRate(rates[writeDimension]))
          return error("Explicit cache rates are not documented at this endpoint.");
      }
      if(mode==="implicit" && !validRate(rates[readDimension]))
        return error("Implicit cache rates are not documented at this endpoint.");
      ({label,sourceUrl,observed}=match);
      snapshot=true;
    } else if (!standard) {
      if (scope && scope !== "Global") return error("This service-tier rate covers Global routing only.");
      const {valid_through: expires, scheduled} = service;
      observed = service.observed_at;
      if (!isoDate(observed) || observed > today) return error("Service-tier observation date is unavailable.");
      if (date !== observed && reviewDue(model, today, observed)) {
        return error("Service-tier verification is due. Only its original observation date can be quoted.");
      }
      const scheduledRate = scheduled && date >= scheduled.start;
      const datedWindow = isoDate(expires) && date >= observed && date <= expires;
      if (!scheduledRate && (expires && date > expires || !datedWindow && date !== today && date !== observed)) {
        return error("No service-tier pricing is documented for this date.");
      }
      const band = (scheduledRate ? scheduled.bands : service.bands).find(period =>
        totalInput >= period.min_input_tokens && (period.max_input_tokens === null || totalInput <= period.max_input_tokens));
      if (!band) return error("No service-tier rate covers this request's input length.");
      rates = band.rates;
      label = serviceTier + " · Global · " + (scheduledRate ? "provider schedule from " + scheduled.start : "observed " + observed);
      if (!scheduledRate && expires) label += " · through " + expires;
      snapshot = !scheduledRate;
      if (scheduledRate) effectivePeriod = {start: scheduled.start, end: null};
      sourceUrl = service.source_url;
    } else if(tiered) {
      // The verified date documents an observation, not an effective start.
      // No historical or scheduled rates are inferred for these snapshots.
      if(!isoDate(tiered.verified_at) || tiered.verified_at > date || tiered.verified_at > today)
        return error("Tier pricing was not observed on or before the requested billing date.");
      if(date!==today && date!==tiered.verified_at) return error("Undated tier snapshot: choose today's date or its recorded verification date.");
      if(model.provider==="Alibaba Cloud" && date!==tiered.verified_at &&
         (reviewDue(model,today,tiered.verified_at) || model.lifecycle?.status!=="current"))
        return error("Reverification is due. Use the recorded observation date.");
      const selected=scopesFor(model,date).find(s=>s.scope===scope);
      if(!selected) return error("Select an explicitly documented billing region.");
      const tier=selected.tiers.find(t=>totalInput>=t.min_input_tokens &&
         (t.max_input_tokens==null||totalInput<=t.max_input_tokens));
      if(!tier) return error("No published tier covers this request's input length.");
      const cacheMinimum = tiered.cache_min_input_tokens ?? 1;
      if (tiered.cache_min_basis === "charged_prefix") {
        if ((cached > 0 && cached < cacheMinimum) || (cacheWrite > 0 && cached + cacheWrite < cacheMinimum))
          return error("Cache estimate requires a billed prefix of at least " + cacheMinimum.toLocaleString("en-US") + " tokens.");
      } else if ((cached || cacheWrite) && totalInput < cacheMinimum) {
        return error("Cache estimate requires at least " + cacheMinimum.toLocaleString("en-US") + " input tokens.");
      }
      // Tier prices are absolute endpoint prices, including any documented uplift.
      rates=reviewedRates(model, tier, date);
      label=selected.scope+" ("+selected.regions.join(", ")+") · "+tier.min_input_tokens.toLocaleString("en-US")+
        (tier.max_input_tokens==null?"+":"–"+tier.max_input_tokens.toLocaleString("en-US"))+
        " input tokens · observed "+tiered.verified_at;
      snapshot=true;
      sourceUrl=tiered.source_url;
      observed=tiered.verified_at;
    } else {
      const effective=effectiveRates(model,date,totalInput,today);
      if(!effective) return error(model.pricing?.standard_observations?.length?"No verified Standard price for this historical/future date; effective transition is unknown.":"No Standard pricing period is stored for this date.");
      ({rates,long,longRule}=effective);
      if (rates.observed_at) {
        snapshot=true;
        observed=rates.observed_at;
        effectivePeriod=null;
        label=(long?"Long-context Standard":"Standard")+" · observed "+observed+" · effective start unknown";
        sourceUrl=rates.source_url;
      } else {
        effectivePeriod = {start: rates.start, end: rates.end};
        label=(long?"Long-context Standard":"Standard")+" · "+rates.start+(rates.end?" → "+rates.end:" onward");
        sourceUrl=model.provenance?.evidence?.pricing;
      }
    }
    const requestedRates = ["input", "output"];
    if (cached > 0) requestedRates.push(readDimension);
    if (cacheWrite > 0) requestedRates.push(writeDimension);
    if (standard && requestedRates.some(dimension => rateReview(model, dimension, date))) {
      return error("A requested rate is unconfirmed or conflicting. Choose a workload with confirmed billing dimensions.");
    }
    if(!validRate(rates.input)||!validRate(rates.output)) return error("Input or output rate is not published.");
    if(cached>0 && !validRate(rates[readDimension])) return error("No published cached-input rate for this billing period. Use uncached input instead.");
    if(cacheWrite>0 && ((!useRegional && !cacheWriteKinds.includes(writeDimension)) || !validRate(rates[writeDimension])))
      return error("No published rate for the selected cache write.");
    const inputCost=input/quantity*rates.input, cachedCost=cached>0?cached/quantity*rates[readDimension]:0, outputCost=output/quantity*rates.output;
    const cacheWriteCost=cacheWrite>0?cacheWrite/quantity*rates[writeDimension]:0;
    const total=inputCost+cachedCost+cacheWriteCost+outputCost;
    if(!Number.isFinite(total)) return error("Workload cost exceeds numeric limits.");
    const checked = rates.checked_at || observed || (standard ? model.provenance?.verified_at : service.observed_at);
    return {ok:true,rates,label,long,longRule,snapshot,sourceUrl,checked,observed,effectivePeriod,readDimension,writeDimension,inputCost,cachedCost,cacheWriteCost,outputCost,total,reviewRequired:reviewDue(model,today,checked)};
  };
  // Input-only embedding endpoints have a published meter but no generative output charge.
  const inputOnlyQuote = (model, options) => {
    const {date, today=utcToday(), input, cached=0, cacheWrite=0, output=0, scope, region, serviceTier="Standard"} = options;
    const basis = model?.pricing_basis;
    if (model?.pricing_status !== "official-paid" || !model.capabilities?.includes("embeddings") ||
        basis?.meter !== "tokens" || basis.dimensions.includes("output") ||
        serviceTier !== "Standard" || scope || region || !isoDate(date) || !isoDate(today) ||
        !validCount(input) || !validCount(cached) || !Number.isSafeInteger(input + cached) || output || cacheWrite) {
      return error("No compatible published input-only token contract.");
    }
    if (Number.isFinite(model.context_window) && input + cached > model.context_window)
      return error("Input exceeds the published context window.");
    const rates = periodForDate(model, date);
    if (!validRate(rates?.input) || (cached > 0 && !validRate(rates.cached_input)) ||
        !Number.isFinite(basis.quantity) || basis.quantity <= 0) return error("A requested input rate is unpublished.");
    const inputCost = input / basis.quantity * rates.input;
    const cachedCost = cached > 0 ? cached / basis.quantity * rates.cached_input : 0;
    const total = inputCost + cachedCost;
    if (!Number.isFinite(total)) return error("Workload cost exceeds numeric limits.");
    return {ok:true, total, rates, inputCost, cachedCost, outputCost:0, cacheWriteCost:0,
      label:"Input-only Standard · " + rates.start + (rates.end ? " through " + rates.end : " onward"),
      sourceUrl:model.provenance?.evidence?.pricing, checked:model.provenance?.verified_at, reviewRequired:reviewDue(model,today)};
  };
  // Native-unit quotes are estimates for the explicitly stored dimension only.
  // Never extrapolate a starting megapixel rate into a full image price.
  const nativeQuote = (model,{date,dimension,units,scope,region,today=utcToday(),serviceTier="Standard"}) => {
    if(serviceTier!=="Standard") return {ok:false,message:"No cataloged rate for the selected service tier."};
    if(!isoDate(date) || model?.pricing_status!=="official-paid" || !model?.pricing_basis || model.pricing_basis.meter==="tokens" ||
       !Number.isFinite(units)||units<0) return {ok:false,message:"No compatible native-unit quote."};
    const review=rateReview(model,dimension,date);
    if(review) return {ok:false,message:"The requested rate is unconfirmed or conflicting.",sourceUrl:review.source_url};
    const regional=regionalUnit(model);
    if (regional) {
      if(!validCount(units) || dimension!==regional.dimension) return error("Enter whole provider-billed units for the documented dimension.");
      const match=regionalContract(model,{date,today,scope,region});
      if(!match.ok) return match;
      const rate=match.contract.rates[dimension];
      if(!validRate(rate)) return error("No published rate for this dimension and endpoint.");
      const total=units/regional.quantity*rate;
      return Number.isFinite(total)?{ok:true,total,rate,quantity:regional.quantity,displayUnit:regional.display_unit,
        observed:match.observed,sourceUrl:match.sourceUrl,label:match.label,snapshot:true,
        reviewRequired:reviewDue(model,today,match.observed)}:error("Workload cost exceeds numeric limits.");
    }
    const basis=model.pricing_basis, period=periodForDate(model,date,today);
    const rate=period?.rates?.[dimension];
    if(!basis.dimensions.includes(dimension)||!Number.isFinite(rate)||rate<0||
       !Number.isFinite(basis.quantity)||basis.quantity<=0) return {ok:false,message:"No published rate for this dimension and date."};
    const total=units/basis.quantity*rate;
    return Number.isFinite(total)?{ok:true,total,rate,quantity:basis.quantity,displayUnit:basis.display_unit,period,sourceUrl:period.source_url||model.provenance?.evidence?.pricing,checked:period.checked_at||model.provenance?.verified_at,reviewRequired:reviewDue(model,today,period.checked_at||model.provenance?.verified_at)}:
      {ok:false,message:"Workload cost exceeds numeric limits."};
  };
  const api = Object.freeze({utcToday, periodForDate, effectiveRates, formatRate, scopesFor, regionalFor, regionalUnit, endpointGroups, serviceTiersFor, canQuoteTokens,
    rateReview, reviewedRates, reviewInterval, reviewDue, reviewWarning, tokenQuote, inputOnlyQuote, nativeQuote});
  if (root) root.SXFPricing = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : (typeof globalThis !== "undefined" ? globalThis : null));
