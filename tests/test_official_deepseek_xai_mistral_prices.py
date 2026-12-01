import copy
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from verify_official_deepseek_xai_mistral_prices import Page, deepseek, xai, mistral, compare, mistral_snapshot_rows, verify_mistral_transitions, mistral_button_pattern, mistral_regional_controls, set_mistral_region, mistral_select_buttons, mistral_control_candidates, mistral_diagnostics

CATALOG = json.loads((Path(__file__).resolve().parents[1]/"data/model-pricing.json").read_text())
DAY = "2026-11-30"
D = """<p>Model prices are listed per 1M tokens.</p><table>
<tr><th colspan="3">MODEL</th><th>deepseek-flash<sup>(1)</sup></th><th>deepseek-v4-pro</th></tr>
<tr><td rowspan="6">PRICING (2)</td><td rowspan="2">1M INPUT TOKENS<br>(CACHE HIT)</td><td>OFF-PEAK</td><td>$0.003</td><td>$0.022</td></tr>
<tr><td>PEAK</td><td>$0.006</td><td>$0.044</td></tr>
<tr><td rowspan="2">1M INPUT TOKENS<br>(CACHE MISS)</td><td>OFF-PEAK</td><td>$0.15</td><td>$0.66</td></tr>
<tr><td>PEAK</td><td>$0.3</td><td>$1.32</td></tr>
<tr><td rowspan="2">1M OUTPUT TOKENS</td><td>OFF-PEAK</td><td>$0.6</td><td>$1.98</td></tr>
<tr><td>PEAK</td><td>$1.2</td><td>$3.96</td></tr></table>
<p>Off-peak rates are half of the peak rates. Peak hours are 01:00 - 04:00 and 06:00 - 10:00 UTC, Monday through Friday, excluding Chinese public holidays.</p>"""
X = """<p>All prices are in USD.</p><p>Prices per 1M tokens</p><table>
<tr><th rowspan="2">Model</th><th rowspan="2">Context</th><th colspan="3">Short context</th><th colspan="3">Long context</th></tr>
<tr><th>Input</th><th>Cached</th><th>Output</th><th>Input</th><th>Cached</th><th>Output</th></tr>
<tr><td><a>grok-4.7</a><div>Long context ≥ 200k tokens</div></td><td>500k</td><td>$2.00</td><td>$0.50</td><td>$6.00</td><td>$4.00</td><td>$1.00</td><td>$12.00</td></tr></table>
<p>Models with long context pricing bill the long context rates for all tokens in a request once its prompt reaches the model's long context threshold.</p>"""
M = """<button aria-pressed="true">Standard</button><button aria-pressed="true">USD</button>
<table><tr><th>Model</th><th>Input</th><th>Cached input</th><th>Output</th></tr>
<tr><td>Mistral Large 4</td><td>$0.7</td><td>$0.07</td><td>$2.1</td></tr>
<tr><td>Mistral Small 4</td><td>$0.15</td><td>$0.015</td><td>$0.6</td></tr></table><p>Prices /M Tokens</p>
<table><tr><th>Model</th><th>Input</th><th>Cached input</th><th>Output</th></tr>
<tr><td>OCR 4.1</td><td>$4</td><td>$0.4</td><td>—</td></tr></table><p>Prices /1000 Pages</p>"""
def find(rows,mid):
    return next(x for x in rows if x["model_id"]==mid)
