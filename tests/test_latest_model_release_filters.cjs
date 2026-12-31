const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const elements = Object.fromEntries(["release-filters","release-period","release-type","release-access","release-search","release-status","release-empty"].map(id=>[id,{value:id==="release-search"?"":"all",hidden:true,textContent:"",handlers:{},addEventListener(event,fn){this.handlers[event]=fn;}}]));
const cards = [
  {dataset:{releaseDate:"2026-12-08",type:"Language",access:"Open weights"},textContent:"Today model"},
  {dataset:{releaseDate:"2026-12-07",type:"Audio",access:"API access"},textContent:"Yesterday audio"},
  {dataset:{releaseDate:"2026-12-02",type:"Language",access:"Open weights"},textContent:"Six days ago"},
  {dataset:{releaseDate:"2026-12-01",type:"Language",access:"Open weights"},textContent:"Seven days ago"},
  {dataset:{releaseDate:"2026-11-09",type:"Audio",access:"API access"},textContent:"Twenty nine days ago"},
  {dataset:{releaseDate:"2026-11-08",type:"Audio",access:"API access"},textContent:"Thirty days ago"},
  {dataset:{releaseDate:"2026-12-09",type:"Language",access:"API access"},textContent:"Future model"}
];
let clock="2026-12-08T23:59:59Z";
class FixedDate extends Date { constructor(...args){super(...(args.length?args:[clock]));} }
const document={getElementById:id=>elements[id],querySelectorAll:()=>cards};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../models/latest/releases.js"),"utf8"),{document,Date:FixedDate});
const period=elements["release-period"],type=elements["release-type"],empty=elements["release-empty"];
const change=(field,value)=>{field.value=value;field.handlers.change();};
const visible=()=>cards.filter(c=>!c.hidden).map(c=>c.textContent);
change(period,"1");assert.deepEqual(visible(),["Today model"]);assert.equal(empty.hidden,true);
change(type,"Audio");assert.equal(empty.hidden,false);assert.match(empty.textContent,/match these filters/);
change(type,"all");change(period,"7");assert.deepEqual(visible(),["Today model","Yesterday audio","Six days ago"]);
change(period,"30");assert.deepEqual(visible(),["Today model","Yesterday audio","Six days ago","Seven days ago","Twenty nine days ago"]);
change(elements["release-access"],"API access");assert.deepEqual(visible(),["Yesterday audio","Twenty nine days ago"]);
elements["release-search"].value=" YESTERDAY ";elements["release-search"].handlers.input();assert.deepEqual(visible(),["Yesterday audio"]);
elements["release-search"].value="";elements["release-search"].handlers.input();change(elements["release-access"],"all");
clock="2026-12-10T00:00:00Z";change(period,"1");assert.equal(empty.hidden,false);assert.match(empty.textContent,/No verified AI model releases recorded for today/);
change(period,"all");assert.equal(visible().length,7);
console.log("PASS: UTC date ranges, type, access, search and truthful empty states");
