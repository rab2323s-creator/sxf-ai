(() => {
  const root = document.querySelector(".cost-calculator-page");
  if (!root) return;

  const modelSelect = document.getElementById("costModel");
  const compareSelect = document.getElementById("compareModel");
  const billingDate = document.getElementById("billingDate");
  const inputTokens = document.getElementById("inputTokens");
  const cachedTokens = document.getElementById("cachedTokens");
  const outputTokens = document.getElementById("outputTokens");
  const requestsPerDay = document.getElementById("requestsPerDay");
  const requestsPerMonth = document.getElementById("requestsPerMonth");
  const dailyVolumeField = document.getElementById("dailyVolumeField");
  const monthlyVolumeField = document.getElementById("monthlyVolumeField");
  const volumeDaily = document.getElementById("volumeDaily");
  const volumeMonthly = document.getElementById("volumeMonthly");
  const tokenPresets = [...document.querySelectorAll("[data-token-preset]")];
  const workloadPresets = [...document.querySelectorAll("[data-workload-preset]")];
  const workloadAssumption = document.getElementById("workloadAssumption");

  const statusNode = document.getElementById("catalogStatus");
  const resultModelName = document.getElementById("resultModelName");
  const officialPricingLink = document.getElementById("officialPricingLink");
  const perRequestNode = document.getElementById("costPerRequest");
  const perDayNode = document.getElementById("costPerDay");
  const perMonthNode = document.getElementById("costPerMonth");
  const perThousandNode = document.getElementById("costPerThousand");
  const dailyRequestsNode = document.getElementById("dailyRequests");
  const requestShapeNode = document.getElementById("requestShape");
  const inputCostNode = document.getElementById("inputCost");
  const cachedCostNode = document.getElementById("cachedCost");
  const outputCostNode = document.getElementById("outputCost");
  const rateProfileNode = document.getElementById("rateProfile");
  const warningNode = document.getElementById("calculatorWarning");

  const comparisonPanel = document.getElementById("comparisonPanel");
  const comparisonPrimaryProvider = document.getElementById("comparisonPrimaryProvider");
  const comparisonPrimaryName = document.getElementById("comparisonPrimaryName");
  const comparisonPrimaryCost = document.getElementById("comparisonPrimaryCost");
  const comparisonSecondaryProvider = document.getElementById("comparisonSecondaryProvider");
  const comparisonSecondaryName = document.getElementById("comparisonSecondaryName");
  const comparisonSecondaryCost = document.getElementById("comparisonSecondaryCost");
  const comparisonDeltaLabel = document.getElementById("comparisonDeltaLabel");
  const comparisonDelta = document.getElementById("comparisonDelta");
  const comparisonMonthlyDelta = document.getElementById("comparisonMonthlyDelta");

  const compareAllToggle = document.getElementById("compareAllToggle");
  const allModelsPanel = document.getElementById("allModelsPanel");
  const allModelsRows = document.getElementById("allModelsRows");
  const allModelsVolumeHeading = document.getElementById("allModelsVolumeHeading");
  const lowestCostModel = document.getElementById("lowestCostModel");
  const lowestCostValue = document.getElementById("lowestCostValue");

  const modelCountNode = document.getElementById("modelCount");
  const providerCountNode = document.getElementById("providerCount");
  const verifiedDateNode = document.getElementById("verifiedDate");

  if (!modelSelect || !billingDate || !perRequestNode) return;

  let catalog = null;
  let byId = new Map();
  let volumeMode = "daily";

  const clampNumber = (value, max) => {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || parsed <= 0) return 0;
    return Math.min(Math.floor(parsed), max);
  };

  const tokenValue = input => clampNumber(input?.value, 10_000_000_000);
  const requestValue = (input, max = 30_000_000_000) => clampNumber(input?.value, max);

  const money = value => {
    if (!Number.isFinite(value)) return "—";
    const abs = Math.abs(value);
    let digits = 2;
    if (abs < 1) digits = 4;
    if (abs < 0.01) digits = 6;
    return "$" + value.toLocaleString(undefined, {minimumFractionDigits: 0, maximumFractionDigits: digits});
  };

  const rateMoney = value => window.SXFPricing.formatRate(value);

  const compactNumber = value => Number(value).toLocaleString(undefined, {maximumFractionDigits: 0});

  const isTokenCalculatorModel = model =>
    model?.pricing_basis?.meter === "tokens" &&
    model?.pricing_status === "official-paid" &&
    model?.calculator_eligible === true;

  const pricingDisplayUnit = model => model?.pricing_basis?.display_unit || "per 1 million tokens";

  const {tokenQuote, regionalFor, endpointGroups, rateReview, reviewWarning, utcToday} = window.SXFPricing;

  const estimate = (model, date, input, cached, output) => {
    if (!isTokenCalculatorModel(model)) return {ok: false, message: "No compatible Standard token rate."};
    const legacy = regionalFor(model)?.legacy_standard;
    const endpoint = legacy && endpointGroups(model,date).find(group => group.scope === legacy.scope);
    return tokenQuote(model, {date, input, cached, output, scope: endpoint?.scope, region: endpoint?.regions[0]});
  };

  const appendModelGroups = (select, includeEmpty = false) => {
    select.replaceChildren();
    if (includeEmpty) {
      const empty = document.createElement("option");
      empty.value = "";
      empty.textContent = "No comparison";
      select.appendChild(empty);
    }
    const groups = new Map();
    for (const model of catalog.models || []) {
      if (!isTokenCalculatorModel(model)) continue;
      if (!groups.has(model.provider)) groups.set(model.provider, []);
      groups.get(model.provider).push(model);
    }
    for (const [provider, models] of groups) {
      const group = document.createElement("optgroup");
      group.label = provider;
      for (const model of models) {
        const option = document.createElement("option");
        option.value = model.model_id;
        option.textContent = model.model;
        group.appendChild(option);
      }
      select.appendChild(group);
    }
  };

  const syncCompareOptions = () => {
    const selected = modelSelect.value;
    [...compareSelect.options].forEach(option => {
      option.disabled = Boolean(option.value && option.value === selected);
    });
    if (compareSelect.value === selected) compareSelect.value = "";
  };

  const sourceForModel = model => {
    const sources = model?.official_sources || [];
    return sources.find(url => /pricing/i.test(url)) || sources[0] || "/models/pricing/";
  };

  const warningsFor = (model, estimateResult, input, cached, output) => {
    const warnings = [];
    if (estimateResult?.reviewRequired) warnings.push(reviewWarning);
    const totalInput = input + cached;
    if (estimateResult?.long) {
      warnings.push("Long-context pricing is active because total input exceeds " + Number(estimateResult.longRule.threshold_input_tokens).toLocaleString() + " tokens. The stored multiplier applies to the request.");
    }
    if (totalInput > Number(model.context_window)) {
      warnings.push("Total input exceeds the model's published context window of " + Number(model.context_window).toLocaleString() + " tokens.");
    }
    if (output > Number(model.max_output)) {
      warnings.push("Output exceeds the model's published maximum output of " + Number(model.max_output).toLocaleString() + " tokens.");
    }
    return warnings;
  };

  const volume = () => {
    if (volumeMode === "monthly") {
      const monthly = requestValue(requestsPerMonth);
      return {monthly, daily: monthly / 30};
    }
    const daily = requestValue(requestsPerDay, 1_000_000_000);
    return {daily, monthly: daily * 30};
  };

  const setVolumeMode = (mode, preserveTotal = true) => {
    if (!["daily", "monthly"].includes(mode) || mode === volumeMode) return;
    const previous = volume();
    volumeMode = mode;

    if (preserveTotal) {
      if (mode === "monthly") {
        requestsPerMonth.value = String(Math.round(previous.monthly));
      } else {
        requestsPerDay.value = String(Math.round(previous.monthly / 30));
      }
    }

    dailyVolumeField.hidden = mode !== "daily";
    monthlyVolumeField.hidden = mode !== "monthly";
    volumeDaily.classList.toggle("is-active", mode === "daily");
    volumeMonthly.classList.toggle("is-active", mode === "monthly");
    volumeDaily.setAttribute("aria-pressed", String(mode === "daily"));
    volumeMonthly.setAttribute("aria-pressed", String(mode === "monthly"));
    render();
  };

  const renderComparison = (primaryModel, primaryEstimate, date, input, cached, output, monthlyRequests) => {
    const secondaryId = compareSelect.value;
    if (!secondaryId) {
      comparisonPanel.hidden = true;
      return;
    }
    const secondaryModel = byId.get(secondaryId);
    const secondaryQuote = estimate(secondaryModel, date, input, cached, output);
    const secondaryEstimate = secondaryQuote.ok ? secondaryQuote : null;
    comparisonPanel.hidden = false;

    comparisonPrimaryProvider.textContent = primaryModel.provider || "Provider";
    comparisonPrimaryName.textContent = primaryModel.model || "Model";
    comparisonPrimaryCost.textContent = money(primaryEstimate?.total);
    comparisonSecondaryProvider.textContent = secondaryModel?.provider || "Provider";
    comparisonSecondaryName.textContent = secondaryModel?.model || "Model";
    comparisonSecondaryCost.textContent = money(secondaryEstimate?.total);

    if (!primaryEstimate || !secondaryEstimate) {
      comparisonDeltaLabel.textContent = "No comparable rate";
      comparisonDelta.textContent = "—";
      comparisonMonthlyDelta.textContent = "A compatible Standard price is unavailable for one or both models.";
      return;
    }

    if (primaryEstimate.reviewRequired || secondaryEstimate.reviewRequired) {
      comparisonDeltaLabel.textContent = "Reverification required";
      comparisonDelta.textContent = "—";
      const names = [primaryEstimate.reviewRequired && primaryModel.model,
        secondaryEstimate.reviewRequired && secondaryModel.model].filter(Boolean).join(", ");
      comparisonMonthlyDelta.textContent = names + ": " + reviewWarning;
      return;
    }

    const difference = secondaryEstimate.total - primaryEstimate.total;
    const absolute = Math.abs(difference);
    const monthly = absolute * monthlyRequests;

    if (Math.abs(difference) < 1e-12) {
      comparisonDeltaLabel.textContent = "Same direct token cost";
      comparisonDelta.textContent = "$0";
      comparisonMonthlyDelta.textContent = "No cost difference for this workload.";
    } else if (difference > 0) {
      comparisonDeltaLabel.textContent = primaryModel.model + " costs less";
      comparisonDelta.textContent = money(absolute) + " / request";
      comparisonMonthlyDelta.textContent = money(monthly) + " difference at this monthly volume.";
    } else {
      comparisonDeltaLabel.textContent = secondaryModel.model + " costs less";
      comparisonDelta.textContent = money(absolute) + " / request";
      comparisonMonthlyDelta.textContent = money(monthly) + " difference at this monthly volume.";
    }
  };

  const renderAllModels = (date, input, cached, output, monthlyRequests) => {
    if (!catalog || !allModelsRows) return;
    const rows = (catalog.models || []).map(model => {
      const quote = estimate(model, date, input, cached, output);
      return {
        model, result: quote.ok ? quote : null, eligible: quote.ok && !quote.reviewRequired && !model.limited_access,
        status: model.limited_access ? "Provider approval required" :
          !quote.ok ? quote.message : quote.reviewRequired ? reviewWarning : quote.long ? "Long-context rate" : "Comparable"
      };
    });

    rows.sort((a, b) => {
      if (a.eligible !== b.eligible) return a.eligible ? -1 : 1;
      if (!a.eligible) return a.model.model.localeCompare(b.model.model);
      return a.result.total - b.result.total || a.model.model.localeCompare(b.model.model);
    });

    allModelsRows.replaceChildren();
    for (const row of rows) {
      const tr = document.createElement("tr");
      if (!row.eligible) tr.classList.add("is-ineligible");
      if (row.model.model_id === modelSelect.value) tr.classList.add("is-selected");

      const modelCell = document.createElement("th");
      modelCell.scope = "row";
      const link = document.createElement("a");
      link.href = row.model.sxf_url || "/models/";
      link.textContent = row.model.model;
      modelCell.appendChild(link);

      const providerCell = document.createElement("td");
      providerCell.textContent = row.model.provider;

      const perRequestCell = document.createElement("td");
      perRequestCell.className = "all-model-price";
      perRequestCell.textContent = row.result ? money(row.result.total) : "—";

      const monthlyCell = document.createElement("td");
      monthlyCell.className = "all-model-price";
      monthlyCell.textContent = row.result ? money(row.result.total * monthlyRequests) : "—";

      const statusCell = document.createElement("td");
      statusCell.className = "all-model-status";
      statusCell.textContent = row.status;

      tr.append(modelCell, providerCell, perRequestCell, monthlyCell, statusCell);
      allModelsRows.appendChild(tr);
    }

    const cheapest = rows.find(row => row.eligible);
    if (cheapest) {
      lowestCostModel.textContent = cheapest.model.model;
      lowestCostValue.textContent = money(cheapest.result.total) + " / request · " + money(cheapest.result.total * monthlyRequests) + " at this monthly volume";
    } else {
      lowestCostModel.textContent = "No confirmed comparable model";
      lowestCostValue.textContent = "A valid Standard price within its verification window is required for this workload.";
    }
    allModelsVolumeHeading.textContent = volumeMode === "monthly" ? "Monthly cost" : "30-day cost";
  };

  const render = () => {
    if (!catalog) return;
    syncCompareOptions();
    const model = byId.get(modelSelect.value);
    if (!model || !isTokenCalculatorModel(model)) {
      resultModelName.textContent = modelSelect.value;
      for (const item of [perRequestNode, perDayNode, perMonthNode, perThousandNode, inputCostNode, cachedCostNode, outputCostNode])
        item.textContent = "—";
      rateProfileNode.textContent = "This linked model is unavailable for Standard token billing. Choose another model to calculate.";
      return;
    }

    const input = tokenValue(inputTokens);
    const cached = tokenValue(cachedTokens);
    const output = tokenValue(outputTokens);
    const usage = volume();
    const date = billingDate.value;
    const result = estimate(model, date, input, cached, output);

    resultModelName.textContent = model.model;
    officialPricingLink.href = sourceForModel(model);
    officialPricingLink.target = "_blank";
    officialPricingLink.rel = "noopener noreferrer";
    requestShapeNode.textContent = compactNumber(input + cached) + " input · " + compactNumber(output) + " output tokens";
    dailyRequestsNode.textContent = volumeMode === "monthly"
      ? compactNumber(usage.monthly) + " requests / month"
      : compactNumber(usage.daily) + " requests / day";

    if (!result.ok) {
      perRequestNode.textContent = "—";
      perDayNode.textContent = "—";
      perMonthNode.textContent = "—";
      perThousandNode.textContent = "—";
      inputCostNode.textContent = "—";
      cachedCostNode.textContent = "—";
      outputCostNode.textContent = "—";
      rateProfileNode.textContent = result.message;
      warningNode.hidden = true;
      renderComparison(model, null, date, input, cached, output, usage.monthly);
      renderAllModels(date, input, cached, output, usage.monthly);
      return;
    }

    perRequestNode.textContent = money(result.total);
    perDayNode.textContent = money(result.total * usage.daily);
    perMonthNode.textContent = money(result.total * usage.monthly);
    perThousandNode.textContent = money(result.total * 1000);
    inputCostNode.textContent = money(result.inputCost);
    cachedCostNode.textContent = money(result.cachedCost);
    outputCostNode.textContent = money(result.outputCost);

    const periodLabel = result.snapshot ? result.label :
      result.rates.end ? result.rates.start + " → " + result.rates.end : result.rates.start + " onward";
    rateProfileNode.textContent = [
      result.long ? "Long-context Standard" : "Standard API",
      periodLabel,
      "Input " + rateMoney(result.rates.input) + " " + pricingDisplayUnit(model),
      result.rates.cached_input == null
        ? (rateReview(model, "cached_input", date) ? "Cached rate unconfirmed" : "Cached rate unpublished")
        : "Cached " + rateMoney(result.rates.cached_input) + " " + pricingDisplayUnit(model),
      "Output " + rateMoney(result.rates.output) + " " + pricingDisplayUnit(model)
    ].join(" · ");

    const warnings = warningsFor(model, result, input, cached, output);
    if (model.limited_access) warnings.push("Provider approval is required for this model.");
    warningNode.hidden = warnings.length === 0;
    warningNode.textContent = warnings.join(" ");
    renderComparison(model, result, date, input, cached, output, usage.monthly);
    renderAllModels(date, input, cached, output, usage.monthly);
  };

  const clearPresetState = () => {
    tokenPresets.forEach(button => button.classList.remove("is-active"));
    workloadPresets.forEach(button => button.classList.remove("is-active"));
    if (workloadAssumption) {
      workloadAssumption.hidden = true;
      workloadAssumption.textContent = "";
    }
  };

  tokenPresets.forEach(button => button.addEventListener("click", () => {
    inputTokens.value = button.dataset.input || "0";
    cachedTokens.value = button.dataset.cached || "0";
    outputTokens.value = button.dataset.output || "0";
    clearPresetState();
    button.classList.add("is-active");
    render();
  }));

  workloadPresets.forEach(button => button.addEventListener("click", () => {
    inputTokens.value = button.dataset.input || "0";
    cachedTokens.value = button.dataset.cached || "0";
    outputTokens.value = button.dataset.output || "0";
    requestsPerMonth.value = button.dataset.monthly || "0";
    if (volumeMode !== "monthly") {
      volumeMode = "monthly";
      dailyVolumeField.hidden = true;
      monthlyVolumeField.hidden = false;
      volumeDaily.classList.remove("is-active");
      volumeMonthly.classList.add("is-active");
      volumeDaily.setAttribute("aria-pressed", "false");
      volumeMonthly.setAttribute("aria-pressed", "true");
    }
    clearPresetState();
    button.classList.add("is-active");
    workloadAssumption.hidden = false;
    workloadAssumption.textContent =
      button.textContent.trim() + ": " +
      compactNumber(Number(button.dataset.input || 0)) + " uncached input · " +
      compactNumber(Number(button.dataset.cached || 0)) + " cached input · " +
      compactNumber(Number(button.dataset.output || 0)) + " output · " +
      compactNumber(Number(button.dataset.monthly || 0)) + " requests / month.";
    render();
  }));

  [inputTokens, cachedTokens, outputTokens].forEach(node => {
    node?.addEventListener("input", () => {
      clearPresetState();
      render();
    });
  });

  [modelSelect, compareSelect, billingDate].forEach(node => {
    node?.addEventListener("input", render);
    node?.addEventListener("change", render);
  });

  requestsPerDay?.addEventListener("input", render);
  requestsPerMonth?.addEventListener("input", render);

  volumeDaily?.addEventListener("click", () => setVolumeMode("daily"));
  volumeMonthly?.addEventListener("click", () => setVolumeMode("monthly"));

  compareAllToggle?.addEventListener("click", () => {
    const willOpen = allModelsPanel.hidden;
    allModelsPanel.hidden = !willOpen;
    compareAllToggle.setAttribute("aria-expanded", String(willOpen));
    compareAllToggle.querySelector("span").textContent = willOpen ? "↑" : "↓";
    if (willOpen) render();
  });

  fetch("/data/model-pricing.json", {cache: "no-store"})
    .then(response => {
      if (!response.ok) throw new Error("Could not load model pricing catalog");
      return response.json();
    })
    .then(data => {
      if (!Array.isArray(data.models) || data.models.length === 0) throw new Error("Pricing catalog is empty");
      catalog = data;
      byId = new Map(data.models.map(model => [model.model_id, model]));
      appendModelGroups(modelSelect);
      appendModelGroups(compareSelect, true);
      if (byId.has("gpt-6-sol")) modelSelect.value = "gpt-6-sol";
      billingDate.value = utcToday();
      const prefill = window.SXFWorkloadPrefill?.parse(location.search, id => Boolean(id && id.length <= 160));
      if (prefill) {
        if (!isTokenCalculatorModel(byId.get(prefill.model))) {
          modelSelect.prepend(new Option(prefill.model + " · unavailable", prefill.model));
        }
        modelSelect.value = prefill.model;
        billingDate.value = prefill.date;
        inputTokens.value = prefill.input;
        cachedTokens.value = prefill.cached;
        outputTokens.value = prefill.output;
        setVolumeMode("monthly", false);
        requestsPerMonth.value = prefill.requests;
      }
      modelCountNode.textContent = String(data.models.length);
      providerCountNode.textContent = String(new Set(data.models.map(model => model.provider)).size);
      verifiedDateNode.textContent = data.source_verified || "Unavailable";
      statusNode.textContent = "Catalog snapshot " + (data.source_verified || "");
      statusNode.classList.add("is-ready");
      render();
    })
    .catch(() => {
      statusNode.textContent = "Pricing unavailable";
      statusNode.classList.add("is-error");
      rateProfileNode.textContent = "The pricing dataset could not be loaded. Try the Model Pricing database for the current published rates.";
      warningNode.hidden = false;
      warningNode.textContent = "Calculator unavailable because the canonical pricing dataset did not load.";
      if (compareAllToggle) compareAllToggle.disabled = true;
    });
})();
