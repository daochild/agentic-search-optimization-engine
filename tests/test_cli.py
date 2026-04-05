from pathlib import Path
import json
import unittest

from seo_agent_cli.cli import main


FIXTURES = Path(__file__).parent / "fixtures"


class CliTests(unittest.TestCase):
    def test_cli_json_output(self) -> None:
        output_path = FIXTURES / "report.json"
        if output_path.exists():
            output_path.unlink()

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

        output_path.unlink()

    def test_cli_reads_competitors_from_serp_file(self) -> None:
        output_path = FIXTURES / "report_from_serp.json"
        if output_path.exists():
            output_path.unlink()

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


if __name__ == "__main__":
    unittest.main()

