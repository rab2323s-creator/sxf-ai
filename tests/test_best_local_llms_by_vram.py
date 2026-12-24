#!/usr/bin/env python3
"""Regression contract for the editorial local LLM by VRAM guide."""
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "tools/local-llm-vram-finder/index.html"
CSS = PAGE.parent / "guide.css"
JS = PAGE.parent / "selector.js"
CANONICAL = "https://sxf.si/tools/local-llm-vram-finder/"

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()
        self.images = []
    def handle_starttag(self, tag, attrs):
        p = dict(attrs)
        if p.get("id"): self.ids.add(p["id"])
        if tag == "a": self.links.append(p.get("href", ""))
        if tag == "img": self.images.append(p)

def main():
    html = PAGE.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    js = JS.read_text(encoding="utf-8")
    parsed = PageParser()
    parsed.feed(html)
    assert '<link rel="canonical" href="' + CANONICAL + '">' in html
    assert '<meta name="robots" content="index,follow' in html
    assert '<html lang="en">' in html
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
    title = "LLM VRAM Calculator: Find Models for Your GPU | SXF / AI"
    description = ("Estimate local LLM GPU memory needs. Compare model sizes and quantizations, "
                   "explore VRAM requirements, and check the assumptions behind each estimate.")
    heading = "LLM VRAM Calculator: How Much VRAM Do You Need?"
    assert f"<title>{title}</title>" in html
    assert f'<meta name="description" content="{description}">' in html
    assert re.sub("<[^>]+>", "", re.search("<h1[^>]*>(.*?)</h1>", html)[1]) == heading
    for attribute, prefix in (("property", "og"), ("name", "twitter")):
        for key, value in (("title", title), ("description", description)):
            assert f'{attribute}="{prefix}:{key}" content="{value}"' in html
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])["@graph"]
    nodes = {node["@type"]: node for node in graph}
    assert nodes["WebPage"]["name"] == title and nodes["TechArticle"]["headline"] == heading
    assert nodes["TechArticle"]["datePublished"] == "2026-10-24"
    assert f'Updated <time datetime="{nodes["TechArticle"]["dateModified"]}">' in html
    for kind in ("WebPage", "WebApplication"):
        assert nodes[kind]["description"] == description and nodes[kind]["url"] == CANONICAL
    assert "schema.org" in html and '"TechArticle"' in html
    for id_ in ("quick-picks", "model-finder", "comparison", "memory", "setup", "questions", "sources-title"):
        assert id_ in parsed.ids, id_
    for url in ("https://ollama.com/library/qwen3/tags",
                "https://ollama.com/library/gemma3/tags",
                "https://docs.ollama.com/context-length"):
        assert url in parsed.links, url
    assert "download sizes" in html.lower()
    # Reviewed measured evidence is visible but cannot silently replace estimates.
    for snippet in ('id="measured-evidence"', '64.23 generated tokens/second',
                    'highest observed', 'entire-GPU', 'reported by Ollama',
                    'original ZIP is not publicly hosted', 'qwen3-vl:4b-instruct',
                    'not</em> verified', 'not</strong> GPU usage',
                    'Original ZIP is not publicly hosted here'):
        assert snippet.lower() in html.lower(), snippet
    assert 'href="#measured-evidence"' in html
    assert 'eval_count × 10⁹ / eval_duration_ns' in html
    assert '06 / FROM DECISION TO EXECUTION' in html
    assert '07 / PRACTICAL QUESTIONS' in html
    assert 'The model catalog as a whole has not undergone independent' in html
    assert 'one exact configuration and fixture' in html
    assert 'github.com/rab2323s-creator/sxf-ai/blob/main/docs/benchmarks/tesla-t4-qwen3-vl-4b-instruct-2026-10-24.md' in html
    assert json.loads((ROOT / "data/local-llm-benchmarks.json").read_text())["measurements"] == []
    assert 'id="vram-reviewed-evidence"' in html
    assert (ROOT / "data/local-llm-reviewed-evidence.json").is_file()
    assert "not measured peak VRAM" in html
    assert "noindex" not in html
    assert "@media(max-width:650px)" in css
    assert "prefers-reduced-motion" in css
    assert "evaluate(" in js and "textContent" in js
    assert "innerHTML" in js and "esc(" in js
    assert '<label id="vram-capacity-field" for="vram-capacity">' in html
    assert "syncModeControls(mode)" in js and "capacityField.hidden=reverse" in js
    assert "form.classList.toggle('vram-reverse-mode',reverse)" in js
    assert ".vram-page #vram-capacity-field[hidden]{display:none!important}" in css
    assert ".vram-controls.vram-reverse-mode" in css
    tools_hub = (ROOT / "tools/index.html").read_text(encoding="utf-8")
    assert 'href="/tools/local-llm-vram-finder/"' in tools_hub
    assert 'guides/best-local-llms-by-vram' not in tools_hub
    assert not (ROOT / 'guides/best-local-llms-by-vram').exists()
    sitemap = (ROOT / 'sitemap.xml').read_text(encoding='utf-8')
    assert CANONICAL in sitemap
    assert 'https://sxf.si/guides/best-local-llms-by-vram/' not in sitemap
    assert 'id="vram-search"' in html and 'id="vram-mode"' in html
    assert "/data/local-llm-catalog.json" in parsed.links
    catalog = json.loads((ROOT / "data/local-llm-catalog.json").read_text())
    for model in catalog["models"]:
        if model.get("origin") and model["quantization"] == "Q4_K_M":
            assert model["sourceUrl"] in parsed.links
            assert model["licenseUrl"] in parsed.links
            size = model["sizeBytes"] / 1e9
            assert f'{model["family"]}</th><td>{size:.3f} GB</td><td>{size+2:.2f} GB</td>' in html
    assert (ROOT / "data/local-llm-sources.json").is_file()
    assert (ROOT / "scripts/update_local_llm_catalog.py").is_file()
    result = subprocess.run(
        ["node", "-e", """
          const s=require('./tools/local-llm-vram-finder/selector.js');
          const list=s.validate(require('./data/local-llm-catalog.json'));
          const assert=require('node:assert/strict');
          const data=require('./data/local-llm-catalog.json');
          const summary=s.sourceSummary(data);
          assert(summary.includes(list.length+' artifacts'));
          for(const format of ['GGUF','Ollama']){
            const entries=list.filter(m=>m.format===format);
            assert(summary.includes(entries.length+(format==='GGUF'?' GGUF':' rounded Ollama')));
            assert(summary.includes(entries[0].checkedAt));
          }
          assert.deepEqual(s.CAPACITIES,[4,6,8,10,12,16,20,24,32,48,64,80,96,128]);
          const llama=s.search('LLaMa','all',list);
          assert(llama.length && llama.every(m=>m.family.startsWith('Llama ')));
          assert.equal(s.search('Llama','all',list.filter(m=>m.format==='Ollama')).length,0);
          assert.equal(s.search('ollama:qwen3:8b','chat',list).length,1);
          assert.equal(s.search('unindexed-family','all',list).length,0);
          const phi=s.search('Phi-3','chat',list)[0];
          assert.equal(s.hardwareFor(phi,4096,'chat').suggested,6);
          assert.equal(s.hardwareFor(phi,8192,'chat'),null);
          const sample={...llama[0],sizeBytes:6000000000};
          const screen=bytes=>s.evaluate(8,'chat',4096,[{...sample,sizeBytes:bytes}])[0];
          assert.match(s.fitLabel(screen(6000000000)),/Exact/);
          assert.match(s.fitLabel(screen(5500000000)),/Near limit/);
          assert.match(s.fitLabel(screen(4500000000)),/Within/);
          assert.match(s.fitLabel(screen(6000000001)),/over budget/);
          assert.equal(screen(8000000000).status,'tight');
          assert.equal(screen(8000000001).status,'out');
          assert.equal(s.hardwareFor({...sample,sizeBytes:6000000001},4096,'chat').suggested,10);
          assert.equal(s.estimate({...sample,sizeBytes:null},4096,'chat'),null);
          for(const bad of [0,-5,9,129,NaN])assert.equal(s.evaluate(bad,'chat',4096,list).length,0);
          const imageFile=list.find(m=>m.format==='GGUF' && m.extraAssets);
          const imagePlan=s.estimate(imageFile,8192,'vision');
          assert.deepEqual([imagePlan.base,imagePlan.image,imagePlan.assets,imagePlan.allowance],[3,1,1,5]);
          assert.equal(s.estimate(list.find(m=>m.format==='Ollama'&&m.workloads.includes('vision')),8192,'vision').allowance,4);
          assert.equal(s.estimate(imageFile,8192,'chat').allowance,3);
          for(const m of list){
            for(const workload of m.workloads){
              for(const ctx of [4096,8192,16384,32768]){
                const same=s.evaluate(16,workload,ctx,[m])[0];
                const reverse=s.hardwareFor(m,ctx,workload);
                if(m.contextLimit && ctx>m.contextLimit){
                  assert(!same && !reverse);
                  continue;
                }
                if(!same||same.planning!==reverse.planning)throw Error('Forward/reverse mismatch '+m.id);
              }
            }
          }
          if(s.evaluate(8,'invalid',8192,list).length)throw Error('bad task');
          if(!s.search('coder','all',list).length)throw Error('search missing');
          const families=s.groupFamilies(s.evaluate(16,'chat',8192,list));
          if(families.some(g=>!g.variants.length))throw Error('empty family');
          const vision=list.find(m=>m.format==='GGUF'&&m.workloads.includes('vision'));
          if(!s.visionEvidence(vision).includes('NOT validated'))throw Error('Missing vision caveat');
          const low=list.find(m=>m.quantization==='Q2_K');
          const q4=list.find(m=>m.quantization==='Q4_K_M');
          if(!(s.quantRank(low)>s.quantRank(q4)))throw Error('low-bit quality caution');
          const coding=s.groupFamilies(s.evaluate(16,'coding',8192,list).filter(m=>m.status!=='out'));
          const conditional=coding.find(g=>g.primary.quantization==='Q2_K');
          if(!conditional||!s.screeningAssessment(conditional,'gpu','coding').label.startsWith('Conditional'))throw Error('Low-bit labeled as preferred');
          const ordinary=coding.find(g=>!g.quantWarning);
          if(!ordinary||!s.screeningAssessment(ordinary,'gpu','coding').label.includes('Memory candidate'))throw Error('Memory-only candidate label missing');
          const visionGroups=s.groupFamilies(s.evaluate(24,'vision',4096,list));
          const visionCandidate=visionGroups.find(g=>g.primary.format==='GGUF'&&!g.quantWarning);
          if(!visionCandidate||!s.screeningAssessment(visionCandidate,'gpu','vision').label.includes('Needs validation'))throw Error('Unverified vision not flagged');
          const reverse=s.screeningAssessment(ordinary,'model','coding');
          if(!reverse.label.includes('Estimated GPU tier'))throw Error('Reverse must disclose estimate');
          const measurable={modelId:list[0].id,gpu:'Test-only GPU',runtime:'test',quantization:list[0].tag,measuredAt:'2026-10-24',sourceUrl:'https://example.org/evidence',tokensPerSecond:12.5,contextTokens:4096,concurrency:1,evidenceType:'measured',reviewStatus:'draft-not-published'};
          const draft=s.joinBenchmarks(list,{schemaVersion:1,measurements:[measurable]});
          if(draft[0].measurements.length!==0)throw Error('Unapproved evidence leaked');
          const approved=s.joinBenchmarks(list,{schemaVersion:1,measurements:[{...measurable,reviewStatus:'approved'}]});
          if(approved[0].measurements.length!==1)throw Error('Approved measured evidence hidden');
          const study=require('./data/local-llm-reviewed-evidence.json');
          if(s.reviewedCaseStudy(study,'','vision'))throw Error('Unsearched case study must stay hidden');
          if(s.reviewedCaseStudy(study,'qwen','vision'))throw Error('Broad family query must not expose measured figure');
          if(s.reviewedCaseStudy(study,'qwen3-vl:4b','vision'))throw Error('Thinking variant must not inherit Instruct results');
          const exact=s.reviewedCaseStudy(study,'qwen3-vl','vision');
          if(!s.reviewedCaseStudy(study,'qwen3-vl:4b-instruct','vision'))throw Error('Exact Instruct tag search not shown');
          if(!exact||exact.modelTag!=='qwen3-vl:4b-instruct')throw Error('Exact Instruct case study not shown');
          if(s.reviewedCaseStudy(study,'qwen3-vl:8b','vision'))throw Error('Case study leaked to wrong model');
          if(s.reviewedCaseStudy(study,'qwen3-vl','coding'))throw Error('Vision test shown on coding workflow');
          if(s.reviewedCaseStudy(study,'gemma','vision'))throw Error('Vision test leaked to unrelated model');
          const card=s.reviewedCaseStudyHTML(exact,4096);
          const otherContext=s.reviewedCaseStudyHTML(exact,8192);
          if(!otherContext.includes('Different context selected')||!otherContext.includes('8192'))throw Error('Context mismatch disclosure missing');
          if(!card.includes('64.23')||!card.includes('4,455')&& !card.includes('4455')||!card.includes('not model-only VRAM')||!card.includes('qwen3-vl:4b-instruct'))throw Error('Missing measured evidence caveats');
          if(s.reviewedCaseStudy({...study,observations:[{...exact,reviewStatus:'approved'}]},'qwen3-vl','vision'))throw Error('Wrong case-study approval state accepted');
          if(s.reviewedCaseStudy({...study,observations:[{...exact,sourceUrl:'javascript:alert(1)'}]},'qwen3-vl','vision'))throw Error('Untrusted source link accepted');
          if(list.some(m=>m.id==='ollama:qwen3-vl:4b-instruct'))throw Error('Exact tested variant unexpectedly added to source catalog');
          if(s.joinBenchmarks(list,require('./data/local-llm-benchmarks.json')).some(m=>m.measurements&&m.measurements.length))throw Error('Case study must not approve benchmark registry');
          console.log('PASS: v3.1 conditional, vision, reverse and memory-only evidence labels');
          console.log('PASS: v3 all forward/reverse estimates, family grouping, vision and quantization caveats');
        """], cwd=ROOT, capture_output=True, text=True, check=True
    )
    print(result.stdout.strip())
    print("PASS: VRAM guide SEO, HTML, design and cross-page integration")

if __name__ == "__main__":
    main()
