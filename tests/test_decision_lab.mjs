import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {baseline, makeNode, validate, decode, share, fromShare, csv, usePreset} from "../tools/ai-decision-lab/scenario.mjs";
import {discovery, indexCatalog, quote, lifecycle, endpointOptions, pricing} from "../tools/ai-decision-lab/catalog.mjs";
import {evidenceIndex, evaluationPlan, measured} from "../tools/ai-decision-lab/evidence.mjs";
import {layout, simulate, retries} from "../tools/ai-decision-lab/graph.mjs";
import {compute, localEstimate, optimize, routed, single, sensitivity, vramFinder, reviewCost, summarize} from "../tools/ai-decision-lab/economics.mjs";

const require = createRequire(import.meta.url);
const compare = require("../compare/decision-engine.js");
const prefill = require("../assets/workload-prefill.js");
const json = path => JSON.parse(readFileSync(new URL("../" + path, import.meta.url), "utf8"));
const canon = json("api/v1/models.json");
const transitions = json("data/model-lifecycle.json");
const data = json("data/model-evaluations.json");
const today = "2026-12-04";
const suite = indexCatalog(canon, transitions);
const base = baseline(today);
const near = (value, target) => assert.ok(Math.abs(value - target) < 1e-8, value + " != " + target);
const fixed = {id: "hard", type: "tool", label: "Processing", fee: 0.05, retries: 0, failure: 0};
const e = (from, to, kind = "next", share = 1) => ({from, to, kind, share});
const source = makeNode("source", "source");
assert.deepEqual(canon, json("data/model-pricing.json"));
assert.equal(suite.models.length, canon.models.length);

const synthetic = (id, rate = 2, overrides = {}) => ({
  model_id: id, model: id, provider: "Fixture", modalities: {input: ["text"], output: ["text"]},
  access: {official_api: true, self_hostable: false}, lifecycle: {status: "current"},
  provenance: {verified_at: today, evidence: {pricing: "https://example.com/prices", lifecycle: "https://example.com/lifecycle"}},
  capabilities: ["general", "coding"], context_window: 15000, max_output: 5000,
  pricing_basis: {meter: "tokens", dimensions: ["input", "output"], quantity: 1e6}, calculator_eligible: true,
  pricing_status: "official-paid", pricing: {standard: [{start: "2026-01-01", end: null, input: rate, output: rate,
    cached_input: 0.5, cache_write_5m: 4}]}, ...overrides
});
const models = indexCatalog({currency: "USD", models: [
  synthetic("economy", 5), synthetic("premium", 50),
  synthetic("unknown-context", 5, {context_window: null}),
  synthetic("no-capability", 5, {capabilities: []}),
  synthetic("wrong-modalities", 5, {modalities: {input: ["audio"], output: ["text"]}}),
  synthetic("missing-modality", 5, {modalities: {}}),
  synthetic("missing-price", 5, {pricing: {standard: []}}),
  synthetic("historical", 5, {lifecycle: {status: "deprecated"}}),
  synthetic("stale", 5, {provenance: {verified_at: "2026-10-01"}})
]});
const task = {...base, budget: null, requests: 100000, workload: {...base.workload, input: 1000, output: 0}};
const screening = discovery(models, task, today);
const row = id => screening.rows.find(r => r.model.model_id === id);
assert.deepEqual(screening.eligible.map(r => r.model.model_id), ["economy", "stale", "premium"]);
assert.match(row("unknown-context").uncertain.join(), /Context limit/);
assert.match(row("no-capability").uncertain.join(), /Capability/);
assert.match(row("wrong-modalities").excluded.join(), /modalities/);
assert.match(row("missing-modality").uncertain.join(), /modality evidence/);
assert.equal(row("missing-price").monthly, null);
assert.match(row("historical").excluded.join(), /Historical/);
assert.match(row("stale").warnings.join(), /Reverification/);
assert.equal(discovery(models, {...task, verifiedOnly: true}, today).eligible.some(row => row.model.model_id === "stale"), false);
assert.equal(discovery(models, {...task, historical: true}, today).eligible.some(row => row.model.model_id === "historical"), true);
assert.equal(discovery(models, {...task, required: ["vision"], providers: ["Other"]}, today).eligible.length, 0);

const economy = models.byId.get("economy");
const input = (extra = {}) => ({...task.workload, ...extra});
assert.ok(quote(economy, input({input: 10000, output: 5000}), today).ok);
assert.match(quote(economy, input({input: 10001, output: 5000}), today).message, /context/i);
assert.match(quote(economy, input({input: 1, output: 5001}), today).message, /maximum output/i);
assert.equal(quote(economy, input({date: "2025-12-31"}), today).ok, false);
assert.equal(quote(economy, input({date: "2026-01-01"}), today).ok, true);
assert.equal(quote(economy, input({region: "us-east-1", scope: "Regional"}), today).ok, false);
const cache = input({input: 1000, cached: 2000, cacheWrite: 500, cacheKind: "cache_write_5m", output: 100});
near(quote(economy, cache, today).total, (1000*5 + 2000*0.5 + 500*4 + 100*5) / 1e6);
assert.equal(quote(economy, {...cache, cacheKind: "cache_write_1h"}, today).ok, false);

