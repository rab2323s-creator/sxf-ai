// SXF secondary analysis, 2026-12-05. No model inference.
// Source data: https://raw.githubusercontent.com/Telecommunication-Telemedia-Assessment/ai_upscaling/bce62eb9560024729d1617c73ad46d5f839291a0/evaluation/mos.csv
// Academic authors: Steve Göring, Rasmus Merten, Alexander Raake (IEEE ISM 2024).
// LPIPS aggregates: https://github.com/bradhinkel/SD_image_upscaler/blob/ff406a56439a6d661d38646c723440c8b4cf048a/README.md
import {readFileSync} from "node:fs";
function analyze(csv){
const lines=csv.trim().split(/\r?\n/);if(lines.shift()!=="stimuli_file,mos,count,ci,std,factor,upscaler,base_img")throw Error("CSV header changed");
const rows=lines.map(l=>{const a=l.split(",");if(a.length!==8)throw Error("Unexpected CSV row");return {mos:Number(a[1]),count:Number(a[2]),factor:a[5],method:a[6],img:a[7]}});
if(rows.some(r=>!Number.isFinite(r.mos)||r.mos<1||r.mos>5||!Number.isInteger(r.count)||r.count<1))throw Error("Invalid MOS");
const methods=["Real-ESRGAN","BSRGAN","waifu2x","KXNet","lanczos"];
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const round=n=>Number(n.toFixed(6));
const factors={};
for(const factor of ["x2","x4"]){
 const maps=methods.map(m=>{const a=rows.filter(r=>r.method===m&&r.factor===factor);const map=new Map(a.map(r=>[r.img,r]));if(map.size!==a.length)throw Error("Duplicate source key");return map});
 const common=[...maps[0].keys()].filter(k=>maps.every(m=>m.has(k)));if(common.length!==136||maps.some(m=>m.size!==common.length))throw Error("Expected complete paired set");
 const uniqueWins=Object.fromEntries(methods.slice(0,4).map(m=>[m,0]));let ties=0;
 for(const k of common){const scores=maps.slice(0,4).map(m=>m.get(k).mos);const high=Math.max(...scores);const winners=scores.map((s,i)=>s===high?i:-1).filter(i=>i>=0);if(winners.length===1)uniqueWins[methods[winners[0]]]++;else ties++}
 const groups=methods.map((method,i)=>({method,images:common.length,ratings:common.reduce((s,k)=>s+maps[i].get(k).count,0),mean_mos:round(mean(common.map(k=>maps[i].get(k).mos))),unique_best_among_four_ai:uniqueWins[method]??null}));
 const pair=methods.slice(1).map((method,i)=>{const delta=common.map(k=>maps[0].get(k).mos-maps[i+1].get(k).mos);return {comparator:method,mean_difference:round(mean(delta)),real_higher:delta.filter(x=>x>0).length,equal:delta.filter(x=>x===0).length,real_lower:delta.filter(x=>x<0).length}});
 factors[factor]={images:common.length,groups,ties_among_four_ai:ties,real_esrgan_pairwise:pair};
}
const ref=rows.filter(r=>r.factor==="x1"&&r.method==="src_images_1080");
return {total_rows:rows.length,total_rating_count:rows.reduce((s,r)=>s+r.count,0),reference_images:ref.length,reference_mean_mos:round(mean(ref.map(r=>r.mos))),factors,scale_drop:methods.map((method,i)=>({method,mos_drop_2x_to_4x:round(factors.x2.groups[i].mean_mos-factors.x4.groups[i].mean_mos)}))};
}
if(!process.argv[2])throw Error("Usage: node benchmark-analysis.mjs /path/to/mos.csv");
const lpips=[["HYPIR + per-image caption",0.254],["HYPIR generic prompt",0.254],["SUPIR Ultra",0.289],["Real-ESRGAN",0.297],["SD x4-upscaler",0.306],["our two-stage",0.425]].map(([method,mean_lpips])=>({method,mean_lpips,relative_lower_vs_real_pct:Number(((.297-mean_lpips)/.297*100).toFixed(2))}));
const full=[["Real-ESRGAN",0.254,0.299,0.475],["SD x4-upscaler (stage A only)",0.29,0.334,0.543],["bicubic",0.441,0.517,0.692],["Lanczos",0.452,0.531,0.697]].map(([method,x4,x5,x10])=>({method,x4,x5,x10,increase_4x_to_10x_pct:Number(((x10-x4)/x4*100).toFixed(2))}));
console.log(JSON.stringify({academic:analyze(readFileSync(process.argv[2],"utf8")),external_2026:{subset_results:lpips,full_results:full}},null,2));
