import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {baseline, makeNode, validate, decode, share, fromShare, csv, usePreset} from "../tools/ai-project-cost-calculator/scenario.mjs";
import {discovery, indexCatalog, quote, lifecycle, endpointOptions, pricing} from "../tools/ai-project-cost-calculator/catalog.mjs";
import {evidenceIndex, evaluationPlan, measured} from "../tools/ai-project-cost-calculator/evidence.mjs";
import {layout, simulate, retries} from "../tools/ai-project-cost-calculator/graph.mjs";
import {compute, localEstimate, optimize, routed, single, sensitivity, vramFinder, reviewCost, summarize} from "../tools/ai-project-cost-calculator/economics.mjs";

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
assert.equal(validate({...base, measurements: {...base.measurements, accepted: 1}}).measurements.accepted, 1);
assert.throws(() => validate({...base, measurements: {...base.measurements, tested: 2, completed: 1, accepted: 2}}));
assert.equal(validate({...task, requests: 100000000}).requests, 100000000);
assert.equal(usePreset(base, "documents").meter, "pages");
assert.match(csv([["=cmd()", 6], ["double\"quote", null]]), /"'=cmd\(\)","6"\r\n"double""quote",""/);
const payload = {model: "gpt-6-astra", input: 2000, cached: 1000, output: 800, requests: 1000, date: today};
assert.deepEqual(prefill.parse("?" + prefill.query(payload), x => x === payload.model), payload);
assert.equal(prefill.parse("?" + prefill.query({...payload, requests: "1e9"}), () => true), null);
assert.equal(pricing.reviewDue(economy, today), false);
console.log("PASS: canonical catalog, dated and regional pricing, hard gates, routing and enterprise economics, evidence, local VRAM, and scenario contracts.");

const {restoreRecords, saveRecords, storageKey, backupKey, importScenario, worksheetFromQuery} =
  await import("../tools/ai-project-cost-calculator/storage.mjs");
const {capacityKey, equivalentComparison, localCapacityEvidence} = await import("../tools/ai-project-cost-calculator/local.mjs");
const {workloadForNode, isSuitableNode} = await import("../tools/ai-project-cost-calculator/economics.mjs");
const {screenMeasured} = await import("../tools/ai-project-cost-calculator/evidence.mjs");
const pending = json("data/model-candidates/queue.json").candidates;
const targets = ["gpt-6.2-astra", "gpt-6.2-sol", "claude-fable-5-2", "gemini-4-argon",
  "gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen"];
for (const id of targets) {
  const match = pending.find(item => item.observed_identity.provider_native_id === id);
  assert.ok(suite.byId.has(id) || match?.evidence.length, id + " must be cataloged or tracked with official evidence");
}
assert.equal(lifecycle(suite.byId.get("gemini-3.7-flash"), today).redirected.target_id, "gemini-3.8-flash");

// Corrupt and legacy workspaces recover record-by-record. Simulate browser quota failure.
const legacy = structuredClone(base);
legacy.version = 1;
delete legacy.worksheet;
delete legacy.nativeContract;
delete legacy.economics.reviewLayers;
for (const key of ["capacityKey", "throughput", "costsConfirmed", "devices", "deviceHosting"]) delete legacy.local[key];
legacy.name = "مرحبا עברית";
const malformed = JSON.stringify({active: 2, scenarios: [legacy, {version: 99}, {...base, name: "Keep me"}]});
const recovered = restoreRecords(malformed);
assert.deepEqual(recovered.scenarios.map(s => s.name), ["مرحبا עברית", "Keep me"]);
assert.equal(recovered.active, 1);
assert.equal(recovered.original, malformed);
assert.equal(restoreRecords("[malformed").original, "[malformed");
assert.equal(restoreRecords(JSON.stringify({scenarios: [base], active: -9})).active, 0);
assert.throws(() => validate({...base, name: "abc\u202etxt"}));
assert.match(csv([["\u202e=SUM(A1)"], ["\tbegin"]]), /"'=SUM\(A1\)"\r\n"'\tbegin"/);
const store = new Map([[storageKey, malformed]]);
const browserStorage = {
  getItem: key => store.get(key) ?? null,
  setItem: (key, value) => store.set(key, value)
};
assert.throws(() => saveRecords({...browserStorage, setItem: () => { throw new DOMException("Quota", "QuotaExceededError"); }},
  recovered.scenarios, recovered.active, recovered.original), {name: "QuotaExceededError"});
assert.equal(store.get(storageKey), malformed);
saveRecords(browserStorage, recovered.scenarios, recovered.active, recovered.original);
saveRecords(browserStorage, recovered.scenarios, recovered.active, null);
assert.equal(store.get(backupKey), malformed);
assert.equal(restoreRecords(store.get(storageKey)).scenarios.length, 2);
assert.throws(() => saveRecords(browserStorage, [base], 0, "a different corrupt workspace"), /existing|already/i);
const eleven = Array.from({length: 11}, (_, i) => ({...base, name: "Saved " + i}));
const worksheet = worksheetFromQuery("?v=1&project=rag&deployment=api", today);
assert.equal(importScenario(eleven, worksheet, true), 11);
assert.equal(importScenario(eleven, worksheetFromQuery("?v=1&project=rag&deployment=api", "2026-12-05"), true), 11);
assert.equal(eleven.length, 12);
assert.throws(() => importScenario(eleven, worksheetFromQuery("?v=1&project=coding", today), true), /has 12/);
assert.equal(eleven.length, 12);
assert.equal(importScenario(eleven, JSON.parse(JSON.stringify(worksheet)), true), 11);

// Native costs are comparable only inside the same verified operating class.
const voice = {...usePreset(base, "voice"), budget: null, requests: 5000};
const allVoice = discovery(suite, voice, today);
assert.ok(allVoice.eligible.some(row => row.monthly > 0) && !allVoice.comparable);
assert.equal(allVoice.eligible.some(row => row.autoEligible), false);
assert.equal(compute(voice, suite, today, [], allVoice.eligible).total, undefined);
const recorded = {...voice, nativeContract: "recorded-en"};
const voiceRows = discovery(suite, recorded, today);
assert.ok(voiceRows.comparable);
const scribeRow = voiceRows.rows.find(row => row.model.model_id === "scribe_v2");
assert.deepEqual(scribeRow.uncertain, []);
near(scribeRow.monthly, 5000 / 60 * 0.20);
const disputedCatalog = structuredClone(canon);
disputedCatalog.models.find(model => model.model_id === "scribe_v2").rate_reviews = [{
  dimension: "minute", status: "conflicting", observed_at: "2026-11-30",
  source_url: "https://elevenlabs.io/pricing/api", note: "Disputed rate fixture"
}];
const disputed = discovery(indexCatalog(disputedCatalog, transitions), recorded, today);
assert.match(disputed.rows.find(row => row.model.model_id === "scribe_v2").uncertain.join(), /conflicting/);
assert.ok(!disputed.eligible.some(row => row.model.model_id === "scribe_v2"));
const independentlySorted = ["nova-3", "gpt-transcribe", "scribe_v2"].map(id => {
  const model = suite.byId.get(id);
  const x = model.pricing.standard.find(period => period.start <= today && (!period.end || period.end >= today));
  return [id, 5000 * x.rates.minute / model.pricing_basis.quantity];
}).sort((a,b) => a[1] - b[1]);
assert.deepEqual(voiceRows.eligible.map(row => row.model.model_id), independentlySorted.map(row => row[0]));
near(compute(recorded, suite, today, [], voiceRows.eligible).total.monthly, independentlySorted[0][1]);
assert.ok(allVoice.eligible.some(row => row.model.model_id === "flux-general-en"));
const documents = {...usePreset(base, "documents"), nativeContract: "ocr-pages", budget: null};
near(compute(documents, suite, today, [], discovery(suite, documents, today).eligible).total.monthly, 40);
assert.equal(quote(suite.byId.get("flux-2-pro"), input({units: 1}), today).ok, false);

