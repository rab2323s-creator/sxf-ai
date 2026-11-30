"use strict";
// SXF discovery and review planner. No network, filesystem or publication side effects.
const providerNames=Object.freeze({
  openai:"OpenAI",anthropic:"Anthropic",google:"Google",xai:"xAI",
  deepseek:"DeepSeek",mistral:"Mistral AI",cohere:"Cohere",
  "alibaba":"Alibaba Cloud","moonshotai":"Moonshot AI","zai":"Z.ai",minimax:"MiniMax"
});
const {reviewInterval,reviewDue}=require("../assets/pricing-policy.js");
const key=(provider,id)=>JSON.stringify([provider,id]);
const normal=value=>Array.from((value||"").toLowerCase()).filter(c=>/[\p{L}\p{N}]/u.test(c)).join("");
const validId=value=>typeof value==="string"&&value.trim()===value&&value.length>0&&value.length<=512&&!/[\u0000-\u001f\u007f]/.test(value);
const validUrl=value=>typeof value==="string"&&/^https:\/\/[^/?#\s]+(?:[/?#]|$)/.test(value);
const dateOnly=value=>typeof value==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value))&&new Date(value).toISOString().slice(0,10)===value;
const digestKey=(provider,id)=>"cand_discovery_"+Array.from(key(provider,id)).map(c=>c.codePointAt(0).toString(16).padStart(6,"0")).join("");
function identityIndex(registry){
  const exact=new Map(),names=new Map();
  for(const entry of registry.models||[]){
    const cid=entry.canonical_model_id,p=entry.provider;
    for(const [status,tokens] of [["exact",[cid,...(entry.provider_native_ids||[])]],["alias",entry.aliases||[]],["renamed",entry.renamed_from||[]]]){
      for(const token of tokens){
        const k=key(p,token),old=exact.get(k);
        if(old&&old.matched_model_id!==cid)throw Error("Conflicting provider identity: "+k);
        exact.set(k,{status,matched_model_id:cid,confidence:"high",possible_duplicates:[]});
      }
    }
    const n=normal(entry.display_name);
    if(n){const k=key(p,n);if(!names.has(k))names.set(k,new Set());names.get(k).add(cid);}
  }
  return {resolve(p,id,name){
    const matched=exact.get(key(p,id));
    if(matched)return matched;
    const matches=[...(names.get(key(p,normal(name)))||[])].sort();
    return {status:matches.length===1?"possible_duplicate":matches.length>1?"ambiguous":"new",
      matched_model_id:null,confidence:matches.length===1?"medium":matches.length>1?"low":"high",possible_duplicates:matches};
  }};
}
function inventory(payload,provider,source){
  if(!Array.isArray(payload))throw Error("Inventory must be an array");
  const rows=[];
  for(const item of payload){
    const id=item?.id,name=item?.display_name||item?.displayName||id;
    if(!validId(id)||!validId(name))continue;
    rows.push({provider,id,name,source,kind:"official_api",host:provider});
  }
  return rows;
}
function registryHints(payload,source){
  if(!payload||typeof payload!=="object"||Array.isArray(payload))throw Error("Unsupported discovery feed");
  const rows=[];
  for(const [host,entry] of Object.entries(payload)){
    if(!validId(host)||!entry||!entry.models||typeof entry.models!=="object"||Array.isArray(entry.models))continue;
    const provider=Object.hasOwn(providerNames,host)?providerNames[host]:null;
    for(const [id,m] of Object.entries(entry.models)){
      if(!validId(id)||!m||typeof m!=="object")continue;
      const name=validId(m.name)?m.name:id;
      rows.push({provider,id,name,source,kind:"external_hint",host});
    }
  }
  if(!rows.length)throw Error("Discovery feed returned no readable model identities");
  return rows;
}
function buildReport({catalog,registry,queue,observations=[],documents={},audit={},sources=[],now}){
  if(!dateOnly(now?.slice(0,10)))throw Error("Explicit UTC date required");
  const today=now.slice(0,10),anchor=Date.parse(today),index=identityIndex(registry);
  const known=new Map(catalog.models.map(m=>[m.model_id,m]));
  if(known.size!==catalog.models.length)throw Error("Duplicate canonical model ID");
  const existing=new Map();
  for(const c of queue.candidates||[]){
    if(c.observed_identity?.provider_native_id)existing.set(key(c.provider,c.observed_identity.provider_native_id),c);
  }
  const tasks=new Map(),grouped=new Map(),unknownHosts=new Map(),pending=[];
  const task=(model,reason,detail)=>{
    if(!model)return;
    const id=model.model_id;
    if(!tasks.has(id))tasks.set(id,{model_id:id,provider:model.provider,verified_at:model.provenance.verified_at,
      official_pricing_url:model.provenance.evidence.pricing,reasons:[]});
    const reasons=tasks.get(id).reasons;
    if(!reasons.some(r=>r.reason===reason&&r.detail===detail))reasons.push({reason,detail});
  };
  for(const m of catalog.models){
    const checked=m.provenance.verified_at,life=m.lifecycle.status,interval=reviewInterval(m);
    if(!dateOnly(checked)||!interval||checked>today)throw Error("Invalid provenance: "+m.model_id);
    const age=(anchor-Date.parse(checked))/86400000;
    if(reviewDue(m,today))task(m,"review_due",String(age)+" days since verification");
    const periods=m.pricing?.standard||[];
    const active=periods.filter(p=>p.start<=today&&(!p.end||p.end>=today));
    if(active.length>1)throw Error("Overlapping active rate: "+m.model_id);
    if(m.pricing_status==="official-paid"&&periods.length&&!active.length&&life!=="deprecated")
      task(m,"no_active_rate","No documented Standard rate covers "+today);
    if(life!=="deprecated")for(const p of active){
      if(p.end&&(Date.parse(p.end)-anchor)/86400000<=7)task(m,"rate_expiring",p.end);
    }
    if(life!=="deprecated")for(const [name,tier] of Object.entries(m.service_tiers||{})){
      const observed=tier.observed_at;
      if(reviewDue({...m,provenance:{...m.provenance,verified_at:observed}},today))
        task(m,"service_tier_review_due",name+" · "+observed);
      if(tier.valid_through && today>tier.valid_through && (!tier.scheduled || today<tier.scheduled.start))
        task(m,"service_tier_expired",name+" · "+tier.valid_through);
      else if(tier.valid_through && today<=tier.valid_through && Date.parse(tier.valid_through)-anchor<=7*86400000)
        task(m,"service_tier_expiring",name+" · "+tier.valid_through);
    }
  }
  for(const [url,doc] of Object.entries(documents.observations||{})){
    for(const id of doc.models||[]){
      if(doc.state==="unavailable")task(known.get(id),"document_unavailable",url);
      if(doc.state==="changed"||doc.pending_change)task(known.get(id),"document_changed",url);
    }
  }
  for(const row of audit.models||[]){
    if(row.audit_status==="review_difference")task(known.get(row.model_id),"external_price_difference","Not equivalent to a direct-provider rate; investigate only");
  }
  for(const o of observations){
    if(!validId(o.id)||!validId(o.name)||!validUrl(o.source)||!["official_api","official_document","external_hint"].includes(o.kind))continue;
    if(!o.provider){
      if(o.kind!=="external_hint")continue;
      if(!unknownHosts.has(o.host))unknownHosts.set(o.host,new Set());
      unknownHosts.get(o.host).add(o.id);continue;
    }
    const k=key(o.provider,o.id);
    if(!grouped.has(k))grouped.set(k,[]);
    const rows=grouped.get(k);
    if(!rows.some(r=>r.kind===o.kind&&r.source===o.source))rows.push(o);
  }
  const discovery=[];
  for(const [k,rows] of grouped){
    const official=rows.filter(o=>o.kind==="official_api");
    const document=rows.find(o=>o.kind==="official_document");
    const first=official[0]||document||rows[0];
    const resolved=index.resolve(first.provider,first.id,first.name);
    if(resolved.matched_model_id)continue;
    const prior=existing.get(k);
    const disposition=prior?"already_in_review_queue":resolved.status!=="new"?"identity_review":
      official.length?"official_candidate":document?"official_document_only":"external_hint_only";
    discovery.push({provider:first.provider,provider_native_id:first.kind==="official_document"?null:first.id,
      ...(document&&{document_id_hint:document.id}),display_name:first.name,
      identity:resolved,disposition,existing_candidate_id:prior?.candidate_id||null,
      observations:rows.map(o=>({kind:o.kind,source:o.source,host:o.host}))});
    if(disposition==="official_candidate"){
      pending.push({candidate_id:digestKey(first.provider,first.id),detected_at:now,provider:first.provider,canonical_model_id:null,
        change_type:"new_model",observed_identity:{provider_native_id:first.id,display_name:first.name},
        identity_resolution:resolved,proposed_record:null,diff:{model_id:{before:null,after:first.id}},
        evidence:official.map(o=>({url:o.source,source_type:"official_api_reference",retrieved_at:now})),
        validation:{status:"pending",errors:[],warnings:["API inventory establishes an observed identity only. Pricing, lifecycle, access and specifications require field-level verification."]},
        review:{status:"pending",reviewed_by:null,reviewed_at:null}});
    }
  }
  const sortId=row=>row.model_id||row.provider_native_id||row.document_id_hint||row.observed_identity?.provider_native_id;
  const cmp=(a,b)=>a.provider.localeCompare(b.provider)||sortId(a).localeCompare(sortId(b));
  const review=[...tasks.values()].sort(cmp);
  discovery.sort(cmp);pending.sort(cmp);
  return {schema_version:"1.0",observed_at:now,catalog_verified_at:catalog.source_verified,publication:"review_only",
    sources,summary:{canonical_models:known.size,canonical_providers:new Set(catalog.models.map(m=>m.provider)).size,
      review_models:review.length,discovery_items:discovery.length,official_candidates:pending.length,
      official_document_hints:discovery.filter(x=>x.disposition==="official_document_only").length,
      external_hints:discovery.filter(x=>x.disposition==="external_hint_only").length,unmapped_hosts:unknownHosts.size},
    review,discovery,unmapped_hosts:[...unknownHosts].map(([host,ids])=>({host,observed_model_count:ids.size})).sort((a,b)=>a.host.localeCompare(b.host)),
    candidate_queue:{schema_version:"1.0",policy:"Unapproved official inventory observations; never automatically publish.",candidates:pending}};
}
module.exports={identityIndex,inventory,registryHints,buildReport};
