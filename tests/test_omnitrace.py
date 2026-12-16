from __future__ import annotations

from fastapi.testclient import TestClient

from eval.context_vs_rag_eval import run_evaluation
from omnitrace.api import create_app
from omnitrace.corpus import SCENARIO_SPECS, build_all_scenarios, build_scenario_bundle
from omnitrace.rag_baseline import analyze_with_rag
from omnitrace.savant_client import SUBQ_MODEL, SUBQ_RESPONSES_URL, SavantClient, analyze_full_context


def test_corpus_scenarios_and_scales() -> None:
    demo_bundles = build_all_scenarios(scale="demo_200k")
    assert len(demo_bundles) == 5
    for bundle in demo_bundles:
        assert 8000 <= bundle.char_count <= 30000
        assert len(bundle.expected_hops) == 4
        assert len(bundle.offending_commit_sha) == 6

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
        assert result.hop_count == 4
        assert result.commit_match is True
        assert result.commit_sha_recovered == bundle.offending_commit_sha
        assert [h.hop_index for h in result.hops_found] == [1, 2, 3, 4]
        assert "--- a/" in result.remediation_diff


def test_savant_client_http_payload_and_endpoint() -> None:
    captured: dict = {}

    def mock_transport(url: str, headers: dict[str, str], payload: dict) -> dict:
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = payload
        return {"output_text": "Verified 4-hop causal chain from mocked SubQ response."}

    client = SavantClient(api_key="test-subq-key", transport=mock_transport)
    bundle = build_scenario_bundle(SCENARIO_SPECS[0].scenario_id, scale="demo_200k")
    result = client.analyze(bundle)

    assert captured["url"] == SUBQ_RESPONSES_URL
    assert captured["url"] == "https://api.subq.ai/v1/responses"
    assert captured["headers"]["Authorization"] == "Bearer test-subq-key"
    assert captured["headers"]["Content-Type"] == "application/json"
    assert captured["payload"]["model"] == SUBQ_MODEL
    assert captured["payload"]["model"] == "subq-savant-1.4"
    assert bundle.offending_commit_sha in captured["payload"]["input"][1]["content"]
    assert result.hop_count == 4
    assert result.commit_match is True
    assert result.root_cause == "Verified 4-hop causal chain from mocked SubQ response."


def test_fastapi_health_and_scenarios() -> None:
    client = TestClient(create_app())

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert "omnitrace-4m" in index_resp.text

    scn_resp = client.get("/v1/scenarios")
    assert scn_resp.status_code == 200
    scenarios = scn_resp.json()["scenarios"]
    assert len(scenarios) == 5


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
    summaries = run_evaluation(scale="demo_200k")
    by_method = {s.method: s for s in summaries}

    rag5 = by_method["Chunked BM25 RAG (k=5)"]
    rag10 = by_method["Chunked BM25 RAG (k=10)"]
    savant = by_method["SubQ Savant 4M Full Context"]

    assert rag5.commits_matched == 0
    assert rag10.commits_matched == 0
    assert savant.hops_recovered == 20
    assert savant.commits_matched == 5
    assert savant.full_chain_recall == 5
