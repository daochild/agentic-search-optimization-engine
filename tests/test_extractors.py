from pathlib import Path
import unittest

from seo_agent_cli.extractors import extract_seo_signals


FIXTURES = Path(__file__).parent / "fixtures"


class ExtractorTests(unittest.TestCase):
    def test_extracts_core_signals_and_keywords(self) -> None:
        html = (FIXTURES / "target_site.html").read_text(encoding="utf-8")
        signals = extract_seo_signals(html)

        self.assertIn("SEO Automation Platform", signals.title)
        self.assertTrue(signals.meta_description.startswith("Automate keyword research"))
        self.assertGreaterEqual(len(signals.headings), 2)
        self.assertIn("keyword", signals.keyword_scores)
        self.assertIn("seo automation", signals.keyword_scores)
        self.assertIn("pricing", signals.keyword_scores)


if __name__ == "__main__":
    unittest.main()

