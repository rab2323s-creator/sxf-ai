#!/usr/bin/env node
// Registry-driven static directory. Run from any working directory.
// node scripts/build_tools_directory.mjs [--check]
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
function esc(x){return String(x).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function icon(name){const paths={layers:'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',calculator:'<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h1m6 0h1m-8 4h1m6 0h1"/>',cpu:'<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 9h6v6H9zM9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4"/>',workflow:'<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="15" y="15" width="6" height="6" rx="1"/><path d="M9 6h6a3 3 0 0 1 3 3v6M6 9v9h9"/>',chart:'<path d="M3 3v18h18M7 16l4-5 4 2 6-7"/><path d="M17 6h4v4"/>',image:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8" cy="9" r="1.5"/><path d="m3 17 5-5 4 4 4-6 5 7"/>',briefcase:'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V4h8v3M3 13h18M10 13v2h4v-2"/>',flask:'<path d="M9 3h6M10 3v7L4 19a1 1 0 0 0 1 2h14a1 1 0 0 0 1-2l-6-9V3M7 15h10"/>'};return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${paths[name]}</svg>`;}
function renderDirectory(d){
  const featured=d.entries.filter(e=>e.featured),regular=d.entries.filter(e=>!e.featured),pageCount=new Set(d.entries.map(e=>e.url.split("#")[0])).size;
  const catMap=Object.fromEntries(d.categories.map(c=>[c.id,c]));
  const card=e=>{const c=catMap[e.category],route=e.url.split("#")[0],title=esc(e.title),link=esc(e.url);return `<article class="tool-directory-card${e.featured?" tool-directory-featured-card":""}" data-tool-card data-tool-category="${c.id}">\n  <div class="tool-card-top"><span class="tool-card-icon">${icon(c.icon)}</span><span class="tool-card-type">${e.featured?"FLAGSHIP":esc(c.label)}</span></div>\n  <h3>${title}</h3>\n  <p>${esc(e.description)}</p>\n  <div class="tool-card-actions"><a class="tool-open" href="${link}">${e.featured?"Open AI Project Cost Calculator":"Open tool"} <span aria-hidden="true">↗</span><span class="sr-only">${e.featured?"":" — "+title}</span></a>${e.url.includes("#")?`<a class="tool-context" href="${esc(route)}">Full page <span class="sr-only">— ${title}</span></a>`:""}</div>\n</article>`;};
  const groups=d.categories.map(c=>{const items=regular.filter(e=>e.category===c.id);return items.length?`<section class="tool-directory-group" id="tools-${c.id}" data-tool-group aria-labelledby="tools-${c.id}-title">\n<div class="tool-group-heading"><div><p class="eyebrow">${icon(c.icon)} ${esc(c.label.toUpperCase())}</p><h2 id="tools-${c.id}-title">${esc(c.label)}</h2><p>${esc(c.description)}</p></div><span class="tool-group-count" data-tool-group-count>${items.length} tools</span></div>\n<div class="tool-directory-grid">\n${items.map(card).join("\n")}\n</div>\n</section>`:"";}).join("\n");
  return `<section class="section-hero shell tool-hub-hero"><nav class="breadcrumbs" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><span aria-current="page">Tools</span></nav><p class="hero-kicker"><span class="pulse-dot"></span>SOURCE-BACKED DECISION TOOLS</p><h1>AI Tools &amp; <span>Interactive Labs</span></h1><p class="section-intro">Choose AI models, calculate API costs, plan agent workflows and find the right local hardware. Explore SXF's interactive calculators, selectors and research labs, with direct access to each tool and its supporting evidence.</p><div class="tool-hub-stats"><div><strong>${d.entries.length}</strong><span>Tool entries</span></div><div><strong>${pageCount}</strong><span>Resource pages</span></div><div><strong>${d.categories.length}</strong><span>Categories</span></div></div></section>\n<section class="shell tool-directory" id="tools-directory" aria-labelledby="tool-directory-title">\n<div class="tool-directory-intro"><div><p class="eyebrow">SXF / AI DIRECTORY</p><h2 id="tool-directory-title">Find a tool for your next decision.</h2><p>Open the interactive section directly. For context, assumptions and sources, follow the full-page link.</p></div></div>\n<nav class="tool-category-jump" aria-label="Jump to tool category" data-tool-jump>${d.categories.map(c=>`<a href="#tools-${c.id}">${esc(c.label)}</a>`).join("")}</nav>\n<div class="tool-directory-controls" data-tool-controls hidden><label class="tool-search-label" for="tool-directory-search">Search all tools</label><div class="tool-search-row"><input id="tool-directory-search" type="search" placeholder="Search calculators, models, VRAM, agents…" autocomplete="off"><button type="button" class="tool-reset" data-tool-reset>Reset</button></div><div class="tool-filters" role="group" aria-label="Filter tools by category"><button type="button" data-tool-filter="all" aria-pressed="true">All tools</button>${d.categories.map(c=>`<button type="button" data-tool-filter="${c.id}" aria-pressed="false">${esc(c.label)}</button>`).join("")}</div></div>\n<p class="tool-directory-status" role="status" aria-live="polite" aria-atomic="true" data-tool-status>${d.entries.length} tools available across ${pageCount} pages.</p>\n<div class="tool-directory-empty" data-tool-empty hidden><h3>No matching tools</h3><p>Try a different search or category.</p><button type="button" class="tool-reset" data-tool-reset>Show all tools</button></div>\n${featured.length?`<section class="tool-directory-group tool-featured-group" id="tools-featured" data-tool-group aria-labelledby="tools-featured-title"><div class="tool-group-heading"><div><p class="eyebrow">START HERE</p><h2 id="tools-featured-title">Flagship tools</h2></div></div><div class="tool-directory-grid">${featured.map(card).join("\n")}</div></section>`:""}\n${groups}\n</section>`;
}
function renderSchema(d){return '<script type="application/ld+json" id="tools-directory-schema">'+JSON.stringify({"@context":"https://schema.org","@type":"ItemList","@id":"https://sxf.si/tools/#tool-directory-list","name":"SXF AI Tools and Interactive Labs","numberOfItems":d.entries.length,"itemListElement":d.entries.map((e,i)=>({"@type":"ListItem","position":i+1,"item":{"@type":"Thing","name":e.title,"description":e.description,"url":"https://sxf.si"+e.url}}))}).replace(/</g,"\\u003c")+'</script>';}
function replaceMarked(html,markers,block){const [s,e]=markers;const i=html.indexOf(s),j=html.indexOf(e);if(i<0||j<i||html.indexOf(s,i+1)>=0||html.indexOf(e,j+1)>=0)throw new Error("Missing or repeated directory marker: "+s);return html.slice(0,i+s.length)+"\n"+block+"\n"+html.slice(j);}
function refreshPage(html,d){return replaceMarked(replaceMarked(html,["<!-- SXF:TOOLS_DIRECTORY_START -->","<!-- SXF:TOOLS_DIRECTORY_END -->"],renderDirectory(d)),["<!-- SXF:TOOLS_DIRECTORY_SCHEMA_START -->","<!-- SXF:TOOLS_DIRECTORY_SCHEMA_END -->"],renderSchema(d));}
const read = relative => fs.readFileSync(path.join(root, relative), 'utf8');
const registry = JSON.parse(read('data/tools-directory.json'));
const sitemap = new Set([...read('sitemap.xml').matchAll(/<loc>(.*?)<\/loc>/g)].map(m => m[1]));
const routes = new Set();
const urls = new Set();
const categoryIds = new Set();
if (registry.version !== 1 || !Array.isArray(registry.categories) || !Array.isArray(registry.entries) || !registry.entries.length) throw Error('Invalid tools registry');
for (const c of registry.categories) {
  if (!/^[a-z][a-z-]+$/.test(c.id) || categoryIds.has(c.id) || !c.label || !c.description || !['layers','calculator','cpu','workflow','chart','image','briefcase','flask'].includes(c.icon)) throw Error('Invalid or duplicate category: '+c.id);
  categoryIds.add(c.id);
}
const pageCache = new Map();
for (const e of registry.entries) {
  if (!categoryIds.has(e.category) || typeof e.title !== 'string' || !e.title.trim() || typeof e.description !== 'string' || !e.description.trim() || !/^\/[a-z0-9][a-z0-9/-]*\/(?:#[A-Za-z0-9_-]+)?$/.test(e.url) || urls.has(e.url)) throw Error('Invalid or duplicate tool: '+JSON.stringify(e));
  urls.add(e.url);
  const [route, anchor] = e.url.split('#');
  routes.add(route);
  if (!sitemap.has('https://sxf.si'+route)) throw Error('Missing sitemap route: '+route);
  if (!pageCache.has(route)) pageCache.set(route, read(route.slice(1)+'index.html'));
  const target = pageCache.get(route);
  if (anchor) {
    const ids = [...target.matchAll(/\bid\s*=\s*(?:"([^"]+)"|'([^']+)')/g)].map(m => m[1] || m[2]);
    if (ids.filter(id => id === anchor).length !== 1) throw Error('Expected exactly one target anchor: '+e.url);
  }
}
const filename = path.join(root,'tools/index.html');
const current = fs.readFileSync(filename,'utf8');
const rendered = refreshPage(current,registry);
if (process.argv.includes('--check')) {
  if (current !== rendered) throw Error('Stale tool directory: run node scripts/build_tools_directory.mjs and commit tools/index.html');
} else if (current !== rendered) {
  fs.writeFileSync(filename,rendered);
}
console.log('Tools directory: '+urls.size+' distinct links, '+routes.size+' resource pages; all routes and fragments validated.');
