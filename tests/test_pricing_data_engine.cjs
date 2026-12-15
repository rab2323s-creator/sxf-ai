"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs");
const {identityIndex,inventory,registryHints,buildReport}=require("../scripts/pricing_data_engine.cjs");
const load=p=>JSON.parse(fs.readFileSync(p,"utf8"));
const catalog=load("data/model-pricing.json"),registry=load("data/model-identity/registry.json"),queue=load("data/model-candidates/queue.json");
const now="2026-11-30T12:00:00.000Z",url="https://api.openai.com/v1/models";
const solId="gpt-5.6-sol";
const currentSol=catalog.models.find(model=>model.model_id===solId);
const promotion=load("data/model-history.json").events.find(event=>event.model_id===solId &&
  event.verified_at==="2026-11-10" && event.changes?.some(change=>change.field==="pricing"));
const historicalSol={...currentSol,pricing:promotion.changes.find(change=>change.field==="pricing").after,
 provenance:{...currentSol.provenance,verified_at:promotion.verified_at}};
const astra=catalog.models.find(m=>m.model_id==="gpt-6-astra");
const astraUpdate=load("data/model-history.json").events.find(e=>e.model_id===astra.model_id && e.verified_at==="2026-12-15");
const historicalAstra={...astra,pricing:astraUpdate.changes.find(c=>c.field==="pricing").before,
 provenance:{...astra.provenance,verified_at:"2026-11-10"}};
const historicalCatalog={...catalog,models:[...catalog.models.filter(model=>model.provenance.verified_at<=now.slice(0,10)),historicalSol,historicalAstra]};
const release=buildReport({catalog,registry,queue,now:catalog.source_verified+"T12:00:00.000Z"});
assert.equal(release.summary.canonical_models,catalog.models.length);
const index=identityIndex(registry);
for(const entry of registry.models){
 assert.equal(index.resolve(entry.provider,entry.canonical_model_id,entry.display_name).matched_model_id,entry.canonical_model_id);
 for(const alias of entry.aliases||[])assert.equal(index.resolve(entry.provider,alias,entry.display_name).matched_model_id,entry.canonical_model_id);
}
const before=JSON.stringify(catalog);
const observations=[
 ...inventory([{id:"gpt-6-astra"},{id:"sxf-test-new",display_name:"SXF test new"},{id:"sxf-test-ambiguous",display_name:"GPT-6 Astra"}],"OpenAI",url),
 ...registryHints({openai:{models:{"sxf-test-new":{name:"SXF test new"},"sxf-external-only":{name:"External only"}}},unmapped:{models:{id:{name:"Other host"}}}},"https://example.com/catalog")
];
const report=buildReport({catalog:historicalCatalog,registry,queue,observations,now,documents:{observations:{"https://example.com":{state:"changed",models:["gpt-6-astra"]}}},audit:{models:[{model_id:"gpt-6-astra",audit_status:"review_difference"}]}});
assert.equal(JSON.stringify(catalog),before);
assert.equal(report.summary.canonical_models,historicalCatalog.models.length);
assert.equal(report.summary.official_candidates,1);
assert.equal(report.summary.external_hints,1);
assert.equal(report.summary.unmapped_hosts,1);
assert.equal(report.candidate_queue.candidates[0].proposed_record,null);
assert.equal(report.candidate_queue.candidates[0].review.status,"pending");
assert.equal(report.candidate_queue.candidates[0].evidence[0].source_type,"official_api_reference");
assert.ok(report.discovery.some(r=>r.disposition==="identity_review"));
assert.ok(report.review.some(r=>r.model_id==="gpt-5.6-sol"&&r.reasons.some(x=>x.reason==="rate_expiring")));
assert.ok(report.review.some(r=>r.model_id==="gpt-6-astra"&&r.reasons.some(x=>x.reason==="external_price_difference")&&r.reasons.some(x=>x.reason==="document_changed")));
assert.equal(buildReport({catalog:historicalCatalog,registry,queue,observations,now}).candidate_queue.candidates[0].candidate_id,report.candidate_queue.candidates[0].candidate_id);
const after=buildReport({catalog:historicalCatalog,registry,queue,now:"2026-12-01T12:00:00.000Z"});
assert.ok(after.review.some(r=>r.model_id==="gpt-5.6-sol"&&r.reasons.some(x=>x.reason==="no_active_rate")));
const base=historicalAstra,entry=registry.models[0],big={...catalog,models:[]},ident={models:[]},input=[];
for(let i=0;i<10000;i++){const id="sxf-stress-"+i,name="SXF Stress "+i;big.models.push({...base,model_id:id,model:name});ident.models.push({...entry,canonical_model_id:id,display_name:name,provider_native_ids:[id],aliases:[],renamed_from:[]});input.push({provider:base.provider,id,name,kind:"official_api",host:base.provider,source:url});}
const result=buildReport({catalog:big,registry:ident,queue:{candidates:[]},observations:input,now});
assert.equal(result.summary.canonical_models,10000);assert.equal(result.summary.discovery_items,0);
console.log("PASS: exact identity, pending-only candidates, source uncertainty, expiry, immutable catalog and 10,000-model discovery");