const haiku = suite.byId.get("claude-haiku-5-5");
const haikuShape = input({input: 1300, output: 260});
near(quote(haiku, haikuShape, today).total, 0.00026);
assert.equal(quote(haiku, {...haikuShape, region: "United States"}, today).ok, false);
const approved = json("data/model-candidates/approved-2026-12-15.json").approved_candidates;
const checkedDay = "2026-12-15";
const atCheck = (model, options) => quote(model, {...options, date: checkedDay}, checkedDay);
const approvedHaiku = approved.find(x => x.candidate_id === "cand_decision_lab_claude_haiku_5_5_pricing");
const approvedGemini = approved.find(x => x.candidate_id === "cand_decision_lab_gemini_3_1_pro_preview_pricing");
const memo = input({input: 1000, cached: 512, cacheWrite: 512, cacheKind: "cache_write_5m", output: 200});
const cost = (1000*.1 + 512*.01 + 512*.125 + 200*.5) / 1e6;
near(atCheck(approvedHaiku.proposed_record, {...memo, scope: "Global"}).total, cost);
near(atCheck(approvedHaiku.proposed_record, {...memo, scope: "US-only inference"}).total, cost * 1.1);
assert.match(atCheck(approvedHaiku.proposed_record, {...memo, scope: "Global", input: 1, cached: 1, cacheWrite: 0}).message, /512/);
near(atCheck(approvedGemini.proposed_record, input({input: 4000, cached: 500, output: 200})).total, (8000+100+2400)/1e6);
assert.equal(approvedHaiku.review.status, "approved");
assert.match(quote(haiku, {...memo, scope: "Global"}, today).message, /cached-input/);
const flash = suite.byId.get("gemini-3.8-flash");
const flex = input({tier: "Flex", date: "2026-12-20", input: 5000, output: 2000});
near(quote(flash, flex, today).total, .005625);
const flexSeries = sensitivity({...single(base,flash.model_id), workload: {...flex, date: today}}, {},
  "date", "2027-01-03", item => compute(item, suite, today, [], []));
near(flexSeries[0].monthly, 56.25);
near(flexSeries.at(-1).monthly, 112.5);

const huge = {...local, requests: 100_000_000, deployment: "local", local: {
  ...local.local, utilization: 0.25, devices: 16, idleWatts:100, activeWatts: 100,
  throughput: 10, costsConfirmed: true, hosting: 20, deviceHosting: 1
}};
huge.local.capacityKey = capacityKey(huge);
const hugeEstimate = localEstimate(huge, artifacts);
near(hugeEstimate.requiredRate, 100000000/(730*.25*3600));
assert.equal(hugeEstimate.requiredDevices, 16);
near(hugeEstimate.hardware, 1600);
near(hugeEstimate.energy, 292);
near(hugeEstimate.monthly, 1928);
assert.ok(hugeEstimate.feasible);
assert.ok(!localEstimate({...huge, local:{...huge.local, devices:1}}, artifacts).feasible);
assert.equal(localEstimate({...huge, concurrency: 8}, artifacts).measured, null);
const hybrid = routed({...task, local: {...huge.local}}, "", "premium", 0.25, "local");
hybrid.nodes.find(n => n.type === "local").failure = .5;
hybrid.nodes.find(n => n.type === "local").retries = 1;
hybrid.local.capacityKey = capacityKey(hybrid);
const hybridResult = compute(hybrid, models, today, artifacts, []);
near(hybridResult.local.invocations, 112500);
assert.ok(hybridResult.ok && !hybridResult.noCapacity);
const localBaseline = single({...task, local: {...huge.local}}, "");
localBaseline.nodes[1].type = "local";
localBaseline.local.capacityKey = capacityKey(localBaseline);
const mixedNodes = {...localBaseline, nodes:[...localBaseline.nodes, makeNode("second","local"), makeNode("review","review")],
  edges:[...localBaseline.edges, e("source", "second"), e("primary","review","success")]};
near(compute(mixedNodes, models, today, artifacts, []).local.invocations, task.requests * 2);
const behindFallback = {...mixedNodes, nodes: mixedNodes.nodes.map(node => node.id === "primary" ? {...node, type:"model", modelId:"economy", failure:.25} : node),
  edges:[e("source","primary"),e("primary","second","failure"), e("primary","review","success")]};
near(compute(behindFallback, models, today, artifacts, []).local.invocations, task.requests * .25);
const unknownPool = {...hybrid, local: {...hybrid.local, throughput: null}};
assert.ok(compute(unknownPool, models, today, artifacts, []).noCapacity);
assert.equal(compute({...huge, local:{...huge.local, throughput:null}}, models, today, artifacts, []).ok, false);
const wrongPool = single({...task, local:huge.local}, "economy", "local");
assert.match(compute(wrongPool, models, today, artifacts, []).error, /artifact/i);

const costAssumptions = {...task, economics: {...task.economics, infrastructure: 500, reviewRate:.1, reviewMinutes: 1, reviewHourly: 60}};
const cloud = compute(single(costAssumptions, "economy"), models, today, artifacts, []);
const deploymentCost = equivalentComparison(costAssumptions, cloud, hugeEstimate);
near(deploymentCost.cloudTotal, 500 + 500 + 10000);
near(deploymentCost.localTotal, 1928 + 500 + 10000);
assert.equal(deploymentCost.breakEven, 385600);
assert.equal(equivalentComparison(costAssumptions, cloud, {...hugeEstimate, maxInvocations:100000}).breakEven, null);
assert.equal(equivalentComparison(costAssumptions, cloud, {...hugeEstimate, feasible:false}).localTotal, null);
const reviewPair = {...single(costAssumptions, "economy"), nodes:[source,makeNode("primary","model","economy"),
  {...makeNode("review","review"),minutes:1,hourly:6}], edges:[e("source","primary"),e("primary","review")]};
