const assert = require("node:assert/strict");
const {quote, endpoints, billingModes} = require("../providers/alibaba-cloud/cost-lab.js");
const {models} = require("../data/model-pricing.json");
const {models: evidence} = require("../data/provider-page-content/alibaba-cloud-evidence.json");
const find = id => models.find(model => model.model_id === id);
const legacy = id => {
  const model = structuredClone(find(id));
  delete model.pricing.regional;
  return model;
};
const max = legacy("qwen3.8-max");
const tiered = legacy("qwen3.5-397b-a17b");
const global = {scope: "Global", region: "Germany (Frankfurt)"};
const singapore = {scope: "International", region: "Singapore"};
const date = "2026-12-02";
const workload = {
  requests: 10000, input: 4000, output: 800, cached: 0, cacheWrite: 0,
  endpoint: global, mode: "Standard", recorded: true, budget: null,
};
const price = (model, fields={}, today=date) =>
  quote(model, evidence[model.model_id] || {}, {...workload, ...fields}, today);
const near = (value, expected) => assert(Math.abs(value - expected) < 1e-8, [value, expected]);
assert.deepEqual(endpoints(max, evidence[max.model_id]).map(({scope}) => scope), ["Global", "Global"]);
assert(billingModes(tiered, singapore).includes("Standard"));
near(price(tiered).monthly, 15.136);
near(price(tiered).daily, 15.136 / 30);
near(price(tiered).annual, 15.136 * 12);
const octoberMax = structuredClone(max);
octoberMax.provenance.verified_at = "2026-10-06";
near(price(octoberMax, {date: "2026-10-09"}).monthly, 105.608);
near(price(tiered, {input: 131072}).rates.input, 0.172);
near(price(tiered, {input: 131073}).rates.output, 2.58);
near(price(tiered, {endpoint: singapore}).monthly, 52.8);
assert.match(price(tiered, {recorded: false}).message, /reverification/i);
assert.match(price(tiered, {recorded: false}, "2026-10-11").message, /different tier boundaries/);
assert.match(price(tiered, {date: "2026-10-10"}).message, /Undated tier snapshot/);
assert.match(price(max, {endpoint: singapore}).message, /endpoint and scope/);
assert.match(price(max, {endpoint: {...global, region: "Unlisted region"}}).message, /endpoint and scope/);
assert.match(price(max, {mode: "Batch"}).message, /unavailable/);
assert.match(price(tiered, {cached: 50}).message, /cached-input rate/);
assert.match(price(max, {input: 100, cached: 70, cacheWrite: 31}).message, /inside the total input/);
near(price(max, {cached: 1000}).monthly, 91.168);
near(price(max, {cached: 1000}).cachedCost, 0.000206);
assert.match(price(tiered, {input: 258049, output: 0}).message, /input limit/);
assert.match(price(tiered, {input: 250000, output: 15000}).message, /context window/);
assert.match(price(tiered, {output: 65537}).message, /maximum output/);
assert.equal(price(tiered, {input: 0, output: 0, requests: 0}).monthly, 0);
assert.equal(price(tiered, {requests: 0}).monthly, 0);
assert.equal(price(tiered, {budget: 1}).capacity, 660);
assert.equal(price(tiered, {budget: 0}).capacity, 0);
for (const value of [-1, 0.5, Infinity, NaN, Number.MAX_SAFE_INTEGER + 1]) {
  assert.equal(price(tiered, {requests: value}).ok, false);
}
assert.equal(price(tiered, {budget: Infinity}).ok, false);
assert.equal(price(tiered, {budget: -1}).ok, false);
assert.equal(price(find("qwen3-coder-next")).ok, false);

const future = structuredClone(max);
future.pricing.standard[0].end = "2026-12-01";
assert.match(price(future, {recorded: true, date}).message, /No Standard pricing period/);
future.pricing.standard[0].end = null;
future.pricing.standard[0].cache_write_5m = 2.063;
near(price(future, {cacheWrite: 100, cacheWriteKind: "cache_write_5m"}).cacheWriteCost, .0002063);
assert.match(price(future, {cacheWrite: 100, cacheWriteKind: "cache_write_1h"}).message, /cache write/);
future.pricing_basis.quantity = 1000;
near(price(future, {requests: 1, input: 1000, output: 0}).monthly, 1.65);
future.pricing.standard[0].output = undefined;
assert.match(price(future).message, /Output|output/);
console.log("PASS: Alibaba costs, exact scope and tiers, dates, usage, cache, limits and units");

