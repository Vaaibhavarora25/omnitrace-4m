from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from omnitrace.corpus import build_scenario_bundle, list_scenario_summaries
from omnitrace.models import CompareReport, CompareRequest, RepoAnalyzeRequest
from omnitrace.rag_baseline import analyze_with_rag
from omnitrace.repo_ingest import pack_git_repository
from omnitrace.savant_client import SavantClient

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="omnitrace-4m", version="0.1.0")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "omnitrace-4m"}

    @app.get("/v1/scenarios")
    def get_scenarios() -> dict[str, list[dict[str, str]]]:
        return {"scenarios": list_scenario_summaries()}

    @app.post("/v1/analyze/compare", response_model=CompareReport)
    def compare_analysis(req: CompareRequest) -> CompareReport:
        try:
            bundle = build_scenario_bundle(req.scenario_id, scale=req.scale)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        rag_result = analyze_with_rag(bundle, k=req.rag_k)
        savant_result = SavantClient().analyze(bundle)

        return CompareReport(
            scenario_id=bundle.scenario_id,
            title=bundle.title,
            scale=bundle.scale,
            corpus_chars=bundle.char_count,
            corpus_tokens=bundle.estimated_tokens,
            expected_commit_sha=bundle.offending_commit_sha,
            rag_result=rag_result,
            savant_result=savant_result,
        )

    @app.post("/v1/analyze/repo", response_model=CompareReport)
    def analyze_local_repo(req: RepoAnalyzeRequest) -> CompareReport:
        try:
            bundle = pack_git_repository(
                req.repo_path,
                incident_symptom=req.incident_symptom,
                log_excerpt=req.log_excerpt,
                max_commits=req.max_commits,
                max_files=req.max_files,
            )
            rag_result = analyze_with_rag(bundle, k=req.rag_k)
            savant_result = SavantClient().analyze(bundle, force_live=req.use_live_api)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return CompareReport(
            scenario_id=bundle.scenario_id,
            title=bundle.title,
            scale=bundle.scale,
            corpus_chars=bundle.char_count,
            corpus_tokens=bundle.estimated_tokens,
            expected_commit_sha=bundle.offending_commit_sha,
            rag_result=rag_result,
            savant_result=savant_result,
        )

    return app


app = create_app()
