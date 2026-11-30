const assert=require("node:assert/strict");
const fs=require("node:fs");
const policy=require("../assets/pricing-policy.js");
const data=JSON.parse(fs.readFileSync("data/model-pricing.json","utf8"));
const sol=data.models.find(m=>m.model_id==="gpt-5.6-sol");
assert.equal(policy.periodForDate(sol,"2026-11-30").input,4);
assert.equal(policy.periodForDate(sol,"2026-12-01"),null);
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