const {exampleWorkload, quoteSpecialist} = require("../providers/alibaba-cloud/cost-lab.js");
const fresh = structuredClone(max);
assert.equal(fresh.provenance.verified_at, date);
const qwen4 = find("qwen4-max");
near(price(qwen4, {recorded: false}).monthly, 90.44);
near(price(qwen4, {endpoint: singapore, recorded: false}).monthly, 96);
assert.match(price(qwen4, {date: "2026-12-01"}).message, /Undated tier snapshot/);
assert.match(price(qwen4, {cached: 50}).message, /cached-input rate/);
const flash = find("qwen3.6-flash");
near(price(flash, {input: 256000, recorded: false}).rates.input, 0.165);
near(price(flash, {input: 256001, recorded: false}).rates.input, 0.66);
assert.equal(price(legacy("qwen3.8-27b")).ok, false);
const example = exampleWorkload(fresh, evidence[max.model_id], date);
assert(example && !example.recorded);
near(quote(fresh, evidence[max.model_id], example, date).monthly, 105.608);
const recorded = exampleWorkload(tiered, evidence[tiered.model_id], date, true);
near(quote(tiered, evidence[tiered.model_id], recorded, date).monthly, 15.136);
assert.equal(recorded.date, tiered.pricing.tiered.verified_at);
assert.equal(quote(fresh, evidence[max.model_id], recorded, date).ok, false,
  "Refreshing a comparison model must not move the primary recorded snapshot to the wrong date");

assert.equal(exampleWorkload(fresh, evidence[max.model_id], "2027-01-01"), null);
assert.equal(exampleWorkload(fresh, {}, date), null);
fresh.lifecycle.status = "deprecated";
assert.equal(exampleWorkload(fresh, evidence[max.model_id], date), null);
const refreshedTier = structuredClone(tiered);
refreshedTier.pricing.tiered.verified_at = date;
const updatedScope = exampleWorkload(refreshedTier, evidence[tiered.model_id], date);
assert.deepEqual(updatedScope.endpoint, singapore, "Only the documented scope with unaffected bands may be quoted");
const globalTiers = refreshedTier.pricing.tiered.scopes.find(scope => scope.scope === "Global").tiers;
globalTiers[0].max_input_tokens = 128000;
globalTiers[1].min_input_tokens = 128001;
assert.deepEqual(exampleWorkload(refreshedTier, evidence[tiered.model_id], date).endpoint, singapore);
globalTiers[1].max_input_tokens = 256000;
assert.deepEqual(exampleWorkload(refreshedTier, evidence[tiered.model_id], date).endpoint, global);
const tierModel = {...max, service_tiers: {Batch: {}}};
assert(!billingModes(tierModel, global, evidence[max.model_id]).includes("Batch"));
assert(billingModes(tierModel, global, {service_regions: {Batch: [global.region]}}).includes("Batch"));

const image = {
  model_id: "fixture-image", access: {official_api: true}, lifecycle: {status: "current"}, pricing_status: "official-paid",
  provenance: {verified_at: date, evidence: {pricing: "https://example.com/image"}},
  pricing_basis: {meter: "images", quantity: 1, dimensions: ["image"], display_unit: "per image"},
  pricing: {standard: [{start: "2026-10-01", rates: {image: 0.04}}]},
};
const nativeRef = {standard_scope: singapore.scope, standard_regions: [singapore.region]};
const images = {endpoint: singapore, dimension: "image", units: 275, recorded: false};
near(quoteSpecialist(image, nativeRef, images, date).total, 11);
assert.equal(quoteSpecialist(image, nativeRef, {...images, units: 0.5}, date).ok, false);
assert.equal(quoteSpecialist(image, nativeRef, {...images, dimension: "editing"}, date).ok, false);
assert.equal(quoteSpecialist(image, nativeRef, {...images, endpoint: global}, date).ok, false);
assert.equal(quoteSpecialist(image, nativeRef, images, "2027-01-01").ok, false);
near(quoteSpecialist(image, nativeRef, {...images, recorded: true}, "2027-01-01").total, 11);
assert.equal(quote(image, nativeRef, workload, date).ok, false);
const speech = {...image, pricing_basis: {...image.pricing_basis, meter: "minutes", display_unit: "per minute"}};
near(quoteSpecialist(speech, nativeRef, {...images, units: 1.5}, date).total, 0.06);
console.log("PASS: verified current quote defaults, deprecated and conflicting scopes, and independent native billing");

