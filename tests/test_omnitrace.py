"""Automated tests for omnitrace-4m corpus, RAG baseline, live SubQ Savant JSON client, and repo ingestion."""

from __future__ import annotations

import json
import pathlib
from fastapi.testclient import TestClient
import pytest

from eval.context_vs_rag_eval import run_evaluation
from omnitrace.api import create_app
from omnitrace.corpus import SCENARIO_SPECS, build_all_scenarios, build_scenario_bundle
from omnitrace.rag_baseline import analyze_with_rag
from omnitrace.repo_ingest import pack_git_repository
from omnitrace.savant_client import SUBQ_MODEL, SUBQ_RESPONSES_URL, SavantClient, analyze_full_context


def test_corpus_scenarios_and_scales() -> None:
    demo_bundles = build_all_scenarios(scale="demo_200k")
    assert len(demo_bundles) == 5
    for bundle in demo_bundles:
        assert 8000 <= bundle.char_count <= 30000
        assert len(bundle.expected_hops) == 4
        assert len(bundle.offending_commit_sha) == 6

    mid_bundle = build_scenario_bundle(SCENARIO_SPECS[0].scenario_id, scale="scale_1m")
    assert mid_bundle.char_count >= 900_000

    full_bundle = build_scenario_bundle(SCENARIO_SPECS[0].scenario_id, scale="full_4m")
    assert full_bundle.char_count >= 2_000_000
    assert full_bundle.estimated_tokens >= 500_000


def test_rag_baseline_misses_distant_hops() -> None:
    bundles = build_all_scenarios(scale="demo_200k")
    for bundle in bundles:
        rag_k5 = analyze_with_rag(bundle, k=5)
        assert rag_k5.hop_count < 4
        assert rag_k5.commit_match is False
        assert rag_k5.commit_sha_recovered is None

        rag_k10 = analyze_with_rag(bundle, k=10)
        assert rag_k10.hop_count < 4
        assert rag_k10.commit_match is False


def test_full_context_recovers_all_4_hops_offline() -> None:
    bundles = build_all_scenarios(scale="demo_200k")
    for bundle in bundles:
        result = analyze_full_context(bundle)
        assert result.execution_mode == "offline_deterministic"
        assert result.hop_count == 4
        assert result.commit_match is True
        assert result.commit_sha_recovered == bundle.offending_commit_sha
        assert [h.hop_index for h in result.hops_found] == [1, 2, 3, 4]
        assert "--- a/" in result.remediation_diff


def test_savant_client_parses_live_json_without_regex_cheat() -> None:
    captured: dict = {}

    def mock_transport(url: str, headers: dict[str, str], payload: dict) -> dict:
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = payload
        return {
            "output_text": json.dumps(
                {
                    "commit_sha": "c84f1a",
                    "root_cause": "Commit c84f1a set max_idle_conns = 0, exhausting pg-primary.",
                    "remediation_diff": "- max_idle_conns = 0\n+ max_idle_conns = 32",
                    "hops": [
                        {"hop_index": 1, "service": "git-commit-diff", "timestamp": "07:55Z", "evidence": "c84f1a diff", "correlation_id": "checkout_pool_max_idle"},
                        {"hop_index": 2, "service": "checkout-api", "timestamp": "08:14Z", "evidence": "churn", "correlation_id": "req_trace_c84f1a_9921"},
                        {"hop_index": 3, "service": "pg-primary", "timestamp": "08:15Z", "evidence": "ShareLock", "correlation_id": "span_blk_7741"},
                        {"hop_index": 4, "service": "edge-gateway", "timestamp": "08:15Z", "evidence": "HTTP 503", "correlation_id": "span_blk_7741"},
                    ],
                }
            ),
            "usage": {"total_tokens": 14820},
        }

    client = SavantClient(api_key="test-subq-key", transport=mock_transport)
    bundle = build_scenario_bundle(SCENARIO_SPECS[0].scenario_id, scale="demo_200k")
    result = client.analyze(bundle, force_live=True)

    assert captured["url"] == SUBQ_RESPONSES_URL
    assert captured["headers"]["Authorization"] == "Bearer test-subq-key"
    assert captured["payload"]["model"] == SUBQ_MODEL
    assert result.execution_mode == "live_subq_savant"
    assert result.api_tokens_reported == 14820
    assert result.context_tokens_used == 14820
    assert result.hop_count == 4
    assert result.commit_match is True
    assert result.commit_sha_recovered == "c84f1a"
    assert "max_idle_conns = 32" in result.remediation_diff


def test_savant_client_force_live_requires_key(monkeypatch) -> None:
    monkeypatch.delenv("SUBQ_API_KEY", raising=False)
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)
    client = SavantClient(api_key=None)
    assert client.api_key is None
    bundle = build_scenario_bundle(SCENARIO_SPECS[0].scenario_id, scale="demo_200k")
    with pytest.raises(RuntimeError):
        client.analyze(bundle, force_live=True)


def test_pack_real_git_repository() -> None:
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    bundle = pack_git_repository(
        repo_root,
        incident_symptom="Compare endpoint latency check",
        log_excerpt="ERROR /v1/analyze/compare returned 503 under load",
        max_commits=5,
        max_files=30,
    )
    assert bundle.scale == "real_repo"
    assert bundle.char_count > 2000
    assert "=== GIT COMMIT HISTORY" in bundle.telemetry_text
    assert "ERROR /v1/analyze/compare" in bundle.telemetry_text


def test_fastapi_health_scenarios_and_repo_endpoint() -> None:
    client = TestClient(create_app())

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert "omnitrace-4m" in index_resp.text

    scn_resp = client.get("/v1/scenarios")
    assert scn_resp.status_code == 200
    assert len(scn_resp.json()["scenarios"]) == 5

    repo_root = str(pathlib.Path(__file__).resolve().parents[1])
    repo_resp = client.post(
        "/v1/analyze/repo",
        json={"repo_path": repo_root, "incident_symptom": "Check recent commits", "use_live_api": False},
    )
    assert repo_resp.status_code == 200
    assert repo_resp.json()["scale"] == "real_repo"
    assert repo_resp.json()["savant_result"]["execution_mode"] == "offline_deterministic"


def test_fastapi_analyze_compare() -> None:
    client = TestClient(create_app())
    resp = client.post(
        "/v1/analyze/compare",
        json={"scenario_id": "scn-02-retry-storm", "scale": "demo_200k", "rag_k": 5},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["expected_commit_sha"] == "e31b09"
    assert data["rag_result"]["commit_match"] is False
    assert data["rag_result"]["hop_count"] < 4
    assert data["savant_result"]["commit_match"] is True
    assert data["savant_result"]["commit_sha_recovered"] == "e31b09"
    assert data["savant_result"]["hop_count"] == 4


def test_eval_script_metrics() -> None:
    summaries = run_evaluation(scale="demo_200k", live=False)
    by_method = {s.method: s for s in summaries}

    rag5 = by_method["Chunked BM25 RAG (k=5)"]
    rag10 = by_method["Chunked BM25 RAG (k=10)"]
    savant = by_method["SubQ Savant 4M Full Context"]

    assert rag5.commits_matched == 0
    assert rag10.commits_matched == 0
    assert savant.hops_recovered == 20
    assert savant.commits_matched == 5
    assert savant.full_chain_recall == 5
