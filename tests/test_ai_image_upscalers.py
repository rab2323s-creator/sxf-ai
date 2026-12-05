#!/usr/bin/env python3
from pathlib import Path
import json,re
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
SLUG="best-ai-image-upscalers"
PATH="/guides/"+SLUG+"/"
URL="https://sxf.si"+PATH
dir=ROOT/"guides"/SLUG
page=(dir/"index.html").read_text()
assert len(re.findall(r"<h1\b",page))==1
assert '<link rel="canonical" href="'+URL+'"' in page
assert "index,follow" in page
data=json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',page,re.S).group(1))
assert any(x["@type"]=="TechArticle" for x in data["@graph"])
faq=next(x for x in data["@graph"] if x["@type"]=="FAQPage")
assert len(faq["mainEntity"])==16
for name in ("upscaler-guide.svg","scale-growth.svg","resampling-baseline.svg"):
    ET.parse(dir/"images"/name)
    assert name in page
ids=re.findall(r'\bid="([^"]+)"',page)
assert len(ids)==len(set(ids))
for anchor in re.findall(r'href="#([^"]+)"',page):
    assert anchor in ids,anchor
assert URL in (ROOT/"sitemap.xml").read_text()
assert 'href="'+PATH+'"' in (ROOT/"guides/index.html").read_text()
assert '"href": "'+PATH+'"' in (ROOT/"scripts/update_news.py").read_text()
assert 'href="'+PATH+'"' in (ROOT/"guides/best-ai-image-generators/index.html").read_text()
assert (dir/"lab.js").is_file()
r=json.loads((dir/"baseline-results.json").read_text())
assert r["nearest"]["psnr"]>0 and r["bilinear"]["psnr"]>0
print("PASS: upscaler guide metadata, anchors, assets, links and baseline")

# Verify secondary evidence artifacts and their explicit attribution.
assert 'id="independent-benchmarks"' in page
assert 'SXF has not independently executed' in page
for name in ("benchmark-mos.svg","benchmark-lpips.svg"):
    ET.parse(dir/"images"/name)
    assert name in page
bench=json.loads((dir/"benchmark-analysis.json").read_text())
assert bench["academic"]["total_rows"]==1496
for factor in ("x2","x4"):
    f=bench["academic"]["factors"][factor]
    assert f["images"]==136
    assert sum(g["unique_best_among_four_ai"] or 0 for g in f["groups"])+f["ties_among_four_ai"]==136
    assert all(r["real_higher"]+r["equal"]+r["real_lower"]==136 for r in f["real_esrgan_pairwise"])
assert bench["external_2026"]["n_subset"]==12
assert (dir/"benchmark-analysis.mjs").is_file()
print("PASS: secondary benchmark data and attribution")

# Mobile shortlist and published-image viewer contract.
assert 'id="visual-benchmarks"' in page
assert 'id="visual-inspector"' in page
assert page.count('data-up-tool=')==7
assert 'grid_forest_hf_texture.png' in page and 'grid_dubai_fine_arch.png' in page
assert 'redistribution rights' in page and 'instead of hosting them' in page
assert (dir/"visual-comparison.js").is_file()
print("PASS: responsive shortlist and attributed published image inspector")
