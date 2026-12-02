(function (root) {
  "use strict";
  const fail = message => ({ok: false, message});
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const tokenIds = new Set(["qwen3.8-max", "qwen3.8-27b", "qwen3.5-397b-a17b"]);
  const nativeUnits = {
    "qwen-image-2.1-pro": ["Image Generation", "Per image", 1, "generated images"],
    "qwen3-tts-flash": ["TTS", "Per 10,000 characters", 10000, "provider-billed characters"],
    "qwen3-asr-flash": ["Audio Duration", "Per second", 1, "provider-billed whole seconds"]
  };
  const decimal = /^(?:0|[1-9]\\d*)(?:\\.\\d+)?$/;
  function rate(contract, name, unit) {
    const row = contract.rates?.[name];
    if (!Array.isArray(row) || row.length !== 2 || row[1] !== unit ||
        typeof row[0] !== "string" || !decimal.test(row[0])) return null;
    const value = Number(row[0]);
    return Number.isFinite(value) && value > 0 ? value : null;
  }
  function endpoints(observation) {
    const result = new Map();
    for (const contract of observation.contracts || []) {
      for (const region of contract.regions || []) {
        const key = JSON.stringify([contract.scope, region]);
        result.set(key, {key, scope: contract.scope, region});
      }
    }
    return [...result.values()];
  }
  function band(contract, id) {
    if (id !== "qwen3.5-397b-a17b")
      return contract.request_band ? null : [1, 1000000];
    const m = /^(1|128,001)–(128,000|256,000) input tokens$/.exec(contract.request_band || "");
    if (!m) return null;
    return m.slice(1).map(s => Number(s.replaceAll(",", "")));
  }
  function quote(observation, model, reference, workload, today = new Date().toISOString().slice(0, 10)) {
    if (!observation || !model || model.model_id !== observation.model_id ||
        model.access?.official_api !== true || observation.currency !== "USD" ||
        observation.effective_from !== null) return fail("No compatible observed contract.");
    const day = /^\\d{4}-\\d{2}-\\d{2}$/;
    const observed = observation.reviewed_on;
    if (!day.test(observed) || !day.test(today) || !Number.isFinite(Date.parse(observed)) ||
        !Number.isFinite(Date.parse(today)) || observed > today) return fail("Invalid or future observation date.");
    if (!["recorded", "current"].includes(workload.freshness)) return fail("Select an observation mode.");
    if (workload.freshness === "current" &&
        (Date.parse(today) - Date.parse(observed) >= 30 * 86400000 || model.lifecycle?.status !== "current"))
      return fail("Reverification due. Use recorded list rates only.");
    const candidates = (observation.contracts || []).filter(c =>
      c.scope === workload.scope && c.regions.includes(workload.region));
    const withEvidence = (result, contract) => ({...result, ok: true, observed,
      source: contract.source_url || observation.source_url, scope: workload.scope, region: workload.region});
    if (tokenIds.has(model.model_id)) {
      const {requests, input, output, cacheMode, read, write} = workload;
      if (![requests,input,output,read,write].every(count) || input < 1 ||
          !Number.isSafeInteger(input + output)) return fail("Enter valid whole request and token counts.");
      if (read > input || write > input - read) return fail("Cache tokens must fit within total input.");
      if (!Number.isSafeInteger(model.context_window) || !Number.isSafeInteger(model.max_output) ||
          !Number.isSafeInteger(reference?.max_input) || input > reference.max_input ||
          output > model.max_output || input + output > model.context_window)
        return fail("Workload exceeds documented conservative model limits.");
      if (!["none","implicit","explicit"].includes(cacheMode) ||
          (cacheMode === "none" && (read || write)) || (cacheMode === "implicit" && write))
        return fail("Cache counts do not match the selected cache mode.");
      if ((read || write) && input < 1024) return fail("Cache estimate requires at least 1,024 input tokens.");
      const matched = candidates.filter(c => {
        const limits = band(c, model.model_id);
        return limits && input >= limits[0] && input <= limits[1];
      });
      if (matched.length !== 1) return fail("No unique observed input band for this endpoint.");
      const contract = matched[0], unit = "Per 1M tokens";
      const inRate = rate(contract, "Input", unit), outRate = rate(contract, "Output", unit);
      const readRate = cacheMode === "implicit" ? rate(contract, "Input(Implicit Cache)", unit)
        : cacheMode === "explicit" ? rate(contract, "Explicit Cache Read", unit) : null;
      const writeRate = cacheMode === "explicit" ? rate(contract, "Explicit Cache Creation", unit) : null;
      if (inRate === null || outRate === null || (read && readRate === null) || (write && writeRate === null))
        return fail("The selected rate or cache dimension is not documented for this endpoint.");
      if ((cacheMode === "implicit" && readRate === null) ||
          (cacheMode === "explicit" && (readRate === null || writeRate === null)))
        return fail("This cache mode is not documented for this endpoint.");
      const perRequest = ((input-read-write)*inRate + output*outRate +
        read*(readRate ?? 0) + write*(writeRate ?? 0)) / 1000000;
      const total = perRequest * requests;
      if (!Number.isFinite(total)) return fail("Estimate exceeds the numeric range.");
      return withEvidence({total, perRequest, unit: "monthly requests"}, contract);
    }
    const spec = nativeUnits[model.model_id];
    if (!spec || candidates.length !== 1 || !count(workload.units)) return fail("Enter whole billed units for a documented region.");
    const [label, unit, quantity, display] = spec, contract = candidates[0];
    const value = rate(contract, label, unit);
    if (value === null) return fail("No compatible observed specialist rate.");
    const total = workload.units * value / quantity;
    if (!Number.isFinite(total)) return fail("Estimate exceeds the numeric range.");
    return withEvidence({total, rate: value, unit: display}, contract);
  }
  if (typeof module === "object" && module.exports) {
    module.exports = {quote, endpoints};
    return;
  }
  const form = document.querySelector("[data-regional-observation-lab]");
  const payload = document.querySelector("#qwen-observed-rates");
  const catalog = document.querySelector("#qwen-catalog");
  if (!form || !payload || !catalog) return;
  const {models, reference} = JSON.parse(catalog.textContent);
  const modelById = new Map(models.map(m => [m.model_id,m]));
  const observations = JSON.parse(payload.textContent).observations.filter(o => modelById.has(o.model_id));
  if (!observations.length) return;
  const fields = form.elements, tokens = form.querySelector("[data-observed-tokens]"),
    native = form.querySelector("[data-observed-native]"), result = form.querySelector("[data-observed-result]"),
    source = form.querySelector("[data-observed-source]"), help = form.querySelector("[data-observed-help]");
  const obs = () => observations.find(o => o.model_id === fields.model.value);
  const selected = () => endpoints(obs()).find(ep => ep.key === fields.endpoint.value);
  function toggle(group, active) {
    group.hidden = !active;
    group.querySelectorAll("input,select").forEach(field => {field.disabled = !active;});
  }
  function clear() {result.textContent = ""; source.replaceChildren();}
  function syncCache() {
    const active = tokenIds.has(fields.model.value);
    const mode = fields.cacheMode.value;
    fields.read.disabled = !active || mode === "none";
    fields.write.disabled = !active || mode !== "explicit";
    if (fields.read.disabled) fields.read.value = "0";
    if (fields.write.disabled) fields.write.value = "0";
  }
  function update() {
    const observation = obs(), isToken = tokenIds.has(observation.model_id);
    fields.endpoint.replaceChildren(...endpoints(observation).map(ep => new Option(ep.scope+" · "+ep.region,ep.key)));
    toggle(tokens,isToken); toggle(native,!isToken);
    fields.cacheMode.value = "none"; syncCache();
    if (!isToken) form.querySelector("[data-observed-unit]").textContent = "("+nativeUnits[observation.model_id][3]+")";
    help.textContent = isToken
      ? "Use measured billable token counts. Implicit and explicit cache modes cannot be combined. Cache storage and other charges are excluded."
      : observation.model_id === "qwen3-tts-flash"
      ? "Enter the provider's billable character count: Chinese characters, kanji and hanja count twice; SSML tags are excluded."
      : observation.model_id === "qwen3-asr-flash"
      ? "Enter already-billed whole seconds. No per-file duration rounding is assumed."
      : "Enter generated image count. Beijing scope wording differs between official documents; verify the exact deployment.";
    clear();
  }
  fields.model.replaceChildren(...observations.map(o => new Option(modelById.get(o.model_id).model,o.model_id)));
  fields.model.addEventListener("change",update);
  fields.cacheMode.addEventListener("change",syncCache);
  form.addEventListener("input",clear);
  form.addEventListener("change",clear);
  form.addEventListener("submit",event => {
    event.preventDefault();
    const o = obs(), ep = selected();
    const q = quote(o,modelById.get(o.model_id),reference[o.model_id],{...ep,
      freshness:fields.freshness.value,requests:fields.requests.valueAsNumber,input:fields.input.valueAsNumber,
      output:fields.output.valueAsNumber,cacheMode:fields.cacheMode.value,
      read:fields.read.valueAsNumber,write:fields.write.valueAsNumber,units:fields.units.valueAsNumber});
    clear();
    if (!q.ok) {result.textContent=q.message; return;}
    result.textContent = "USD "+q.total.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:8})+
      " estimated monthly list charge";
    source.append(q.scope+" · "+q.region+" · observed "+q.observed+" · ");
    const a=document.createElement("a");
    if (typeof q.source === "string" && /^https:\\/\\/www\\.alibabacloud\\.com\\//.test(q.source)) {
      a.href=q.source; a.textContent="Official rate source"; source.append(a);
    }
  });
  update(); form.hidden=false;
})(typeof window !== "undefined" ? window : globalThis);
