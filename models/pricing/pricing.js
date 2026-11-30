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

  const {periodForDate, utcToday, tokenQuote, nativeQuote, scopesFor, canQuoteTokens, reviewDue} = window.SXFPricing;
  const scopeSelect=document.getElementById("pricingScope"), scopeField=document.getElementById("pricingScopeField");
  const comparison=document.getElementById("pricingComparison");
  const nativeModel=document.getElementById("pricingNativeModel"), nativeDimension=document.getElementById("pricingNativeDimension"), nativeUnits=document.getElementById("pricingNativeUnits");
  const option=(value,label)=>{const node=document.createElement("option");node.value=value;node.textContent=label;return node;};
  const syncScope=()=>{
    if(!scopeSelect||!scopeField)return;
    const model=byId.get(modelSelect.value), prior=scopeSelect.value;
    const scopes=scopesFor(model);
    scopeSelect.replaceChildren(...scopes.map(s=>option(s.scope,s.scope+" · "+s.regions.join(", "))));
    if(scopes.some(s=>s.scope===prior))scopeSelect.value=prior;
    else if(scopes.some(s=>s.scope==="Global"))scopeSelect.value="Global";
    scopeField.hidden=!scopes.length;
  };
  const renderComparison=(date,input,cached,output,count)=>{
    if(!comparison||!catalog)return;
    comparison.replaceChildren();
    const ranked=[];
    for(const model of catalog.models||[]){
      if(model.lifecycle?.status!=="current"||reviewDue(model)||!Number.isFinite(model.context_window)||!Number.isFinite(model.max_output))continue;
      if(scopesFor(model).length && scopeSelect?.value && scopeSelect.value!=="Global")continue;
      const quote=tokenQuote(model,{date,input,cached,output,scope:"Global"});
      if(quote.ok)ranked.push({model,total:quote.total*count,snapshot:quote.snapshot});
    }
    ranked.sort((a,b)=>a.total-b.total||a.model.model.localeCompare(b.model.model));
    if(!ranked.length){comparison.textContent="No recently checked, compatible Global or Standard model for this workload.";return;}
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
    if(reset)nativeDimension.replaceChildren(...model.pricing_basis.dimensions.map(d=>option(d,d.replaceAll("_"," "))));
    basis.textContent=model.pricing_basis.display_unit;
    const units=nativeUnits.value===""?NaN:Number(nativeUnits.value);
    const result=nativeQuote(model,{date:pricingDate.value||utcToday(),dimension:nativeDimension.value,units});
    total.textContent=result.ok?money(result.total):"—";
    note.textContent=(result.ok?rateMoney(result.rate)+" "+result.displayUnit+". Published dimension only; additional charges are excluded.":result.message)+
      (reviewDue(model)?" Reverification required.":"")+(model.lifecycle?.status==="deprecated"?" Historical model.":"")+
      (model.notes?.length?" "+model.notes[0]:"");
  };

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
    const values=[uncachedInput,cachedInput,outputTokens].map(el=>el.value===""?NaN:Number(el.value));
    const [input,cached,output]=values;
    const count=requests?.value===""?NaN:Number(requests?.value||1);
    const date=pricingDate.value||utcToday();
    const validCount=Number.isSafeInteger(count)&&count>=1&&count<=1000000000;
    const quote=tokenQuote(model,{date,input,cached,output,scope:scopeSelect?.value});
    if(validCount&&values.every(n=>Number.isSafeInteger(n)&&n>=0))renderComparison(date,input,cached,output,count);
    else if(comparison)comparison.textContent="Enter valid workload quantities.";
    if(!quote.ok||!validCount){
      for(const node of [totalNode,monthly,inputCostNode,cachedCostNode,outputCostNode])if(node)node.textContent="—";
      rateProfileNode.textContent=validCount?quote.message:"Monthly request count must be a whole number between 1 and 1 billion.";
      warningNode.hidden=true;return;
    }
    const {rates,long,longRule,snapshot,total,inputCost,cachedCost,outputCost}=quote;
    totalNode.textContent=money(total);
    if(monthly)monthly.textContent=money(total*count);
    inputCostNode.textContent=money(inputCost);cachedCostNode.textContent=money(cachedCost);outputCostNode.textContent=money(outputCost);
    rateProfileNode.textContent=[quote.label,"Input "+rateMoney(rates.input)+" "+pricingDisplayUnit(model),
      "Cached "+(rates.cached_input==null?"not published":rateMoney(rates.cached_input)+" "+pricingDisplayUnit(model)),
      "Output "+rateMoney(rates.output)+" "+pricingDisplayUnit(model)].join(" · ");
    const warnings=[];
    if(quote.reviewRequired)warnings.push("Last recorded verification: "+model.provenance?.verified_at+". Reverification required; estimate is not confirmed current pricing.");
    if(model.lifecycle?.status==="deprecated")warnings.push("Historical model; verify routing and billing before use.");
    if(snapshot)warnings.push("Undated observed tier snapshot, not a historically or prospectively confirmed price.");
    if(long)warnings.push("Long-context pricing applies to the entire request at the documented threshold of "+longRule.threshold_input_tokens.toLocaleString()+" tokens.");
    if(model.context_window==null||model.max_output==null)warnings.push("Some workload limits are not published.");
    warningNode.hidden=!warnings.length;warningNode.textContent=warnings.join(" ");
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
  document.getElementById("pricingExportJSON")?.addEventListener("click",()=>{
    if(!catalog)return;
    const visible=new Set(tableRows.filter(row=>!row.hidden).map(row=>row.querySelector("th small")?.textContent));
    const payload={...catalog,models:catalog.models.filter(m=>visible.has(m.model_id))};
    const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
    const link=document.createElement("a");link.href=url;link.download="sxf-pricing.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  const refreshVerification = () => {
    const today = utcToday();
    for (const row of tableRows) {
      const node=row.querySelector(".pricing-verification"); if(!node) continue;
      const expired=node.dataset.until && today>node.dataset.until;
      if(expired){for(const cell of [...row.cells].slice(4,7))cell.textContent="—";}
      const stale=today>=node.dataset.due;
      const state=row.dataset.lifecycle==="deprecated"?"Historical":expired?"Expired snapshot":stale?"Review required":node.textContent.split(" · ")[0];
      node.dataset.state=expired?"expired":stale?"review":"checked";
      node.textContent=state+" · "+node.dataset.checked;
    }
  };
  refreshVerification();
  updateFilters();
  const historyNode=document.getElementById("pricingHistory"), historySelect=document.getElementById("pricingHistoryModel");
  const priceSummary=record=>{
    if(!record)return "No recorded price";
    if(record.tiered)return record.tiered.scopes.map(s=>s.scope+": "+s.tiers.map(t=>
      t.min_input_tokens.toLocaleString("en-US")+(t.max_input_tokens==null?"+":"–"+t.max_input_tokens.toLocaleString("en-US"))+
      " tokens "+rateMoney(t.input)+" in / "+rateMoney(t.output)+" out").join("; ")).join(" · ");
    return (record.standard||[]).map(p=>{
      const rates=p.rates?Object.entries(p.rates).map(([k,v])=>k+" "+rateMoney(v)).join(", "):
        ["input","cached_input","output"].filter(k=>p[k]!=null).map(k=>k+" "+rateMoney(p[k])).join(", ");
      return p.start+" → "+(p.end||"open-ended")+": "+rates;
    }).join("; ")+(record.long_context?" · "+record.long_context.condition:"") || "No recorded Standard period";
  };
  if(historyNode)fetch("/data/model-history.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("History unavailable");return r.json();}).then(data=>{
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
  modelSelect.addEventListener("change",()=>{syncScope();updateCalculator();});
  scopeSelect?.addEventListener("change",updateCalculator);
  nativeModel?.addEventListener("change",()=>updateNative(true));
  nativeDimension?.addEventListener("change",()=>updateNative());
  nativeUnits?.addEventListener("input",()=>updateNative());
  pricingDate.addEventListener("change",()=>updateNative());
  [pricingDate, uncachedInput, cachedInput, outputTokens, requests].forEach(node => {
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
      if(nativeModel){nativeModel.replaceChildren(...data.models.filter(m=>m.pricing_status==="official-paid"&&m.pricing_basis.meter!=="tokens"&&m.pricing?.standard?.length).map(m=>option(m.model_id,m.model+" · "+m.provider)));updateNative(true);}
      updateCalculator();
      updateFilters();
    })
    .catch(() => {
      rateProfileNode.textContent = "The pricing dataset could not be loaded.";
      warningNode.hidden = false;
      warningNode.textContent = "Calculator unavailable. The server-rendered pricing table remains available above.";
    });
})();