const astra = suite.byId.get("gpt-6-astra");
const atThreshold = quote(astra, input({input: 272000, output: 2000}), today);
const aboveThreshold = quote(astra, input({input: 272000, cached: 1, output: 2000}), today);
near(atThreshold.total, (272000*10 + 2000*50)/1e6);
near(aboveThreshold.total, (272000*20 + 1*2 + 2000*75)/1e6);
near(quote(astra, input({tier: "Batch", input: 2000, output: 1000}), today).total, (2000*5 + 1000*25)/1e6);
near(compare.pricing(astra, compare.workload({input: 272000, cached: 1, output: 2000, requests: 1}), today).total, aboveThreshold.total);

let scheduled = 0;
for (const model of suite.models) for (const [tier, rule] of Object.entries(model.service_tiers || {})) {
  if (!rule.scheduled) continue;
  const band = rule.scheduled.bands[0];
  const tokens = Math.max(100, band.min_input_tokens);
  const output = 100;
  const quoteAt = quote(model, input({date: rule.scheduled.start, tier, input: tokens, output}), rule.observed_at);
  assert.ok(quoteAt.ok, quoteAt.message);
  near(quoteAt.total, (tokens*band.rates.input + output*band.rates.output)/model.pricing_basis.quantity);
  scheduled++;
}
assert.ok(scheduled > 0);
const regionModel = suite.models.find(model => model.pricing?.regional?.contracts?.some(contract => contract.bands?.length));
const observed = regionModel.pricing.regional.observed_at;
const regionContract = regionModel.pricing.regional.contracts[0];
const firstBand = regionContract.bands[0];
const exact = {date: observed, tier: "Standard", scope: regionContract.scope, region: regionContract.regions[0],
  input: Math.max(15, firstBand.min_input_tokens), output: 10};
