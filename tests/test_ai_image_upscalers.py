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
