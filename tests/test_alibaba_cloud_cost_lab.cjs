const assert = require("node:assert/strict");
const {quote, endpoints, billingModes} = require("../providers/alibaba-cloud/cost-lab.js");
const {models} = require("../data/model-pricing.json");
const {models: evidence} = require("../data/provider-page-content/alibaba-cloud-evidence.json");
const find = id => models.find(model => model.model_id === id);
const max = find("qwen3.8-max");
const tiered = find("qwen3.5-397b-a17b");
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
near(price(max, {date: "2026-10-09"}).monthly, 105.608);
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
future.pricing.standard[0].end = "2026-10-08";
assert.match(price(future, {recorded: true, date: "2026-10-09"}).message, /No Standard pricing period/);
future.pricing.standard[0].end = null;
future.pricing.standard[0].cache_write_5m = 2.063;
near(price(future, {cacheWrite: 100, cacheWriteKind: "cache_write_5m"}).cacheWriteCost, .0002063);
assert.match(price(future, {cacheWrite: 100, cacheWriteKind: "cache_write_1h"}).message, /cache write/);
future.pricing_basis.quantity = 1000;
near(price(future, {requests: 1, input: 1000, output: 0}).monthly, 1.65);
future.pricing.standard[0].output = undefined;
assert.match(price(future).message, /Output|output/);
console.log("PASS: Alibaba costs, exact scope and tiers, dates, usage, cache, limits and units");
