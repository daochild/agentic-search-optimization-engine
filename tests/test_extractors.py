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

    def test_handles_malformed_html_without_crashing(self) -> None:
        html = """<!doctype html>
<html lang="en"><head>
<title>Broken SEO Page</title
<meta name="description" content="Malformed but still useful page"
</head>
<body>
  <h1>Primary heading
  <div><h2>Secondary heading
  <a href="/pricing">Pricing
  <p>SEO automation keyword clustering competitor analysis
"""
        signals = extract_seo_signals(html)

        self.assertTrue(signals.title in {"", "Broken SEO Page"} or "Broken SEO Page" in signals.title)
        self.assertGreaterEqual(len(signals.headings), 1)
        self.assertIn("/pricing", signals.links)
        self.assertIn("seo", signals.keyword_scores)
        self.assertIn("keyword clustering", signals.keyword_scores)

    def test_empty_title_and_description_are_preserved_as_empty(self) -> None:
        html = """<!doctype html>
<html lang="en"><head>
  <title>   </title>
  <meta name="description" content="   ">
</head>
<body>
  <h1>Keyword research workflow</h1>
  <p>Build content clusters for SEO teams.</p>
</body></html>
"""
        signals = extract_seo_signals(html)

        self.assertEqual(signals.title, "")
        self.assertEqual(signals.meta_description, "")
        self.assertIn("keyword", signals.keyword_scores)
        self.assertIn("workflow", signals.keyword_scores)

    def test_missing_title_and_description_return_empty_fields(self) -> None:
        html = """<!doctype html>
<html><body>
  <h1>SEO audit checklist</h1>
  <p>Content optimization and competitor research.</p>
</body></html>
"""
        signals = extract_seo_signals(html)

        self.assertEqual(signals.title, "")
        self.assertEqual(signals.meta_description, "")
        self.assertIn("seo audit", signals.keyword_scores)
        self.assertIn("checklist", signals.keyword_scores)


if __name__ == "__main__":
    unittest.main()

