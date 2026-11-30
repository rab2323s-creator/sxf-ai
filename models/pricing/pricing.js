(() => {
  const tableRows = [...document.querySelectorAll("[data-pricing-row]")];
  const filters = [...document.querySelectorAll("[data-pricing-filter]")];
  const search = document.getElementById("pricingSearch");
  const empty = document.getElementById("pricingEmpty");
  const modelSelect = document.getElementById("pricingModel");
  const pricingDate = document.getElementById("pricingDate");
  const uncachedInput = document.getElementById("pricingInput");
  const cachedInput = document.getElementById("pricingCached");
  const outputTokens = document.getElementById("pricingOutput");
  const totalNode = document.getElementById("pricingTotal");
  const inputCostNode = document.getElementById("pricingInputCost");
  const cachedCostNode = document.getElementById("pricingCachedCost");
  const outputCostNode = document.getElementById("pricingOutputCost");
  const rateProfileNode = document.getElementById("pricingRateProfile");
  const warningNode = document.getElementById("pricingWarning");
  const presets = [...document.querySelectorAll("[data-pricing-preset]")];

  if (!modelSelect || !pricingDate || !totalNode) return;

  const meterFilter = document.getElementById("pricingMeter");
  const lifecycleFilter = document.getElementById("pricingLifecycle");
  const statusFilter = document.getElementById("pricingStatus");
  const sortFilter = document.getElementById("pricingSort");
  const countNode = document.getElementById("pricingCount");
  const requests = document.getElementById("pricingRequests");
  const monthly = document.getElementById("pricingMonthly");
  const originalOrder = new Map(tableRows.map((row, i) => [row, i]));
  let activeProvider = "all";
  let catalog = null;
  let byId = new Map();

  const number = value => {
    const parsed = Number(value);
    return Number.isFinite(parsed) && parsed >= 0 ? Math.floor(parsed) : 0;
  };

  const money = value => {
    const abs = Math.abs(value);
    const digits = abs >= 100 ? 2 : abs >= 1 ? 4 : 6;
    return "$" + value.toLocaleString(undefined, {
      minimumFractionDigits: 0,
      maximumFractionDigits: digits
    });
  };

  const rateMoney = value => window.SXFPricing.formatRate(value);

  const isTokenCalculatorModel = model =>
    model?.pricing_basis?.meter === "tokens" &&
    model?.pricing_status === "official-paid" &&
    model?.calculator_eligible === true;

  const pricingQuantity = model => Number(model?.pricing_basis?.quantity || 1_000_000);
  const pricingDisplayUnit = model => model?.pricing_basis?.display_unit || "per 1 million tokens";

  const {periodForDate, effectiveRates, utcToday} = window.SXFPricing;

  const updateFilters = () => {
    const query = (search?.value || "").trim().toLowerCase();
    let visible = 0;
    for (const row of tableRows) {
      const providerMatch = activeProvider === "all" || row.dataset.provider === activeProvider;
      const haystack = (row.dataset.search || "").toLowerCase();
      const searchMatch = !query || haystack.includes(query);
      const matches = (control, value) => !control || control.value === "all" || control.value === value;
      const show = providerMatch && searchMatch && matches(meterFilter, row.dataset.meter)
        && matches(lifecycleFilter, row.dataset.lifecycle) && matches(statusFilter, row.dataset.status);
      row.hidden = !show;
      if (show) visible += 1;
    }
    if (empty) empty.hidden = visible !== 0;
    if (countNode) countNode.textContent = visible + " of " + tableRows.length + " models";
    const text = row => row.querySelector("th a")?.textContent || "";
    const sorted = [...tableRows].sort((a,b) => {
      if (sortFilter?.value === "name") return text(a).localeCompare(text(b));
      if (sortFilter?.value === "provider") return a.dataset.provider.localeCompare(b.dataset.provider) || text(a).localeCompare(text(b));
      if (sortFilter?.value === "checked") return (b.querySelector("[data-checked]")?.dataset.checked || "").localeCompare(a.querySelector("[data-checked]")?.dataset.checked || "");
      return originalOrder.get(a)-originalOrder.get(b);
    });
    const body = tableRows[0]?.parentNode;
    if (body) sorted.forEach(row => body.appendChild(row));
  };

  const populateModels = models => {
    modelSelect.replaceChildren();
    const groups = new Map();
    for (const model of models) {
      if (!isTokenCalculatorModel(model)) continue;
      if (!groups.has(model.provider)) groups.set(model.provider, []);
      groups.get(model.provider).push(model);
    }

    for (const [provider, modelsForProvider] of groups) {
      const group = document.createElement("optgroup");
      group.label = provider;
      for (const model of modelsForProvider) {
        const option = document.createElement("option");
        option.value = model.model_id;
        option.textContent = model.model;
        group.appendChild(option);
      }
      modelSelect.appendChild(group);
    }

    if (byId.has("gpt-6-sol")) modelSelect.value = "gpt-6-sol";
  };

  const updateCalculator = () => {
    if (!catalog) return;
    const model = byId.get(modelSelect.value);
    if (!model) return;
    if (!isTokenCalculatorModel(model)) {
      totalNode.textContent = "—";
      if (monthly) monthly.textContent = "—";
      inputCostNode.textContent = "—";
      cachedCostNode.textContent = "—";
      outputCostNode.textContent = "—";
      rateProfileNode.textContent = "This model has no provider-published Standard paid token rate eligible for the calculator.";
      warningNode.hidden = true;
      return;
    }

    const input = number(uncachedInput?.value);
    const cached = number(cachedInput?.value);
    const output = number(outputTokens?.value);
    const totalInput = input + cached;
    const date = pricingDate.value || utcToday();
    const effective = effectiveRates(model, date, totalInput);

    if (!effective) {
      totalNode.textContent = "—";
      if (monthly) monthly.textContent = "—";
      inputCostNode.textContent = "—";
      cachedCostNode.textContent = "—";
      outputCostNode.textContent = "—";
      rateProfileNode.textContent = "No Standard pricing period is stored for this date.";
      warningNode.hidden = true;
      return;
    }

    const {rates, long, longRule} = effective;
    const quantity = pricingQuantity(model);
    if (cached > 0 && rates.cached_input == null) {
      totalNode.textContent = inputCostNode.textContent = cachedCostNode.textContent = outputCostNode.textContent = "—";
      if (monthly) monthly.textContent = "—";
      rateProfileNode.textContent = "No published cached-input rate for this billing period. Use uncached input instead.";
      warningNode.hidden = true;
      return;
    }
    const cachedRate = rates.cached_input ?? rates.input;
    const inputCost = input / quantity * rates.input;
    const cachedCost = cached / quantity * cachedRate;
    const outputCost = output / quantity * rates.output;
    const total = inputCost + cachedCost + outputCost;

    totalNode.textContent = money(total);
    if (monthly) monthly.textContent = money(total * Math.max(1, number(requests?.value)));
    inputCostNode.textContent = money(inputCost);
    cachedCostNode.textContent = money(cachedCost);
    outputCostNode.textContent = money(outputCost);

    const periodLabel = rates.end ? rates.start + " → " + rates.end : rates.start + " onward";
    const profile = [
      long ? "Long-context Standard" : "Standard",
      periodLabel,
      "Input " + rateMoney(rates.input) + " " + pricingDisplayUnit(model),
      "Cached " + (rates.cached_input == null ? "not published" : rateMoney(rates.cached_input) + " " + pricingDisplayUnit(model)),
      "Output " + rateMoney(rates.output) + " " + pricingDisplayUnit(model)
    ];
    rateProfileNode.textContent = profile.join(" · ");

    const warnings = [];
    const checked = model.provenance?.verified_at;
    const days = {preview:7,current:30,legacy:90,deprecated:180}[model.lifecycle?.status] || 30;
    if (checked && Date.parse(utcToday()) - Date.parse(checked) > days * 86400000)
      warnings.push("Last recorded verification: " + checked + ". Reverification required; estimate is not confirmed current pricing.");
    if (model.lifecycle?.status === "deprecated") warnings.push("Historical model; verify routing and billing before use.");
    if (long) {
      warnings.push("Long-context pricing is active at the documented threshold of " +
        Number(longRule.threshold_input_tokens).toLocaleString() +
        " tokens. The published multiplier applies to the entire request.");
    }
    if (Number.isFinite(Number(model.context_window)) && model.context_window != null &&
        totalInput + output > Number(model.context_window)) {
      warnings.push("Input plus output exceeds this model's published context window of " +
        Number(model.context_window).toLocaleString() + " tokens.");
    }
    if (Number.isFinite(Number(model.max_output)) && model.max_output != null &&
        model.max_output !== "unlimited" && output > Number(model.max_output)) {
      warnings.push("Output tokens exceed this model's published maximum output of " +
        Number(model.max_output).toLocaleString() + " tokens.");
    }

    warningNode.hidden = warnings.length === 0;
    warningNode.textContent = warnings.join(" ");
  };

  filters.forEach(button => button.addEventListener("click", () => {
    filters.forEach(item => item.classList.remove("is-active"));
    button.classList.add("is-active");
    activeProvider = button.dataset.pricingFilter || "all";
    updateFilters();
  }));

  search?.addEventListener("input", updateFilters);
  [meterFilter,lifecycleFilter,statusFilter,sortFilter].forEach(node => node?.addEventListener("change",updateFilters));
  document.getElementById("pricingExport")?.addEventListener("click", () => {
    const quote = value => '"' + String(value).replace(/"/g,'""') + '"';
    const rows = [...(tableRows[0]?.parentNode?.rows || [])].filter(row => !row.hidden);
    const lines = [["Model","Provider","Context","Max output","Primary rate","Cached rate","Output rate","Billing unit","Lifecycle","Verification"], ...rows.map(row => [
      row.querySelector("th a")?.textContent || "", ...[...row.cells].slice(1,7).map(cell => cell.innerText), row.dataset.meter, row.dataset.lifecycle, row.querySelector(".pricing-verification")?.textContent || ""
    ])].map(row => row.map(quote).join(","));
    const url = URL.createObjectURL(new Blob([lines.join("\r\n")],{type:"text/csv;charset=utf-8"}));
    const a = document.createElement("a"); a.href=url; a.download="sxf-pricing.csv"; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  const refreshVerification = () => {
    const today = utcToday();
    for (const row of tableRows) {
      const node=row.querySelector(".pricing-verification"); if(!node) continue;
      const expired=node.dataset.until && today>node.dataset.until;
      if(expired){for(const cell of [...row.cells].slice(4,7))cell.textContent="—";}
      const stale=today>node.dataset.due;
      const state=row.dataset.lifecycle==="deprecated"?"Historical":expired?"Expired snapshot":stale?"Review required":node.textContent.split(" · ")[0];
      node.dataset.state=expired?"expired":stale?"review":"checked";
      node.textContent=state+" · "+node.dataset.checked;
    }
  };
  refreshVerification();
  updateFilters();
  const historyNode=document.getElementById("pricingHistory");
  if(historyNode) fetch("/data/model-history.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("History unavailable");return r.json();}).then(data=>{
    const events=(data.events||[]).filter(e=>e.type!=="baseline" && e.changes?.some(c=>c.field==="pricing")).slice(-8).reverse();
    historyNode.replaceChildren();
    for(const event of events){
      const article=document.createElement("article"), label=document.createElement("strong"), date=document.createElement("time"), note=document.createElement("p");
      label.textContent=event.model_id;date.textContent=event.verified_at;date.dateTime=event.verified_at;
      note.textContent="Pricing record updated · see model record for billing periods.";
      article.append(label,date,note);historyNode.append(article);
    }
    if(!events.length) historyNode.textContent="No recorded pricing changes.";
  }).catch(()=>{historyNode.textContent="Pricing history unavailable. The change ledger remains linked below.";});
  [modelSelect, pricingDate, uncachedInput, cachedInput, outputTokens, requests].forEach(node => {
    node?.addEventListener("input", updateCalculator);
    node?.addEventListener("change", updateCalculator);
  });

  presets.forEach(button => button.addEventListener("click", () => {
    uncachedInput.value = button.dataset.input || "0";
    cachedInput.value = button.dataset.cached || "0";
    outputTokens.value = button.dataset.output || "0";
    updateCalculator();
  }));

  fetch("/data/model-pricing.json", {cache: "no-store"})
    .then(response => {
      if (!response.ok) throw new Error("Could not load model pricing catalog");
      return response.json();
    })
    .then(data => {
      catalog = data;
      byId = new Map((data.models || []).map(model => [model.model_id, model]));
      pricingDate.value = utcToday();
      populateModels(data.models || []);
      updateCalculator();
      updateFilters();
    })
    .catch(() => {
      rateProfileNode.textContent = "The pricing dataset could not be loaded.";
      warningNode.hidden = false;
      warningNode.textContent = "Calculator unavailable. The server-rendered pricing table remains available above.";
    });
})();