assert.equal(run(reviewPair).reviewConflict, true);
assert.equal(run(reviewPair).total, null);
near(run({...reviewPair,economics:{...reviewPair.economics,reviewLayers:"both"}}).total.monthly, 21000);
near(run({...reviewPair,economics:{...reviewPair.economics,reviewLayers:"graph"}}).total.monthly, 11000);
near(run({...reviewPair,economics:{...reviewPair.economics,reviewLayers:"project"}}).total.monthly, 11000);
const singleFailure = single(task,"economy");
singleFailure.nodes[1].failure = .1;
near(run(singleFailure).modeledCompletion, .9);
assert.equal(run(routing).modeledCompletion, null);
assert.equal(run({...singleFailure,economics:{...task.economics,completion:.99}}).completionMismatch, true);
const finance = summarize({requests:100,variable:50,fixed:100,implementation:1200,completion:1,acceptance:.5,valuePerAccepted:10});
near(finance.firstYear, 3000);
near(finance.roi, 100);
near(finance.payback, 24/7);
const screenedEstimate = run(single(task, "economy"));
const screenedSample = {...screenedEstimate.scenario, measurements: {...base.measurements,
  tested: 50, completed: 40, accepted: 30, cost: 90, fingerprint: screenedEstimate.evaluationFingerprint()}};
assert.equal(screenMeasured([run(screenedSample)], {acceptance:.75,failure:.25,maxCost:3})[0].rejects.join(), "acceptance");

const round = {nodes:[source,fixed,{...fixed,id:"another"},{...fixed,id:"third"}],
  edges:[e("source","hard","route",.333333),e("source","another","route",.333333),e("source","third","route",.333333)],requests:100};
near(simulate(round, () => 0, reviewCost).rows.slice(1).reduce((sum,row) => sum + row.calls, 0),100);
assert.throws(() => layout(round.nodes, round.edges.map(edge => ({...edge,share:.33}))), /100%/);
assert.throws(() => validate({...base, priceFactor:0}), /priceFactor/);
assert.equal(isSuitableNode("model",suite.byId.get("mistral-ocr-4-1")),false);
const embedding = makeNode("embed","embedding","mistral-embed-2312");
assert.equal(workloadForNode(usePreset(base,"rag"),embedding,suite.byId.get(embedding.modelId)).output,0);
const missingNode = run(single(task,"missing-price"));
assert.match(missingNode.error,/primary.*missing-price/);
const routes = optimize(task, screening.eligible, models, today, [], {premium:"premium",share:0,failure:.2,retries:0,overhead:0});
assert.ok(!routes.some(item=>item.name === "Economy + premium"));
near(routes.find(item=>item.name === "Primary + fallback").result.total.monthly,1500);
near(routes.find(item=>item.name === "Multi-stage workflow").result.total.monthly,4500);
console.log("PASS: P0 storage, native pricing and graph capacity, plus review, tiered dates, ROI, explicit optimization and measurement fixtures.");

// Independently specified assumed rates used by the static worked examples.
const exampleQuote = node => ({ok: true, total: {routine: 0.001, specialist: 0.006,
  embed: 0.0001, generate: 0.004}[node.modelId]});
const exampleTask = {...base, requests: 100000};
near(simulate(single(exampleTask, "specialist"), exampleQuote, reviewCost).variable, 600);
near(simulate(routed(exampleTask, "routine", "specialist", 0.2, "model", "router", 0.0002), exampleQuote, reviewCost).variable, 220);
const rag = {requests: 20000, nodes: [source, makeNode("embed", "embedding", "embed"), makeNode("answer", "model", "generate")],
  edges: [e("source", "embed"), e("embed", "answer")]};
near(simulate(rag, exampleQuote, reviewCost).variable + 45, 127);
const hardwareHours = 200;
const localCalls = 3000000;
const devices = Math.ceil(localCalls / (3600 * hardwareHours * 2.5));
assert.equal(devices, 2);
assert.equal(devices * 250 + 100, 600);
near(localCalls * 0.0003, 900);
const invoice = summarize({requests: 10000, completion: 1, acceptance: 0.8, valuePerAccepted: 0.3,
  variable: 0, fixed: 1200, implementation: 3600});
near(invoice.monthlyValue, 2400);
near(invoice.firstYear, 18000);
near(invoice.payback, 3);
near(invoice.roi, 60);
console.log("PASS: four public AI Project Cost Calculator worked examples.");

const {overlappingPaths} = await import("../tools/ai-project-cost-calculator/graph.mjs");
const pdf = usePreset(base, "pdf");
assert.ok(!pdf.required.includes("ocr"));
assert.deepEqual(pdf.inputMedia, ["PDF"]);
const pdfRows = discovery(suite, {...pdf, budget: null}, today).rows;
for (const id of ["claude-sonnet-5-5","claude-haiku-5-5","claude-opus-5-5","claude-fable-5-1"])
  assert.ok(!pdfRows.find(row => row.model.model_id === id).uncertain.some(reason => reason.includes("PDF input")));
assert.ok(pdfRows.find(row => row.model.model_id === "gpt-6-astra").uncertain.includes("PDF input support has not been verified in this catalog"));
assert.ok(pdfRows.find(row => row.model.model_id === "mistral-ocr-4-1").excluded.some(reason => reason.includes("billing meter")));
assert.deepEqual(fromShare(share(usePreset(base, "documents"))).required, ["ocr"]);
assert.deepEqual(decode(JSON.stringify(usePreset(base, "document-rag"))).inputMedia, ["text"]);
assert.throws(() => validate({...base, requests: 0}), /requests/);
assert.throws(() => validate({...base, requests: 100_000_001}), /requests/);
assert.equal(csv([[0.1 + 0.2, 1.234567890123456e-10, "=2+2"]]), '"0.3","1.23456789012346e-10","\'=2+2"\r\n');
const additive = {...task, requests: 100, nodes: [source, {...fixed, failure: .25}, makeNode("review", "review")],
  edges: [e("source", "hard"), e("hard", "review"), e("hard", "review", "failure")]};
const additiveResult = run(additive);
assert.equal(additiveResult.graph.rows.find(row => row.id === "review").calls, 125);
assert.equal(overlappingPaths(additiveResult.graph, additive.edges)[0].extraCalls, 25);
const exclusive = [e("source", "hard"), e("hard", "review", "success"), e("hard", "review", "failure")];
assert.deepEqual(overlappingPaths(run({...additive, edges: exclusive}).graph, exclusive), []);
console.log("PASS: documented document workflows, canonical bounds, report precision and additive path diagnostics.");