// Public model-index excerpts, reduced to the link structure for offline tests.
// Known provider indexes can list historical versions. Never infer availability.
const {documentSources,documentHints}=require("../scripts/pricing_discovery_sources.cjs");
const za=documentSources.find(s=>s.provider==="Z.ai"),mi=documentSources.find(s=>s.provider==="Mistral AI");
const zaFixture=[
 "- [GLM-5.3-Flash/FlashX](https://docs.z.ai/guides/vlm/glm-5.3-flash.md)",
 "- [GLM-5.3](https://docs.z.ai/guides/llm/glm-5.3.md)",
 "- [GLM-5.2](https://docs.z.ai/guides/llm/glm-5.2.md)",
 "- [GLM-5.3](https://docs.z.ai/guides/llm/glm-5.3.md)",
 "- [Thinking Mode](https://docs.z.ai/guides/capabilities/thinking-mode.md)",
 "- [Other](https://example.com/guides/llm/glm-fake.md)"
].join("\n");
const miFixture=[
 "- [Models Overview](https://docs.mistral.ai/models.md)",
 "- [Z.ai GLM 5.3](https://docs.mistral.ai/models/zai-glm-5-3.md)",
 "- [DeepSeek V4.1 Flash 1017](https://docs.mistral.ai/models/deepseek-v4-flash-1017.md)",
 "- [Shieldstral 1.0](https://docs.mistral.ai/models/shieldstral-1-0.md)",
 "- [Mistral Medium 3.5](https://docs.mistral.ai/models/mistral-medium-3-5-26-04.md)",
 "- [Voxtral TTS](https://docs.mistral.ai/models/voxtral-tts-26-03.md)"
].join("\n");
const publicHints=[...documentHints(zaFixture,za),...documentHints(miFixture,mi)];
assert.deepEqual(publicHints.map(r=>r.id),["glm-5.3-flash","glm-5.3","glm-5.2","shieldstral-1-0","mistral-medium-3-5-26-04","voxtral-tts-26-03"]);
assert.throws(()=>documentHints("No model links",za),/no recognizable/);
assert.throws(()=>documentHints("No model links",mi),/no recognizable/);
const publicDiscovery=buildReport({catalog,registry,queue,observations:publicHints,now:catalog.source_verified+"T12:00:00.000Z"});
assert.equal(publicDiscovery.candidate_queue.candidates.length,0);
assert.ok(publicDiscovery.discovery.every(r=>r.provider_native_id===null));
assert.ok(publicDiscovery.discovery.every(r=>r.observations.every(o=>o.kind==="official_document")));
// Documentation slugs can differ from canonical IDs. Exact IDs are suppressed;
// normalized display-name matches stay identity-review leads, never candidates.
assert.ok(!publicDiscovery.discovery.some(r=>r.document_id_hint==="glm-5.3"));
const shield=publicDiscovery.discovery.find(r=>r.document_id_hint==="shieldstral-1-0");
assert.equal(shield?.disposition,"identity_review");
assert.deepEqual(shield.identity.possible_duplicates,["shieldstral-1.0"]);
console.log("PASS: verified public model index shapes, third-party exclusion, identity deduplication and review-only document hints");
assert.deepEqual(documentHints([
  "- [Mistral Medium 3.5](/llms/models/mistral-medium-3-5-26-04/llms.txt)",
  "- [Other vendor](/llms/models/deepseek-v4-pro/llms.txt)",
  "- [Untrusted](https://other.invalid/llms/models/mistral-false/llms.txt)"
].join("\n"),mi).map(row=>row.id),["mistral-medium-3-5-26-04"]);
