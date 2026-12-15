"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {parseStandard,compare}=require("../scripts/verify_official_openai_prices.cjs");
const fixture="# Pricing\nFlagship models\nPrices per 1M tokens.\nStandard\n### Standard pricing data\n| Model | Short context input | Short context output | Short context cached input | Short context 30m write | Short context 12h write | Long context input | Long context output | Long context cached input | Long context 30m write | Long context 12h write |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n| gpt-6.1-sol | $2.00 | $10.00 | $0.10 | $2.50 | $5.00 | $4.00 | $15.00 | $0.20 | $5.00 | $10.00 |\n| gpt-6-luna | $0.10 | $0.50 | $0.01 | $0.125 | $0.25 | $0.20 | $0.75 | $0.02 | $0.25 | $0.50 |\n| Model | Input | Output | Cached input |\n| --- | --- | --- | --- |\n| gpt-4o | $2.50 | $10.00 | $1.25 |\n\nBatch\n### Batch pricing data\n| gpt-6.1-sol | $1 | $5 |\nShort context: ≤272K input tokens. Long context: >272K input tokens.\n";
const catalog=JSON.parse(fs.readFileSync("data/model-pricing.json","utf8"));
const day="2026-11-30";
const run=text=>compare(catalog,parseStandard(text),day);
const find=(rows,id)=>rows.find(r=>r.model_id===id);
for(const id of ["gpt-6.1-sol","gpt-6-luna"]){const m=find(run(fixture),id);assert.equal(m.status,"stored_values_match");assert.equal(m.fields.length,8);assert.equal(m.additional_published_fields.length,2);}
assert.equal(find(run(fixture.replace("$2.00 | $10.00","$3.00 | $10.00")),"gpt-6.1-sol").status,"review_required");
assert.equal(find(run(fixture.replace("$0.10 | $2.50","- | $2.50")),"gpt-6.1-sol").status,"review_required");
assert.equal(find(run(fixture.replace("272K input tokens. Long","128K input tokens. Long")),"gpt-6.1-sol").status,"context_policy_unconfirmed");
assert.equal(find(run(fixture.replace("gpt-6-luna |","gpt-6-luna-new |")),"gpt-6-luna").status,"exact_row_missing");
assert.throws(()=>parseStandard(fixture.replace("Prices per 1M tokens.","Prices per token.")));
assert.throws(()=>parseStandard(fixture.replace("### Batch pricing data","### Flex pricing data")));
assert.throws(()=>parseStandard(fixture.replace("gpt-6-luna |","gpt-6.1-sol |")));
assert.throws(()=>parseStandard(fixture.replace("$0.125","USD 0.125")));
const before=JSON.stringify(catalog);run(fixture);assert.equal(JSON.stringify(catalog),before);
console.log("PASS: official Standard pricing evidence, exact IDs, units, context, duplicates, unknown rates and read-only isolation");
const fast = fixture.replace("Batch\n### Batch pricing data",
  '<a id="background-completion-windows"></a>\nSee [eligible background requests].\nFast\n### Fast pricing data');
assert.deepEqual(run(fast), run(fixture));
assert.throws(() => parseStandard(fast.replace("See ", "| Unexpected | ")));
