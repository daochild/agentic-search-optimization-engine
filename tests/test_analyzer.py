from pathlib import Path
import unittest

from seo_agent_cli.analyzer import SeoAnalysisService


FIXTURES = Path(__file__).parent / "fixtures"


class AnalyzerTests(unittest.TestCase):
    def test_builds_result_with_competitor_gaps(self) -> None:
        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[
                str(FIXTURES / "competitor_agency.html"),
                str(FIXTURES / "competitor_content.html"),
            ],
            max_competitors=5,
            max_core_terms=15,
        )

        self.assertGreaterEqual(len(result.niche_hypotheses), 1)
        self.assertEqual(len(result.competitors), 2)
        self.assertTrue(any(item.source == "competitor_gap" for item in result.seo_core))
        self.assertTrue(any("keyword gap analysis" in item.term for item in result.seo_core))
        self.assertIn("Digital marketing and SEO", [item.name for item in result.niche_hypotheses])


if __name__ == "__main__":
    unittest.main()

