from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import tempfile
import unittest

from seo_agent_cli.cli import build_parser, main


FIXTURES = Path(__file__).parent / "fixtures"


class CliTests(unittest.TestCase):
    def test_cli_parser_accepts_llm_timeout(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "analyze",
                "--site",
                str(FIXTURES / "target_site.html"),
                "--llm-provider",
                "ollama",
                "--llm-timeout",
                "250",
            ]
        )

        self.assertEqual(args.llm_provider, "ollama")
        self.assertEqual(args.llm_timeout, 250)

    def test_cli_parser_accepts_serve_mode(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "serve",
                "--host",
                "0.0.0.0",
                "--port",
                "9000",
                "--artifacts-dir",
                "phase4-artifacts",
            ]
        )

        self.assertEqual(args.command, "serve")
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 9000)
        self.assertEqual(args.artifacts_dir, "phase4-artifacts")

    def test_cli_parser_defaults_serve_artifacts_to_data(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["serve"])

        self.assertEqual(args.artifacts_dir, "data")

    def test_cli_analyze_writes_default_report_to_data_folder(self) -> None:
        previous_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            os.chdir(temp_dir)
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    exit_code = main(
                        [
                            "analyze",
                            "--site",
                            str((FIXTURES / "target_site.html").resolve()),
                            "--competitor",
                            str((FIXTURES / "competitor_agency.html").resolve()),
                            "--llm-provider",
                            "none",
                            "--format",
                            "json",
                        ]
                    )

                self.assertEqual(exit_code, 0)
                created = list((Path(temp_dir) / "data").glob("target-site_analysis_*.json"))
                self.assertEqual(len(created), 1)
                payload = json.loads(created[0].read_text(encoding="utf-8"))
                self.assertIn("seo_core", payload)
            finally:
                os.chdir(previous_cwd)

    def test_cli_json_output(self) -> None:
        output_path = FIXTURES / "report.json"
        if output_path.exists():
            output_path.unlink()

        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            exit_code = main(
                [
                    "analyze",
                    "--site",
                    str(FIXTURES / "target_site.html"),
                    "--competitor",
                    str(FIXTURES / "competitor_agency.html"),
                    "--format",
                    "json",
                    "--output",
                    str(output_path),
                ]
            )

        self.assertEqual(exit_code, 0)
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertIn("seo_core", payload)
        self.assertEqual(payload["target"]["source"], str(FIXTURES / "target_site.html"))
        self.assertIn("niche_summary", payload)
        self.assertIn("content_brief", payload)

        output_path.unlink()

    def test_cli_reads_competitors_from_serp_file(self) -> None:
        output_path = FIXTURES / "report_from_serp.json"
        if output_path.exists():
            output_path.unlink()

        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            exit_code = main(
                [
                    "analyze",
                    "--site",
                    str(FIXTURES / "target_site.html"),
                    "--serp-file",
                    str(FIXTURES / "serp_results.json"),
                    "--format",
                    "json",
                    "--output",
                    str(output_path),
                ]
            )

        self.assertEqual(exit_code, 0)
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(len(payload["competitors"]), 2)

        output_path.unlink()

    def test_cli_analyze_with_query_and_file_provider(self) -> None:
        output_path = FIXTURES / "report_from_query.json"
        serp_fixture = FIXTURES / "cli_local_query_results.html"
        if output_path.exists():
            output_path.unlink()

        try:
            serp_fixture.write_text(
                f"""<!doctype html>
<html><body>
  <div class=\"result\"><a class=\"result__a\" href=\"{(FIXTURES / 'competitor_agency.html').resolve().as_uri()}\">Agency SERP result</a><div class=\"result__snippet\">Keyword gap analysis and SEO services.</div></div>
  <div class=\"result\"><a class=\"result__a\" href=\"{(FIXTURES / 'competitor_content.html').resolve().as_uri()}\">Content SERP result</a><div class=\"result__snippet\">Topic clusters and content briefs.</div></div>
</body></html>""",
                encoding="utf-8",
            )

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                exit_code = main(
                    [
                        "analyze",
                        "--site",
                        str(FIXTURES / "target_site.html"),
                        "--query",
                        "купить машину украина",
                        "--provider",
                        "file",
                        "--serp-source",
                        str(serp_fixture),
                        "--geo",
                        "ua",
                        "--language",
                        "uk",
                        "--device",
                        "mobile",
                        "--search-engine",
                        "google",
                        "--llm-provider",
                        "none",
                        "--format",
                        "json",
                        "--output",
                        str(output_path),
                    ]
                )

            self.assertEqual(exit_code, 0)
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["query"], "купить машину украина")
            self.assertEqual(payload["search_result"]["context"]["geo"], "ua")
            self.assertEqual(len(payload["competitors"]), 2)
            self.assertEqual(payload["niche_summary"]["summary"], "LLM enrichment disabled.")
        finally:
            output_path.unlink(missing_ok=True)
            serp_fixture.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()

