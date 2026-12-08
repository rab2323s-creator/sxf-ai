const assert=require("node:assert/strict");
const fs=require("node:fs");
const media=require("../assets/pricing-media.js");
const policy=require("../assets/pricing-policy.js");
const data=JSON.parse(fs.readFileSync("data/model-pricing.json","utf8"));
const sol=data.models.find(m=>m.model_id==="gpt-5.6-sol");
assert.equal(policy.periodForDate(sol,"2026-11-30").input,4);
assert.equal(policy.periodForDate(sol,"2026-12-01"),null);
assert.equal(policy.periodForDate(sol,"2026-12-07"),null);
assert.equal(policy.periodForDate(sol,"2026-12-08").input,5);
for(const model of data.models.filter(m=>m.pricing?.long_context)){
 const rule=model.pricing.long_context;
 const period=model.pricing.standard[0];
 const day=period.start;
 const n=rule.threshold_input_tokens;
 assert.equal(policy.effectiveRates(model,day,n-1).long,false,model.model_id);
 assert.equal(policy.effectiveRates(model,day,n).long,rule.condition.includes("at or above"),model.model_id);
 assert.equal(policy.effectiveRates(model,day,n+1).long,true,model.model_id);
}
assert.equal(policy.formatRate(null),"—");
assert.equal(policy.formatRate(0),"$0.00");
console.log("PASS: every long-context boundary, promotion expiry and unknown-rate display");

const model=id=>data.models.find(m=>m.model_id===id);
const quote=(id,input,scope="Global",date="2026-11-30",cached=0)=>policy.tokenQuote(model(id),{date,today:"2026-11-30",input,cached,output:1000,scope});
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,[a,b]);
close(quote("claude-haiku-5-5",100000).total,.0105);
close(quote("claude-haiku-5-5",100001).total,.0525005);
close(quote("gemini-3.1-pro-preview",200000).total,.412);
close(quote("gemini-3.1-pro-preview",200001).total,.818004);
close(quote("qwen3.5-397b-a17b",100000,"International","2026-10-09").total,.0636);
assert.equal(quote("qwen3.5-397b-a17b",100000,"International").ok,false);
assert.equal(quote("qwen3.5-397b-a17b",100000,"unknown").ok,false);
assert.equal(quote("qwen3.5-397b-a17b",100000,"Global","2026-11-29").ok,false);
assert.equal(quote("qwen3.5-397b-a17b",100000,"Global","2026-11-30",1).ok,false);
assert.equal(quote("qwen3.5-397b-a17b",262144).ok,false);
assert.equal(quote("gpt-5.6-sol",100000,"Global","2026-12-01").ok,false);
assert.equal(quote("gpt-5.6-sol",0.5).ok,false);
assert.equal(policy.reviewDue(model("claude-haiku-5-5"),"2026-11-30"),true);
close(policy.nativeQuote(model("scribe_v2"),{date:"2026-11-16",dimension:"minute",units:120}).total,.44);
close(policy.nativeQuote(model("mistral-ocr-4-1"),{date:"2026-11-30",dimension:"page",units:1000}).total,4);
assert.equal(policy.nativeQuote(model("scribe_v2"),{date:"2026-11-30",dimension:"image",units:100}).ok,false);
for(const m of data.models.filter(m=>m.pricing?.tiered)){
 for(const scope of m.pricing.tiered.scopes)for(const t of scope.tiers){
  const n=t.min_input_tokens;
  const date=m.pricing.tiered.verified_at;
  const result=policy.tokenQuote(m,{date,today:date,input:n,cached:0,output:0,scope:scope.scope});
  assert.equal(result.ok,true,m.model_id);assert.equal(result.rates.input,t.input);
 }
}
console.log("PASS: explicit regional tiers, dated snapshot guard, request limits, native billing quantity and freshness");

const writeQuote=(id,input,cacheWrite,cacheWriteKind)=>policy.tokenQuote(model(id),{
 date:"2026-11-30",today:"2026-11-30",input,cacheWrite,cacheWriteKind,output:0,scope:"Global"
});
close(writeQuote("claude-opus-5-5",99000,1000,"cache_write_5m").total,.401);
close(writeQuote("gpt-6-astra",271001,1000,"cache_write").total,5.44502);
assert.equal(writeQuote("claude-haiku-5-5",99000,1000,"cache_write").ok,false);
assert.equal(writeQuote("qwen3.5-397b-a17b",99000,1000,"cache_write").ok,false);
assert.equal(policy.nativeQuote(model("scribe_v2"),{date:"2026-02-30",dimension:"minute",units:120}).ok,false);
for(const serviceTier of ["Batch","Priority","Fast","Flex"]){
 assert.equal(policy.tokenQuote(model("mistral-small-2603"),{date:"2026-11-30",input:1000,output:1000,serviceTier}).ok,false);
 assert.equal(policy.nativeQuote(model("scribe_v2"),{date:"2026-11-30",dimension:"minute",units:120,serviceTier}).ok,false);
}
console.log("PASS: documented cache writes, combined input threshold and unsupported service tier rejection");


