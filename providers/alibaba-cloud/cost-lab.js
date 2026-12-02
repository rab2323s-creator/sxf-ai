(function (root) {
  "use strict";

  const policy = typeof module === "object" && module.exports
    ? require("../../assets/pricing-policy.js")
    : root.SXFPricing;
  const writeKinds = [
    ["cache_write", "Cache write"], ["cache_write_5m", "5-minute write"],
    ["cache_write_1h", "1-hour write"], ["cache_write_12h", "12-hour write"],
  ];
  const error = message => ({ok: false, message});
  const finiteCount = count => Number.isSafeInteger(count) && count >= 0;
  const modelDate = (model, mode) => mode === "Standard"
    ? policy.regionalFor(model)?.observed_at || model.pricing?.tiered?.verified_at || model.provenance?.verified_at
    : model.service_tiers?.[mode]?.observed_at;

  function endpoints(model, reference = {}, date) {
    const scoped = policy.endpointGroups(model, date);
    const groups = scoped.length ? scoped : reference.standard_scope && reference.standard_regions?.length
      ? [{scope: reference.standard_scope, regions: reference.standard_regions}] : [];
    return groups.flatMap(({scope, regions}) => regions.map(region => ({scope, region})));
  }

  const sameEndpoint = (left, right) => left?.scope === right?.scope && left?.region === right?.region;
  const isTextGeneration = model => model?.pricing_basis?.meter === "tokens"
    && model.access?.official_api === true && model.modalities?.input?.includes("text") && model.modalities?.output?.includes("text");

  function billingModes(model, endpoint, reference = {}) {
    return policy.serviceTiersFor(model).filter(mode => mode === "Standard" ||
      (endpoint.scope === "Global" && reference.service_regions?.[mode]?.includes(endpoint.region)));
  }

  function quote(model, reference = {}, workload, today = policy.utcToday()) {
    const {requests, input, output, cached, cacheWrite, cacheWriteKind, endpoint, mode, recorded, budget} = workload;
    if (!isTextGeneration(model) || !policy.canQuoteTokens(model)) return error("No compatible approved token contract.");
    const regional = mode === "Standard" && policy.regionalFor(model);
    const observed = modelDate(model, mode);
    const date = recorded ? workload.date || observed : today;
    if (!endpoint || !endpoints(model, reference, date).some(row => sameEndpoint(row, endpoint))) {
      return error("This endpoint and scope have no approved contract for the model.");
    }
    if (!billingModes(model, endpoint, reference).includes(mode)) return error("The selected billing mode is unavailable at this endpoint.");
    if (![requests, input, output, cached, cacheWrite].every(finiteCount) ||
        !Number.isSafeInteger(input + output)) return error("Enter non-negative whole request and token counts.");
    if (cacheWrite > input || cached > input - cacheWrite) return error("Cache hits and writes must fit inside the total input.");
    if (input === 0 && (requests > 0 || output > 0)) return error("A request requires at least one input token.");
    if (budget !== null && (!Number.isFinite(budget) || budget < 0)) return error("Enter a non-negative budget.");
    if (!Number.isSafeInteger(model.context_window) || !Number.isSafeInteger(model.max_output)) {
      return error("The model lacks published limits for validating this workload.");
    }
    if (reference.max_input && input > reference.max_input) return error("Input exceeds the documented thinking-mode input limit.");
    if (mode === "Standard" && model.pricing?.long_context) {
      const rule = model.pricing.long_context;
      const applies = input > Number(rule.threshold_input_tokens) ||
        (input === Number(rule.threshold_input_tokens) && (rule.condition || "").includes("at or above"));
      if (applies && [cached && "cached_input", cacheWrite && cacheWriteKind, "input", "output"]
        .filter(Boolean).some(dimension => typeof rule.multipliers?.[dimension] !== "number")) {
        return error("The long-context contract lacks a multiplier for a requested billing dimension.");
      }
    }

    if (!recorded && model.lifecycle?.status === "deprecated") {
      return error("Current estimate withheld. The catalog marks this model deprecated.");
    }
    if (!observed || observed > today || !date || date > today) return error("No verified rate date is available.");
    if (!regional && recorded && mode === "Standard" && model.pricing?.tiered && date !== observed) {
      return error("Undated tier snapshot. Use its recorded verification date.");
    }
    if (recorded && mode !== "Standard" && date !== observed) {
      return error("No service-tier observation for the selected recorded date.");
    }
    if (!regional && policy.reviewDue(model, date, observed)) {
      return error(recorded ? "No rate verified for the same recorded date." :
        "Current estimate withheld. The catalog rate needs reverification. Select Recorded observation to reproduce the dated example.");
    }
    if (!regional && !recorded && mode === "Standard") {
      const scoped = policy.scopesFor(model).find(group => group.scope === endpoint.scope);
      const conflicts = reference.tier_ceiling_conflicts || [];
      if (scoped?.tiers.some(tier => conflicts.some(band => band.recorded === tier.max_input_tokens))) {
        return error("Current estimate withheld. The catalog and provider document different tier boundaries.");
      }
    }
    const empty = !requests && !input && !output;
    if (empty && !regional) return {ok: true, noWorkload: true, monthly: 0, daily: 0, annual: 0};
    const result = policy.tokenQuote(model, {
      today, date, ...endpoint, serviceTier: mode, cacheMode: workload.cacheMode,
      input: empty ? 1 : input - cached - cacheWrite, cached, cacheWrite, cacheWriteKind, output,
    });
    if (!result.ok) return result;
    if (empty) return {ok: true, noWorkload: true, monthly: 0, daily: 0, annual: 0};
    const monthly = result.total * requests;
    const annual = monthly * 12;
    if (!Number.isFinite(annual)) return error("Volume exceeds the numeric range for this estimate.");
    const capacity = budget !== null && result.total > 0 ? Math.floor(budget / result.total) : null;
    return {
      ...result, date, observed: regional && date < observed ? (model.pricing.tiered?.verified_at || date) : observed, recorded, monthly, annual, daily: monthly / 30,
      capacity: Number.isSafeInteger(capacity) ? capacity : null,
    };
  }

  function quoteSpecialist(model, reference = {}, {endpoint, dimension, units, recorded}, today = policy.utcToday()) {
    if (model?.access?.official_api !== true) return error("No approved hosted specialist contract.");
    if (!endpoint || !endpoints(model, reference).some(row => sameEndpoint(row, endpoint))) {
      return error("This endpoint and scope have no approved specialist rate.");
    }
    const meter = model?.pricing_basis?.meter;
    const fractional = ["minutes", "instance_hours"].includes(meter);
    if (!Number.isFinite(units) || units < 0 || units > Number.MAX_SAFE_INTEGER ||
        (!fractional && !Number.isSafeInteger(units))) return error("Enter valid units for this meter.");
    const observed = modelDate(model, "Standard");
    if (!observed || observed > today || policy.reviewDue(model, observed, observed)) {
      return error("No verified specialist rate date is available.");
    }
    if (!recorded && (policy.reviewDue(model, today, observed) || model.lifecycle?.status === "deprecated")) {
      return error("Current estimate withheld. Check the verification date and model lifecycle.");
    }
    const date = recorded ? observed : today;
    const result = policy.nativeQuote(model, {date, today, dimension, units, ...endpoint});
    return result.ok ? {...result, date, observed, recorded,
      sourceUrl: result.sourceUrl || model.provenance?.evidence?.pricing} : result;
  }

  function exampleWorkload(model, reference, today = policy.utcToday(), recorded = false) {
    if (!isTextGeneration(model)) return null;
    const scopes = policy.scopesFor(model);
    for (const endpoint of endpoints(model, reference)) {
      for (const mode of billingModes(model, endpoint, reference)) {
        const observed = modelDate(model, mode);
        const date = recorded ? observed : today;
        if (!date || date > today || policy.reviewDue(model, date, observed)) continue;
        const service = model.service_tiers?.[mode];
        const tiered = scopes.find(group => group.scope === endpoint.scope);
        const bands = service?.scheduled && date >= service.scheduled.start
          ? service.scheduled.bands : service?.bands || tiered?.tiers || [];
        for (const input of new Set([4000, 1, ...bands.map(band => band.min_input_tokens)])) {
          const output = Math.min(800, model.max_output, model.context_window - input);
          if (!(output > 0)) continue;
          const workload = {endpoint, mode, input, output, requests: 10000, cached: 0,
            cacheWrite: 0, budget: null, date, recorded};
          if (quote(model, reference, workload, today).ok) return workload;
        }
      }
    }
    return null;
  }

  if (typeof module === "object" && module.exports) {
    module.exports = {billingModes, endpoints, modelDate, quote, quoteSpecialist, exampleWorkload};
    return;
  }

  const container = document.querySelector("[data-qwen-lab]");
  const data = document.querySelector("#qwen-catalog");
  if (!policy || !container || !data) return;
  const {models, currency, reference} = JSON.parse(data.textContent);
  const modelById = new Map(models.map(model => [model.model_id, model]));
  const form = container.querySelector("form");
  const results = container.querySelector("[data-quote-results]");
  const status = container.querySelector("[data-quote-status]");
  const copySummary = container.querySelector("[data-copy-summary]");
  const currentModel = () => modelById.get(form.elements.model.value);
  const selectedDate = () => form.elements.dateMode.value === "historical"
    ? currentModel()?.pricing?.tiered?.verified_at : undefined;
  const currentEndpoint = () => {
    const model = currentModel();
    return endpoints(model, reference[model?.model_id], selectedDate())[Number(form.elements.region.value)];
  };
  const names = new Intl.NumberFormat("en-US");
  const formatter = currency ? new Intl.NumberFormat("en-US", {
    style: "currency", currency, currencyDisplay: "narrowSymbol", maximumFractionDigits: 8,
  }) : null;
  const money = value => value > 0 && value < 0.00000001
    ? "< " + formatter.format(0.00000001) : formatter.format(value);

  function node(tag, value) {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = value;
    return element;
  }

  function setModes() {
    const field = form.elements.mode;
    const old = field.value;
    const endpoint = currentEndpoint();
    field.replaceChildren(...(endpoint ? billingModes(currentModel(), endpoint, reference[currentModel().model_id]) : [])
      .map(value => new Option(value === "Standard" ? "Standard pay-as-you-go" : value, value)));
    if ([...field.options].some(option => option.value === old)) field.value = old;
    const prices = currentModel()?.pricing || {};
    const service = currentModel()?.service_tiers?.[field.value];
    const bands = service ? [...service.bands, ...(service.scheduled?.bands || [])].map(band => band.rates) :
      [...(prices.standard || []), ...(prices.tiered?.scopes || []).flatMap(group => group.tiers)];
    const regional = field.value === "Standard" && !selectedDate() && policy.regionalFor(currentModel());
    const scoped = regional?.contracts?.find(contract => contract.scope === endpoint?.scope &&
      contract.regions.includes(endpoint?.region));
    const implicit = scoped?.bands?.some(band => band.rates.cached_input != null);
    const explicit = scoped?.bands?.some(band => band.rates.explicit_cache_read != null && band.rates.explicit_cache_creation != null);
    const cacheMode = form.elements.cacheMode;
    const prior = cacheMode.value;
    const cacheOptions = [["none","Uncached"], ...(implicit ? [["implicit","Implicit cache"]] : []),
      ...(explicit ? [["explicit","Explicit cache"]] : [])];
    cacheMode.replaceChildren(...cacheOptions.map(([key,label])=>new Option(label,key)));
    cacheMode.value = cacheOptions.some(([key])=>key===prior) ? prior : implicit ? "implicit" : "none";
    cacheMode.closest("label").hidden = !regional || cacheOptions.length===1;
    const writes = regional ? (explicit ? [["explicit_cache_creation","Explicit cache creation"]] : [])
      : writeKinds.filter(([key]) => bands.some(band => typeof band[key] === "number"));
    for (const label of form.querySelectorAll("[data-write], [data-write-kind]")) label.hidden = !writes.length;
    form.elements.cacheWriteKind.replaceChildren(...writes.map(([key, label]) => new Option(label, key)));
    syncCacheWrite();
  }

  function syncCacheWrite() {
    const fields = form.elements;
    const explicitOnly = fields.cacheWriteKind.value === "explicit_cache_creation";
    fields.cacheWrite.disabled = !fields.cacheWriteKind.options.length ||
      (explicitOnly && fields.cacheMode.value !== "explicit");
    if (fields.cacheWrite.disabled) fields.cacheWrite.value = "0";
  }

  function setEndpoints(preferred) {
    const model = currentModel();
    const dateMode = form.elements.dateMode;
    const historical = dateMode.querySelector('option[value="historical"]');
    historical.hidden = !(policy.regionalFor(model) && model?.pricing?.tiered);
    historical.disabled = historical.hidden;
    if (historical.disabled && dateMode.value === "historical") dateMode.value = "recorded";
    const options = endpoints(model, reference[model?.model_id], selectedDate());
    form.elements.region.replaceChildren(...options.map(({scope, region}, index) =>
      new Option(scope + " · " + region, index)));
    const same = options.findIndex(item => preferred && sameEndpoint(item, preferred));
    if (same >= 0) form.elements.region.value = same;
    setModes();
  }

  function resultCard(model, result, workload) {
    const card = node("article");
    card.className = "qwen-result";
    card.append(node("h4", model.model));
    if (!result.ok) {
      card.append(node("p", result.message));
      return card;
    }
    if (result.noWorkload) {
      card.append(node("p", "Zero requests and tokens · " + money(0) + " in projected usage."));
      return card;
    }

    const main = node("p", money(result.monthly) + " " + currency);
    main.className = "qwen-estimated-cost";
    card.append(main, node("p", "Estimated per month · " + names.format(workload.requests) + " requests"),
      node("p", names.format(workload.input) + " input · " + names.format(workload.output) + " output tokens per request"));
    const costs = [
      ["Per request", money(result.total)], ["Daily average", money(result.daily)], ["Annual", money(result.annual)],
      ["Uncached input / month", money(result.inputCost * workload.requests)],
      ["Output / month", money(result.outputCost * workload.requests)],
    ];
    if (workload.cached) costs.push(["Cache hits / month", money(result.cachedCost * workload.requests)]);
    if (workload.cacheWrite) costs.push(["Cache writes / month", money(result.cacheWriteCost * workload.requests)]);
    if (result.capacity !== null) costs.push(["Requests within budget", names.format(result.capacity)]);
    const breakdown = node("dl");
    for (const [label, value] of costs) {
      const row = node("div");
      row.append(node("dt", label), node("dd", value));
      breakdown.append(row);
    }
    card.append(breakdown);
    card.append(node("p", (result.recorded ? "Recorded estimate" : "Current eligible estimate") +
      " · " + result.date + " · " + workload.mode + " · " + workload.endpoint.region + " · " + result.label));
    const basis = model.pricing_basis.display_unit || ("per " + names.format(model.pricing_basis.quantity) + " tokens");
    const dimensions = "Input " + money(result.rates.input) + " · Output " + money(result.rates.output) +
      (workload.cached ? " · Cache hit " + money(result.rates[result.readDimension]) : "") +
      (workload.cacheWrite ? " · Cache write " + money(result.rates[result.writeDimension]) : "");
    card.append(node("p", dimensions + " " + currency + " " + basis + " · verified " + result.observed));
    if (result.sourceUrl) {
      const source = node("a", "Official billing evidence");
      source.href = result.sourceUrl;
      card.append(source);
    }
    return card;
  }

  function calculate() {
    results.replaceChildren();
    copySummary.hidden = true;
    if (!form.checkValidity()) {
      status.textContent = "Check the highlighted workload inputs before estimating.";
      return;
    }
    const primary = currentModel();
    if (!formatter || !primary) {
      status.textContent = "No cataloged models with a supported billing currency are available.";
      return;
    }
    const fields = form.elements;
    const workload = {
      endpoint: currentEndpoint(), mode: fields.mode.value, recorded: fields.dateMode.value !== "current",
      requests: fields.requests.valueAsNumber, input: fields.input.valueAsNumber, output: fields.output.valueAsNumber,
      cached: fields.cached.valueAsNumber, cacheWrite: fields.cacheWrite.valueAsNumber,
      cacheWriteKind: fields.cacheWriteKind.value, budget: fields.budget.value ? fields.budget.valueAsNumber : null,
    };
    const secondary = modelById.get(fields.compare.value);
    if (secondary === primary) {
      status.textContent = "Choose a different model for comparison.";
      return;
    }
    if (policy.regionalFor(primary) && !selectedDate() && workload.mode === "Standard")
      workload.cacheMode = fields.cacheMode.value;
    if (workload.recorded) workload.date = selectedDate() || modelDate(primary, workload.mode);
    const first = quote(primary, reference[primary.model_id] || {}, workload);
    results.append(resultCard(primary, first, workload));
    if (secondary) {
      const second = quote(secondary, reference[secondary.model_id] || {}, workload);
      results.append(resultCard(secondary, second, workload));
      if (first.ok && second.ok && !first.noWorkload && !second.noWorkload &&
          first.date === second.date && first.monthly !== second.monthly) {
        const lower = first.monthly < second.monthly ? primary.model : secondary.model;
        const savings = money(Math.abs(first.monthly - second.monthly));
        results.append(node("p", lower + " estimates " + savings + " less per month for this request shape and billing scope."));
      } else if (!first.ok || !second.ok) {
        results.append(node("p", "A comparable estimate requires both models to support the same endpoint, rate date and billing dimensions."));
      }
    }
    status.textContent = first.ok ? "Estimate updated." : "Primary estimate unavailable.";
    copySummary.hidden = !navigator.clipboard || !results.querySelector(".qwen-estimated-cost");
  }

  const eligible = [...form.elements.model.options].map(option => modelById.get(option.value));

  function applyExample(model, workload) {
    const fields = form.elements;
    fields.model.value = model.model_id;
    setEndpoints(workload.endpoint);
    fields.mode.value = workload.mode;
    setModes();
    fields.dateMode.value = workload.recorded ? "recorded" : "current";
    for (const [key, value] of Object.entries({
      input: workload.input, output: workload.output, requests: workload.requests, cached: 0, cacheWrite: 0, budget: "",
    })) fields[key].value = value;
    const comparable = eligible.find(other => other !== model &&
      quote(other, reference[other.model_id], workload, today).ok);
    fields.compare.value = comparable?.model_id || "";
    calculate();
  }

  function loadExample() {
    const candidates = [...eligible.filter(model => policy.scopesFor(model).length),
      ...eligible.filter(model => !policy.scopesFor(model).length)];
    for (const model of candidates) {
      const workload = exampleWorkload(model, reference[model.model_id], today, true);
      if (workload) {
        applyExample(model, workload);
        return;
      }
    }
    status.textContent = "No compatible recorded request could be reproduced.";
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    calculate();
  });
  form.elements.model.addEventListener("change", () => setEndpoints());
  form.elements.region.addEventListener("change", setModes);
  form.elements.mode.addEventListener("change", setModes);
  form.elements.cacheMode.addEventListener("change", syncCacheWrite);
  form.elements.dateMode.addEventListener("change", () => setEndpoints(currentEndpoint()));
  form.addEventListener("input", () => {
    if (results.childElementCount) {
      results.replaceChildren();
      copySummary.hidden = true;
      status.textContent = "Workload changed. Estimate cost to update the results.";
    }
  });
  container.querySelector("[data-worked-example]").addEventListener("click", loadExample);
  container.querySelector("[data-currency]").textContent = currency ? "(" + currency + ")" : "";
  const today = policy.utcToday();
  const newestChecks = new Map();
  for (const check of document.querySelectorAll("[data-rate-check][data-interval]")) {
    if (!check.dataset.rateCheck || !check.dataset.interval) continue;
    const age = Date.parse(today) - Date.parse(check.dataset.rateCheck);
    const due = age < 0 || age >= Number(check.dataset.interval) * 86400000;
    check.textContent = due ? "Reverification due" : "Within review window";
    const row = check.closest("[data-rate-model]");
    if (row && (!newestChecks.has(row.dataset.rateModel) || check.dataset.rateCheck > newestChecks.get(row.dataset.rateModel).date))
      newestChecks.set(row.dataset.rateModel, {date: check.dataset.rateCheck, due});
  }
  const current = new Map(eligible.map(model => [model.model_id,
    exampleWorkload(model, reference[model.model_id], today)]).filter(([, workload]) => workload));
  const specialist = document.querySelector("[data-specialist]");
  const specialistModels = specialist
    ? [...specialist.elements.model.options].map(option => modelById.get(option.value)) : [];
  const nativeDimensions = model => policy.regionalUnit(model) ? [policy.regionalUnit(model).dimension] : model.pricing_basis.dimensions;
  function specialistExample(model) {
    for (const endpoint of endpoints(model, reference[model.model_id])) {
      for (const dimension of nativeDimensions(model)) {
        const workload = {endpoint, dimension, units: 100, recorded: false};
        if (quoteSpecialist(model, reference[model.model_id], workload, today).ok) return workload;
      }
    }
    return null;
  }
  const specialistCurrent = new Map(specialistModels.map(model => [model.model_id, specialistExample(model)])
    .filter(([, workload]) => workload));
  for (const [selector, value] of [
    ["[data-current-coverage]", current.size + specialistCurrent.size],
    ["[data-overdue-coverage]", [...newestChecks.values()].filter(check => check.due).length],
  ]) {
    const cell = document.querySelector(selector);
    cell.textContent = value;
    cell.parentElement.hidden = false;
  }

  if (specialist) {
    const fields = specialist.elements;
    const model = () => modelById.get(fields.model.value);
    const output = specialist.querySelector("[data-specialist-status]");
    const evidence = specialist.querySelector("[data-specialist-source]");
    function specialistFields(workload) {
      const currentModel = model();
      const scoped = endpoints(currentModel, reference[currentModel.model_id]);
      fields.region.replaceChildren(...scoped.map(({scope, region}, index) =>
        new Option(scope + " · " + region, index)));
      fields.dimension.replaceChildren(...nativeDimensions(currentModel).map(dimension =>
        new Option(dimension.replaceAll("_", " "), dimension)));
      specialist.querySelector("[data-specialist-unit]").textContent =
        "(" + (policy.regionalUnit(currentModel)?.display_unit || currentModel.pricing_basis.meter.replaceAll("_", " ")) + ")";
      specialist.querySelector("[data-specialist-help]").textContent = ({
        image: "Enter the count of generated images.",
        second: "Enter already-billed whole audio seconds. No per-file rounding is assumed.",
        character: "Enter provider-billed characters. Chinese characters, kanji and hanja count twice. SSML tags are excluded.",
      })[policy.regionalUnit(currentModel)?.dimension] || "";
      if (workload) {
        fields.region.value = scoped.findIndex(endpoint => sameEndpoint(endpoint, workload.endpoint));
        fields.dimension.value = workload.dimension;
      }
      output.textContent = "";
      evidence.replaceChildren();
    }
    function calculateSpecialist() {
      const currentModel = model();
      const ref = reference[currentModel.model_id];
      const endpoint = endpoints(currentModel, ref)[Number(fields.region.value)];
      const result = quoteSpecialist(currentModel, ref, {endpoint, dimension: fields.dimension.value,
        units: fields.units.valueAsNumber, recorded: fields.dateMode.value === "recorded"});
      evidence.replaceChildren();
      output.textContent = result.ok
        ? money(result.total) + " " + currency + " estimated per month for this dimension"
        : result.message;
      if (result.ok) {
        evidence.append((result.recorded ? "Recorded" : "Current") + " · " + endpoint.scope + " · " + endpoint.region + " · " +
          money(result.rate) + " " + currency + " " + result.displayUnit + " · verified " + result.observed + " · ");
        if (result.sourceUrl) {
          const source = node("a", "Official billing evidence");
          source.href = result.sourceUrl;
          evidence.append(source);
        }
      }
    }
    specialist.addEventListener("input", () => {
      output.textContent = "";
      evidence.replaceChildren();
    });
    fields.model.addEventListener("change", () => specialistFields());
    specialist.addEventListener("submit", event => {
      event.preventDefault();
      calculateSpecialist();
    });
    const first = specialistCurrent.entries().next().value;
    if (first) fields.model.value = first[0];
    specialistFields(first?.[1]);
    specialist.hidden = false;
    if (first) calculateSpecialist();
  }

  const copyStatus = node("span");
  copyStatus.setAttribute("role", "status");
  copySummary.after(copyStatus);
  async function copy(value, target) {
    try {
      await navigator.clipboard.writeText(value);
      target.textContent = "Copied.";
    } catch {
      target.textContent = "Clipboard unavailable. Select the text to copy it.";
    }
  }
  if (navigator.clipboard) {
    copySummary.addEventListener("click", () => copy(results.innerText, copyStatus));
    for (const button of document.querySelectorAll("[data-copy]")) {
      const target = document.getElementById(button.dataset.copy);
      const feedback = node("span");
      feedback.setAttribute("role", "status");
      button.after(feedback);
      button.hidden = false;
      button.addEventListener("click", () => copy(target.textContent, feedback));
    }
  }
  document.querySelector("[data-lab-fallback]").hidden = true;
  container.hidden = false;
  const first = current.entries().next().value;
  if (first) applyExample(modelById.get(first[0]), first[1]);
  else loadExample();
})(typeof window !== "undefined" ? window : globalThis);