const {budgetTargets, costDrivers} = await import("../tools/ai-project-cost-calculator/targets.mjs");
const fixtureModel = (id, inputRate, outputRate) => synthetic(id, inputRate, {
  pricing: {standard: [{start: "2026-01-01", end: null, input: inputRate, output: outputRate}]}
});
const hypothesis = indexCatalog({currency: "USD", models: [fixtureModel("haiku", .10, .50), fixtureModel("sonnet", 2, 10)]});
const fixture = {...usePreset(base, "support"), requests: 50000, budget: 500,
  nodes: [source, {...makeNode("router", "router"), fee: .0002},
    {...makeNode("haiku", "model", "haiku"), failure: .08, retries: 1, label: "Haiku"},
    {...makeNode("sonnet", "model", "sonnet"), failure: .1, label: "Sonnet"},
    {...makeNode("review", "review"), minutes: 4, hourly: 30}],
  edges: [e("source", "router"), e("router", "haiku", "route", .8), e("router", "sonnet", "route", .2),
    e("haiku", "sonnet", "failure"), e("sonnet", "review", "failure")]};
const hypothetical = (scenario, shortlist = []) => compute(scenario, hypothesis, today, artifacts, shortlist);
const estimateA = hypothetical(fixture);
near(estimateA.total.monthly, 2125.7632);
for (const [id, calls, cost] of [["router", 50000, 10], ["haiku", 43200, 11.232],
  ["sonnet", 10256, 53.3312], ["review", 1025.6, 2051.20]]) {
  const actual = estimateA.graph.rows.find(row => row.id === id);
  near(actual.calls, calls);
  near(actual.monthly, cost);
}
const analysis = budgetTargets(estimateA, hypothetical);
const target = id => analysis.rows.find(item => item.id === id);
near(analysis.excess, 1625.7632);
near(target("requests").target, 11760);
near(target("minutes-review").target, .82);
near(target("failure-sonnet").target, .0207);
near(target("route-router").target, .0403);
assert.equal(target("failure-haiku").state, "unreachable");
near(hypothetical({...fixture, nodes: fixture.nodes.map(node => node.id === "haiku" ? {...node, failure: 0} : node)}).total.monthly, 2072.4);
near(costDrivers(estimateA)[0][1], 2051.2);
for (const [id, step] of [["requests", 1], ["minutes-review", .01], ["failure-sonnet", .0001], ["route-router", .0001]]) {
  const row = target(id);
  assert.ok(hypothetical(row.scenario).total.monthly <= 500);
  const next = structuredClone(row.scenario);
  if (id === "requests") next.requests += step;
  if (id === "minutes-review") next.nodes.find(n => n.id === "review").minutes += step;
  if (id === "failure-sonnet") next.nodes.find(n => n.id === "sonnet").failure += step;
  if (id === "route-router") {
    next.edges.find(edge => edge.kind === "route" && edge.to === "sonnet").share += step;
    next.edges.find(edge => edge.kind === "route" && edge.to === "haiku").share -= step;
  }
  assert.ok(hypothetical(next).total.monthly > 500, id);
}
assert.equal(budgetTargets(estimateA, hypothetical, new Set(["requests"])).rows[0].state, "skipped");
assert.ok(budgetTargets(hypothetical({...fixture, economics: {...fixture.economics, operations: 600}}),
  hypothetical).rows.every(row => row.state === "unreachable"));
assert.equal(budgetTargets(hypothetical({...fixture, nodes: fixture.nodes.map(node =>
  node.id === "haiku" ? {...node, modelId: "unknown"} : node)}), hypothetical).state, "invalid");
const nonmonotone = {...fixture, edges: [...fixture.edges, e("haiku", "review", "success")]};
assert.equal(budgetTargets(hypothetical(nonmonotone), hypothetical).rows.find(row => row.id === "failure-haiku").state, "unknown");
const autoTask = {...task, requests: 50000, budget: 1};
const autoResult = hypothetical(autoTask, [{model: hypothesis.byId.get("sonnet"), quote: {ok: true}}]);
const fixedSelection = budgetTargets(autoResult, scenario => {
  assert.equal(scenario.nodes[1].modelId, "sonnet");
  return hypothetical(scenario);
});
assert.equal(fixedSelection.rows[0].target, 500);
console.log("PASS: agreed budget boundaries, next-step failure, route normalization, locks, nonmonotonic and frozen selection safeguards.");

const {scenarioDiff, roundedBridge} = await import("../tools/ai-project-cost-calculator/diff.mjs");
const scenarioB = {...fixture, name: "Scenario B",
  economics: {...fixture.economics, operations: 300, build: 8000, completion: .95, acceptance: .90, value: 1.50},
  nodes: [source, fixture.nodes[3], fixture.nodes[4]],
  edges: [e("source", "sonnet"), e("sonnet", "review", "failure")]};
const estimateB = hypothetical(scenarioB);
const diff = scenarioDiff(estimateA, estimateB);
near(estimateB.total.monthly, 10560);
near(diff.monthly, 8434.2368);
near(diff.annual, 12 * 8434.2368);
near(diff.implementation, 8000);
near(diff.firstYear, 12 * 8434.2368 + 8000);
for (const [label, amount] of [["Router", -10], ["Haiku", -11.232], ["Sonnet", 206.6688],
  ["Human review", 7948.8], ["Operations", 300]]) {
  const row = diff.bridge.rows.find(item => item.label === label);
  near(row.delta, amount);
  if (row.quantity != null) near(row.quantity + row.unitCost, amount);
}
near(diff.bridge.display.reduce((sum, row) => sum + row.displayDelta, 0), 8434.24);
near(scenarioDiff(estimateB, estimateA).monthly, -diff.monthly);
assert.ok(!diff.assumptions.some(row => row.key === "requests"));
assert.deepEqual(scenarioDiff(estimateA, estimateA).bridge.rows, []);
assert.ok(roundedBridge([{delta: .001}, {delta: .004}], .005).some(row => row.state === "Rounding"));
const onlyGrowth = scenarioDiff(estimateB, hypothetical({...scenarioB, requests: 55000}));
assert.ok(onlyGrowth.bridge.rows.every(row => row.unitCost === 0 || Math.abs(row.unitCost) < 1e-12));
const dual = {...scenarioB, nodes: [...scenarioB.nodes, {...scenarioB.nodes[1], id: "another"}],
  edges: [...scenarioB.edges, e("source", "another")]};
