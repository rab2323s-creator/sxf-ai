"""Local regression checks for the targeted maintenance changes."""
import json
import re
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import update_news as news


class MaintenanceTests(unittest.TestCase):
    def test_published_counts_match_generation_inputs(self):
        archive = json.loads((ROOT / 'data/archive.json').read_text())['items']
        current = json.loads((ROOT / 'data/news.json').read_text())['items']
        by_url = {item['url']: item for item in archive}
        accepted_current = news.discoverable_news([by_url[item['url']] for item in current])
        accepted_archive = news.discoverable_news(archive)
        home = (ROOT / 'index.html').read_text()
        signals = (ROOT / 'signals/index.html').read_text()
        self.assertEqual(int(re.search(r'id="storyCount">(\d+)', home)[1]), len(accepted_current))
        self.assertEqual(int(re.search(r'id="signalsCount">(\d+)', signals)[1]), len(accepted_archive))
        self.assertIn('current signals</span>', home)
        self.assertIn('editorially selected archive signals</span>', signals)
        with patch.object(news, 'editorial_public_decision') as decision:
            decision.side_effect = [type('D', (), {'status': s})() for s in ('accept', 'hold', 'reject')]
            self.assertEqual(news.discoverable_news([1, 2, 3]), [1])

    def test_outage_expiry_is_deterministic(self):
        self.assertEqual(news.outage_coverage_label(date(2026, 11, 13)), 'BREAKING SERVICE COVERAGE')
        self.assertEqual(news.outage_coverage_label(date(2026, 11, 14)), 'SERVICE INCIDENT COVERAGE')
        source = (ROOT / 'scripts/update_news.py').read_text()
        self.assertIn('{outage_coverage_label()}</p>', source)
        signals = (ROOT / 'signals/index.html').read_text()
        self.assertIn('SERVICE INCIDENT COVERAGE', signals)
        self.assertNotIn('BREAKING SERVICE COVERAGE', signals)

    def test_featured_cards_and_tool_link(self):
        html = (ROOT / 'research/index.html').read_text()
        section = html.split('<section class="research-featured shell" aria-labelledby="featured-research-title">', 1)[1].split('</section>', 1)[0]
        cards = re.findall(r'<article class="research-featured-card(?: [^"]*)?">', section)
        self.assertEqual(int(re.search(r'id="featuredResearchCount">(\d+)', html)[1]), len(cards))
        self.assertIn('section[aria-labelledby="featured-research-title"] .research-featured-card', (ROOT / 'section.js').read_text())
        self.assertEqual(html.count('href="/tools/#tools-benchmarks"'), 1)
        self.assertIn('id="tools-benchmarks"', (ROOT / 'tools/index.html').read_text())

if __name__ == '__main__':
    unittest.main()