{
  const policy = require("../assets/pricing-policy.js");
  const estimate = (id, scope, region, work = {}, today = date) => {
    const model = find(id), endpoint = {scope, region};
    const {freshness="recorded", read=0, write=0, units=100, ...fields} = work;
    const recorded = freshness === "recorded";
    const unit = policy.regionalUnit(model);
    if (unit) {
      const result = quoteSpecialist(model, evidence[id], {endpoint, dimension:unit.dimension, units, recorded}, today);
      const direct = policy.nativeQuote(model,{...endpoint, dimension:unit.dimension, units,
        today, date:recorded?date:today});
      assert.equal(result.ok, direct.ok);
      if(result.ok) near(result.total,direct.total);
      return result;
    }
    const result = price(model, {endpoint, recorded, cached:read, cacheWrite:write, ...fields}, today);
    return {...result, total:result.monthly};
  };
  const sg = "Singapore", de = "Germany (Frankfurt)", cn = "China (Beijing)";
  near(estimate("qwen3.8-27b","International",sg).total,44);
  near(estimate("qwen3.8-27b","International",sg,{cacheMode:"implicit",read:2000}).total,36);
  near(estimate("qwen3.8-27b","International",sg,{cacheMode:"explicit",read:1000,write:1000}).total,40.75);
  near(estimate("qwen3.8-max","Global",de).total,105.608);
  near(estimate("qwen3.8-max","US","US (Virginia)").total,128);
  near(estimate("qwen3.8-max","US","US (Virginia)",{cacheMode:"explicit",read:1000}).total,109.7);
  near(estimate("qwen3.8-max","US","US (Virginia)",{cacheMode:"explicit",write:1000}).total,133);
  near(estimate("qwen3.8-max","Global","US (Virginia)").total,105.608);
  assert.equal(estimate("qwen3.8-max","US","US (Virginia)",{mode:"Batch"}).ok,false);
  assert.equal(estimate("qwen3.8-max","US","US (Virginia)",{date:"2026-10-09"}).ok,false);
  near(estimate("qwen3.8-max","Global",de,{date:"2026-10-09"}).total,105.608);
  assert.equal(estimate("qwen3.8-27b","Global",de).ok,false);
  assert.equal(estimate("qwen3.8-27b","International",sg,{cacheMode:"implicit",write:1}).ok,false);
  assert.equal(estimate("qwen3.8-27b","International",sg,{cacheMode:"explicit",read:4001}).ok,false);
  near(estimate("qwen3.5-397b-a17b","Global",de,{requests:1,input:128000,output:0}).total,0.022016);
  near(estimate("qwen3.5-397b-a17b","Global",de,{requests:1,input:128001,output:0}).total,0.05504043);
  near(estimate("qwen3.5-397b-a17b","International",sg,{requests:1,input:256000,output:0}).total,0.1536);
  assert.equal(estimate("qwen3.5-397b-a17b","International",sg,{input:256001,output:0}).ok,false);
  near(estimate("qwen-image-2.1-pro","Global",de,{units:1000}).total,35.333);
  near(estimate("qwen-image-2.1-pro","International",sg,{units:1000}).total,40);
  near(estimate("qwen3-tts-flash","International",sg,{units:100000}).total,1);
  near(estimate("qwen3-tts-flash","China",cn,{units:100000}).total,1.14682);
  near(estimate("qwen3-asr-flash","International",sg,{units:3600}).total,0.126);
  near(estimate("qwen3-asr-flash","China",cn,{units:3600}).total,0.1152);
  assert.equal(estimate("qwen3-asr-flash","International",sg,{units:0.5}).ok,false);
  assert.equal(estimate("qwen-image-2.1-pro","International",sg,{units:Infinity}).ok,false);
  assert.equal(estimate("qwen3-tts-flash","International",sg,{freshness:"current"},"2027-01-01").ok,false);
  assert.equal(estimate("qwen3-tts-flash","International",sg,{freshness:"recorded"},"2027-01-01").ok,true);
  assert.equal(estimate("qwen3-tts-flash","International",sg,{},"2026-12-01").ok,false);
  assert.equal(estimate("qwen-image-2.1-pro","China",cn,{units:1000}).ok,false);
  assert.equal(estimate("qwen3.5-397b-a17b","Global",de,{date:"2026-10-10"}).ok,false);
  near(estimate("qwen3.5-397b-a17b","Global",de,{date:"2026-10-09",requests:1,input:131072,output:0}).total,0.022544384);
  assert.equal(estimate("qwen3.8-27b","International",sg,{cacheMode:"explicit",read:1,input:1023}).ok,false);
  assert.equal(estimate("qwen3.8-27b","International",sg,{freshness:"current"},"2027-01-01").ok,false);
  assert.equal(endpoints(find("qwen3.8-max")).length,7);
  console.log("PASS: dated regional observation quotes and specialist units, cache isolation, decimal band boundaries, freshness");
}
