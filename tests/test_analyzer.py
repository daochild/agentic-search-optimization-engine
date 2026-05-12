from pathlib import Path
import unittest

from seo_agent_cli.analyzer import SeoAnalysisService
from seo_agent_cli.heuristics import infer_niche_hypotheses


FIXTURES = Path(__file__).parent / "fixtures"


class AnalyzerTests(unittest.TestCase):
    def test_infer_niche_prioritizes_defi_analytics_over_generic_saas(self) -> None:
        hypotheses = infer_niche_hypotheses(
            {
                "defi": 20.0,
                "crypto": 8.5,
                "analytics": 7.5,
                "dashboard": 7.0,
                "tvl": 10.5,
                "revenue": 26.5,
                "fees": 22.5,
                "yields": 20.5,
                "chains": 38.0,
                "protocols": 7.5,
                "stablecoins": 11.5,
                "token": 10.0,
                "api": 4.0,
            }
        )

        self.assertTrue(hypotheses)
        self.assertEqual(hypotheses[0].name, "DeFi and crypto analytics")
        self.assertIn("defi", hypotheses[0].evidence)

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
        self.assertIsNotNone(result.niche_summary)
        self.assertTrue(result.opportunity_scores)
        self.assertIsNotNone(result.content_brief)

    def test_analyze_page_warns_on_empty_title_and_description(self) -> None:
        html_path = FIXTURES / "empty_meta_page.html"
        html_path.write_text(
            """<!doctype html>
<html><head><title> </title><meta name="description" content=" "></head>
<body><p>Only body text without headings.</p></body></html>
""",
            encoding="utf-8",
        )
        try:
            service = SeoAnalysisService()
            page = service.analyze_page(str(html_path))

            self.assertEqual(page.title, "")
            self.assertEqual(page.meta_description, "")
            self.assertTrue(any("Title could not be extracted" in warning for warning in page.warnings))
            self.assertTrue(any("No H1/H2/H3 headings" in warning for warning in page.warnings))
        finally:
            html_path.unlink(missing_ok=True)

    def test_query_driven_analyze_uses_serp_shortlist_and_crawl(self) -> None:
        serp_fixture = FIXTURES / "local_query_results.html"
        competitor_one = (FIXTURES / "competitor_agency.html").resolve().as_uri()
        competitor_two = (FIXTURES / "competitor_content.html").resolve().as_uri()
        try:
            serp_fixture.write_text(
                f"""<!doctype html>
<html><body>
  <div class=\"result\"><a class=\"result__a\" href=\"{competitor_one}\">SEO agency results</a><div class=\"result__snippet\">SEO service and keyword gap analysis.</div></div>
  <div class=\"result\"><a class=\"result__a\" href=\"{competitor_two}\">Content cluster results</a><div class=\"result__snippet\">Content briefs and topic clusters.</div></div>
</body></html>""",
                encoding="utf-8",
            )

            service = SeoAnalysisService()
            result = service.analyze(
                target_source=str(FIXTURES / "target_site.html"),
                query="купить машину украина",
                serp_provider_name="file",
                serp_source=str(serp_fixture),
                geo="ua",
                language="uk",
                device="mobile",
                search_engine="google",
                crawl_site=True,
                page_limit=3,
                max_competitors=5,
                max_core_terms=12,
            )

            self.assertEqual(result.query, "купить машину украина")
            self.assertIsNotNone(result.search_result)
            self.assertEqual(result.search_result.context.geo, "ua")
            self.assertEqual(len(result.search_result.results), 2)
            self.assertEqual(len(result.competitors), 2)
            self.assertGreaterEqual(len(result.crawled_pages), 1)
            self.assertTrue(all(page.page_type for page in result.crawled_pages))
            self.assertTrue(result.cluster_bundles)
            self.assertTrue(any(bundle.page_count >= 2 for bundle in result.cluster_bundles))
            self.assertTrue(any(bundle.supporting_pages for bundle in result.cluster_bundles))
        finally:
            serp_fixture.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()

