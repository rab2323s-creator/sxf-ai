#!/usr/bin/env node
"use strict";
// Read-only evidence. No canonical updates or verification-date changes.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const sources={"Anthropic":"https://platform.claude.com/docs/en/about-claude/pricing.md","Google":"https://aistudio.google.com/docs/pricing.md"};
const claude={"claude-fable-5-1":"Claude Fable 5.1","claude-opus-5-5":"Claude Opus 5.5","claude-sonnet-5":"Claude Sonnet 5","claude-sonnet-5-5":"Claude Sonnet 5.5","claude-haiku-4-5-20251001":"Claude Haiku 4.5"};
const googleIds=["gemini-3.5-flash-lite","gemini-embedding-001","gemini-embedding-2","gemini-3.8-flash","gemini-3.7-flash","gemini-3.6-flash"];
function parseClaude(body){
 const lines=body.split(/\r?\n/).map(x=>x.trim()),start=lines.indexOf("## Model pricing"),end=lines.indexOf("## Cloud platform pricing");
 if(start<0||end<=start||lines.filter(x=>x==="## Model pricing").length!==1||!lines.some(x=>x.includes("All prices are in USD.")))throw Error("Claude section or currency unconfirmed");
 const section=lines.slice(start,end),header="| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |",idx=section.indexOf(header);
 if(idx<0||section.filter(x=>x===header).length!==1||!section.some(x=>x.includes("**MTok:** Million tokens.")))throw Error("Claude table units unconfirmed");
 const sep=section[idx+1];if(!/^\|\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*){5}\|$/.test(sep))throw Error("Claude separator invalid");
 const rows=new Map(),notes=section.filter(x=>x.startsWith("*<sup>"));
 for(const line of section.slice(idx+2)){
  if(!line.startsWith("|"))break;
  const cells=line.slice(1,-1).split("|").map(x=>x.trim());if(cells.length!==6||!line.endsWith("|"))throw Error("Claude row invalid");
  if(!Object.values(claude).includes(cells[0]))continue;
  if(rows.has(cells[0]))throw Error("Duplicate Claude row");
  const values={};
  ["input","cache_write_5m","cache_write_1h","cached_input","output"].forEach((k,i)=>{
   const m=cells[i+1].match(/^\$(\d+(?:\.\d+)?) \/ MTok(?:<sup>([123])<\/sup>)?$/);
   if(!m)throw Error("Claude rate invalid");
   if(m[2]){
    const note=notes.filter(x=>x.startsWith("*<sup>"+m[2]+" "));
    if(note.length!==1||!note[0].includes(cells[0]))throw Error("Unknown Claude footnote");
    if(m[2]==="1"||m[2]==="2"){
     if(k!=="cached_input"||!note[0].includes(m[2]==="1"?"0.025x":"0.05x"))throw Error("Cache footnote unconfirmed");
     const mult=m[2]==="1"?0.025:0.05;if(Math.abs(Number(m[1])-Number(values.input)*mult)>1e-12)throw Error("Cache footnote disagreement");
    }else if(!["input","output"].includes(k)||!note[0].includes("is now the standard price")||!note[0].includes("will not occur"))throw Error("Scheduled footnote unconfirmed");
   }
   values[k]=m[1];
  });
  rows.set(cells[0],values);
 }
 if(!rows.size)throw Error("No recognized Claude model rows");
 return rows;
}
function googleDate(s){
 const m=s.match(/^(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})$/);
 if(!m)throw Error("Unsupported date");
 const d=new Date(m[0]+" 00:00:00 UTC");if(!Number.isFinite(d.getTime())||d.getUTCDate()!==Number(m[2]))throw Error("Invalid date");
 return d.toISOString().slice(0,10);
}
function googleAmount(raw,key,day,transitions){
 const lines=raw.split("\n").map(x=>x.trim().replace(/\\$/,"").trim()).filter(Boolean);
 const base=key==="cached_input"?lines.filter(x=>!/^\$\d+(?:\.\d+)? \/ 1,000,000 tokens per hour \(storage price\)(?:(?: through| starting) [A-Za-z]+ \d{1,2}, \d{4}\.)?$/.test(x)):lines;
 const re=/^\$(\d+(?:\.\d+)?)(?: \(text \/ image \/ video \/ audio\))?$/;
 if(base.length===1){const m=base[0].match(re);if(m)return m[1];}
 if(base.length!==2)return null;
 const a=base[0].match(/^\$(\d+(?:\.\d+)?)(?: \(text \/ image \/ video \/ audio\))? through (.+)\.$/),b=base[1].match(/^\$(\d+(?:\.\d+)?)(?: \(text \/ image \/ video \/ audio\))? starting (.+)\.$/);
 if(!a||!b)return null;
 const end=googleDate(a[2]),start=googleDate(b[2]);
 if(Date.parse(start)-Date.parse(end)!==86400000)return null;
 if(day>=start && transitions)transitions[key]={effective_from:start, previous_usd:a[1], observed_usd:b[1]};
 return day<=end?a[1]:b[1];
}
// Current AI Studio Markdown embeds a single HTML table under each tier.
// Feed only an exact Standard table into the same unit/date checks as the legacy markup.
function googleStandardTable(section){
 const tables=[...section.matchAll(/^Standard\s*<table>([\s\S]*?)<\/table>/gm)];
 if(tables.length!==1)return null;
 const rows=[];
 for(const [,row] of tables[0][1].matchAll(/<tr>([\s\S]*?)<\/tr>/g)){
  const cells=[...row.matchAll(/<(th|td)>([\s\S]*?)<\/\1>/g)].map(m=>m[2].trim());
  if(cells.length!==3||cells.some(cell=>/^\s*(?:---|\* )/m.test(cell)))return null;
  rows.push(cells.map(cell=>"* "+cell).join("\n"));
 }
 return rows.join("\n---\n");
}
function parseGoogle(body,day,transitions=new Map()){
 const sections=body.split(/^## /m).slice(1),out=new Map(),seen=new Set();
 if(!body.includes("# Gemini Developer API pricing"))throw Error("Google document title unconfirmed");
 for(const section of sections){
  const first=section.split("\n")[0];
  const pre=section.split(/\{% tab title="Standard" %\}|^(?:### )?Standard\s*$/m)[0];
  const explicit=[...new Set([...pre.matchAll(/`([a-z0-9][a-z0-9.-]*)`/g)].map(m=>m[1]).filter(x=>googleIds.includes(x)))];
  if(explicit.length!==1)continue;
  const id=explicit[0];
  const anchor=id==="gemini-embedding-001"?"gemini-embedding":id;
  if(!first.includes('{% id="'+anchor+'" %}')&&!first.endsWith("{#"+anchor+"}"))continue;
  if(seen.has(id))throw Error("Duplicate Gemini section");seen.add(id);
  const tabs=[...section.matchAll(/\{% tab title="Standard" %\}([\s\S]*?)\{% \/tab %\}/g)];
  const tables=tabs.length===1?[...tabs[0][1].matchAll(/\{% table %\}([\s\S]*?)\{% \/table %\}/g)]:[];
  const table=tabs.length===0?googleStandardTable(section):tables.length===1?tables[0][1]:null;
  if(!table)continue;
  const chunks=table.trim().split(/^\s*---\s*$/m).map(x=>x.trim());
  if(chunks[0].split(/\n/).map(x=>x.trim()).filter(Boolean).join("\n")!=="* Feature\n* Free Tier\n* Paid Tier, per 1M tokens in USD")continue;
  const keys={"Input price":"input","Text input price":"input","Output price (including thinking tokens)":"output","Context caching price":"cached_input"};
  const rates={},dated={};let ambiguous=false;
  for(const chunk of chunks.slice(1)){
   const cells=chunk.split(/^\s*\* /m).slice(1).map(x=>x.trim());
   if(!Object.hasOwn(keys,cells[0]))continue;
   const key=keys[cells[0]];
   if(cells.length!==3||Object.hasOwn(rates,key)){ambiguous=true;break;}
   if(cells[0]==="Text input price"&&id!=="gemini-embedding-2"){ambiguous=true;break;}
   rates[key]=googleAmount(cells[2],key,day,dated);
  }
  if(!ambiguous&&Object.keys(rates).length){out.set(id,rates);transitions.set(id,dated);}
 }
 return out;
}
function compare(catalog,provider,rows,day,transitions=new Map()){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day)throw Error("Invalid UTC date");
 return catalog.models.filter(m=>m.provider===provider).map(m=>{
  const result={model_id:m.model_id,status:"unsupported",fields:[]};
  const key=provider==="Anthropic"?claude[m.model_id]:googleIds.includes(m.model_id)?m.model_id:null;
  if(!key||m.pricing_status!=="official-paid"||m.pricing_basis?.meter!=="tokens"||m.pricing_basis.quantity!==1000000||m.pricing?.tiered||m.pricing?.variable||m.pricing?.long_context||m.lifecycle?.status==="deprecated")return result;
  const expectedSource=provider==="Anthropic"?"https://platform.claude.com/docs/en/about-claude/pricing":"https://ai.google.dev/gemini-api/docs/pricing";
  if(m.provenance?.evidence?.pricing!==expectedSource)return {...result,status:"source_mismatch"};
  if(m.pricing_basis.display_unit!=="per 1 million tokens"&&!(provider==="Google"&&m.model_id==="gemini-embedding-2"&&m.pricing_basis.display_unit==="per 1 million TEXT input tokens (other media separate)"))return result;
  if(m.rate_reviews?.some(r=>r.observed_at<=day))return {...result,status:"existing_rate_review"};
  const active=(m.pricing?.standard||[]).filter(p=>p.start<=day&&(!p.end||day<=p.end));
  if(active.length!==1)return {...result,status:"no_unique_active_period"};
  const row=rows.get(key);if(!row)return {...result,status:"exact_row_missing_or_unrecognized"};
  const latest=m.pricing.standard_observations?.at(-1);
  const p=latest&&latest.observed_at<=day?latest.rates:active[0],fields=Object.keys(p).filter(k=>!["start","end"].includes(k));
  if(!fields.includes("input")||(!m.model_id.startsWith("gemini-embedding")&&!fields.includes("output"))||fields.some(k=>!["input","output","cached_input","cache_write_5m","cache_write_1h"].includes(k)))return result;
  for(const k of fields){
   const value=row[k]??null,amount=p[k];
   const status=value===null?"unconfirmed":typeof amount==="number"&&Number.isFinite(amount)&&amount>=0&&Math.abs(Number(value)-amount)<=1e-12?"match":"difference";
   result.fields.push({dimension:k,catalog_amount:amount,observed_usd:value,status});
   const dated=transitions.get(m.model_id)?.[k];
   if(provider==="Google"&&dated&&status==="difference")result.fields.at(-1).documented_transition=dated;
  }
  result.additional_published_fields=Object.entries(row).filter(([k,v])=>v!==null&&!fields.includes(k)).map(([dimension,observed_usd])=>({dimension,observed_usd}));
  result.status=result.fields.every(f=>f.status==="match")?"stored_values_match":"review_required";
  return result;
 });
}
async function retrieve(url){const res=await fetch(url,{redirect:"error",headers:{Accept:"text/markdown,text/plain","User-Agent":"SXF-Price-Verification/1.0"},signal:AbortSignal.timeout(25000)});if(!res.ok||!/(text\/(markdown|plain)|application\/octet-stream)/i.test(res.headers.get("content-type")||""))throw Error("Unexpected source response");const rd=res.body.getReader(),chunks=[];let size=0;try{for(;;){const {done,value}=await rd.read();if(done)break;size+=value.length;if(size>4*1024*1024)throw Error("Source too large");chunks.push(value);}}finally{await rd.cancel().catch(()=>{});}return Buffer.concat(chunks).toString("utf8");}
async function main(){const output=process.argv[2];if(!output)throw Error("Output required");const catalog=JSON.parse(fs.readFileSync(path.join(__dirname,"../data/model-pricing.json"),"utf8")),now=new Date().toISOString(),day=now.slice(0,10);const reports=await Promise.all(Object.entries(sources).map(async ([provider,source])=>{let report={provider,source,state:"unavailable",observed_at:now,scope:"Selected Standard USD token charges only",publication:"evidence_only",models:[],summary:{}};try{const transitions=new Map(),body=await retrieve(source),rows=provider==="Anthropic"?parseClaude(body):parseGoogle(body,day,transitions);if(!rows.size)throw Error("No recognized price rows");report.models=compare(catalog,provider,rows,day,transitions);report.source_sha256=crypto.createHash("sha256").update(body).digest("hex");report.state="available";for(const row of report.models)report.summary[row.status]=(report.summary[row.status]||0)+1;}catch(e){report.error=String(e.message).slice(0,300);}console.log(JSON.stringify({provider,state:report.state,summary:report.summary,error:report.error}));return report;}));fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,JSON.stringify({schema_version:"1.0",observed_at:now,reports},null,2)+"\n");}
module.exports={parseClaude,parseGoogle,compare};if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1;});
