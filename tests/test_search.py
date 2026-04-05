from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from seo_agent_cli.cli import main
from seo_agent_cli.search import SearchService
from seo_agent_cli.serp import FileSerpProvider, parse_duckduckgo_html


FIXTURES = Path(__file__).parent / "fixtures"


class SearchTests(unittest.TestCase):
    def test_parses_duckduckgo_html_results(self) -> None:
        html = (FIXTURES / "duckduckgo_search_results.html").read_text(encoding="utf-8")
        results = parse_duckduckgo_html(html, limit=3)

        self.assertEqual(len(results), 3)
        self.assertEqual(results[0].position, 1)
        self.assertIn("AUTO.RIA", results[0].title)
        self.assertEqual(results[0].url, "https://auto.ria.com/uk/car/used/")
        self.assertIn("Продажа автомобилей", results[0].snippet)
        self.assertEqual(results[0].page_type, "listing")

    def test_search_service_uses_file_provider(self) -> None:
        service = SearchService(provider=FileSerpProvider(str(FIXTURES / "duckduckgo_search_results.html")))
        result = service.search(query="купить машину украина", limit=2, preserve_limit=3, geo="ua", language="uk", device="mobile", search_engine="google")

        self.assertEqual(result.query, "купить машину украина")
        self.assertEqual(result.provider, "file")
        self.assertEqual(len(result.results), 3)
        self.assertEqual(len(result.primary_results), 2)
        self.assertEqual(result.context.geo, "ua")
        self.assertEqual(result.context.device, "mobile")

    def test_cli_search_json_output(self) -> None:
        output_path = FIXTURES / "search_report.json"
        if output_path.exists():
            output_path.unlink()

        with patch("seo_agent_cli.cli.create_serp_provider", return_value=FileSerpProvider(str(FIXTURES / "duckduckgo_search_results.html"))):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                exit_code = main(
                    [
                        "search",
                        "--query",
                        "купить машину украина",
                        "--top",
                        "3",
                        "--format",
                        "json",
                        "--output",
                        str(output_path),
                    ]
                )

        self.assertEqual(exit_code, 0)
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["query"], "купить машину украина")
        self.assertEqual(len(payload["results"]), 3)
        self.assertEqual(len(payload["primary_results"]), 3)
        self.assertIn("auto.ria.com", payload["results"][0]["url"])

        output_path.unlink()

    def test_cli_search_writes_default_report_to_data_folder(self) -> None:
        previous_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            os.chdir(temp_dir)
            try:
                with patch("seo_agent_cli.cli.create_serp_provider", return_value=FileSerpProvider(str(FIXTURES / "duckduckgo_search_results.html"))):
                    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                        exit_code = main(
                            [
                                "search",
                                "--query",
                                "купить машину украина",
                                "--top",
                                "3",
                                "--format",
                                "json",
                            ]
                        )

                self.assertEqual(exit_code, 0)
                created = list((Path(temp_dir) / "data").glob("auto-ria_search_*.json"))
                self.assertEqual(len(created), 1)
                payload = json.loads(created[0].read_text(encoding="utf-8"))
                self.assertEqual(payload["query"], "купить машину украина")
            finally:
                os.chdir(previous_cwd)


if __name__ == "__main__":
    unittest.main()

