const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("assets/pricing-policy.js", "utf8");
const context = {window: {}, Date};
vm.runInNewContext(source, context, {filename: "assets/pricing-policy.js"});
const {periodForDate, effectiveRates, utcToday} = context.window.SXFPricing;
const fixture = {model_id:"gemini-test", pricing:{standard:[
  {start:"2026-08-13",end:"2026-12-31",input:0.75,cached_input:0.075,output:3.75},
  {start:"2027-01-01",end:null,input:1.5,cached_input:0.15,output:7.5}
]}};
for (const d of ["2026-08-13","2026-10-09","2026-12-31"]) {
  assert.equal(periodForDate(fixture,d).input,0.75);
  assert.equal(periodForDate(fixture,d).output,3.75);
}
assert.equal(periodForDate(fixture,"2027-01-01").input,1.5);
assert.equal(periodForDate(fixture,"2027-01-01").output,7.5);
assert.equal(periodForDate(fixture,"2026-08-12"),null);
assert.equal(effectiveRates(fixture,"2026-10-09",100000).rates.cached_input,0.075);
const missing={model_id:"missing",pricing:{standard:[]}};
assert.equal(periodForDate(missing,"2026-10-09"),null);
assert.throws(()=>periodForDate(fixture,"9/10/2026"),/date/);
const overlapping={model_id:"overlap",pricing:{standard:[
 {start:"2026-01-01",end:"2026-12-31",input:1,output:1},
 {start:"2026-12-31",end:null,input:2,output:2}
]}};
assert.throws(()=>periodForDate(overlapping,"2026-12-31"),/Overlapping/);
const catalog=JSON.parse(fs.readFileSync("data/model-pricing.json","utf8"));
assert.equal(catalog.currency,"USD");
const gemini=catalog.models.find(m=>m.model_id==="gemini-3.7-flash");
assert.ok(gemini);
for(const date of ["2026-10-09","2026-12-31","2027-01-01"]) {
 const a=periodForDate(gemini,date), b=periodForDate(fixture,date);
 assert.equal(a.input,b.input);
 assert.equal(a.output,b.output);
 assert.equal(a.cached_input,b.cached_input);
}
for (const js of ["models/pricing/pricing.js","tools/ai-model-cost-calculator/calculator.js","compare/compare.js"]) {
 const content=fs.readFileSync(js,"utf8");
 assert.match(content,/window\.SXFPricing/);
 assert.doesNotMatch(content,/const periodForDate\s*=/);
 const mode = js.startsWith("tools/") ? "no-cache" : "no-store";
 assert.ok(content.includes(`"/data/model-pricing.json", {cache: "${mode}"}`), js);
}
const assetVersions = {
 "compare/index.html": "20261130-v1-final",
 "models/pricing/index.html": "20261202-regional",
 "tools/ai-model-cost-calculator/index.html": "20261202-regional"
};
for (const [page, version] of Object.entries(assetVersions)) {
 const html=fs.readFileSync(page,"utf8");
 assert.ok(html.includes('/assets/pricing-policy.js?v='+version+'"'), page);
}
console.log("PASS: shared browser date selection, overlap/gap boundaries, Gemini schedule, and cache policy");

const shared=require("../assets/pricing-policy.js");
assert.equal(shared.formatRate(4.951),"$4.951");
assert.equal(shared.formatRate(0.075),"$0.075");
assert.equal(shared.formatRate(0.0045),"$0.0045");
assert.equal(shared.formatRate(1.5),"$1.50");
assert.equal(shared.periodForDate(fixture,"2027-01-01").output,7.5);
{
  const model = structuredClone(catalog.models.find(m => m.model_id === "gpt-6-astra"));
  const request = {date:"2026-12-04", input:272001, output:20, cached:0, cacheWrite:0};
  assert.ok(shared.tokenQuote(model, request).ok);
  delete model.pricing.long_context.multipliers.output;
  assert.equal(shared.tokenQuote(model, request).ok, false);
  assert.ok(shared.tokenQuote(model, {...request, input:272000}).ok);
}

// Complete numeric observation, but no invented effective interval.
const observedFixture={model_id:"observed",pricing_status:"official-paid",calculator_eligible:true,
 pricing_basis:{meter:"tokens",quantity:1000000},lifecycle:{status:"current"},
 provenance:{verified_at:"2026-11-01",evidence:{pricing:"https://example.com/previous"}},
 pricing:{standard:[{start:"2026-01-01",end:null,input:2,output:4}],
 standard_observations:[{observed_at:"2026-12-29",previous_verified_at:"2026-11-01",
 effective_from:null,scope:"Global",source_url:"https://example.com/current",rates:{input:1,output:4}}]}};
for(const day of ["2026-12-29","2026-12-30"]){
 const quote=context.window.SXFPricing.tokenQuote(observedFixture,{date:day,today:"2026-12-30",input:1000000,output:1000000});
 assert.equal(quote.ok,true);assert.equal(quote.total,5);assert.equal(quote.snapshot,true);
 assert.equal(quote.effectivePeriod,null);assert.match(quote.label,/effective start unknown/);
 assert.equal(quote.sourceUrl,"https://example.com/current");
}
assert.equal(periodForDate(observedFixture,"2026-11-01","2026-12-30").input,2);
for(const day of ["2026-11-02","2026-12-28","2026-12-31"])
 assert.equal(periodForDate(observedFixture,day,"2026-12-30"),null);

// A newly published tier snapshot cannot quote an earlier billing day, even
// when that day is the caller's simulated 'today'. Historical snapshots remain intact.
const tierSnapshot = (verified_at, input) => ({verified_at, source_url: "https://example.com/tier", scopes:[{scope:"Global",regions:["Global Standard API"],tiers:[{min_input_tokens:1,max_input_tokens:null,input,output:4}]}]});
const tierFixture = {...observedFixture, pricing:{tiered:tierSnapshot("2026-12-29",1)}};
const tierQuote = (model,date,today=date) => shared.tokenQuote(model,{date,today,scope:"Global",input:1000000,output:0});
assert.equal(tierQuote(tierFixture,"2026-12-15").ok,false);
assert.equal(tierQuote(tierFixture,"2026-12-29","2026-12-15").ok,false);
assert.equal(tierQuote(tierFixture,"2026-12-29").total,1);
assert.equal(tierQuote(tierFixture,"2026-12-30").total,1);
const historicalTier = {...tierFixture,pricing:{...tierFixture.pricing,previous_tiered:tierSnapshot("2026-12-01",2)}};
assert.equal(tierQuote(historicalTier,"2026-12-01","2026-12-30").total,2);
assert.equal(tierQuote(historicalTier,"2026-12-15").total,2);
assert.equal(tierQuote(historicalTier,"2026-11-30").ok,false);
console.log("PASS: new tier prices never leak before observation; dated history preserved.");