assert.equal(scenarioDiff(hypothetical(dual), hypothetical(structuredClone(dual))).components.filter(row => row.state === "Ambiguous").length, 4);
const tokenMap = new Map(dual.nodes.map(node => [node.id, Symbol()]));
assert.equal(scenarioDiff(hypothetical(dual), hypothetical(structuredClone(dual)), {lineageA: tokenMap, lineageB: tokenMap}).components.length, 0);
assert.ok(scenarioDiff(estimateA, hypothetical({...scenarioB, edges: [e("missing", "sonnet")]})).error);
console.log("PASS: reconciled scenario bridge, midpoint decomposition, reversal, safe matching and malformed scenario rejection.");

const {outcomeComparison, wilson95} = await import("../tools/ai-project-cost-calculator/outcomes.mjs");
const localFixture = single({...scenarioB, name: "Local comparison", deployment: "local", local: {
  ...scenarioB.local, artifact: artifacts[0].id, vram: 256, context: 16384, costsConfirmed: true,
  utilization: .25, throughput: .10, hosting: 258.35
}, economics: {...scenarioB.economics, completion: .85, acceptance: .80, reviewRate: .25, reviewMinutes: 4, reviewHourly: 30}}, "", "local");
localFixture.local.capacityKey = capacityKey(localFixture);
assert.ok(hypothetical(localFixture).local.feasible);
near(estimateB.total.accepted, 42750);
near(estimateB.total.costPerAccepted, .2470175438596491);
const sameTarget = outcomeComparison(estimateB, hypothetical(localFixture), hypothetical, {mode: "accepted", goal: 42750});
const [cloudOutcome, localOutcome] = sameTarget.sides;
near(cloudOutcome.assumed.rate, .855);
near(localOutcome.assumed.rate, .68);
assert.equal(localOutcome.requests, 62868);
near(localOutcome.monthly, 31992.35);
near(localOutcome.perAccepted, .7483590643274854);
near(localOutcome.reviewHours.total, 1047.8);
assert.equal(localOutcome.capacity.state, "sufficient");
assert.equal(localOutcome.capacity.throughputSource, "User-entered");
assert.equal(localOutcome.capacity.applicability, "valid");
assert.equal(localOutcome.capacity.costsConfirmed, true);
assert.equal(sameTarget.state, "higher");
assert.equal(sameTarget.parity.state, "unavailable");
const equalReview = {...localFixture, economics: {...localFixture.economics, reviewRate: .10}};
const equalVolume = outcomeComparison(estimateB, hypothetical(equalReview), hypothetical, {goal: 50000});
near(equalVolume.sides[1].monthly, 10558.35);
near(equalVolume.parity.required, .85486640625);
const changedLocal = {...localFixture, local: {...localFixture.local, runtime: "Different runtime"}};
assert.equal(outcomeComparison(estimateB, hypothetical(changedLocal), hypothetical, {goal: 50000}).sides[1].state, "unverified");
const lowThroughput = {...localFixture, local: {...localFixture.local, throughput: .08}};
assert.equal(outcomeComparison(estimateB, hypothetical(lowThroughput), hypothetical, {mode: "accepted", goal: 42750}).sides[1].state, "insufficient");
const zeroOutcome = hypothetical({...scenarioB, economics: {...scenarioB.economics, completion: 0}});
assert.equal(outcomeComparison(estimateB, zeroOutcome, hypothetical, {goal: 50000}).sides[1].state, "zero");
assert.equal(outcomeComparison(estimateB, estimateA, hypothetical, {goal: 50000}).sides[1].state, "missing");
const sample = hypothetical({...scenarioB, measurements: {...scenarioB.measurements, tested: 100, completed: 85, accepted: 80,
  fingerprint: estimateB.evaluationFingerprint()}});
const sampleResult = outcomeComparison(estimateB, sample, hypothetical, {goal: 50000, measuredB: true});
assert.equal(sampleResult.state, "noncomparable");
near(sampleResult.sides[1].assumed.rate, .8);
near(wilson95(80, 100)[0], .7111708344068411);
near(wilson95(80, 100)[1], .8666330666689676);
assert.equal(wilson95(11, 10), null);
console.log("PASS: fixed-volume and fixed-outcome costs, upward request rounding, capacity states, parity and Wilson sample intervals.");

const atPricingThreshold = single({...task, requests: 1000, budget: 500,
  workload: {...task.workload, input: 272000, output: 2000}}, "gpt-6-astra");
const abovePricingThreshold = {...atPricingThreshold, workload: {...atPricingThreshold.workload, cached: 1}};
const evalCatalog = item => compute(item, suite, today, [], []);
assert.equal(budgetTargets(evalCatalog(atPricingThreshold), evalCatalog).rows[0].target, 177);
assert.equal(budgetTargets(evalCatalog(abovePricingThreshold), evalCatalog).rows[0].target, 89);
const twoLocalStages = {...localFixture, nodes: [...localFixture.nodes, makeNode("second-local", "local")],
  edges: [...localFixture.edges, e("source", "second-local")], local: {...localFixture.local, devices: 2}};
const poolChange = {...twoLocalStages, local: {...twoLocalStages.local, hosting: 300}};
const localDiff = scenarioDiff(hypothetical(twoLocalStages), hypothetical(poolChange));
near(localDiff.monthly, 41.65);
assert.equal(localDiff.bridge.rows.length, 1);
assert.equal(localDiff.bridge.rows[0].label, "Local hardware pool");
for (const side of localDiff.sides) {
  assert.equal(side.localCapacity.throughputSource, "User-entered");
  assert.equal(side.localCapacity.applicability, "valid");
  assert.match(side.localFeasibility, /Costs confirmed by user/);
}
assert.equal(scenarioDiff(hypothetical(dual), hypothetical(dual)).components.length, 0);

const {sampleApplicability} = await import("../tools/ai-project-cost-calculator/measurements.mjs");
const {scenarioDisplayNames} = await import("../tools/ai-project-cost-calculator/storage.mjs");
const {num, usd} = await import("../tools/ai-project-cost-calculator/dom.mjs");
const opus = "claude-opus-5-5";
const originalSampleScenario = single({...base, requests: 1000, budget: 500, economics: {
  ...base.economics, reviewRate: 1, reviewMinutes: 3, reviewHourly: 60
}}, opus);
const assess = s => compute(s, suite, today, artifacts, []);
const originalUnbound = assess(originalSampleScenario);
assert.equal(originalUnbound.ok, true, originalUnbound.error);
const opusSample = {...originalSampleScenario, measurements: {...base.measurements,
  tested: 200, completed: 190, accepted: 171, fingerprint: originalUnbound.evaluationFingerprint(), useForEstimate: true}};
const applicability = s => sampleApplicability(s, assess(s).evaluationFingerprint());
near(applicability(opusSample).rates.endToEnd, .855);
near(assess(opusSample).total.accepted, 855);
const oldInterval = wilson95(171, 200);
assert.ok(Math.abs(oldInterval[0] - .7995) < .00015 && Math.abs(oldInterval[1] - .8971) < .00015);
assert.equal(applicability({...opusSample, name: "Cosmetic", budget: 1, requests: 2000, priceFactor: 2,
  economics: {...opusSample.economics, reviewHourly: 90},
  measurements: {...opusSample.measurements, notes: "Updated note"},
  nodes: [...opusSample.nodes].reverse().map(node => ({...node, label: "Renamed"}))}).state, "applicable");

