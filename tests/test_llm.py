from pathlib import Path
import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from seo_agent_cli.analyzer import SeoAnalysisService
from seo_agent_cli.heuristics import infer_niche_hypotheses
from seo_agent_cli.llm import (
    DEFAULT_OLLAMA_MODEL,
    LocalHeuristicLlmProvider,
    NoopLlmProvider,
    OllamaLlmProvider,
    build_cluster_bundles,
    build_prompt,
    create_llm_provider,
)


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


FIXTURES = Path(__file__).parent / "fixtures"


class LlmTests(unittest.TestCase):
    def test_provider_factory(self) -> None:
        self.assertIsInstance(create_llm_provider("local"), LocalHeuristicLlmProvider)
        self.assertIsInstance(create_llm_provider("none"), NoopLlmProvider)
        provider = create_llm_provider("ollama")
        self.assertIsInstance(provider, OllamaLlmProvider)
        self.assertEqual(provider.model, DEFAULT_OLLAMA_MODEL)

    def test_build_prompt_includes_strict_json_contract(self) -> None:
        prompt = build_prompt(
            prompt_key="score_opportunities",
            payload={"opportunities": [{"term": "seo audit"}]},
            response_contract={"type": "object", "required_keys": ["items"]},
        )

        self.assertIn("Prompt key: score_opportunities.", prompt)
        self.assertIn("Prompt version: phase3-v3/score_opportunities.", prompt)
        self.assertIn("Return exactly one valid JSON object.", prompt)
        self.assertIn("Never return null.", prompt)
        self.assertIn("Silently self-check the JSON before answering", prompt)
        self.assertIn('"required_keys": ["items"]', prompt)
        self.assertIn('"term": "seo audit"', prompt)

    def test_local_llm_enrichment_generates_phase3_outputs(self) -> None:
        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[
                str(FIXTURES / "competitor_agency.html"),
                str(FIXTURES / "competitor_content.html"),
            ],
            llm_provider_name="local",
            brief_audience="SEO manager",
            max_core_terms=10,
        )
        self.assertIsNotNone(result.niche_summary)
        self.assertTrue(result.opportunity_scores)
        self.assertTrue(result.gap_explanations)
        self.assertTrue(result.page_recommendations)
        self.assertIsNotNone(result.content_brief)
        self.assertEqual(result.content_brief.audience, "SEO manager")
        self.assertTrue(result.content_brief.sections)

    def test_cluster_bundle_builder_groups_terms(self) -> None:
        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[str(FIXTURES / "competitor_agency.html")],
            llm_provider_name="none",
            max_core_terms=8,
        )
        bundles = build_cluster_bundles(result.seo_core)
        self.assertTrue(bundles)
        self.assertTrue(all(bundle.terms for bundle in bundles))

    def test_cluster_bundle_builder_adds_sitewide_coverage(self) -> None:
        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[str(FIXTURES / "competitor_agency.html")],
            llm_provider_name="none",
            crawl_site=True,
            page_limit=3,
            max_core_terms=10,
        )

        bundles = build_cluster_bundles(result.seo_core, [result.target, *result.crawled_pages])

        self.assertTrue(bundles)
        self.assertTrue(any(bundle.page_count >= 2 for bundle in bundles))
        self.assertTrue(any(bundle.page_types for bundle in bundles))
        self.assertTrue(any(bundle.supporting_pages for bundle in bundles))

    @patch("seo_agent_cli.llm.urlopen")
    def test_ollama_provider_generates_structured_outputs(self, mock_urlopen) -> None:
        responses = [
            {"response": json.dumps({"summary": "Ollama niche summary", "confidence_band": "high", "supporting_evidence": ["seo", "keyword"]})},
            {"response": json.dumps({"items": [{"term": "gap", "score": 88.5, "label": "priority_now", "explanation": "Strong demand."}]})},
            {"response": json.dumps({"items": [{"competitor_url": "file:///competitor", "page_type": "service", "missing_terms": ["gap"], "explanation": "Coverage gap."}]})},
            {"response": json.dumps({"items": [{"cluster": "seo", "recommended_page_type": "landing", "primary_intent": "mixed", "target_terms": ["seo"], "rationale": "Create landing page."}]})},
            {"response": json.dumps({"title": "Ollama brief", "audience": "SEO manager", "search_intent": "mixed", "primary_keywords": ["seo"], "supporting_keywords": ["keyword"], "sections": ["Intro"], "internal_link_ideas": ["Link to /pricing"], "call_to_action": "Request demo"})},
        ]
        mock_urlopen.side_effect = [_FakeResponse(item) for item in responses]

        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[str(FIXTURES / "competitor_agency.html")],
            llm_provider_name="ollama",
            llm_model="deepseek-v3.2:cloud",
            llm_host="http://127.0.0.1:11434",
            max_core_terms=6,
        )

        self.assertEqual(result.niche_summary.summary, "Ollama niche summary")
        self.assertTrue(any(item.term == "gap" and item.score == 88.5 for item in result.opportunity_scores))
        self.assertEqual(result.content_brief.title, "Ollama brief")
        request_payload = json.loads(mock_urlopen.call_args_list[0].args[0].data.decode("utf-8"))
        self.assertEqual(request_payload["model"], "deepseek-v3.2:cloud")
        self.assertIs(request_payload["think"], False)

    @patch("seo_agent_cli.llm.urlopen")
    def test_ollama_provider_parses_markdown_wrapped_json(self, mock_urlopen) -> None:
        responses = [
            {"response": "```json\n{\"summary\": \"Wrapped summary\", \"confidence_band\": \"medium\", \"supporting_evidence\": [\"seo\", \"audit\"]}\n```"},
            {"response": "Here is the JSON you asked for: {\"items\": [{\"term\": \"gap\", \"score\": 77, \"label\": \"priority_now\", \"explanation\": \"High-value term.\"}]}"},
            {"response": json.dumps({"items": [{"competitor_url": "file:///competitor", "page_type": "service", "missing_terms": ["audit"], "explanation": "Missing service coverage."}]})},
            {"response": json.dumps({"items": [{"cluster": "gap", "recommended_page_type": "landing", "primary_intent": "commercial", "target_terms": ["gap", "keyword gap"], "rationale": "Best converted with a landing page."}]})},
            {"response": json.dumps({"title": "Wrapped brief", "audience": "SEO manager", "search_intent": "commercial", "primary_keywords": ["gap"], "supporting_keywords": ["keyword gap"], "sections": ["Overview", "Pricing"], "internal_link_ideas": ["Link to /services/gap-analysis"], "call_to_action": "Book an audit"})},
        ]
        mock_urlopen.side_effect = [_FakeResponse(item) for item in responses]

        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[str(FIXTURES / "competitor_agency.html")],
            llm_provider_name="ollama",
            llm_model="deepseek-v3.2:cloud",
            llm_host="http://127.0.0.1:11434",
            max_core_terms=6,
        )

        self.assertEqual(result.niche_summary.summary, "Wrapped summary")
        self.assertTrue(any(item.term == "gap" and item.score == 77.0 for item in result.opportunity_scores))
        self.assertEqual(result.content_brief.title, "Wrapped brief")

    @patch("seo_agent_cli.llm.urlopen")
    def test_ollama_retries_invalid_json_once(self, mock_urlopen) -> None:
        mock_urlopen.side_effect = [
            _FakeResponse({"response": "not valid json"}),
            _FakeResponse(
                {
                    "response": json.dumps(
                        {
                            "summary": "Recovered summary",
                            "confidence_band": "high",
                            "supporting_evidence": ["seo", "keyword"],
                        }
                    )
                }
            ),
        ]

        service = SeoAnalysisService()
        target_page = service.analyze_page(str(FIXTURES / "target_site.html"))
        hypotheses = infer_niche_hypotheses(target_page.keyword_scores)
        provider = create_llm_provider("ollama", model="deepseek-v3.2:cloud", host="http://127.0.0.1:11434")

        result = provider.summarize_niche(hypotheses, target_page)

        self.assertEqual(result.summary, "Recovered summary")
        self.assertEqual(mock_urlopen.call_count, 2)
        retry_payload = json.loads(mock_urlopen.call_args_list[1].args[0].data.decode("utf-8"))
        self.assertIn("Retry instruction:", retry_payload["prompt"])

    @patch("seo_agent_cli.llm.urlopen", side_effect=URLError("connection refused"))
    def test_ollama_failure_falls_back_to_local(self, mock_urlopen) -> None:
        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[str(FIXTURES / "competitor_agency.html")],
            llm_provider_name="ollama",
            llm_model="deepseek-v3.2:cloud",
        )

        self.assertIsNotNone(result.niche_summary)
        self.assertTrue(any("Ollama enrichment failed; falling back to local provider." in warning for warning in result.warnings))
        self.assertTrue(result.content_brief.title.startswith("Content brief:"))

    @patch("seo_agent_cli.llm.urlopen", side_effect=TimeoutError("timed out"))
    def test_ollama_timeout_falls_back_to_local(self, mock_urlopen) -> None:
        service = SeoAnalysisService()
        result = service.analyze(
            target_source=str(FIXTURES / "target_site.html"),
            competitor_sources=[str(FIXTURES / "competitor_agency.html")],
            llm_provider_name="ollama",
            llm_model="deepseek-v3.2:cloud",
            llm_timeout=1,
        )

        self.assertIsNotNone(result.niche_summary)
        self.assertTrue(any("Ollama enrichment failed; falling back to local provider." in warning for warning in result.warnings))
        self.assertTrue(result.content_brief.title.startswith("Content brief:"))


if __name__ == "__main__":
    unittest.main()