assert.ok(endpointOptions(regionModel, observed).length);
near(quote(regionModel, input(exact), today).total, (exact.input*firstBand.rates.input + exact.output*firstBand.rates.output)/regionModel.pricing_basis.quantity);
assert.equal(quote(regionModel, input({...exact, region: "unsupported"}), today).ok, false);
near(quote(suite.byId.get("mistral-ocr-4-1"), input({input: 0, units: 5}), today).total, 0.02);
near(quote(suite.byId.get("mistral-embed-2312"), input(), today).total, 0.0001);
assert.equal(quote(suite.byId.get("flux-2-max"), input({input: 0}), today).ok, false);
assert.equal(lifecycle(suite.byId.get("gemini-omni-1.1-flash"), today).status, "redirected");
assert.equal(lifecycle(suite.byId.get("gemini-embedding-001"), today).status, "current");
for (const record of transitions.transitions) {
  assert.ok(suite.byId.has(record.model_id));
  assert.ok(["redirected", "announced-shutdown", "earliest-retirement", "successor"].includes(record.kind));
  assert.ok(record.effective_at === null || /^\d{4}-\d{2}-\d{2}$/.test(record.effective_at));
  assert.ok(/^https:\/\//.test(record.source_url));
}

const routing = routed(task, "economy", "premium", 0.2);
const run = s => compute(s, models, today, [], discovery(models, s, today).eligible);
const split = run(routing);
const premium = run(single(task, "premium"));
near(split.total.monthly, 1400);
near(premium.total.monthly, 5000);
near(premium.total.monthly - split.total.monthly, 3600);
near(premium.total.annual - split.total.annual, 43200);
const withOverhead = run(routed(task, "economy", "premium", 0.2, "model", "router", 0.002));
near(withOverhead.total.monthly, 1600);
const zero = run({...routing, economics: {...task.economics, completion: 0, acceptance: 0, value: 10}});
assert.equal(zero.total.costPerAccepted, null);
assert.equal(zero.total.costPerCompleted, null);
assert.equal(run(routing).total.roi, null);

const reviewed = {nodes: [source, {...makeNode("primary", "tool"), fee: .005, failure: .25, retries: 2},
  {...makeNode("fallback", "tool"), fee: .05}, {...makeNode("review", "review"), minutes: 3, hourly: 30}],
  edges: [e("source", "primary"), e("primary", "fallback", "failure"), e("primary", "review", "success")], requests: 100000};
const simulated = simulate(reviewed, () => { throw Error("Unexpected model"); }, reviewCost);
near(simulated.rows.find(row => row.id === "primary").calls, 131250);
near(simulated.retries, 156.25);
near(simulated.fallback, 78.125);
near(simulated.variable, 656.25 + 78.125 + 147656.25);
assert.deepEqual(retries(1, 8), {count: 9, terminalFailure: 1});
near(simulate({nodes: [source, fixed, {...fixed, id: "another"}], edges: [e("source","hard"),e("source","another")], requests: 100},
  () => 0, reviewCost).variable, 10);
near(simulate({nodes: [source, fixed, {...fixed, id: "another"}], edges: [e("source","hard"),e("hard","another")], requests: 100},
  () => 0, reviewCost).variable, 10);
for (const edges of [[e("source","hard"),e("hard","another"),e("another","hard")],
  [e("hard","another")], [e("source","hard","route",0.9), e("source","another")],
  [e("source","hard"),e("source","hard")], [e("source","elsewhere")]]) {
  assert.throws(() => layout([source, fixed, {...fixed, id: "another"}], edges));
}
const optimized = optimize({...task, budget: 1600}, screening.eligible, models, today, [],
  {premium: "premium", share: .2, failure: .05, retries: 0, overhead: .001});
assert.ok(optimized[0].result.overBudget);
assert.equal(optimized.some(item => item.name === "Primary + fallback"), false);
near(optimized.find(item => item.name === "Economy + premium").result.total.monthly, 1500);
near(sensitivity(task, split, "price", 2, run).at(-1).monthly, 2800);
near(sensitivity(task, split, "requests", undefined, run).at(-1).monthly, 2100);
near(sensitivity(task, split, "routing", undefined, run)[2].value, .5);
near(summarize({requests: 100, variable: 50, fixed: 100, implementation: 1200, completion: 1, acceptance: .5, valuePerAccepted: 10}).breakEvenRequests, 200 / 4.5);

const artifacts = vramFinder.validate(json("data/local-llm-catalog.json"));
const local = {...base, local: {...base.local, artifact: "ollama:qwen3:4b", acquisition: 3600, months: 36,
  idleWatts: 100, activeWatts: 300, utilization: 0.5, powerPrice: 0.25, hosting: 20}};
const estimate = localEstimate(local, artifacts);
near(estimate.memory.total, 4.5);
near(estimate.energy, 36.5);
near(estimate.monthly, 156.5);
assert.ok(estimate.compatible);
assert.equal(localEstimate({...local, context: 16384}, artifacts).compatible, false);
assert.equal(localEstimate({...local, local: {...local.local, vram: 4}}, artifacts).compatible, false);
assert.ok(evaluationPlan({...base, concurrency: 12}).some(x => x.includes("12 concurrent")));
assert.deepEqual(measured({...base, measurements: {tested: 50, completed: 40, accepted: 30, cost: 90}}),
  {completion: 0.8, acceptance: 0.75, outcomeCost: 3});
const ev = evidenceIndex(data, "research");
assert.ok(ev.get("gpt-6-astra").some(item => item.current));
assert.ok([...ev.values()].flat().every(item => !Object.hasOwn(item.row, "score")));
const config = {tools: "none", fallback: "disabled", reasoning_effort: "high"};
assert.equal(compare.configurationMatches({model_configuration: config}, {model_configuration: {...config, tools: "enabled"}}), false);
assert.equal(compare.configurationMatches({model_configuration: config}, {model_configuration: {
  reasoning_effort: "high", fallback: "disabled", tools: "none"
}}), true);
assert.equal(compare.configurationMatches({}, {}), false);

const unicode = {...routing, name: "Scenario π"};
assert.deepEqual(decode(JSON.stringify(unicode)), unicode);
assert.deepEqual(fromShare(share(unicode)), unicode);
assert.throws(() => decode(" ".repeat(48001)));
assert.throws(() => fromShare("x".repeat(16001)));
assert.throws(() => validate({...base, requests: Infinity}));
assert.throws(() => validate({...base, requests: "1"}));
assert.throws(() => validate({...base, __proto__: null, surprise: true}));
assert.throws(() => validate({...base, measurements: {...base.measurements, accepted: 1}}));
assert.equal(validate({...task, requests: 100000000}).requests, 100000000);
assert.equal(usePreset(base, "documents").meter, "pages");
assert.match(csv([["=cmd()", 6], ["double\"quote", null]]), /"'=cmd\(\)","6"\r\n"double""quote",""/);
const payload = {model: "gpt-6-astra", input: 2000, cached: 1000, output: 800, requests: 1000, date: today};
assert.deepEqual(prefill.parse("?" + prefill.query(payload), x => x === payload.model), payload);
assert.equal(prefill.parse("?" + prefill.query({...payload, requests: "1e9"}), () => true), null);
assert.equal(pricing.reviewDue(economy, today), false);
console.log("PASS: canonical catalog, dated and regional pricing, hard gates, routing and enterprise economics, evidence, local VRAM, and scenario contracts.");
