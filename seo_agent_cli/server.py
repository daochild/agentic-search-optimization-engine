from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .jobs import JobManager, job_to_api


class AnalyzeJobRequest(BaseModel):
    target_source: str = Field(..., description="Target domain, URL, local file path, or file:// URI.")
    competitor_sources: list[str] = Field(default_factory=list)
    serp_file: str | None = None
    query: str | None = None
    serp_provider_name: str = "duckduckgo"
    serp_source: str | None = None
    geo: str | None = None
    language: str | None = None
    device: str | None = None
    search_engine: str | None = None
    crawl_site: bool = False
    page_limit: int = 1
    llm_provider_name: str = "local"
    llm_model: str | None = None
    llm_host: str | None = None
    llm_timeout: int | None = None
    brief_audience: str = "marketing team"
    max_competitors: int = 5
    max_core_terms: int = 20
    timeout: int = 10


class SearchJobRequest(BaseModel):
    query: str
    limit: int = 5
    preserve_limit: int = 10
    analyze_pages: bool = False
    timeout: int = 10
    geo: str | None = None
    language: str | None = None
    device: str | None = None
    search_engine: str | None = None
    provider: str = "duckduckgo"
    serp_source: str | None = None


class JobEnvelope(BaseModel):
    job: dict[str, Any]


def create_app(job_manager: JobManager | None = None) -> FastAPI:
    manager = job_manager or JobManager.default()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        manager.start()
        app.state.job_manager = manager
        yield
        manager.stop()

    app = FastAPI(
        title="Agentic Search Optimization Engine",
        version="0.4.0",
        description="Phase 4 backend MVP with async jobs, artifact exports, and SEO analysis/search APIs.",
        lifespan=lifespan,
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/jobs")
    def list_jobs(request: Request) -> dict[str, Any]:
        manager = get_job_manager(request)
        return {"jobs": [job_to_api(item) for item in manager.list_jobs()]}

    @app.post("/api/v1/jobs/analyze", status_code=status.HTTP_202_ACCEPTED, response_model=JobEnvelope)
    def submit_analyze_job(payload: AnalyzeJobRequest, request: Request) -> dict[str, Any]:
        manager = get_job_manager(request)
        job = manager.submit_analyze(payload.model_dump())
        return {"job": job_to_api(job)}

    @app.post("/api/v1/jobs/search", status_code=status.HTTP_202_ACCEPTED, response_model=JobEnvelope)
    def submit_search_job(payload: SearchJobRequest, request: Request) -> dict[str, Any]:
        manager = get_job_manager(request)
        job = manager.submit_search(payload.model_dump())
        return {"job": job_to_api(job)}

    @app.get("/api/v1/jobs/{job_id}", response_model=JobEnvelope)
    def get_job(job_id: str, request: Request) -> dict[str, Any]:
        manager = get_job_manager(request)
        try:
            job = manager.require_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}") from exc
        return {"job": job_to_api(job)}

    @app.get("/api/v1/jobs/{job_id}/result")
    def get_job_result(job_id: str, request: Request) -> dict[str, Any]:
        manager = get_job_manager(request)
        try:
            job = manager.require_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}") from exc
        if job.status == "failed":
            raise HTTPException(status_code=409, detail=job.error or "Job failed.")
        if job.status != "succeeded":
            raise HTTPException(status_code=409, detail=f"Job status is {job.status}; result is not ready.")
        return manager.load_result(job_id)

    @app.get("/api/v1/jobs/{job_id}/artifacts")
    def list_job_artifacts(job_id: str, request: Request) -> dict[str, Any]:
        manager = get_job_manager(request)
        try:
            job = manager.require_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}") from exc
        return {
            "job_id": job_id,
            "kind": job.kind,
            "artifacts": {
                key: {
                    "filename": Path(path).name,
                    "download_url": f"/api/v1/jobs/{job_id}/artifacts/{key}",
                }
                for key, path in job.artifacts.items()
            },
        }

    @app.get("/api/v1/jobs/{job_id}/artifacts/{artifact_name}")
    def get_job_artifact(job_id: str, artifact_name: str, request: Request) -> FileResponse:
        manager = get_job_manager(request)
        try:
            job = manager.require_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}") from exc
        if artifact_name not in job.artifacts:
            raise HTTPException(status_code=404, detail=f"Artifact not found: {artifact_name}")
        path = Path(job.artifacts[artifact_name])
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Artifact file missing: {artifact_name}")
        return FileResponse(path, filename=path.name)

    return app


def get_job_manager(request: Request) -> JobManager:
    manager = getattr(request.app.state, "job_manager", None)
    if manager is None:
        raise HTTPException(status_code=500, detail="Job manager is not configured.")
    return manager