class Test(unittest.TestCase):
    def test_deepseek(self):
        rows=compare(CATALOG,"DeepSeek",deepseek(Page(D)),DAY)
        self.assertEqual(len([r for r in rows if r["status"]=="stored_values_match"]),2)
        with self.assertRaises(ValueError): deepseek(Page(D.replace("$0.006","$0.007")))
        with self.assertRaises(ValueError): deepseek(Page(D.replace("01:00","02:00")))
    def test_xai(self):
        self.assertEqual(find(compare(CATALOG,"xAI",xai(Page(X)),DAY),"grok-4.7")["status"],"stored_values_match")
        self.assertEqual(find(compare(CATALOG,"xAI",xai(Page(X.replace("$12.00","$13.00"))),DAY),"grok-4.7")["status"],"review_required")
        self.assertNotIn("grok-4.7",xai(Page(X.replace("≥ 200k","≥ 256k"))))
    def test_mistral(self):
        rows=compare(CATALOG,"Mistral AI",mistral(Page(M)),DAY)
        self.assertEqual(find(rows,"mistral-large-4")["status"],"stored_values_match")
        self.assertEqual(find(rows,"mistral-ocr-4-1")["status"],"stored_values_match")
        self.assertEqual(find(rows,"mistral-small-2603")["status"],"review_required")
        with self.assertRaises(ValueError): mistral(Page(M.replace(">USD<",">EUR<")))
        with self.assertRaises(ValueError): mistral(Page(M.replace('aria-pressed="true"','aria-pressed="false"')))
    def test_mistral_browser_evidence(self):
        def snap(rate="$0.7",unit="Prices /M Tokens",link="/models/mistral-large-4-0"):
            return [{"header":["Model","Input","Cached input","Output"],"unit":unit,
                     "rows":[{"cells":["Mistral Large 4 ↗",rate,"$0.07","$2.1"],"links":[link]}]}]
        standard=snap()
        self.assertIn("mistral-large-4",verify_mistral_transitions(snap("$0.35"),standard,snap("€0.7"),standard,snap("$0.77"),standard))
        for bad in (snap(unit="Prices /1000 Pages"),snap(link="/models/mistral-large-3")):
            with self.assertRaises(ValueError): mistral_snapshot_rows(bad)
        with self.assertRaises(ValueError): verify_mistral_transitions(standard,standard,snap("€0.7"),standard,snap("$0.77"),standard)
        with self.assertRaises(ValueError): verify_mistral_transitions(snap("$0.35"),standard,snap("€0.7"),standard,standard,standard)
        with self.assertRaises(ValueError): verify_mistral_transitions(snap("$0.35"),standard,snap("€0.7"),standard,snap("$0.77"),snap("$0.9"))
    def test_mistral_scope_labels(self):
        self.assertIsNotNone(mistral_button_pattern("USD").fullmatch("USD ($)"))
        self.assertIsNotNone(mistral_button_pattern("Batch").fullmatch("Batch i"))
        self.assertIsNone(mistral_button_pattern("Standard").fullmatch("Non-Standard"))
    def test_mistral_browser_scope_fixture(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Browser dependency not installed")
        with sync_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                self.skipTest("Chromium not installed")
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.set_content("""<label><input type="checkbox" checked>Regional inference (+10%)</label>
                <div><input type="checkbox"><span>Regional inference</span></div>
                <label><input type="checkbox" checked>Newsletter</label>
                <button>USD ($)</button><button>USD</button><button>Batch i</button>""")
                self.assertEqual(len(mistral_regional_controls(page)),2)
                self.assertEqual(set_mistral_region(page,True),2)
                self.assertEqual(set_mistral_region(page,False),2)
                self.assertTrue(page.get_by_label("Newsletter").is_checked())
                self.assertEqual(mistral_select_buttons(page,"USD"),2)
                self.assertEqual(mistral_select_buttons(page,"Batch"),1)
                # Updated documentation uses alternative semantic controls.
                page.set_content("""<div role="tablist"><button role="tab">Standard</button>
                <button role="tab">Batch i</button><button role="tab">Priority i</button></div>
                <label><input type="radio" name="currency">USD ($)</label>
                <label><input type="radio" name="currency">EUR (€)</label>
                <p>Standard</p><button hidden>Standard</button>""")
                self.assertEqual(len(mistral_control_candidates(page,"Standard")),1)
                self.assertEqual(mistral_select_buttons(page,"Standard"),1)
                self.assertEqual(mistral_select_buttons(page,"USD"),1)
                self.assertTrue(page.get_by_label("USD ($)").is_checked())
                self.assertEqual(mistral_select_buttons(page,"EUR"),1)
                self.assertTrue(page.get_by_label("EUR (€)").is_checked())
                self.assertIn("controls",mistral_diagnostics(page))
            finally:
                browser.close()
    def test_grok_without_space(self):
        self.assertIn("grok-4.7",xai(Page(X.replace("</a><div>Long context","</a><span>Long context").replace("200k tokens</div>","200k tokens</span>"))))
    def test_read_only(self):
        before=copy.deepcopy(CATALOG)
        compare(CATALOG,"DeepSeek",deepseek(Page(D)),DAY)
        self.assertEqual(before,CATALOG)
if __name__=="__main__":
    unittest.main()
