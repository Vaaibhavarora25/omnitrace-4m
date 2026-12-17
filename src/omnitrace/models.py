from __future__ import annotations

from pydantic import BaseModel, Field


class CausalHop(BaseModel):
    hop_index: int = Field(..., ge=1, le=4)
    service: str
    timestamp: str
    evidence: str
    correlation_id: str


class CrashScenarioBundle(BaseModel):
    scenario_id: str
    title: str
    scale: str
    offending_commit_sha: str
    expected_hops: list[CausalHop]
    telemetry_text: str
    char_count: int
    estimated_tokens: int


class AnalysisResult(BaseModel):
    method: str
    execution_mode: str = "offline_deterministic"
    hops_found: list[CausalHop]
    hop_count: int
    commit_sha_recovered: str | None = None
    commit_match: bool
    context_tokens_used: int
    api_tokens_reported: int | None = None
    root_cause: str
    remediation_diff: str
    latency_ms: float
    retrieved_chunks_count: int = 0


class RepoAnalyzeRequest(BaseModel):
    repo_path: str
    incident_symptom: str = "Analyze recent commits and source files for potential production regression risks."
    log_excerpt: str = ""
    max_commits: int = Field(default=20, ge=1, le=100)
    max_files: int = Field(default=120, ge=1, le=500)
    rag_k: int = Field(default=5, ge=1, le=20)
    use_live_api: bool = False


class CompareRequest(BaseModel):
    scenario_id: str
    scale: str = "demo_200k"
    rag_k: int = 5


class CompareReport(BaseModel):
    scenario_id: str
    title: str
    scale: str
    corpus_chars: int
    corpus_tokens: int
    expected_commit_sha: str
    rag_result: AnalysisResult
    savant_result: AnalysisResult