const changedDuration = {...opusSample, economics: {...opusSample.economics, reviewMinutes: 1.98}};
for (const altered of [changedDuration, {...opusSample, workload: {...opusSample.workload, input: 1900}},
  single(opusSample, "claude-sonnet-5-5"), {...opusSample, concurrency: 2},
  {...opusSample, nodes: opusSample.nodes.map(node => node.type === "model" ? {...node, failure: .1, retries: 1} : node)}]) {
  const state = applicability(altered);
  assert.equal(state.state, "changed");
  assert.equal(state.tested, 200);
  assert.equal(state.rates, null);
  assert.equal(assess(altered).total.accepted, null);
  const comparison = outcomeComparison(assess(opusSample), assess(altered), assess, {goal: 1000, measuredB: true});
  assert.equal(comparison.sides[1].assumed.applicability, "changed");
  assert.equal(comparison.sides[1].assumed.interval, null);
}
const byTarget = budgetTargets(assess(opusSample), assess).rows.find(item => item.id === "requests").scenario;
assert.ok(byTarget);
assert.equal(applicability(byTarget).state, "unverified");
assert.equal(byTarget.measurements.accepted, 171);
assert.equal(applicability(fromShare(share(opusSample))).state, "applicable");
assert.equal(applicability(decode(JSON.stringify(changedDuration))).state, "changed");
const rebuilt = restoreRecords(JSON.stringify({active: 1, scenarios: [opusSample, changedDuration]}));
assert.deepEqual(rebuilt.scenarios.map(s => applicability(s).state), ["applicable", "changed"]);
const importedLegacy = decode(JSON.stringify({...originalSampleScenario, measurements: {...base.measurements, tested: 200, completed: 190, accepted: 171}}));
assert.equal(applicability(importedLegacy).state, "unverified");
assert.equal(screenMeasured([assess(importedLegacy)], {acceptance: .8, failure: null, maxCost: null})[0].acceptance, null);
const retested = {...changedDuration, measurements: {...base.measurements, tested: 100, completed: 96, accepted: 90,
  fingerprint: assess(changedDuration).evaluationFingerprint()}};
near(applicability(retested).rates.endToEnd, .9);
const automatic = {...base, budget: null};
const withAuto = modelId => compute(automatic, suite, today, artifacts, [{model: suite.byId.get(modelId), quote: {ok: true}}]);
assert.notEqual(withAuto(opus).evaluationFingerprint(), withAuto("claude-sonnet-5-5").evaluationFingerprint());
const measuredLocalBefore = assess(localFixture).evaluationFingerprint();
assert.notEqual(measuredLocalBefore, assess(changedLocal).evaluationFingerprint());
assert.equal(isSuitableNode("reasoning", suite.byId.get(opus), usePreset(base, "vision")), true);
assert.equal(isSuitableNode("reasoning", suite.byId.get("grok-voice-think-fast-2.0"), base), false);
assert.equal(isSuitableNode("reasoning", suite.byId.get(opus), usePreset(base, "pdf")), true);
assert.equal(isSuitableNode("reasoning", suite.byId.get("gpt-6-astra"), usePreset(base, "pdf")), false);
assert.equal(equivalentComparison(base, {graph: {complete: true, variable: 0}}, {...hugeEstimate, monthly: 0}).crossover, "tie");
assert.equal(equivalentComparison(base, {graph: {complete: true, variable: 0}}, hugeEstimate).crossover, "api-zero");
assert.equal(equivalentComparison(base, cloud, {...hugeEstimate, monthly: 0}).crossover, "local-zero");
assert.deepEqual(scenarioDisplayNames([{name: "Imported"}, {name: "Imported"}, {name: "Imported (2)"}]),
  ["Imported (1)", "Imported (3)", "Imported (2)"]);
assert.equal(num(-0.001), "0");
assert.equal(usd(-0.00000001), "$0.00");
console.log("PASS: sample applicability, archived alternatives, legacy and persistence, reasoning role and zero-cost presentation.");

// A $500/month, $5-per-million token fixture. Keep each axis independently
// checkable against its known workload and rates.
const sweepCase = single({...task, economics: {...task.economics, completion: .8,
  reviewMinutes: 2, reviewHourly: 60, infrastructure: 100}}, "economy");
const sweepResult = run(sweepCase);
const sweep = (measure, end) => sensitivity(sweepCase, sweepResult, measure, end, run);
for (const [measure, end, value, monthly] of [
  ["requests", undefined, 150000, 850],
  ["price", 2, 2, 1100],
  ["date", "2026-01-01", "2026-01-01", 600],
  ["input", 2000, 2000, 1100],
  ["output", 500, 500, 850],
  ["cache", 2000, 1000, 150],
  ["acceptance", undefined, 1, 600],
  ["review", undefined, 1, 200600],
  ["failure", .25, .25, 600],
  ["infrastructure", 300, 300, 800]
]) {
  const point = sweep(measure, end).at(-1);
  assert.equal(point.value, value, measure);
  near(point.monthly, monthly);
  near(point.annual, monthly * 12);
}
near(sweep("acceptance")[2].accepted, 600 / 40000);
assert.equal(sweep("acceptance")[0].accepted, null);
assert.equal(sweep("date", "2025-12-31").at(-1).monthly, null);
assert.equal(sweep("input", 20_000_000).at(-1).monthly, null);
assert.equal(sweep("routing")[0].value, null);
near(sensitivity(routing, split, "routing", undefined, run)[2].monthly, 2750);

