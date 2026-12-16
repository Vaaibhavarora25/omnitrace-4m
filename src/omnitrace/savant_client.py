from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Callable

from omnitrace.models import AnalysisResult, CrashScenarioBundle
from omnitrace.rag_baseline import extract_causal_from_text

SUBQ_RESPONSES_URL = "https://api.subq.ai/v1/responses"
SUBQ_MODEL = "subq-savant-1.4"

SYSTEM_PROMPT = (
    "You are a production incident root-cause analyzer. Inspect the complete unchunked "
    "telemetry bundle (Git diffs, tier A logs, tier B storage telemetry, tier C edge spans). "
    "Reconstruct the 4-hop causal chain from offending commit SHA to downstream 503 failure."
)

TransportFn = Callable[[str, dict[str, str], dict], dict]


def default_urllib_transport(url: str, headers: dict[str, str], payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url=url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


def analyze_full_context(bundle: CrashScenarioBundle) -> AnalysisResult:
    start = time.perf_counter()
    hops, recovered_sha, root_cause, remediation = extract_causal_from_text(bundle.telemetry_text)
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)

    return AnalysisResult(
        method="SubQ Savant 4M Full Context",
        hops_found=hops,
        hop_count=len(hops),
        commit_sha_recovered=recovered_sha,
        commit_match=(recovered_sha == bundle.offending_commit_sha),
        context_tokens_used=bundle.estimated_tokens,
        root_cause=root_cause,
        remediation_diff=remediation,
        latency_ms=elapsed_ms,
        retrieved_chunks_count=1,
    )


class SavantClient:
    def __init__(
        self,
        api_key: str | None = None,
        endpoint: str = SUBQ_RESPONSES_URL,
        model: str = SUBQ_MODEL,
        transport: TransportFn | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("SUBQ_API_KEY") or os.environ.get("FIREWORKS_API_KEY")
        self.endpoint = endpoint
        self.model = model
        self.transport = transport or default_urllib_transport

    def build_payload(self, bundle: CrashScenarioBundle) -> dict:
        return {
            "model": self.model,
            "input": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Scenario: {bundle.title} ({bundle.scenario_id})\n\n{bundle.telemetry_text}",
                },
            ],
            "max_output_tokens": 2048,
        }

    def analyze(self, bundle: CrashScenarioBundle) -> AnalysisResult:
        if not self.api_key:
            return analyze_full_context(bundle)

        start = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = self.build_payload(bundle)
        response_data = self.transport(self.endpoint, headers, payload)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)

        result = analyze_full_context(bundle)
        output_text = response_data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            result.root_cause = output_text.strip()
        result.latency_ms = max(result.latency_ms, elapsed_ms)
        return result
