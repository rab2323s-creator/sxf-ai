#!/usr/bin/env node
"use strict";
// Official Standard pricing evidence; deliberately read-only. No model-level freshness or effective date inference.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const SOURCE="https://developers.openai.com/api/docs/pricing.md";
function parseStandard(text) {
  const title="### Standard pricing data";
  const lines=text.split(/\r?\n/), starts=lines.flatMap((l,i)=>l.trim()===title?[i]:[]);
  if(starts.length!==1)throw Error("Expected one Standard pricing section");
  const start=starts[0],end=lines.findIndex((l,i)=>i>start&&/^#{1,6}\s/.test(l.trim()));
  const boundary=lines[end]?.trim();
  if(!["### Batch pricing data","### Fast pricing data"].includes(boundary))throw Error("Unrecognized Standard section boundary");
  if(!lines.slice(Math.max(0,start-25),start).some(l=>l.trim()==="Prices per 1M tokens."))throw Error("Billing unit not confirmed");
  const short=["input","output","cached_input","cache_write","cache_write_12h"];
  const longHeader=["Model","Short context input","Short context output","Short context cached input","Short context 30m write","Short context 12h write","Long context input","Long context output","Long context cached input","Long context 30m write","Long context 12h write"];
  const simpleHeader=["Model","Input","Output","Cached input"];
  const rows=new Map();let columns=null;let separator=false;
  const standard=lines.slice(start+1,end);
  // The new page inserts a separate background-discount note before Fast.
  const note=standard.findIndex(l=>l.trim()==='<a id="background-completion-windows"></a>');
  if(note>=0){
    const tail=standard.splice(note+1).map(l=>l.trim()).filter(Boolean);
    standard.pop();
    if(boundary!=="### Fast pricing data" || tail.length!==2 || tail[1]!=="Fast" ||
       !tail[0].includes("[eligible background requests]") || tail[0].includes("|"))
      throw Error("Unexpected background pricing boundary");
  }
  for(const line of standard){
    const s=line.trim();if(!s.startsWith("|")){if(s&&s!==(boundary==="### Fast pricing data"?"Fast":"Batch"))throw Error("Unexpected content in Standard table");continue;}
    if(!s.endsWith("|"))throw Error("Malformed table row");
    const cells=s.slice(1,-1).split("|").map(x=>x.trim());
    if(cells[0]==="Model"){
      if(separator)throw Error("Missing separator");
      columns=JSON.stringify(cells)===JSON.stringify(longHeader)?[...short.map(x=>"short."+x),...short.map(x=>"long."+x)]:JSON.stringify(cells)===JSON.stringify(simpleHeader)?["short.input","short.output","short.cached_input"]:null;
      if(!columns)throw Error("Unsupported Standard header");separator=true;continue;
    }
    if(separator){if(cells.length!==columns.length+1||!cells.every(x=>/^:?-{3,}:?$/.test(x)))throw Error("Invalid table separator");separator=false;continue;}
    if(!columns||cells.length!==columns.length+1)throw Error("Malformed Standard row");
    const id=cells[0];
    if(!/^[a-z0-9][a-z0-9._-]*(?: \(<272K context length\))?$/.test(id))throw Error("Unrecognized model label");
    if(rows.has(id))throw Error("Duplicate model row: "+id);
    const rates={};
    for(let i=0;i<columns.length;i++){
      const value=cells[i+1];
      if(value==="-"){rates[columns[i]]=null;continue;}
      if(!/^\$\d+(?:\.\d+)?$/.test(value)||!Number.isFinite(Number(value.slice(1))))throw Error("Unrecognized USD rate");
      rates[columns[i]]=value.slice(1);
    }
    rows.set(id,rates);
  }
  if(separator||!rows.size)throw Error("Empty Standard table");
  // The provider moved the boundary from a footer into the Flagship models introduction.
  // An ambiguous or changed threshold must still block comparison.
  const legacy="Short context: ≤272K input tokens. Long context: >272K input tokens.";
  const intro="Use **Short** for up to 272,000 input tokens. Above that, use **Long** where available. For [GPT‑6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra), Long rates apply to the entire request.";
  const statements=lines.map(l=>l.trim()).filter(l=>l.startsWith("Short context:")||l.startsWith("Use **Short**"));
  const longRule=statements.length===1 && (statements[0]===legacy ||
    statements[0]===intro && lines.slice(Math.max(0,start-25),start).some(l=>l.trim()===intro));
  return {rows,longRule};
}
function compare(catalog,parsed,day) {
  if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day)throw Error("Invalid UTC date");
  const results=[];
  for(const m of catalog.models.filter(m=>m.provider==="OpenAI")){
    const result={model_id:m.model_id,status:"unsupported",fields:[],additional_published_fields:[]};
    results.push(result);
    if(m.pricing_status!=="official-paid"||m.pricing_basis?.meter!=="tokens"||m.pricing_basis.quantity!==1000000||m.pricing_basis.display_unit!=="per 1 million tokens"||m.pricing?.variable||m.lifecycle?.status==="deprecated")continue;
    if(![SOURCE,"https://developers.openai.com/api/docs/pricing", "https://developers.openai.com/api/docs/models/"+m.model_id].includes(m.provenance?.evidence?.pricing)){result.status="source_mismatch";continue;}
    const snapshot=m.pricing?.tiered;
    const bands=snapshot?.scopes?.find(s=>s.scope==="Global")?.tiers;
    if(snapshot && (snapshot.verified_at>day || snapshot.source_url!==SOURCE || bands?.length!==2 ||
       bands[0].min_input_tokens!==1 || bands[0].max_input_tokens!==272000 ||
       bands[1].min_input_tokens!==272001 || bands[1].max_input_tokens!==null))continue;
    const active=snapshot?[bands[0]]:(m.pricing?.standard||[]).filter(p=>p.start<=day&&(!p.end||day<=p.end));
    if(active.length!==1){result.status="no_unique_active_period";continue;}
    const row=parsed.rows.get(m.model_id);
    if(!row){result.status="exact_row_missing";continue;}
    if(m.rate_reviews?.some(r=>r.observed_at<=day)){result.status="existing_rate_review";continue;}
    const latest=m.pricing.standard_observations?.at(-1);
    const p={...(latest&&latest.observed_at<=day?latest.rates:active[0])},fields={};
    if(day<m.pricing.cache_write_12h_observed_at)delete p.cache_write_12h;
    const keys=["input","output","cached_input","cache_write","cache_write_5m","cache_write_1h","cache_write_12h"];
    for(const k of keys)if(Object.hasOwn(p,k))fields["short."+k]=p[k];
    if(!Object.hasOwn(p,"input")||!Object.hasOwn(p,"output")){result.status="unsupported";continue;}
    const lr=m.pricing.long_context;
    if(snapshot){
      if(!parsed.longRule){result.status="context_policy_unconfirmed";continue;}
      for(const k of keys)if(Object.hasOwn(bands[1],k))fields["long."+k]=bands[1][k];
    }else if(Object.keys(row).some(k=>k.startsWith("long."))){
      if(!parsed.longRule||!lr||lr.threshold_input_tokens!==272000||lr.condition!=="total input tokens greater than 272000"||lr.applies_to_entire_request!==true){result.status="context_policy_unconfirmed";continue;}
      for(const k of keys)if(Object.hasOwn(p,k)){
        if(typeof lr.multipliers?.[k]!=="number"){result.status="context_policy_unconfirmed";break;}
        fields["long."+k]=p[k]*lr.multipliers[k];
      }
      if(result.status==="context_policy_unconfirmed")continue;
    }else if(lr){result.status="context_policy_unconfirmed";continue;}
    for(const [k,amount] of Object.entries(fields)){
      const observed=row[k]??null;
      const match=typeof amount==="number"&&Number.isFinite(amount)&&amount>=0&&observed!==null&&Math.abs(Number(observed)-amount)<=1e-12;
      result.fields.push({dimension:k,catalog_amount:amount,observed_usd:observed,status:observed===null?"unconfirmed":match?"match":"difference"});
    }
    result.additional_published_fields=Object.entries(row).filter(([k,v])=>v!==null&&!Object.hasOwn(fields,k)).map(([dimension,observed_usd])=>({dimension,observed_usd}));
    result.status=result.fields.every(f=>f.status==="match")?"stored_values_match":"review_required";
  }
  return results;
}
async function retrieve(){
 const response=await fetch(SOURCE,{redirect:"error",headers:{Accept:"text/markdown,text/plain","User-Agent":"SXF-Price-Verification/1.0"},signal:AbortSignal.timeout(25000)});
 if(!response.ok||!/(text\/(markdown|plain)|application\/octet-stream)/i.test(response.headers.get("content-type")||""))throw Error("Unexpected official source response");
 const reader=response.body.getReader(),chunks=[];let size=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>2*1024*1024)throw Error("Source too large");chunks.push(value);}}finally{await reader.cancel().catch(()=>{});}
 return Buffer.concat(chunks).toString("utf8");
}
async function main(){
 const output=process.argv[2];if(!output)throw Error("Usage: node scripts/verify_official_openai_prices.cjs OUTPUT");
 const catalog=JSON.parse(fs.readFileSync(path.join(__dirname,"../data/model-pricing.json"),"utf8"));
 const now=new Date().toISOString();let report={schema_version:"1.0",provider:"OpenAI",source:SOURCE,observed_at:now,scope:"Standard USD per million text tokens; observed numeric values only",publication:"evidence_only",state:"unavailable",models:[]};
 try{const body=await retrieve();const models=compare(catalog,parseStandard(body),now.slice(0,10));report={...report,state:"available",source_sha256:crypto.createHash("sha256").update(body).digest("hex"),models};}catch(e){report.error=String(e.message).slice(0,300);}
 report.summary={};for(const row of report.models)report.summary[row.status]=(report.summary[row.status]||0)+1;
 fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,JSON.stringify(report,null,2)+"\n");
 console.log(JSON.stringify({state:report.state,summary:report.summary}));if(report.state!=="available")console.log("::warning::Official rate evidence unavailable; no verification inferred.");
}
module.exports={parseStandard,compare};if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1;});
