from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from queue import Empty, Queue
import threading
from typing import Any, Callable, Literal
from uuid import uuid4

from .analyzer import SeoAnalysisService
from .reporters import (
    DEFAULT_DATA_DIR,
    derive_report_slug,
    render_analysis,
    render_analysis_csv,
    render_analysis_markdown,
    render_search_csv,
    render_search_markdown,
    render_search_result,
    to_builtin,
)
from .search import SearchService
from .serp import create_serp_provider

JobKind = Literal["analyze", "search"]
JobStatus = Literal["queued", "running", "succeeded", "failed"]


@dataclass(slots=True)
class JobRecord:
    job_id: str
    kind: JobKind
    status: JobStatus
    created_at: str
    params: dict[str, Any]
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    artifacts: dict[str, str] = field(default_factory=dict)
    result_preview: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FileJobStore:
    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir)
        self.jobs_dir = self.root_dir / "jobs"
        self.artifacts_dir = self.root_dir / "artifacts"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def create_job(self, kind: JobKind, params: dict[str, Any]) -> JobRecord:
        job = JobRecord(
            job_id=uuid4().hex,
            kind=kind,
            status="queued",
            created_at=utcnow(),
            params=params,
        )
        self.save_job(job)
        return job

    def save_job(self, job: JobRecord) -> JobRecord:
        with self._lock:
            path = self._job_path(job.job_id)
            temp_path = path.with_suffix(".tmp")
            temp_path.write_text(json.dumps(job.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            temp_path.replace(path)
        return job

    def load_job(self, job_id: str) -> JobRecord | None:
        path = self._job_path(job_id)
        if not path.exists():
            return None
        with self._lock:
            payload = json.loads(path.read_text(encoding="utf-8"))
        return JobRecord(**payload)

    def list_jobs(self) -> list[JobRecord]:
        items: list[JobRecord] = []
        with self._lock:
            for path in sorted(self.jobs_dir.glob("*.json"), reverse=True):
                payload = json.loads(path.read_text(encoding="utf-8"))
                items.append(JobRecord(**payload))
        return items

    def write_artifact(self, job_id: str, name: str, content: str) -> Path:
        path = self.artifact_dir(job_id) / name
        path.write_text(content, encoding="utf-8")
        return path

    def artifact_dir(self, job_id: str) -> Path:
        path = self.artifacts_dir / job_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def read_json_artifact(self, job_id: str, name: str) -> dict[str, Any]:
        path = self.artifact_dir(job_id) / name
        return json.loads(path.read_text(encoding="utf-8"))

    def artifact_path(self, job_id: str, artifact_name: str) -> Path | None:
        path = self.artifact_dir(job_id) / artifact_name
        return path if path.exists() else None

    def _job_path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"


class JobManager:
    def __init__(
        self,
        *,
        store: FileJobStore,
        analyzer_service: SeoAnalysisService | None = None,
        search_service_factory: Callable[..., SearchService] | None = None,
    ) -> None:
        self.store = store
        self.analyzer_service = analyzer_service or SeoAnalysisService()
        self.search_service_factory = search_service_factory or default_search_service_factory
        self._queue: Queue[tuple[str, JobKind]] = Queue()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._worker_lock = threading.Lock()

    @classmethod
    def default(cls, root_dir: str | Path = DEFAULT_DATA_DIR) -> "JobManager":
        return cls(store=FileJobStore(root_dir))

    def start(self) -> None:
        with self._worker_lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, name="seo-agent-job-worker", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        with self._worker_lock:
            if not self._thread:
                return
            self._stop_event.set()
            self._queue.put(("", "analyze"))
            self._thread.join(timeout=timeout)
            self._thread = None

    def submit_analyze(self, params: dict[str, Any]) -> JobRecord:
        return self._submit("analyze", params)

    def submit_search(self, params: dict[str, Any]) -> JobRecord:
        return self._submit("search", params)

    def get_job(self, job_id: str) -> JobRecord | None:
        return self.store.load_job(job_id)

    def list_jobs(self) -> list[JobRecord]:
        return self.store.list_jobs()

    def load_result(self, job_id: str) -> dict[str, Any]:
        job = self.require_job(job_id)
        if job.status != "succeeded":
            raise ValueError(f"Job {job_id} is not finished successfully.")
        json_path = job.artifacts.get("json")
        if not json_path:
            raise ValueError(f"Job {job_id} has no JSON artifact.")
        return json.loads(Path(json_path).read_text(encoding="utf-8"))

    def require_job(self, job_id: str) -> JobRecord:
        job = self.get_job(job_id)
        if job is None:
            raise KeyError(job_id)
        return job

    def _submit(self, kind: JobKind, params: dict[str, Any]) -> JobRecord:
        job = self.store.create_job(kind, params)
        self._queue.put((job.job_id, kind))
        return job

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                job_id, kind = self._queue.get(timeout=0.2)
            except Empty:
                continue
            if not job_id:
                continue
            try:
                self._execute(job_id, kind)
            finally:
                self._queue.task_done()

    def _execute(self, job_id: str, kind: JobKind) -> None:
        job = self.require_job(job_id)
        job.status = "running"
        job.started_at = utcnow()
        job.error = None
        self.store.save_job(job)
        try:
            if kind == "analyze":
                result = self.analyzer_service.analyze(**job.params)
                json_content = render_analysis(result, output_format="json")
                text_content = render_analysis(result, output_format="text")
                markdown_content = render_analysis_markdown(result)
                csv_content = render_analysis_csv(result)
                slug = derive_report_slug(result.target_url, fallback="website")
                job.result_preview = {
                    "target_url": result.target_url,
                    "competitor_count": len(result.competitors),
                    "seo_core_count": len(result.seo_core),
                }
            else:
                result = self._run_search(job.params)
                json_content = render_search_result(result, output_format="json")
                text_content = render_search_result(result, output_format="text")
                markdown_content = render_search_markdown(result)
                csv_content = render_search_csv(result)
                lead_source = next((item.url for item in result.primary_results), None) or next((item.url for item in result.results), None) or result.query
                slug = derive_report_slug(lead_source, fallback=result.query or "website")
                job.result_preview = {
                    "query": result.query,
                    "results_count": len(result.results),
                    "primary_count": len(result.primary_results),
                }

            report_kind = "analysis" if kind == "analyze" else "search"
            date_stamp = report_date_for_job(result.generated_at)
            job.artifacts = {
                "json": str(self.store.write_artifact(job.job_id, f"{slug}_{report_kind}_{date_stamp}.json", json_content)),
                "text": str(self.store.write_artifact(job.job_id, f"{slug}_{report_kind}_{date_stamp}.txt", text_content)),
                "markdown": str(self.store.write_artifact(job.job_id, f"{slug}_{report_kind}_{date_stamp}.md", markdown_content)),
                "csv": str(self.store.write_artifact(job.job_id, f"{slug}_{report_kind}_{date_stamp}.csv", csv_content)),
            }
            job.status = "succeeded"
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)
        finally:
            job.finished_at = utcnow()
            self.store.save_job(job)

    def _run_search(self, params: dict[str, Any]):
        payload = dict(params)
        provider_name = payload.pop("provider", "duckduckgo")
        serp_source = payload.pop("serp_source", None)
        service = self.search_service_factory(provider_name=provider_name, serp_source=serp_source)
        return service.search(**payload)


def default_search_service_factory(*, provider_name: str, serp_source: str | None = None) -> SearchService:
    provider = create_serp_provider(provider_name, source=serp_source)
    return SearchService(provider=provider)


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def report_date_for_job(generated_at: str) -> str:
    try:
        return datetime.fromisoformat(generated_at).strftime("%Y%m%d")
    except ValueError:
        return generated_at[:10].replace("-", "") or "unknown-date"


def job_to_api(job: JobRecord) -> dict[str, Any]:
    payload = job.to_dict()
    payload["artifacts"] = {
        key: Path(value).name
        for key, value in payload.get("artifacts", {}).items()
    }
    return to_builtin(payload)