const withLocal = item => compute(item, models, today, artifacts, []);
const uncertainPool = withLocal(unknownPool);
assert.ok(uncertainPool.total && uncertainPool.noCapacity);
const uncertainSeries = sensitivity(unknownPool, uncertainPool, "price", 2, withLocal);
assert.ok(uncertainSeries.every(point => point.monthly === null && point.error.includes("Throughput missing")));
const limitedPool = {...localBaseline, local: {...localBaseline.local, devices: 1, throughput: .1}};
const limitedSeries = sensitivity(limitedPool, withLocal(limitedPool), "requests", undefined, withLocal);
assert.ok(limitedSeries[0].monthly > 0);
assert.equal(limitedSeries.at(-1).monthly, null);
assert.match(limitedSeries.at(-1).error, /insufficient estimated capacity/i);
const missingCapacity = localCapacityEvidence(localEstimate(unknownPool, artifacts));
assert.equal(missingCapacity.throughputSource, null);
assert.equal(missingCapacity.applicability, "unavailable");
const historicalCapacity = localCapacityEvidence(localEstimate({...huge, concurrency: 8}, artifacts));
assert.equal(historicalCapacity.throughputSource, "User-entered");
assert.equal(historicalCapacity.applicability, "changed");
assert.equal(historicalCapacity.maxInvocations, null);
const matchedCapacity = localCapacityEvidence(hugeEstimate);
assert.equal(matchedCapacity.applicability, "valid");
assert.equal(matchedCapacity.label, "Capacity sufficient under entered assumptions");
const unconfirmedCapacity = localCapacityEvidence(localEstimate({...huge, local: {...huge.local, costsConfirmed: false}}, artifacts));
assert.equal(unconfirmedCapacity.state, "unverified");
assert.equal(unconfirmedCapacity.applicability, "valid");
assert.equal(unconfirmedCapacity.costsStatus, "Costs awaiting user confirmation");
assert.equal(localCapacityEvidence(localEstimate({...huge, local: {...huge.local, devices: 1}}, artifacts)).state, "insufficient");
console.log("PASS: ten independent sensitivity axes, missing/illustrative point suppression and local throughput provenance.");

// A catalog rollout must update new estimates without rewriting a saved billing date or model.
{
  const {reportRows} = await import("../tools/ai-project-cost-calculator/review.mjs");
  const {nativeProfile} = await import("../tools/ai-project-cost-calculator/native.mjs");
  const introduced = synthetic("new-coder", 1, {pricing: {standard: [
    {start: "2026-01-01", end: "2026-12-03", input: 4, output: 4},
    {start: today, end: null, input: 1, output: 1}
  ]}});
  const fixture = {currency: "USD", models: [
    introduced, synthetic("higher", 10), synthetic("unsupported", 0.01, {capabilities: []}),
    synthetic("unpriced", null)
  ]};
  const catalog = indexCatalog(fixture);
  const selected = (modelId, date = today) => ({...task, required: ["coding"], workload: input({modelId, date})});
  const estimate = s => {
    const found = discovery(catalog, s, today);
    const result = compute(s, catalog, today, [], found.eligible);
    return {s, found, result, catalog, today, lab: {routing: {}}, decisions: {},
      routingCandidates: () => found.eligible, localCatalog: []};
  };
  const ctx = estimate(selected("new-coder"));
  assert.deepEqual(ctx.found.eligible.map(row => row.model.model_id), ["new-coder", "higher"]);
  near(ctx.result.total.monthly, 100);
  near(estimate(selected("")).result.total.monthly, 100);
  const past = selected("new-coder", "2026-12-03");
  near(estimate(fromShare(share(past))).result.total.monthly, 400);
  const report = reportRows(ctx);
  near(report.candidates.find(([id]) => id === "new-coder")[4], 100);
  near(report.components.find(([,id]) => id === "new-coder")[3], 100);
  const options = optimize(ctx.s, ctx.found.rows, catalog, today, [],
    {premium: "higher", share: .2, failure: .05, retries: 0, overhead: 0});
  near(options.find(item => item.name === "Economy + premium").result.total.monthly, 280);
  for (const id of ["unsupported", "unpriced", "removed"]) {
    const blocked = estimate(selected(id));
    assert.ok(blocked.result.total == null);
    assert.equal(blocked.result.scenario.workload.modelId, id);
    assert.equal(new Map(reportRows(blocked).requirements).get("Reference model"), id);
  }
  for (const kind of ["announced-shutdown", "redirected"]) {
    const transition = {model_id: "new-coder", kind, effective_at: today};
    const updated = indexCatalog(fixture, {transitions: [transition]}).byId.get("new-coder");
    assert.ok(quote(updated, past.workload, today).ok);
    assert.equal(quote(updated, ctx.s.workload, today).ok, false);
    assert.throws(() => indexCatalog(fixture, {transitions: [{...transition, effective_at: "2026-02-31"}]}));
  }
  const speech = suite.byId.get("scribe_v2");
  assert.ok(nativeProfile(speech));
  assert.equal(nativeProfile({...speech, pricing_basis: introduced.pricing_basis}), null);
  const saved = [structuredClone(worksheet)];
  const changed = {...worksheet, workload: {...worksheet.workload, modelId: "new-coder"}};
  assert.equal(importScenario(saved, changed, true), 1);
  assert.equal(importScenario(saved, structuredClone(changed), true), 1);
  assert.equal(importScenario([changed], worksheet, true, false), 1);
  assert.deepEqual(saved[0], worksheet);
}
console.log("PASS: dated catalog rollout, capability screening, routing, native profiles, exports and worksheet retention.");

// The dated rollout must not leak newer cache contracts or redirects into saved workloads.
const promotedQuote = (id, overrides = {}) => atCheck(suite.byId.get(id),
  input({input: 1000, output: 100, cached: 0, cacheWrite: 0, ...overrides}));
for (const [id, short, long] of [
  ["gpt-6.2-astra", 8, 16], ["gpt-6.3-astra", 8, 16],
  ["gpt-6.2-sol", 2, 4], ["gpt-6.1-terra", 1, 2]
]) {
  near(promotedQuote(id, {input: 272000, output: 0}).total, short * .272);
  near(promotedQuote(id, {input: 272001, output: 0}).total, long * .272001);
  assert.equal(promotedQuote(id, {input: 922001}).ok, false);
  assert.equal(promotedQuote(id, {tier: "Unpublished"}).ok, false);
}
for (const [id, rate] of [["gpt-6-astra",25], ["gpt-6-sol",5], ["gpt-6.1-sol",5],
  ["gpt-5.6-terra",5], ["gpt-6-luna",.25], ["gpt-5.6-luna",.5]]) {
  const model = suite.byId.get(id);
  assert.equal(pricing.periodForDate(model,"2026-12-14").cache_write_12h, undefined);
  for (const [n, factor] of [[272000,1],[272001,2]]) {
    near(promotedQuote(id, {input: 0, output: 0, cacheWrite: n, cacheKind: "cache_write_12h"}).total, n*rate*factor/1e6);
  }
}
assert.equal(promotedQuote("gemini-4-argon").ok, false);
const parse50 = suite.byId.get("parse-v5.0");
const pages = input({date: "2026-12-17", input: 0, output: 0, dimension: "billed_pages", units: 2000});
near(quote(parse50, pages, "2026-12-17").total, 3);
assert.equal(quote(parse50, {...pages, date: "2026-12-16"}, "2026-12-17").ok, false);
assert.equal(lifecycle(parse50, "2027-02-14").status, "current");
assert.equal(lifecycle(parse50, "2027-02-15").status, "shutdown");
assert.match(quote(parse50, {...pages, date: "2027-02-15"}, "2027-02-15").message, /endpoint is no longer available/);
const parseRequirements = {...base, budget: null, meter: "pages", required: ["ocr"], outputMedia: ["text"], workload: pages};
const imageParse = discovery(suite, {...parseRequirements, inputMedia: ["image"]}, pages.date);
assert.ok(imageParse.eligible.some(row => row.model.model_id === "parse-v5.0"));
const pdfParse = discovery(suite, {...parseRequirements, inputMedia: ["PDF"]}, pages.date);
assert.ok(!pdfParse.eligible.some(row => row.model.model_id === "parse-v5.0"));
const parse51 = suite.byId.get("parse-v5.1");
const parse51Workload = {...pages, dimension: "page"};
near(quote(parse51, parse51Workload, pages.date).total, 2);
assert.equal(quote(parse51, {...parse51Workload, date: "2026-12-15"}, pages.date).ok, false);
const parse51Requirements = {...parseRequirements, workload: parse51Workload};
assert.ok(discovery(suite, {...parse51Requirements, inputMedia: ["image"]}, pages.date)
  .eligible.some(row => row.model.model_id === "parse-v5.1"));
