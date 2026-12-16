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
    hops_found: list[CausalHop]
    hop_count: int
    commit_sha_recovered: str | None = None
    commit_match: bool
    context_tokens_used: int
    root_cause: str
    remediation_diff: str
    latency_ms: float
    retrieved_chunks_count: int = 0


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
