import copy
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from verify_official_specialist_prices import Page,runway,ideogram,bfl,elevenlabs,compare,RenderedPage,rendered_snapshot,wait_rendered_prices

CATALOG=json.loads((Path(__file__).resolve().parents[1]/"data/model-pricing.json").read_text())
DAY="2026-12-08"
def table(header,rows):
    return "<table><tr>"+"".join("<th>"+x+"</th>" for x in header)+"</tr>"+"".join("<tr>"+"".join("<td>"+x+"</td>" for x in row)+"</tr>" for row in rows)+"</table>"
R="<h2>Video Generation Pricing</h2><p>Credits can be purchased for $0.01 per credit in the developer portal for a project.</p>"+table(["Model","Pricing"],[["gen4.5","12 credits per second"],["gen4_turbo","5 credits per second"]])
I="<h1>API Pricing</h1><h2>Generate, Remix, Edit, Reframe &amp; Replace Background</h2><p>Priced per output image.</p>"+table(["Ideogram Model","Price per image"],[[v+" "+mode,"US $"+rate] for v in ("3.0","4.0") for mode,rate in (("Turbo","0.03"),("Default","0.06"),("Quality","0.10"))])+table(["Ideogram Model","Price per image"],[["3.0 Turbo","US $0.04"]])
B="<p>1 credit equals $0.01 USD.</p><p>FLUX.2 uses megapixel-based pricing</p>"+table(["Model","Text-to-Image","Image Editing","Best For"],[[label,"from $"+rate,"from $0.07","quality"] for label,rate in (("FLUX.2 [klein] 9B","0.015"),("FLUX.2 [pro]","0.03"),("FLUX.2 [max]","0.07"))])
E="<h1>Flexible pricing for your needs</h1><p>ElevenAPI API</p>"+"".join("<h3>"+label+"</h3><p>"+kind+"</p><p>$"+rate+"</p><p>Price per "+unit+"</p>" for label,kind,rate,unit in (("Scribe v2","Speech to Text","0.20","hour"),("Scribe v2 Realtime","Speech to Text","0.22","hour"),("v4","Text to Speech","0.08","1K characters"),("v4 Turbo","Text to Speech","0.04","1K characters"),("Scribe v2 Medical","Speech to Text","0.20","hour")))
def by_id(rows,mid):return next(r for r in rows if r["model_id"]==mid)
class Test(unittest.TestCase):
    def test_runway(self):
        rows=compare(CATALOG,"Runway",runway(Page(R)),DAY)
        self.assertEqual(by_id(rows,"gen4.5")["status"],"stored_values_match")
        self.assertEqual(by_id(compare(CATALOG,"Runway",runway(Page(R.replace("12 credits","13 credits"))),DAY),"gen4.5")["status"],"review_required")
        for bad in (R.replace("per second","per minute"),R.replace("gen4.5","gen4.5-fast"),R+R):
            with self.assertRaises(ValueError):runway(Page(bad))
    def test_ideogram(self):
        self.assertEqual(sum(r["status"]=="stored_values_match" for r in compare(CATALOG,"Ideogram",ideogram(Page(I)),DAY)),2)
        for bad in (I.replace("US $","EUR €"),I.replace("Priced per output image.","Priced per input image."),I+I):
            with self.assertRaises(ValueError):ideogram(Page(bad))
    def test_ideogram_current_api_table(self):
        scope="<h2>API pricing</h2><h3>Image generation</h3><p>Billed per generated image. Generate, remix, edit, reframe and replace-background endpoints share the model rate.</p>"
        rows=[["Ideogram "+v+" "+mode,"—","US $"+rate] for v in ("3.0","4.0") for mode,rate in (("Turbo","0.03"),("Default","0.06"),("Quality","0.09"))]
        rows.extend([["Ideogram 3.0 Turbo with Character Reference","—","US $0.10"],["Ideogram 4.0 Transparent Turbo 4K","—","US $0.19"]])
        fixture=scope+table(["Model / endpoint","Details","Price"],rows)
        observed=ideogram(Page(fixture))
        self.assertEqual(sum(r["status"]=="stored_values_match" for r in compare(CATALOG,"Ideogram",observed,DAY)),2)
        for bad in (fixture.replace("Billed per generated image.","Billed per megapixel."),fixture.replace("US $","EUR €"),fixture+fixture,fixture.replace("Ideogram 3.0 Turbo</td><td>—","Ideogram 3.0 Turbo</td><td>with reference"),fixture.replace("Ideogram 4.0 Turbo</td>","Ideogram 4.5 Turbo</td>")):
            with self.assertRaises(ValueError):ideogram(Page(bad))
    def test_ideogram_group_column(self):
        scope="<h2>API pricing</h2><p>Billed per generated image. Generate, remix, edit, reframe and replace-background endpoints share the model rate.</p>"
        rates=[[v,"Ideogram "+v+" "+mode,"—","US $"+rate] for v in ("3.0","4.0") for mode,rate in (("Turbo","0.03"),("Default","0.06"),("Quality","0.10"))]
        fixture=scope+table(["","Model / endpoint","Details","Price"],rates)
        self.assertEqual(len(ideogram(Page(fixture))),2)
        for bad in (fixture.replace("US $","EUR €"),fixture+fixture,fixture.replace("<th></th>","<th>Plan</th>"),fixture.replace("Ideogram 3.0 Turbo</td>","Ideogram 3.0 Custom Turbo</td>")):
            with self.assertRaises(ValueError):ideogram(Page(bad))
    def test_bfl(self):
        rows=compare(CATALOG,"Black Forest Labs",bfl(Page(B)),DAY)
        self.assertEqual(sum(r["status"]=="limited_scope_observation" for r in rows),3)
        self.assertFalse(any(r["status"]=="stored_values_match" for r in rows))
        with self.assertRaises(ValueError):bfl(Page(B.replace("from $","$")))
        for variant in (B.replace("from $","From $"),B.replace("from $","starting at $ "),B.replace("from $","<span>From</span><br>$")):
            self.assertEqual(bfl(Page(variant)),bfl(Page(B)))
        plus=B.replace("from $0.015","$0.015+").replace("from $0.03","$0.03+").replace("from $0.07","$0.07+")
        self.assertEqual(bfl(Page(plus)),bfl(Page(B)))
        for bad in (B.replace("from $","from €"),B.replace("from $0.015","from $0.015 per additional MP"),B+B):
            with self.assertRaises(ValueError):bfl(Page(bad))
    def test_elevenlabs(self):
        rows=compare(CATALOG,"ElevenLabs",elevenlabs(Page(E)),DAY)
        for model_id in ("scribe_v2","scribe_v2_realtime","eleven_v4","eleven_v4_turbo"):
            self.assertEqual(by_id(rows,model_id)["status"],"limited_scope_observation")
            self.assertTrue(by_id(rows,model_id)["fields"][0]["numeric_match"])
        old_catalog=copy.deepcopy(CATALOG)
        scribe=next(model for model in old_catalog["models"] if model["model_id"]=="scribe_v2")
        scribe["rate_reviews"]=[{"dimension":"minute","status":"conflicting","observed_at":"2026-11-30"}]
        self.assertEqual(by_id(compare(old_catalog,"ElevenLabs",elevenlabs(Page(E)),DAY),"scribe_v2")
                         ["fields"][0]["status"],"existing_rate_review")
        self.assertNotIn("scribe_v2",elevenlabs(Page(E.replace("Scribe v2</h3>","Scribe v2 Plus</h3>"))))
        with self.assertRaises(ValueError):elevenlabs(Page(E+E))
    def test_rendered_nested_and_hydrated_prices(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                # Nested layout tables must not mix row ownership. Hidden
                # stale API prices must not count as a second matching table.
                scope="<h2>API pricing</h2><p>Billed per generated image. Generate, remix, edit, reframe and replace-background endpoints share the model rate.</p>"
                rates=[["Ideogram "+v+" "+mode,"—","US $"+rate] for v in ("3.0","4.0") for mode,rate in (("Turbo","0.03"),("Default","0.06"),("Quality","0.10"))]
                inner=table(["Model / endpoint","Details","Price"],rates)
                page.set_content(scope+"<table><tr><td>"+inner+"</td></tr></table><div hidden>"+inner.replace("US $0.03","US $9.99")+"</div>")
                parsed=ideogram(RenderedPage(rendered_snapshot(page)))
                self.assertEqual(len(parsed),2)
                self.assertTrue(all(str(v["amount"])=="0.03" for v in parsed.values()))
                # Reproduce the live failure: initial price cells contain
                # only 'from', then provider-side rendering supplies amounts.
                pending=B.replace("from $0.015","from <span id='base'></span>")
                page.set_content(pending+"<script>setTimeout(()=>{document.getElementById('base').textContent='$0.015'},300)</script>")
                rows,_=wait_rendered_prices(page,"Black Forest Labs",timeout=8)
                self.assertEqual(str(rows["flux-2-klein-9b"]["amount"]),"0.015")
                self.assertTrue(all(v["kind"]=="starting_price_only" for v in rows.values()))
                page.set_content(B.replace("from $0.015","from <span hidden>$0.015</span>"))
                with self.assertRaises(ValueError):
                    bfl(RenderedPage(rendered_snapshot(page)))
            finally:
                browser.close()
    def test_rendered_zero_rowspan(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.set_content("<table><thead><tr><th>Model</th><th>Rate</th></tr></thead><tbody><tr><td rowspan='0'>First</td><td>1</td></tr><tr><td>2</td></tr></tbody><tbody><tr><td>Second</td><td>3</td></tr></tbody></table>")
                self.assertEqual(RenderedPage(rendered_snapshot(page)).tables,[[["Model","Rate"],["First","1"],["First","2"],["Second","3"]]])
            finally:
                browser.close()
    def test_read_only_and_dates(self):
        original=copy.deepcopy(CATALOG)
        for provider,parser,body in (("Runway",runway,R),("Ideogram",ideogram,I),("Black Forest Labs",bfl,B),("ElevenLabs",elevenlabs,E)):
            compare(CATALOG,provider,parser(Page(body)),DAY)
        self.assertEqual(CATALOG,original)
        self.assertNotEqual(by_id(compare(CATALOG,"Runway",runway(Page(R)),"2026-01-01"),"gen4.5")["status"],"stored_values_match")
        modified=copy.deepcopy(CATALOG)
        next(m for m in modified["models"] if m["model_id"]=="gen4.5")["pricing_basis"]["quantity"]=60
        self.assertEqual(by_id(compare(modified,"Runway",runway(Page(R)),DAY),"gen4.5")["status"],"catalog_scope_changed")
if __name__=="__main__":unittest.main()
