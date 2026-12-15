/* Standard API charges for individual modalities with a published billing unit. */
(function (root) {
  "use strict";
  const isDate = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value;

  const quote = (model, {date, dimension, units, scope, region, serviceTier = "Standard", today = new Date().toISOString().slice(0, 10)}) => {
    const billing = model?.media_billing;
    const component = billing?.dimensions?.find(row => row.id === dimension);
    if (!component || model.pricing_status !== "official-paid") {
      return {ok: false, message: "No published charge for this billing dimension."};
    }
    if (serviceTier !== "Standard" || (billing.region
        ? region !== billing.region || scope !== "In-Region"
        : scope || region)) {
      return {ok: false, message: "No confirmed Standard media rate at this endpoint."};
    }
    const observed = billing.observed_at;
    if (!isDate(date) || !isDate(today) || !isDate(observed) || observed > today ||
        (date !== today && date !== observed)) {
      return {ok: false, message: "Choose today or the recorded observation date for this rate."};
    }
    const days = model.lifecycle?.status === "preview" ? 7 : 30;
    if (date === today && Date.parse(today) - Date.parse(observed) >= days * 86400000) {
      return {ok: false, message: "This observed charge requires a new source check."};
    }
    const {rate, quantity, unit, label, discrete} = component;
    if (!Number.isFinite(units) || units < 0 || (discrete && !Number.isSafeInteger(units))) {
      return {ok: false, message: discrete ? "Enter a non-negative whole number of units." : "Enter a non-negative quantity."};
    }
    if (!Number.isFinite(rate) || rate < 0 || !Number.isFinite(quantity) || quantity <= 0) {
      return {ok: false, message: "No confirmed rate for this billing dimension."};
    }
    const total = units / quantity * rate;
    return Number.isFinite(total)
      ? {ok: true, total, rate, quantity, displayUnit: "per " + quantity.toLocaleString("en-US") + " " + unit,
        label: label + " · official Standard rate observed " + observed}
      : {ok: false, message: "Workload cost exceeds numeric limits."};
  };

  const api = Object.freeze({quote});
  if (root) root.SXFMedia = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : null);
