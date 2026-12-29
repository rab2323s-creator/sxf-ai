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
  let selectableIds;
  let volumeMode = "daily";

  const {tokenQuote, regionalFor, endpointGroups, rateReview, reviewDue, reviewWarning, utcToday} = window.SXFPricing;
  const money = value => {
    if (!Number.isFinite(value)) return "—";
    if (value > 0 && value < 1e-8) return "< $0.00000001";
    return "$" + value.toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 8});
  };
  const compactNumber = value => value.toLocaleString("en-US");
  const invalid = message => ({ok: false, message});

  // A review of Global Standard reads and output does not renew the whole model.
  // Never apply it to another snapshot, region, service tier or cache write.
  const priceReview = model => {
    const review = catalog.provenance?.standard_token_reviews?.[model?.model_id];
    if (review?.scope !== "Global" || review.verified_at > utcToday() ||
        (review.tier_snapshot_at ?? null) !== (model.pricing.tiered?.verified_at ?? null)) return null;
    return review;
  };

  const isTokenCalculatorModel = model => selectableIds.has(model?.model_id);

  const exclusion = model => {
    if (!model) return "This model ID is absent from the pricing catalog.";
    const basis = model.pricing_basis;
    if (model.pricing_status === "not-published") return "No verified provider price published.";
    if (model.pricing_status === "self-hosted") return "Self-hosted. No direct API rate.";
    if (model.pricing_status === "free-preview") return "Free preview without a paid Standard rate.";
    if (model.pricing_status !== "official-paid") return "No verified direct provider rate.";
    if (basis?.meter !== "tokens") return "Billed in " + (basis?.meter || "an unsupported unit") + ".";
    if (basis.quantity !== 1_000_000) return "Unsupported token billing quantity.";
    if (model.pricing.variable) return "Variable pricing requires a time-of-day selection.";
    if (model.capabilities.includes("embeddings")) return "Embedding endpoint without generated text.";
    if (model.pricing.tiered) {
      if (model.limited_access) return "Restricted tier. Provider approval required.";
      if (model.pricing.regional) return "Requires endpoint and region selection in Model Pricing.";
      const tier = model.pricing.tiered;
      if (!Number.isFinite(model.context_window) || !Number.isFinite(model.max_output))
        return "Tier lacks verified context or output limits.";
      if (!priceReview(model) || tier.basis !== "input_tokens_per_request" ||
          !tier.scopes.some(group => group.scope === "Global" && group.tiers.length))
        return "No reviewed Global tier for this calculator. Check Model Pricing.";
      return "Unsupported Global tier.";
    }
    if (model.limited_access) return "Restricted access. No supported Standard quote.";
    if (regionalFor(model)) return "Requires endpoint and region selection in Model Pricing.";
    if (model.media_billing || model.capabilities.some(c => /generation|speech|transcription|tts/.test(c)))
      return "Specialist or media endpoint outside text billing.";
    if (model.pricing.standard?.at(-1)?.end) return "Only historical pricing is recorded.";
    return "Missing supported Standard input and output rates.";
  };

  // Provider documents checked on this date describe current caching, not a historical schedule.
  const cacheChecked = "2026-12-24";
  const cacheSources = {
    OpenAI: "https://developers.openai.com/api/docs/guides/prompt-caching",
    Anthropic: "https://platform.claude.com/docs/en/build-with-claude/prompt-caching",
    Google: "https://ai.google.dev/gemini-api/docs/caching",
    "Mistral AI": "https://docs.mistral.ai/inference/conversations/advanced/prompt-caching",
    "Alibaba Cloud": "https://www.alibabacloud.com/help/en/model-studio/context-cache",
    xAI: "https://docs.grok.com/developers/advanced-api-usage/prompt-caching/usage-and-pricing"
  };
  const claudeMinimum = {
    "claude-haiku-4-5-20251001": 4096, "claude-sonnet-5": 1024,
    "claude-opus-5-5": 512, "claude-opus-5-6": 512,
    "claude-sonnet-5-5": 512, "claude-sonnet-5-6": 512,
    "claude-fable-5-1": 512, "claude-mythos-5-1": 512
  };

  function cacheTerms(model, date, review) {
    const {tiered, regional} = model.pricing;
    const current = date === cacheChecked || date === utcToday();
    // An observed snapshot can establish a minimum on its own observation day.
    if (tiered && (current || date === tiered.verified_at)) {
      const prefixMinimum = current ? review?.min_cached_prefix : null;
      return {minimum: tiered.cache_min_input_tokens || prefixMinimum,
        prefix: tiered.cache_min_basis === "charged_prefix" || Boolean(prefixMinimum)};
    }
    if (regional && (current || date === regional.observed_at))
      return {minimum: regional.cache_min_input_tokens};
    if (!current) return {};
    if (model.provider === "OpenAI" && /^gpt-(?:5\.6|6(?:\.1)?)-(?:astra|sol|luna|terra)$/.test(model.model_id))
      return {minimum: 1024, prefix: true};
    if (model.provider === "Anthropic") return {minimum: claudeMinimum[model.model_id], prefix: true};
    if (model.provider === "Mistral AI") return {minimum: 64, block: 64};
    return {minimum: review?.min_cache_input || model.pricing.cache_min_input_tokens};
  }

  function cacheAssumption(terms) {
    if (!terms.minimum) return "No cache minimum verified for this model and date. Assumes the provider billed the entered reads.";
    const requirement = terms.prefix ? "a matching prefix of at least " : "a prompt of at least ";
    return "Assumes a cache hit with " + requirement + compactNumber(terms.minimum) +
      " tokens. Billed reads alone cannot confirm a match.";
  }

  const estimate = (model, date, input, cached, output) => {
    if (!isTokenCalculatorModel(model)) return invalid(exclusion(model));
    const review = priceReview(model);
    const tier = model.pricing.tiered;
    const regional = regionalFor(model);
    const options = {date, input, cached, output};
    if (tier) {
      if (!review) return invalid("No matching review for this Global tier.");
      if (![tier.verified_at, review.verified_at, utcToday()].includes(date))
        return invalid("Global snapshot only. Choose " + tier.verified_at + ", " + review.verified_at + " or today (UTC).");
      options.scope = "Global";
      // Replay the same terms on the day they were rechecked, never as a date range.
      const replay = date === review.verified_at && date !== utcToday();
      // This form knows the total prompt and billed reads, not the length of the
      // reusable prefix. Other quote consumers may explicitly supply a prefix.
      const readsOnly = cached > 0 && tier.cache_min_basis === "charged_prefix";
      if (replay || readsOnly) {
        const terms = {...tier};
        if (replay) terms.verified_at = date;
        if (readsOnly) terms.cache_min_basis = "total_input";
        model = {...model, pricing: {...model.pricing, tiered: terms}};
      }
    } else if (regional) {
      const endpoint = endpointGroups(model, date).find(group => group.scope === regional.legacy_standard?.scope);
      if (!endpoint) return invalid("No supported regional endpoint for this date.");
      options.scope = endpoint.scope;
      options.region = endpoint.regions[0];
    }
    const quote = tokenQuote(model, options);
    if (!quote.ok) {
      const withheld = ["input", "output", ...(cached ? ["cached_input"] : [])]
        .map(dimension => rateReview(model, dimension, date)).find(Boolean);
      return withheld ? {ok: false, message: withheld.note || quote.message, sourceUrl: withheld.source_url} : quote;
    }
    if (cached) {
      const terms = cacheTerms(model, date, review);
      if (input + cached < terms.minimum)
        return invalid("Total input is too short for caching. At least " + compactNumber(terms.minimum) +
          (terms.prefix ? " tokens must share a prefix." : " input tokens are required."));
      if (terms.block && cached % terms.block)
        return invalid("Mistral reports cache reads in blocks of " + terms.block + " tokens.");
      quote.cacheNote = cacheAssumption(terms);
    }
    if (tier) quote.label = quote.label.replace("Global (Global Standard API)", "Global Standard");
    if (review && date >= review.verified_at && review.verified_at >= quote.checked) {
      quote.checked = review.verified_at;
      quote.sourceUrl = review.source_url;
      quote.reviewRequired = reviewDue(model, utcToday(), quote.checked);
    }
    if (review && date < review.verified_at && quote.checked < review.verified_at)
      quote.laterReview = review.verified_at;
    return quote;
  };

  const validate = () => {
    const requests = volumeMode === "daily" ? requestsPerDay : requestsPerMonth;
    const fields = [inputTokens, cachedTokens, outputTokens];
    const errors = [];
    for (const field of [...fields, requests, billingDate]) {
      field.removeAttribute("aria-invalid");
      if (field.value && field.validity.valid && (field !== billingDate || /^\d{4}-\d{2}-\d{2}$/.test(field.value))) continue;
      field.setAttribute("aria-invalid", "true");
      const label = field.labels[0].querySelector("span").textContent;
      errors.push(field === billingDate ? "Choose a valid billing date." :
        label + " must be a whole number from " + field.min + " to " + compactNumber(Number(field.max)) + ".");
    }
    if (!errors.length && fields.every(field => field.valueAsNumber === 0)) {
      errors.push("Enter at least one input, cached or output token.");
      fields.forEach(field => field.setAttribute("aria-invalid", "true"));
    }
    return errors.join(" ");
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
        option.textContent = model.model + (model.limited_access ? " · approval required" : "");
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

  const volume = () => {
    if (volumeMode === "monthly") {
      const monthly = requestsPerMonth.valueAsNumber;
      return {monthly, daily: monthly / 30};
    }
    const daily = requestsPerDay.valueAsNumber;
    return {daily, monthly: daily * 30};
  };

  const setVolumeMode = (mode, preserveTotal = true) => {
    if (!["daily", "monthly"].includes(mode) || mode === volumeMode) return;
    const previous = volume();
    volumeMode = mode;

    if (preserveTotal && Number.isSafeInteger(previous.monthly) && previous.monthly > 0) {
      if (mode === "monthly") {
        requestsPerMonth.value = String(Math.round(previous.monthly));
      } else {
        requestsPerDay.value = String(Math.max(1, Math.round(previous.monthly / 30)));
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
    const secondaryEstimate = estimate(secondaryModel, date, input, cached, output);
    comparisonPanel.hidden = false;

    comparisonPrimaryProvider.textContent = primaryModel.provider || "Provider";
    comparisonPrimaryName.textContent = primaryModel.model || "Model";
    comparisonPrimaryCost.textContent = money(primaryEstimate?.total);
    comparisonSecondaryProvider.textContent = secondaryModel?.provider || "Provider";
    comparisonSecondaryName.textContent = secondaryModel?.model || "Model";
    comparisonSecondaryCost.textContent = money(secondaryEstimate?.total);
    document.getElementById("secondaryQuoteNote").textContent = secondaryEstimate.ok
      ? ["per request", "Rate check " + secondaryEstimate.checked, secondaryEstimate.cacheNote].filter(Boolean).join(" · ")
      : "Unavailable";

    const blocked = [[primaryModel, primaryEstimate], [secondaryModel, secondaryEstimate]]
      .map(([model, quote]) => !quote.ok ? model.model + " — " + quote.message :
        model.limited_access ? model.model + " requires provider approval." : "").filter(Boolean);
    if (blocked.length) {
      comparisonDeltaLabel.textContent = "Comparison unavailable";
      comparisonDelta.textContent = "—";
      comparisonMonthlyDelta.textContent = blocked.join(" ");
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
      comparisonDelta.textContent = money(0);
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
    const rows = [];
    const providers = new Set();
    let count = 0;
    for (const model of catalog.models) {
      if (allModelsPanel.hidden && !isTokenCalculatorModel(model)) continue;
      const quote = estimate(model, date, input, cached, output);
      const eligible = quote.ok && !quote.reviewRequired && !model.limited_access;
      if (eligible) {
        count++;
        providers.add(model.provider);
      }
      if (allModelsPanel.hidden) continue;
      rows.push({
        model, eligible, result: quote.ok ? quote : null,
        status: !quote.ok ? quote.message : [
          model.limited_access && "Provider approval required",
          quote.reviewRequired && reviewWarning,
          quote.snapshot ? quote.label : quote.long ? "Long-context rate" : "Standard",
          "Rate check " + quote.checked, quote.cacheNote
        ].filter(Boolean).join(" · ")
      });
    }
    document.getElementById("compatibleCount").textContent =
      count + " comparable models · " + providers.size + " providers for this workload";
    if (allModelsPanel.hidden) return;
    rows.sort((a, b) => {
      if (a.eligible !== b.eligible) return a.eligible ? -1 : 1;
      if (!a.eligible) return a.model.model.localeCompare(b.model.model);
      return a.result.total - b.result.total || a.model.model.localeCompare(b.model.model);
    });

    const fragment = document.createDocumentFragment();
    document.getElementById("comparisonCount").textContent =
      count + " comparable · " + (rows.length - count) + " excluded";
    const filter = document.getElementById("comparisonFilter").value;
    for (const row of rows) {
      if ((filter === "eligible" && !row.eligible) || (filter === "excluded" && row.eligible)) continue;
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
      perRequestCell.dataset.label = "Per request";
      perRequestCell.textContent = row.result ? money(row.result.total) : "—";

      const monthlyCell = document.createElement("td");
      monthlyCell.className = "all-model-price";
      monthlyCell.dataset.label = volumeMode === "monthly" ? "Monthly" : "30 days";
      monthlyCell.textContent = row.result ? money(row.result.total * monthlyRequests) : "—";

      const statusCell = document.createElement("td");
      statusCell.className = "all-model-status";
      statusCell.textContent = row.status;

      tr.append(modelCell, providerCell, perRequestCell, monthlyCell, statusCell);
      fragment.appendChild(tr);
    }
    allModelsRows.replaceChildren(fragment);

    const cheapest = count ? rows[0] : null;
    if (cheapest) {
      lowestCostModel.textContent = cheapest.model.model;
      lowestCostValue.textContent = money(cheapest.result.total) + " / request · " + money(cheapest.result.total * monthlyRequests) + " at this monthly volume";
    } else {
      lowestCostModel.textContent = "No confirmed comparable model";
      lowestCostValue.textContent = "No unrestricted model has a confirmed quote for these tokens and date. See the exclusions below.";
    }
    allModelsVolumeHeading.textContent = volumeMode === "monthly" ? "Monthly cost" : "30-day cost";
  };

  const render = () => {
    if (!catalog) return;
    syncCompareOptions();
    const model = byId.get(modelSelect.value);
    const date = billingDate.value;
    const input = inputTokens.valueAsNumber;
    const cached = cachedTokens.valueAsNumber;
    const output = outputTokens.valueAsNumber;
    const usage = volume();
    const error = validate();
    const result = error ? invalid(error) : estimate(model, date, input, cached, output);
    const review = priceReview(model);
    const tier = model?.pricing.tiered;
    const applicableReview = review && date >= review.verified_at ? review : null;
    const checked = result.checked || applicableReview?.verified_at || tier?.verified_at || model?.provenance?.verified_at;
    const source = result.sourceUrl || applicableReview?.source_url || tier?.source_url || model?.provenance?.evidence?.pricing;
    resultModelName.textContent = model?.model || modelSelect.value;
    officialPricingLink.hidden = !source;
    officialPricingLink.href = source || "/models/pricing/";
    const cacheLink = document.getElementById("cacheSource");
    const cacheUrl = review?.cache_source_url || cacheSources[model?.provider];
    cacheLink.hidden = !cached || !cacheUrl;
    if (cacheUrl) cacheLink.href = cacheUrl;
    const due = result.reviewRequired;
    const status = !result.ok ? "No quote" : due ? "Provisional · review due" :
      model.limited_access ? "Approval required" : "Within review window";
    document.getElementById("priceStatus").textContent =
      status + (checked ? " · " + (result.ok ? "Rate check " : "Record checked ") + checked : "") +
      (result.laterReview ? ". The " + result.laterReview + " review did not verify this earlier billing date." : "");
    const mobile = document.getElementById("mobileEstimate");
    mobile.textContent = result.ok ? money(result.total) + " / request" : "No estimate";
    document.getElementById("mobileStatus").textContent = result.ok
      ? status + (cached ? " · Assumes billed cache hits" : "") : result.message;
    for (const [node, cost] of [[perRequestNode, result.total], [perDayNode, result.total * usage.daily],
      [perMonthNode, result.total * usage.monthly], [perThousandNode, result.total * 1000],
      [inputCostNode, result.inputCost], [cachedCostNode, result.cachedCost], [outputCostNode, result.outputCost]]) {
      node.textContent = result.ok ? money(cost) : "—";
    }
    perRequestNode.classList.toggle("long-amount", perRequestNode.textContent.length > 9);
    requestShapeNode.textContent = error ? "" : compactNumber(input + cached) + " input · " + compactNumber(output) + " output tokens";
    dailyRequestsNode.textContent = error ? "" : volumeMode === "monthly"
      ? compactNumber(usage.monthly) + " requests / month"
      : compactNumber(usage.daily) + " requests / day";
    const warnings = [];
    if (!result.ok) {
      rateProfileNode.textContent = result.message;
    } else {
      const {rates, longRule} = result;
      const cachedRate = rates[result.readDimension];
      const format = window.SXFPricing.formatRate;
      rateProfileNode.textContent = [
        result.label, "USD / 1M tokens", "Input " + format(rates.input),
        cachedRate == null ? (rateReview(model, "cached_input", date) ? "Cache rate unconfirmed" : "Cache rate unavailable")
          : "Cache read " + format(cachedRate), "Output " + format(rates.output)
      ].join(" · ");
      if (result.reviewRequired) warnings.push(reviewWarning);
      if (result.cacheNote) warnings.push(result.cacheNote);
      if (result.long) warnings.push("Long-context rates apply to the entire request. Input threshold " +
        compactNumber(longRule.threshold_input_tokens) + " tokens, including cache reads.");
      if (model.limited_access) warnings.push("Provider approval required. Excluded from rankings.");
      if (model.model_id === "claude-fable-5-2") warnings.push("Check Anthropic’s access and data retention requirements.");
    }
    warningNode.hidden = !warnings.length;
    warningNode.textContent = warnings.join(" ");
    if (error || !model) {
      comparisonPanel.hidden = true;
      if (allModelsRows.childElementCount) allModelsRows.replaceChildren();
      lowestCostModel.textContent = "No estimate";
      lowestCostValue.textContent = result.message;
      document.getElementById("comparisonCount").textContent = "";
      document.getElementById("compatibleCount").textContent = "Correct the workload to compare.";
      return;
    }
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

  for (const field of [modelSelect, compareSelect, billingDate]) field.addEventListener("input", render);

  for (const field of [requestsPerDay, requestsPerMonth]) {
    field.addEventListener("input", () => { clearPresetState(); render(); });
  }
  document.getElementById("comparisonFilter").addEventListener("change", render);

  volumeDaily?.addEventListener("click", () => setVolumeMode("daily"));
  volumeMonthly?.addEventListener("click", () => setVolumeMode("monthly"));

  compareAllToggle?.addEventListener("click", () => {
    const willOpen = allModelsPanel.hidden;
    allModelsPanel.hidden = !willOpen;
    compareAllToggle.setAttribute("aria-expanded", String(willOpen));
    compareAllToggle.querySelector("span").textContent = willOpen ? "↑" : "↓";
    if (willOpen) render();
    else allModelsRows.replaceChildren();
  });

  statusNode.textContent = "Loading pricing…";
  fetch("/data/model-pricing.json", {cache: "no-cache"})
    .then(response => {
      if (!response.ok) throw new Error("Could not load model pricing catalog");
      return response.json();
    })
    .then(data => {
      if (!Array.isArray(data.models) || data.models.length === 0) throw new Error("Pricing catalog is empty");
      if (data.currency !== "USD") throw new Error("Unsupported currency");
      selectableIds = new Set(data.calculator_policy?.model_cost_selectable_ids);
      catalog = data;
      byId = new Map(data.models.map(model => [model.model_id, model]));
      if (!data.models.some(isTokenCalculatorModel)) throw new Error("Missing supported models");
      appendModelGroups(modelSelect);
      appendModelGroups(compareSelect, true);
      if (isTokenCalculatorModel(byId.get("gpt-6-sol"))) modelSelect.value = "gpt-6-sol";
      billingDate.value = utcToday();
      const prefill = window.SXFWorkloadPrefill?.parse(location.search, id => Boolean(id && id.length <= 160));
      if (prefill) {
        clearPresetState();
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
      const selectable = data.models.filter(isTokenCalculatorModel);
      modelCountNode.textContent = String(selectable.length);
      providerCountNode.textContent = String(new Set(selectable.map(model => model.provider)).size);
      verifiedDateNode.textContent = data.source_verified || "Unavailable";
      statusNode.textContent = selectable.length + " models · " + providerCountNode.textContent + " providers";
      statusNode.classList.add("is-ready");
      render();
    })
    .catch(() => {
      catalog = null;
      document.getElementById("mobileEstimate").textContent = "Pricing unavailable";
      statusNode.textContent = "Pricing unavailable";
      statusNode.classList.add("is-error");
      rateProfileNode.textContent = "The pricing dataset could not be loaded. Try the Model Pricing database for the current published rates.";
      warningNode.hidden = false;
      warningNode.textContent = "Calculator unavailable because the canonical pricing dataset did not load.";
      if (compareAllToggle) compareAllToggle.disabled = true;
    });
})();
