(() => {
  const tableRows = [...document.querySelectorAll("[data-pricing-row]")];
  const filters = [...document.querySelectorAll("[data-pricing-filter]")];
  const search = document.getElementById("pricingSearch");
  const empty = document.getElementById("pricingEmpty");
  const modelSelect = document.getElementById("pricingModel");
  const pricingDate = document.getElementById("pricingDate");
  const uncachedInput = document.getElementById("pricingInput");
  const cachedInput = document.getElementById("pricingCached");
  const cacheWriteTokens = document.getElementById("pricingCacheWrite");
  const cacheWriteKind = document.getElementById("pricingCacheWriteKind");
  const cacheWriteCostNode = document.getElementById("pricingCacheWriteCost");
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
  let appliedSort = "default";
  let catalog = null;
  let byId = new Map();

  const money = value => {
    const abs = Math.abs(value);
    const digits = abs >= 100 ? 2 : abs >= 1 ? 4 : 6;
    return "$" + value.toLocaleString(undefined, {
      minimumFractionDigits: 0,
      maximumFractionDigits: digits
    });
  };

  const rateMoney = value => window.SXFPricing.formatRate(value);

  const pricingDisplayUnit = model => model?.pricing_basis?.display_unit || "per 1 million tokens";

  const {periodForDate, utcToday, tokenQuote, nativeQuote, scopesFor, regionalFor, regionalUnit, endpointGroups, canQuoteTokens, reviewWarning, rateReview, serviceTiersFor} = window.SXFPricing;
  const scopeSelect=document.getElementById("pricingScope"), scopeField=document.getElementById("pricingScopeField");
  const regionSelect=document.getElementById("pricingRegion"), regionField=document.getElementById("pricingRegionField");
  const regionalCache=document.getElementById("pricingCacheMode"), cacheField=document.getElementById("pricingCacheModeField");
  const nativeEndpoint=document.getElementById("pricingNativeEndpoint"), nativeEndpointField=document.getElementById("pricingNativeEndpointField");
  const serviceSelect=document.getElementById("pricingServiceTier"), serviceField=document.getElementById("pricingServiceTierField");
  const rateSource=document.getElementById("pricingRateSource"), nativeSource=document.getElementById("pricingNativeSource");
  const showSource=(link,url)=>{
    link.hidden=!url;
    if(url)link.href=url;
    else link.removeAttribute("href");
  };
  const comparison=document.getElementById("pricingComparison");
  const nativeModel=document.getElementById("pricingNativeModel"), nativeDimension=document.getElementById("pricingNativeDimension"), nativeUnits=document.getElementById("pricingNativeUnits");
  const option=(value,label)=>{const node=document.createElement("option");node.value=value;node.textContent=label;return node;};
  const billingDate=()=>pricingDate.value||utcToday();
  const regionalActive=model=>Boolean(regionalFor(model) && billingDate()>=regionalFor(model).observed_at);
  function syncRegion(){
    const model=byId.get(modelSelect.value);
    const group=serviceSelect.value==="Standard" ? endpointGroups(model,billingDate())
      .find(entry=>entry.scope===scopeSelect.value) : null;
    const prior=regionSelect.value, priorCache=regionalCache.value;
    const regions=regionalFor(model) ? group?.regions || [] : [];
    regionSelect.replaceChildren(...regions.map(region=>option(region,region)));
    if(regions.includes(prior)) regionSelect.value=prior;
    regionField.hidden=!regions.length;
    const bands=regionalActive(model)?group?.bands||[]:[];
    const modes=[["none","Uncached"]];
    if(bands.some(band=>band.rates.cached_input!=null)) modes.push(["implicit","Implicit cache"]);
    if(bands.some(band=>band.rates.explicit_cache_read!=null&&band.rates.explicit_cache_creation!=null))
      modes.push(["explicit","Explicit cache"]);
    regionalCache.replaceChildren(...modes.map(([value,label])=>option(value,label)));
    regionalCache.value=modes.some(([value])=>value===priorCache)?priorCache:(modes[1]?.[0]||"none");
    cacheField.hidden=modes.length===1;
  }
  const syncScope=()=>{
    if(!scopeSelect||!scopeField)return;
    const model=byId.get(modelSelect.value), prior=scopeSelect.value;
    const service=serviceSelect.value;
    const available=serviceTiersFor(model);
    serviceSelect.replaceChildren(...available.map(tier=>option(tier,tier)));
    serviceSelect.value=available.includes(service)?service:"Standard";
    serviceField.hidden=available.length===1;
    const scopes=serviceSelect.value==="Standard"?endpointGroups(model,billingDate()):[];
    scopeSelect.replaceChildren(...scopes.map(s=>option(s.scope,s.scope+" · "+s.regions.join(", "))));
    if(scopes.some(s=>s.scope===prior))scopeSelect.value=prior;
    else if(scopes.some(s=>s.scope==="Global"))scopeSelect.value="Global";
    scopeField.hidden=!scopes.length;
    syncRegion();
  };
  const renderComparison=(workload,count)=>{
    if(!comparison||!catalog)return;
    comparison.replaceChildren();
    const ranked=[];
    for(const model of catalog.models||[]){
      if(model.limited_access||model.lifecycle?.status!=="current"||!Number.isFinite(model.context_window)||!Number.isFinite(model.max_output))continue;
      if((scopesFor(model).length || regionalFor(model)) && scopeSelect?.value && scopeSelect.value!=="Global")continue;
      const global=endpointGroups(model,workload.date).find(group=>group.scope==="Global");
      const region=regionalFor(model)?global?.regions[0]:undefined;
      const quote=tokenQuote(model,{...workload,scope:"Global",region});
      if(quote.ok&&!quote.reviewRequired)ranked.push({model,total:quote.total*count,snapshot:quote.snapshot});
    }
    ranked.sort((a,b)=>a.total-b.total||a.model.model.localeCompare(b.model.model));
    if(!ranked.length){comparison.textContent="No recently checked, compatible Global model for the selected service tier for this workload.";return;}
    for(const entry of ranked.slice(0,8)){
      const line=document.createElement("div"),name=document.createElement("a"),amount=document.createElement("strong");
      name.href=entry.model.sxf_url;name.textContent=entry.model.model+(entry.snapshot?" · snapshot":"");
      amount.textContent=money(entry.total);line.append(name,amount);comparison.append(line);
    }
  };
  const updateNative=(reset=false)=>{
    if(!nativeModel||!nativeDimension)return;
    const model=byId.get(nativeModel.value), total=document.getElementById("pricingNativeTotal"), basis=document.getElementById("pricingNativeBasis"), note=document.getElementById("pricingNativeNote");
    if(!model){total.textContent="—";return;}
    const options = [];
    const unit=regionalUnit(model);
    if(unit) options.push(option(unit.dimension,unit.dimension));
    if(model.pricing_basis.meter!=="tokens"&&model.pricing?.standard?.length){
      options.push(...model.pricing_basis.dimensions.map(d=>option(d,d.replaceAll("_"," "))));
    }
    options.push(...(model.media_billing?.dimensions||[]).map(d=>option(d.id,d.label)));
    if(reset) {
      nativeDimension.replaceChildren(...options);
      const endpoints=unit ? regionalFor(model).contracts.flatMap(group=>group.regions.map(region=>
        option(JSON.stringify([group.scope,region]),group.scope+" · "+region))) : [];
      const mediaRegion=model.media_billing?.region;
      if(mediaRegion) endpoints.push(option(JSON.stringify(["In-Region",mediaRegion]),"In-Region · "+mediaRegion));
      nativeEndpoint.replaceChildren(...endpoints);
      nativeEndpointField.hidden=!endpoints.length;
    }
    const units=nativeUnits.value===""?NaN:Number(nativeUnits.value);
    const dimension=nativeDimension.value, date=pricingDate.value||utcToday();
    const media=model.media_billing?.dimensions?.find(d=>d.id===dimension);
    const [scope,region]=nativeEndpoint.value?JSON.parse(nativeEndpoint.value):[];
    const result=media ? window.SXFMedia.quote(model,{date,dimension,units,scope,region}) : nativeQuote(model,{date,dimension,units,scope,region});
    basis.textContent=media?media.label+" · "+media.unit:unit?.display_unit||model.pricing_basis.display_unit;
    showSource(nativeSource,media?model.media_billing.source_url:result.sourceUrl||model.provenance.evidence.pricing);
    total.textContent=result.ok?money(result.total):"—";
    note.textContent=(result.ok ? [result.label,rateMoney(result.rate)+" "+result.displayUnit,
      "Individual billing charge."].filter(Boolean).join(" · ") : result.message)+
      (result.reviewRequired?" "+reviewWarning:"")+(model.lifecycle?.status==="deprecated"?" Historical model.":"");
  };

  const updateFilters = () => {
    const terms = (search?.value || "").toLowerCase().split(/\s+/).filter(Boolean);
    let visible = 0;
    for (const row of tableRows) {
      const providerMatch = activeProvider === "all" || row.dataset.provider === activeProvider;
      const haystack = (row.dataset.search || "").toLowerCase();
      const searchMatch = terms.every(term => haystack.includes(term));
      const matches = (control, value) => !control || control.value === "all" || control.value === value;
      const show = providerMatch && searchMatch && matches(meterFilter, row.dataset.meter)
        && matches(lifecycleFilter, row.dataset.lifecycle) && matches(statusFilter, row.dataset.status);
      row.hidden = !show;
      if (show) visible += 1;
    }
    if (empty) empty.hidden = visible !== 0;
    if (countNode) countNode.textContent = visible + " of " + tableRows.length + " models";
    const sort = sortFilter?.value || "default";
    if (sort === appliedSort) return;
    appliedSort = sort;
    const text = row => row.querySelector("th a")?.textContent || "";
    const sorted = [...tableRows].sort((a,b) => {
      if (sort === "name") return text(a).localeCompare(text(b));
      if (sort === "provider") return a.dataset.provider.localeCompare(b.dataset.provider) || text(a).localeCompare(text(b));
      if (sort === "checked") return (b.querySelector("[data-checked]")?.dataset.checked || "").localeCompare(a.querySelector("[data-checked]")?.dataset.checked || "");
      return originalOrder.get(a)-originalOrder.get(b);
    });
    const body = tableRows[0]?.parentNode;
    if (body) sorted.forEach(row => body.appendChild(row));
  };

  const populateModels = models => {
    modelSelect.replaceChildren();
    const groups = new Map();
    for (const model of models) {
      if (!canQuoteTokens(model)) continue;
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
    syncScope();
  };

  const updateCalculator = () => {
    if (!catalog) return;
    const model = byId.get(modelSelect.value);
    if (!model) return;
    const values=[uncachedInput,cachedInput,cacheWriteTokens,outputTokens].map(el=>el.value===""?NaN:Number(el.value));
    const [input,cached,cacheWrite,output]=values;
    const count=requests?.value===""?NaN:Number(requests?.value||1);
    const date=pricingDate.value||utcToday();
    const validCount=Number.isSafeInteger(count)&&count>=1&&count<=1000000000;
    const workload={date,input,cached,cacheWrite,cacheWriteKind:cacheWriteKind.value,output,serviceTier:serviceSelect.value};
    const quote=tokenQuote(model,{...workload,scope:scopeSelect?.value,region:regionSelect.value || undefined,
      cacheMode:regionalActive(model) && serviceSelect.value==="Standard"?regionalCache.value:undefined});
    if(validCount&&values.every(n=>Number.isSafeInteger(n)&&n>=0))renderComparison(workload,count);
    else if(comparison)comparison.textContent="Enter valid workload quantities.";
    showSource(rateSource,quote.ok&&validCount?quote.sourceUrl:null);
    if(!quote.ok||!validCount){
      for(const node of [totalNode,monthly,inputCostNode,cachedCostNode,cacheWriteCostNode,outputCostNode])if(node)node.textContent="—";
      rateProfileNode.textContent=validCount?quote.message:"Monthly request count must be a whole number between 1 and 1 billion.";
      warningNode.hidden=true;return;
    }
    const {rates,long,longRule,snapshot,total,inputCost,cachedCost,cacheWriteCost,outputCost}=quote;
    totalNode.textContent=money(total);
    if(monthly)monthly.textContent=money(total*count);
    inputCostNode.textContent=money(inputCost);cachedCostNode.textContent=money(cachedCost);cacheWriteCostNode.textContent=money(cacheWriteCost);outputCostNode.textContent=money(outputCost);
    rateProfileNode.textContent=[quote.label,"Input "+rateMoney(rates.input)+" "+pricingDisplayUnit(model),
      "Cached "+(rates[quote.readDimension]==null?"not published":rateMoney(rates[quote.readDimension])+" "+pricingDisplayUnit(model)),
      ...(cacheWrite>0?["Cache write "+rateMoney(rates[quote.writeDimension])+" "+pricingDisplayUnit(model)]:[]),
      "Output "+rateMoney(rates.output)+" "+pricingDisplayUnit(model)].join(" · ");
    const warnings=[];
    if(model.limited_access)warnings.push("Provider approval is required for this model.");
    if(quote.reviewRequired)warnings.push("Last recorded verification: "+quote.checked+". "+reviewWarning);
    if(model.lifecycle?.status==="deprecated")warnings.push("Historical model; verify routing and billing before use.");
    if(snapshot)warnings.push("Observed list-price snapshot. An effective pricing interval is unavailable.");
    if(long&&longRule)warnings.push("Long-context pricing applies to the entire request at the documented threshold of "+longRule.threshold_input_tokens.toLocaleString()+" tokens.");
    if(model.context_window==null||model.max_output==null)warnings.push("Some workload limits are not published.");
    warningNode.hidden=!warnings.length;warningNode.textContent=warnings.join(" ");
  };

  filters.forEach(button => button.addEventListener("click", () => {
    filters.forEach(item => {
      item.classList.toggle("is-active",item===button);
      item.setAttribute("aria-pressed",String(item===button));
    });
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
  document.getElementById("pricingExportJSON")?.addEventListener("click",()=>{
    if(!catalog)return;
    const visible=new Set(tableRows.filter(row=>!row.hidden).map(row=>row.dataset.modelId));
    const payload={...catalog,models:catalog.models.filter(m=>visible.has(m.model_id))};
    const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
    const link=document.createElement("a");link.href=url;link.download="sxf-pricing.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  const refreshVerification = () => {
    const today = utcToday();
    for (const row of tableRows) {
      const node=row.querySelector(".pricing-verification"); if(!node) continue;
      const model=byId.get(row.dataset.modelId);
      const period=model?periodForDate(model,today):null;
      const expired=Boolean(node.dataset.until && today>node.dataset.until && !period);
      const beforeStoredPeriod=Boolean(node.dataset.from && today<node.dataset.from && !period);
      const stale=today>=node.dataset.due;
      let state=node.textContent.split(" · ")[0];
      const blocked=dimension=>model&&rateReview(model,dimension,today);
      const review=model?.rate_reviews?.some(item=>today>=item.observed_at);
      if(model && !regionalFor(model) && period && (period.observed_at||node.dataset.from!==period.start||review) && model.pricing_status==="official-paid"){
        const basis=model.pricing_basis;
        const labels=basis.meter==="tokens"
          ? ["input","cached_input","output"].map(key=>blocked(key)?"Under review":rateMoney(period[key]))
          : [blocked(basis.dimensions[0])?"Under review":rateMoney(period.rates?.[basis.dimensions[0]])+" "+basis.display_unit,"—","—"];
        labels.forEach((label,index)=>{row.cells[4+index].textContent=label;});
        state=period.observed_at?"Observed (effective date unknown)":"Checked";
      } else if(expired || beforeStoredPeriod){
        for(const cell of [...row.cells].slice(4,7))cell.textContent="—";
      }
      if(review)state="Rates under review";
      else if(row.dataset.lifecycle==="deprecated")state="Historical";
      else if(expired)state="Expired snapshot";
      else if(beforeStoredPeriod)state="No active rate";
      else if(stale && state!=="No active rate")state="Review required";
      node.dataset.state=expired?"expired":stale||review?"review":"checked";
      node.textContent=state+" · "+node.dataset.checked;
    }
  };
  refreshVerification();
  updateFilters();
  const historyNode=document.getElementById("pricingHistory"), historySelect=document.getElementById("pricingHistoryModel");
  const priceSummary=record=>{
    if(!record)return "No recorded price";
    const regional=record.regional;
    if(regional)return regional.contracts.map(contract=>
      contract.scope+" ("+contract.regions.join(", ")+"): "+(contract.rates
        ? Object.entries(contract.rates).map(([key,value])=>key+" "+rateMoney(value)).join(", ")+" "+regional.native_unit.display_unit
        : contract.bands.map(band=>band.min_input_tokens.toLocaleString("en-US")+"–"+band.max_input_tokens.toLocaleString("en-US")+
          " tokens "+Object.entries(band.rates).map(([key,value])=>key+" "+rateMoney(value)).join(", ")).join("; "))
    ).join(" · ")+" · observed "+regional.observed_at+" · effective start unknown";
    if(record.tiered)return record.tiered.scopes.map(s=>s.scope+": "+s.tiers.map(t=>
      t.min_input_tokens.toLocaleString("en-US")+(t.max_input_tokens==null?"+":"–"+t.max_input_tokens.toLocaleString("en-US"))+
      " tokens "+rateMoney(t.input)+" in / "+rateMoney(t.output)+" out").join("; ")).join(" · ");
    return (record.standard||[]).map(p=>{
      const rates=p.rates?Object.entries(p.rates).map(([k,v])=>k+" "+rateMoney(v)).join(", "):
        ["input","cached_input","cache_write","cache_write_5m","cache_write_1h","cache_write_12h","output"].filter(k=>p[k]!=null).map(k=>k+" "+rateMoney(p[k])).join(", ");
      return p.start+" → "+(p.end||(record.standard_observations?.length?"recorded open period; later transition unknown":"open-ended"))+": "+rates;
    }).concat((record.standard_observations||[]).map(p=>p.observed_at+" · observed · effective start unknown: "+
      Object.entries(p.rates).map(([k,v])=>k+" "+rateMoney(v)).join(", "))).join("; ")+(record.long_context?" · "+record.long_context.condition:"") || "No recorded Standard period";
  };
  const loadHistory=()=>fetch("/data/model-history.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("History unavailable");return r.json();}).then(data=>{
    const events=(data.events||[]).filter(e=>e.type!=="baseline"&&e.changes?.some(c=>c.field==="pricing")).reverse();
    if(historySelect)historySelect.append(...[...new Set(events.map(e=>e.model_id))].sort().map(id=>option(id,id)));
    const renderHistory=()=>{
      historyNode.replaceChildren();
      const selected=historySelect?.value||"all", matches=events.filter(e=>selected==="all"||e.model_id===selected);
      for(const event of matches){
        const article=document.createElement("article"), label=document.createElement("strong"), date=document.createElement("time");
        label.textContent=event.model_id;date.textContent=event.verified_at;date.dateTime=event.verified_at;
        article.append(label,date);
        const change=event.changes.find(c=>c.field==="pricing"), details=document.createElement("details"), summary=document.createElement("summary"), before=document.createElement("p"), after=document.createElement("p");
        summary.textContent="Inspect recorded pricing change";before.textContent="Before: "+priceSummary(change.before);after.textContent="After: "+priceSummary(change.after);
        details.append(summary,before,after);article.append(details);historyNode.append(article);
      }
      if(!matches.length)historyNode.textContent="No recorded pricing changes.";
    };
    historySelect?.addEventListener("change",renderHistory);renderHistory();
  }).catch(()=>{historyNode.textContent="Pricing history unavailable. The change ledger remains linked below.";});
  if(historyNode){
    const historyObserver=new IntersectionObserver(entries=>{
      if(!entries.some(entry=>entry.isIntersecting))return;
      historyObserver.disconnect();
      loadHistory();
    },{rootMargin:"400px"});
    historyObserver.observe(historyNode);
  }
  modelSelect.addEventListener("change",()=>{syncScope();updateCalculator();});
  scopeSelect?.addEventListener("change",()=>{syncRegion();updateCalculator();});
  regionSelect.addEventListener("change",updateCalculator);
  regionalCache.addEventListener("change",updateCalculator);
  nativeEndpoint.addEventListener("change",()=>updateNative());
  serviceSelect.addEventListener("change",()=>{syncScope();updateCalculator();});
  nativeModel?.addEventListener("change",()=>updateNative(true));
  nativeDimension?.addEventListener("change",()=>updateNative());
  nativeUnits?.addEventListener("input",()=>updateNative());
  for(const event of ["input","change"])pricingDate.addEventListener(event,()=>{syncScope();updateCalculator();updateNative();});
  cacheWriteKind.addEventListener("change",updateCalculator);
  [pricingDate, uncachedInput, cachedInput, cacheWriteTokens, outputTokens, requests].forEach(node => {
    node?.addEventListener("input", updateCalculator);
    node?.addEventListener("change", updateCalculator);
  });

  presets.forEach(button => button.addEventListener("click", () => {
    uncachedInput.value = button.dataset.input || "0";
    cachedInput.value = button.dataset.cached || "0";
    cacheWriteTokens.value = "0";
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
      document.getElementById("pricingExportJSON").disabled = false;
      byId = new Map((data.models || []).map(model => [model.model_id, model]));
      refreshVerification();
      pricingDate.value = utcToday();
      populateModels(data.models || []);
      if(nativeModel){nativeModel.replaceChildren(...data.models.filter(m=>m.pricing_status==="official-paid"&&(m.media_billing||regionalUnit(m)||m.pricing_basis.meter!=="tokens"&&m.pricing?.standard?.length)).map(m=>option(m.model_id,m.model+" · "+m.provider)));updateNative(true);}
      updateCalculator();
      updateFilters();
    })
    .catch(() => {
      rateProfileNode.textContent = "The pricing dataset could not be loaded.";
      warningNode.hidden = false;
      warningNode.textContent = "Calculator unavailable. The server-rendered pricing table remains available above.";
    });
})();