assert.ok(!discovery(suite, {...parse51Requirements, inputMedia: ["PDF"]}, pages.date)
  .eligible.some(row => row.model.model_id === "parse-v5.1"));
const live1 = suite.byId.get("gemini-live-1");
const liveWorkload = input({date: pages.date, input: 0, output: 0, dimension: "audio_output", units: 1000});
near(quote(live1, liveWorkload, pages.date).total, .012);
assert.equal(quote(live1, {...liveWorkload, dimension: "audio_minutes"}, pages.date).ok, false);
assert.equal(quote(suite.byId.get("gemini-live-duplex-1"), liveWorkload, pages.date).ok, false);
assert.equal(suite.byId.has("dreamina-seedance-2-6-261215"), false);
assert.equal(suite.byId.has("dreamina-seedance-2-6-flash-261215"), false);
near(promotedQuote("gemini-4-carbon").total, .006);
assert.equal(promotedQuote("gemini-4-carbon", {cached: 50}).ok, false);
near(promotedQuote("gemini-4-neon").total, .0045);
near(promotedQuote("gemini-4-hydrogen").total, .00225);
near(promotedQuote("claude-fable-5-2").total, .012);
assert.equal(promotedQuote("claude-fable-5-2", {cached: 511}).ok, false);
const rollout = discovery(suite, {...base, budget: null, workload: {...base.workload, date: checkedDay}}, checkedDay);
assert.ok(!rollout.eligible.some(row=>row.model.model_id==="claude-mythos-5-2"));
assert.ok(rollout.rows.find(row=>row.model.model_id==="claude-mythos-5-2").uncertain.some(s=>s.includes("approval")));
for (const [id,dimension,rate] of [
  ["gemini-4-live","audio_output",12], ["gemini-nano-banana-3","image_output",30],
  ["gemini-4-live-translate","audio_input",3.5], ["gemini-transcribe-1","text_output",7.5],
  ["gemini-transcribe-live-1","audio_input",2.5]
]) {
  assert.equal(promotedQuote(id).ok, false);
  near(promotedQuote(id, {dimension, units: 1000}).total, rate/1000);
}
console.log("PASS: approved models, observed cache writes, restricted access, measured media and historical routing.");
const novaEmbeddings = "amazon.nova-2-multimodal-embeddings-v1:0";
for (const [dimension, total] of [["audio_input", .14], ["video_input", .7],
  ["standard_image_input", .06], ["document_image_input", .6], ["text_input", .000135]]) {
  const part = {dimension, units: 1000};
  const priced = promotedQuote(novaEmbeddings, part);
  near(priced.total, total);
  assert.deepEqual(priced.endpoint, {scope: "In-Region", region: "us-east-1"});
  assert.equal(promotedQuote(novaEmbeddings, {...part, tier: "Batch"}).ok, false);
  assert.equal(promotedQuote(novaEmbeddings, {...part, region: "us-west-2"}).ok, false);
}
assert.equal(promotedQuote(novaEmbeddings).ok, false);
console.log("PASS: five in-region Standard embedding meters, native units and no inferred Batch or cross-region terms.");

const accessRestricted = ["claude-mythos-5-1", "gpt-5.6-cyber", "gpt-rosalind-research", "gemini-3.8-flash-cyber"];
for (const id of accessRestricted) {
  const model = suite.byId.get(id);
  const work = {...baseline(checkedDay), budget: null, providers: [model.provider]};
  const screened = discovery(suite, work, checkedDay);
  assert.ok(screened.rows.find(row => row.model.model_id === id).uncertain.some(reason => reason.includes("approval")));
  assert.ok(!screened.eligible.some(row => row.model.model_id === id));
  assert.equal(compare.pricing(model, compare.workload({input: 1000, cached: 0, output: 100, requests: 1}), checkedDay).available, false);
}
const restrictedSelection = {...baseline(checkedDay), workload: {...baseline(checkedDay).workload, modelId: "claude-mythos-5-1"}};
const restoredRestricted = fromShare(share(restrictedSelection));
const restrictedResult = compute(restoredRestricted, suite, checkedDay, artifacts,
  discovery(suite, restoredRestricted, checkedDay).eligible);
assert.equal(restrictedResult.ok, false);
assert.match(restrictedResult.error, /approval/);
assert.equal(restrictedResult.scenario.nodes[1].modelId, "claude-mythos-5-1");

const sonic = "amazon.nova-2-sonic-v1:0";
for (const [dimension, total] of [["audio_input", .003], ["audio_output", .012], ["text_input", .00033], ["text_output", .00275]]) {
  const measuredCharge = {dimension, units: 1000, scope: "In-Region", region: "us-east-1"};
  near(promotedQuote(sonic, measuredCharge).total, total);
  assert.equal(promotedQuote(sonic, {...measuredCharge, region: "us-west-2"}).ok, false);
  assert.equal(promotedQuote(sonic, {...measuredCharge, tier: "Batch"}).ok, false);
}
assert.equal(promotedQuote(sonic).ok, false);
assert.equal(promotedQuote("glm-5.4").ok, false);
assert.equal(lifecycle(suite.byId.get("qwen3-coder-next"), "2026-10-10").status, "shutdown");
const ultra = suite.byId.get("stable-image-ultra");
const oneImage = {dimension: "image", units: 1};
near(quote(ultra, input({...oneImage, date: "2026-12-14"}), checkedDay).total, .08);
const unconfirmed = quote(ultra, input({...oneImage, date: checkedDay}), checkedDay);
assert.equal(unconfirmed.ok, false);
assert.equal(unconfirmed.sourceUrl, "https://docs.stability.ai/pricing.md");
console.log("PASS: restricted access, retained shared selection, approved native units, retired endpoint and historical Ultra pricing.");
