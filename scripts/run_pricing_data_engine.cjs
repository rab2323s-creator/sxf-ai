#!/usr/bin/env node
"use strict";
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const {inventory,registryHints,buildReport}=require("./pricing_data_engine.cjs");
const {documentSources,documentHints}=require("./pricing_discovery_sources.cjs");
const ROOT=path.resolve(__dirname,"..");
const read=file=>JSON.parse(fs.readFileSync(file,"utf8"));
const optional=file=>file&&fs.existsSync(file)?read(file):{};
const MAX=24*1024*1024,MAX_PAGES=20;
const registryURL="https://models.dev/api.json?type=all";
const endpoints=[
 {provider:"OpenAI",url:"https://api.openai.com/v1/models",env:"OPENAI_API_KEY",auth:key=>({Authorization:"Bearer "+key})},
 {provider:"Anthropic",url:"https://api.anthropic.com/v1/models?limit=100",env:"ANTHROPIC_API_KEY",auth:key=>({"x-api-key":key,"anthropic-version":"2023-06-01"}),pagination:"anthropic"},
 {provider:"Google",url:"https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",env:"GEMINI_API_KEY",auth:key=>({"x-goog-api-key":key}),pagination:"google"},
 {provider:"Mistral AI",url:"https://api.mistral.ai/v1/models",env:"MISTRAL_API_KEY",auth:key=>({Authorization:"Bearer "+key})}
];
async function fetchBody(url,accept,headers={}){
  const response=await fetch(url,{headers:{Accept:accept,"User-Agent":"SXF-Data-Engine/2.0",...headers},redirect:"error",signal:AbortSignal.timeout(25000)});
  if(!response.ok)throw Error("HTTP "+response.status);
  const reader=response.body.getReader(),chunks=[];let size=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>MAX)throw Error("Response size limit");chunks.push(value);}}
  finally{await reader.cancel().catch(()=>{});}
  return Buffer.concat(chunks).toString("utf8");
}
const fetchJSON=async (url,headers)=>JSON.parse(await fetchBody(url,"application/json",headers));
async function official(endpoint,secret){
  let next=new URL(endpoint.url),rows=[],seen=new Set();
  for(let page=0;page<MAX_PAGES;page++){
    if(seen.has(next.href))throw Error("Repeated inventory cursor");
    seen.add(next.href);
    const payload=await fetchJSON(next.href,endpoint.auth(secret));
    const list=endpoint.pagination==="google"?payload.models:payload.data;
    if(!Array.isArray(list))throw Error("Invalid inventory response");
    rows.push(...inventory(endpoint.pagination==="google"?list.map(m=>({...m,id:typeof m.name==="string"?m.name.replace(/^models\//,""):null,name:undefined})):list,endpoint.provider,endpoint.url.split("?")[0]));
    let cursor=null;
    if(endpoint.pagination==="anthropic"&&payload.has_more){if(!payload.last_id)throw Error("Missing cursor");cursor=payload.last_id;}
    if(endpoint.pagination==="google")cursor=payload.nextPageToken||null;
    if(!cursor)return rows;
    next=new URL(endpoint.url);next.searchParams.set(endpoint.pagination==="google"?"pageToken":"after_id",cursor);
  }
  throw Error("Inventory page limit");
}
function save(file,obj){
  fs.mkdirSync(path.dirname(file),{recursive:true});
  const tmp=file+".tmp";fs.writeFileSync(tmp,JSON.stringify(obj,null,2)+"\n");fs.renameSync(tmp,file);
}
async function main(){
  const output=process.argv[2];if(!output)throw Error("Usage: node scripts/run_pricing_data_engine.cjs OUTPUT [DOCUMENT_REPORT] [AUDIT_REPORT]");
  const observations=[],sources=[];
  const results=await Promise.all([
    (async()=>{try{return {source:registryURL,kind:"external_hint",state:"available",rows:registryHints(await fetchJSON(registryURL),registryURL)};}catch(e){return {source:registryURL,kind:"external_hint",state:"unavailable",error:e.message,rows:[]};}})(),
    ...documentSources.map(async config=>{
      const base={source:config.url,provider:config.provider,kind:"official_document"};
      try{
        const markdown=await fetchBody(config.url,"text/markdown,text/plain");
        return {...base,state:"available",rows:documentHints(markdown,config)};
      }catch(e){return {...base,state:"unavailable",error:e.message,rows:[]};}
    }),
    ...endpoints.map(async ep=>{const secret=process.env[ep.env];const base={source:ep.url.split("?")[0],provider:ep.provider,kind:"official_api"};
      if(!secret)return {...base,state:"not_configured",rows:[]};
      try{return {...base,state:"available",rows:await official(ep,secret)};}catch(e){return {...base,state:"unavailable",error:e.message,rows:[]};}
    })
  ]);
  for(const {rows,...status} of results){observations.push(...rows);sources.push({...status,observed_count:rows.length});}
  const files=["data/model-pricing.json","data/model-identity/registry.json","data/model-candidates/queue.json"].map(p=>path.join(ROOT,p));
  const [catalog,registry,queue]=files.map(read);
  const report=buildReport({catalog,registry,queue,observations,documents:optional(process.argv[3]),audit:optional(process.argv[4]),sources,now:new Date().toISOString()});
  report.catalog_sha256=crypto.createHash("sha256").update(fs.readFileSync(files[0])).digest("hex");
  save(output,report);save(path.join(path.dirname(output),"pending-candidates.json"),report.candidate_queue);
  process.stdout.write(JSON.stringify(report.summary)+"\n");
  if(sources.some(s=>s.state==="unavailable"))process.stdout.write("::warning::One or more discovery endpoints unavailable; no canonical changes made.\n");
}
main().catch(e=>{process.stderr.write("Data engine failed: "+e.message+"\n");process.exitCode=1;});
