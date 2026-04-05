from __future__ import annotations

from pathlib import Path
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from seo_agent_cli.jobs import FileJobStore, JobManager
from seo_agent_cli.server import create_app


FIXTURES = Path(__file__).parent / "fixtures"


class ServerTests(unittest.TestCase):
    def test_health_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            app = create_app(JobManager(store=FileJobStore(temp_dir)))
            with TestClient(app) as client:
                response = client.get("/health")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "ok")

    def test_analyze_job_lifecycle_and_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            app = create_app(JobManager(store=FileJobStore(temp_dir)))
            with TestClient(app) as client:
                created = client.post(
                    "/api/v1/jobs/analyze",
                    json={
                        "target_source": str(FIXTURES / "target_site.html"),
                        "competitor_sources": [str(FIXTURES / "competitor_agency.html")],
                        "llm_provider_name": "none",
                        "max_core_terms": 8,
                    },
                )
                self.assertEqual(created.status_code, 202)
                job_id = created.json()["job"]["job_id"]

                job = self._wait_for_job(client, job_id)
                self.assertEqual(job["status"], "succeeded")
                self.assertEqual(job["kind"], "analyze")
                self.assertIn("json", job["artifacts"])
                self.assertIn("markdown", job["artifacts"])
                self.assertIn("csv", job["artifacts"])
                self.assertTrue(job["artifacts"]["json"].startswith("target-site_analysis_"))
                self.assertTrue(job["artifacts"]["json"].endswith(".json"))

                result = client.get(f"/api/v1/jobs/{job_id}/result")
                self.assertEqual(result.status_code, 200)
                payload = result.json()
                self.assertIn("seo_core", payload)
                self.assertEqual(payload["target"]["source"], str(FIXTURES / "target_site.html"))

                artifacts = client.get(f"/api/v1/jobs/{job_id}/artifacts")
                self.assertEqual(artifacts.status_code, 200)
                self.assertIn("markdown", artifacts.json()["artifacts"])

                markdown = client.get(f"/api/v1/jobs/{job_id}/artifacts/markdown")
                self.assertEqual(markdown.status_code, 200)
                self.assertIn("# SEO analysis", markdown.text)

                csv_artifact = Path(temp_dir) / "artifacts" / job_id / job["artifacts"]["csv"]
                self.assertTrue(csv_artifact.exists())

    def test_search_job_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            app = create_app(JobManager(store=FileJobStore(temp_dir)))
            with TestClient(app) as client:
                created = client.post(
                    "/api/v1/jobs/search",
                    json={
                        "query": "купить машину украина",
                        "limit": 2,
                        "preserve_limit": 3,
                        "provider": "file",
                        "serp_source": str(FIXTURES / "duckduckgo_search_results.html"),
                        "geo": "ua",
                        "language": "uk",
                    },
                )
                self.assertEqual(created.status_code, 202)
                job_id = created.json()["job"]["job_id"]

                job = self._wait_for_job(client, job_id)
                self.assertEqual(job["status"], "succeeded")
                self.assertEqual(job["kind"], "search")
                self.assertTrue(job["artifacts"]["json"].startswith("auto-ria_search_"))
                self.assertTrue(job["artifacts"]["json"].endswith(".json"))

                result = client.get(f"/api/v1/jobs/{job_id}/result")
                self.assertEqual(result.status_code, 200)
                payload = result.json()
                self.assertEqual(payload["query"], "купить машину украина")
                self.assertEqual(len(payload["results"]), 3)

                csv_download = client.get(f"/api/v1/jobs/{job_id}/artifacts/csv")
                self.assertEqual(csv_download.status_code, 200)
                self.assertIn("position,title,url", csv_download.text)

    def _wait_for_job(self, client: TestClient, job_id: str, timeout_seconds: float = 5.0) -> dict:
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            response = client.get(f"/api/v1/jobs/{job_id}")
            self.assertEqual(response.status_code, 200)
            payload = response.json()["job"]
            if payload["status"] in {"succeeded", "failed"}:
                return payload
            time.sleep(0.05)
        self.fail(f"Job {job_id} did not finish within {timeout_seconds} seconds")


if __name__ == "__main__":
    unittest.main()