const when = {date:"2026-11-30",today:"2026-12-01"};
const workload = {...when,input:100000,output:10000};
const astra = model("gpt-6-astra");
close(policy.tokenQuote(astra,{...workload,serviceTier:"Batch"}).total,.75);
assert.ok(policy.tokenQuote(model("gemini-3.8-flash"),{...workload,serviceTier:"Priority"}).ok);
assert.equal(policy.tokenQuote(astra,{...workload,date:"2026-11-29",serviceTier:"Batch"}).ok,false);
assert.equal(policy.tokenQuote(astra,{...workload,date:"2027-01-15",today:"2027-01-15",serviceTier:"Batch"}).ok,false);
assert.equal(policy.tokenQuote(model("mistral-small-2603"),{...workload,cached:1}).ok,false);
assert.ok(policy.tokenQuote(model("mistral-small-2603"),workload).ok);
close(policy.nativeQuote(model("scribe_v2"),{...when,dimension:"minute",units:120}).total,.4);
const disputedScribe = {...model("scribe_v2"), rate_reviews: [{
 dimension:"minute",status:"conflicting",observed_at:"2026-11-30",source_url:"https://elevenlabs.io/pricing/api"
}]};
assert.equal(policy.nativeQuote(disputedScribe,{...when,dimension:"minute",units:120}).ok,false);
for(const [id,before,after] of [["scribe_v2",.44,.40],["scribe_v2_realtime",.78,.44]]){
 const transcription=(date)=>policy.nativeQuote(model(id),{date,dimension:"minute",units:120});
 close(transcription("2026-11-16").total,before);
 close(transcription("2026-11-17").total,after);
}
for(const [id,total] of [["eleven_v4",.20],["eleven_v4_turbo",.10]]){
 const synthesis=(date)=>policy.nativeQuote(model(id),{date,dimension:"character",units:2500});
 assert.equal(synthesis("2026-12-07").ok,false);
 close(synthesis("2026-12-08").total,total);
}
const currentSol={date:"2026-12-08",today:"2026-12-08",output:1000,scope:"Global",cached:1000,cacheWrite:1000};
for(const [cacheWriteKind,shortCost,longCost] of [
 ["cache_write",1.38675,2.75851], ["cache_write_12h",1.393,2.77101]
]){
 close(policy.tokenQuote(sol,{...currentSol,input:270000,cacheWriteKind}).total,shortCost);
 close(policy.tokenQuote(sol,{...currentSol,input:270001,cacheWriteKind}).total,longCost);
}
close(media.quote(model("scribe_v2"),{...when,dimension:"observed_audio_minutes",units:120}).total,.4);
close(media.quote(model("gemini-embedding-2"),{...when,dimension:"audio_embedding",units:200000}).total,1.3);
assert.equal(media.quote(model("gemini-embedding-2"),{...when,dimension:"audio_embedding",units:1.5}).ok,false);
assert.equal(media.quote(model("gemini-embedding-2"),{...when,date:"2026-11-29",dimension:"audio_embedding",units:200000}).ok,false);
console.log("PASS: verified service tiers, guarded Standard rates, and partial media dimensions");

// Official OpenAI observed specialist charges; the observation is not a new effective period.
const observed={date:"2026-11-30",today:"2026-11-30"};
close(media.quote(model("gpt-live-1"),{...observed,dimension:"active_audio_minutes",units:10}).total,.5);
close(media.quote(model("gpt-live-1"),{...observed,dimension:"standby_audio_minutes",units:10}).total,.2);
for(const [dimension,rate] of Object.entries({audio_input_tokens:32,audio_cached_tokens:.4,audio_output_tokens:64,image_input_tokens:5,image_cached_tokens:.5})){
 close(media.quote(model("gpt-realtime-2.1"),{...observed,dimension,units:1000000}).total,rate);
 assert.equal(media.quote(model("gpt-realtime-2.1"),{...observed,dimension,units:.5}).ok,false);
}
assert.equal(media.quote(model("gpt-live-1"),{date:"2026-12-30",today:"2026-12-30",dimension:"standby_audio_minutes",units:1}).ok,false);
console.log("PASS: OpenAI observed live and realtime modality charges");

// Public metadata describes the implemented pricing explorer, not a blanket exclusion.
const publicApi=JSON.parse(fs.readFileSync("api/v1/models.json","utf8"));
assert.deepEqual(publicApi,data);
const contract=data.calculator_policy.pricing_explorer;
assert.deepEqual(new Set(contract.token_service_tiers),new Set(["Standard","Batch","Flex","Fast","Priority","Ultrafast"]));
assert.deepEqual(new Set(contract.cache_write_dimensions),new Set(["cache_write","cache_write_5m","cache_write_1h","cache_write_12h"]));
for(const m of data.models){
 for(const tier of policy.serviceTiersFor(m))assert.ok(contract.token_service_tiers.includes(tier),tier);
}
assert.equal(contract.non_standard_scope,"Global");
assert.equal(contract.standard_tiered_scopes,true);
assert.equal(contract.regional_standard_observations,true);
assert.deepEqual(contract.regional_cache_dimensions,["cached_input","explicit_cache_read","explicit_cache_creation"]);
assert.equal(contract.native_standard_rates,true);
assert.equal(contract.media_billing_dimensions,true);
assert.equal(contract.cache_storage_charges,false);
assert.equal(contract.variable_time_of_day_pricing,false);
assert.ok(data.calculator_excludes.some(s=>s.includes("Prompt-cache storage charges")));
assert.ok(!data.calculator_excludes.some(s=>/^Batch, Flex|^Prompt-cache write and|^Regional or data-residency uplifts$/.test(s)));
assert.ok(data.calculator_policy.rule.includes("not a universal quote-availability guarantee"));
console.log("PASS: public API calculator metadata agrees with supported quote paths");
