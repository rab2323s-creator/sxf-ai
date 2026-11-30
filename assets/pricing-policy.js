/* SXF Standard API pricing: date-policy implementation for browser consumers.
   Source of amounts: /data/model-pricing.json. Dates are inclusive UTC calendar days.
   Keep parity with scripts/update_news.py:active_standard_price; tested in CI. */
(function (root) {
  "use strict";
  const utcToday = () => new Date().toISOString().slice(0, 10);
  const isoDate = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value)) && new Date(value).toISOString().slice(0,10) === value;
  const periodForDate = (model, date) => {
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
    return ordered.find(period => date >= period.start && (!period.end || date <= period.end)) || null;
  };
  const cacheWriteKinds = Object.freeze(["cache_write", "cache_write_5m", "cache_write_1h"]);
  const effectiveRates = (model, date, totalInput) => {
    const period = periodForDate(model, date);
    if (!period) return null;
    const rates = {...period};
    const longRule = model?.pricing?.long_context;
    const long = Boolean(longRule && (totalInput > Number(longRule.threshold_input_tokens) || (totalInput === Number(longRule.threshold_input_tokens) && (longRule.condition || "").includes("at or above"))));
    if (long) {
      for (const field of ["input", "cached_input", ...cacheWriteKinds, "output"]) {
        if (typeof rates[field] === "number" && typeof longRule.multipliers?.[field] === "number") {
          rates[field] *= longRule.multipliers[field];
        }
      }
    }
    return {rates, long, longRule};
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
  const scopesFor = model => model?.pricing?.tiered?.scopes || [];
  const canQuoteTokens = model => model?.pricing_status === "official-paid" &&
    model?.pricing_basis?.meter === "tokens" && (model.calculator_eligible === true || scopesFor(model).length > 0);
  const reviewInterval = model => ({
    preview: 7, current: model?.pricing_status === "official-paid" ? 30 : 45, legacy: 90, deprecated: 180
  })[model?.lifecycle?.status];
  const reviewDue = (model, today=utcToday()) => {
    const checked=model?.provenance?.verified_at;
    const days=reviewInterval(model);
    return !isoDate(today) || !isoDate(checked) || !days || checked>today ||
      Date.parse(today)-Date.parse(checked)>=days*86400000;
  };
  const tokenQuote = (model, options) => {
    const {date, input, cached=0, cacheWrite=0, cacheWriteKind="cache_write", output, scope, serviceTier="Standard", today=utcToday()}=options;
    const error=(message)=>({ok:false,message});
    if(serviceTier!=="Standard") return error("No cataloged rate for the selected service tier.");
    if(!canQuoteTokens(model)) return error("No compatible published token rate.");
    if(!isoDate(date) || !isoDate(today)) return error("Select a valid UTC billing date.");
    if(![input,cached,cacheWrite,output].every(n=>Number.isSafeInteger(n)&&n>=0) ||
       !Number.isSafeInteger(input+cached+cacheWrite+output)) return error("Enter non-negative whole token counts.");
    const quantity=model.pricing_basis.quantity;
    if(!Number.isFinite(quantity)||quantity<=0) return error("Unknown billing quantity.");
    const totalInput=input+cached+cacheWrite;
    if(Number.isFinite(model.context_window) && totalInput+output>model.context_window)
      return error("Input plus output exceeds the published context window.");
    if(Number.isFinite(model.max_output) && output>model.max_output)
      return error("Output exceeds the published maximum output.");
    let rates, label, long=false, longRule=null, snapshot=false;
    const tiered=model.pricing?.tiered;
    if(tiered) {
      // The verified date documents an observation, not an effective start.
      // No historical or scheduled rates are inferred for these snapshots.
      if(date!==today && date!==tiered.verified_at) return error("Undated tier snapshot: choose today's date or its recorded verification date.");
      const selected=scopesFor(model).find(s=>s.scope===scope);
      if(!selected) return error("Select an explicitly documented billing region.");
      const tier=selected.tiers.find(t=>totalInput>=t.min_input_tokens &&
         (t.max_input_tokens==null||totalInput<=t.max_input_tokens));
      if(!tier) return error("No published tier covers this request's input length.");
      rates=tier;
      label=selected.scope+" ("+selected.regions.join(", ")+") · "+tier.min_input_tokens.toLocaleString("en-US")+
        (tier.max_input_tokens==null?"+":"–"+tier.max_input_tokens.toLocaleString("en-US"))+
        " input tokens · observed "+tiered.verified_at;
      snapshot=true;
    } else {
      const effective=effectiveRates(model,date,totalInput);
      if(!effective) return error("No Standard pricing period is stored for this date.");
      ({rates,long,longRule}=effective);
      label=(long?"Long-context Standard":"Standard")+" · "+rates.start+(rates.end?" → "+rates.end:" onward");
    }
    const valid=n=>typeof n==="number"&&Number.isFinite(n)&&n>=0;
    if(!valid(rates.input)||!valid(rates.output)) return error("Input or output rate is not published.");
    if(cached>0 && !valid(rates.cached_input)) return error("No published cached-input rate for this billing period. Use uncached input instead.");
    if(cacheWrite>0 && (!cacheWriteKinds.includes(cacheWriteKind)||!valid(rates[cacheWriteKind])))
      return error("No published rate for the selected cache write.");
    const inputCost=input/quantity*rates.input, cachedCost=cached/quantity*(rates.cached_input??0), outputCost=output/quantity*rates.output;
    const cacheWriteCost=cacheWrite>0?cacheWrite/quantity*rates[cacheWriteKind]:0;
    const total=inputCost+cachedCost+cacheWriteCost+outputCost;
    if(!Number.isFinite(total)) return error("Workload cost exceeds numeric limits.");
    return {ok:true,rates,label,long,longRule,snapshot,inputCost,cachedCost,cacheWriteCost,outputCost,total,reviewRequired:reviewDue(model,today)};
  };
  // Native-unit quotes are estimates for the explicitly stored dimension only.
  // Never extrapolate a starting megapixel rate into a full image price.
  const nativeQuote = (model,{date,dimension,units,serviceTier="Standard"}) => {
    if(serviceTier!=="Standard") return {ok:false,message:"No cataloged rate for the selected service tier."};
    if(!isoDate(date) || model?.pricing_status!=="official-paid" || !model?.pricing_basis || model.pricing_basis.meter==="tokens" ||
       !Number.isFinite(units)||units<0) return {ok:false,message:"No compatible native-unit quote."};
    const basis=model.pricing_basis, period=periodForDate(model,date);
    const rate=period?.rates?.[dimension];
    if(!basis.dimensions.includes(dimension)||!Number.isFinite(rate)||rate<0||
       !Number.isFinite(basis.quantity)||basis.quantity<=0) return {ok:false,message:"No published rate for this dimension and date."};
    const total=units/basis.quantity*rate;
    return Number.isFinite(total)?{ok:true,total,rate,quantity:basis.quantity,displayUnit:basis.display_unit,period}:
      {ok:false,message:"Workload cost exceeds numeric limits."};
  };
  const api = Object.freeze({utcToday, periodForDate, effectiveRates, formatRate, scopesFor, canQuoteTokens, reviewInterval, reviewDue, tokenQuote, nativeQuote});
  if (root) root.SXFPricing = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : (typeof globalThis !== "undefined" ? globalThis : null));
