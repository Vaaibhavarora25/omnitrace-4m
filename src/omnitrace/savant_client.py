"""SubQ Savant 1.4 Live JSON client + transparent offline deterministic baseline."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Callable

from omnitrace.models import AnalysisResult, CausalHop, CrashScenarioBundle
from omnitrace.rag_baseline import extract_causal_from_text

SUBQ_RESPONSES_URL = os.environ.get("SUBQ_ENDPOINT", "https://api.subq.ai/v1/responses")
SUBQ_MODEL = os.environ.get("SUBQ_MODEL", "subq-savant-1.4")

SYSTEM_PROMPT = (
    "You are an unchunked full-context production root-cause analyzer. "
    "Read the entire bundle (Git commits, source files, logs, DB slow queries, edge spans) and return ONLY strict JSON with keys: "
    '{"commit_sha": "<6-12 char sha or null>", "root_cause": "<concise 2-sentence explanation>", '
    '"remediation_diff": "<unified diff or exact fix>", '
    '"hops": [{"hop_index": 1, "service": "...", "timestamp": "...", "evidence": "...", "correlation_id": "..."}]}.'
)

TransportFn = Callable[[str, dict[str, str], dict], dict]


def default_urllib_transport(url: str, headers: dict[str, str], payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url=url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


def analyze_full_context_offline(bundle: CrashScenarioBundle) -> AnalysisResult:
    """Offline deterministic 4-hop causal-chain extractor (used ONLY when no SUBQ_API_KEY is supplied)."""
    start = time.perf_counter()
    hops, recovered_sha, root_cause, remediation = extract_causal_from_text(bundle.telemetry_text)
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)

    return AnalysisResult(
        method="SubQ Savant 4M Full Context",
        execution_mode="offline_deterministic",
        hops_found=hops,
        hop_count=len(hops),
        commit_sha_recovered=recovered_sha,
        commit_match=bool(bundle.offending_commit_sha and recovered_sha == bundle.offending_commit_sha),
        context_tokens_used=bundle.estimated_tokens,
        api_tokens_reported=None,
        root_cause=root_cause,
        remediation_diff=remediation,
        latency_ms=elapsed_ms,
        retrieved_chunks_count=1,
    )


# Backward-compatible alias
analyze_full_context = analyze_full_context_offline


def _extract_response_text(response_data: dict) -> str:
    if isinstance(response_data.get("output_text"), str) and response_data["output_text"].strip():
        return response_data["output_text"].strip()
    output_items = response_data.get("output")
    if isinstance(output_items, list):
        chunks = []
        for item in output_items:
            if isinstance(item, dict):
                for c in item.get("content", []) or []:
                    if isinstance(c, dict) and isinstance(c.get("text"), str):
                        chunks.append(c["text"])
        if chunks:
            return "\n".join(chunks).strip()
    choices = response_data.get("choices")
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message") or {}
        if isinstance(msg.get("content"), str):
            return msg["content"].strip()
    return ""


def _extract_usage_tokens(response_data: dict) -> int | None:
    usage = response_data.get("usage")
    if not isinstance(usage, dict):
        return None
    val = usage.get("total_tokens") or usage.get("input_tokens") or usage.get("prompt_tokens")
    return int(val) if isinstance(val, (int, float)) else None


def _parse_savant_json(raw_text: str) -> dict | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.I | re.M).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not match:
            return None
        try:
            obj = json.loads(match.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


class SavantClient:
    """Client for SubQ Savant 1.4 (`SUBQ_API_KEY` from environment); never silently fakes live calls with regex."""

    def __init__(
        self,
        api_key: str | None = None,
        endpoint: str | None = None,
        model: str | None = None,
        transport: TransportFn | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("SUBQ_API_KEY")
        self.endpoint = endpoint or SUBQ_RESPONSES_URL
        self.model = model or SUBQ_MODEL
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

    def analyze(self, bundle: CrashScenarioBundle, *, force_live: bool = False) -> AnalysisResult:
        if not self.api_key:
            if force_live:
                raise RuntimeError("SUBQ_API_KEY is not set; live SubQ Savant inference requires SUBQ_API_KEY.")
            return analyze_full_context_offline(bundle)

        start = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = self.build_payload(bundle)
        response_data = self.transport(self.endpoint, headers, payload)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)

        raw_text = _extract_response_text(response_data)
        if not raw_text:
            raise RuntimeError(f"Live SubQ Savant response contained no text output: keys={list(response_data.keys())}")

        reported_tokens = _extract_usage_tokens(response_data)
        parsed = _parse_savant_json(raw_text)

        if parsed is None:
            # Plain-text live model answer (no regex fallback substitution!)
            sha_m = re.search(r"\b([a-f0-9]{6,12})\b", raw_text)
            sha = sha_m.group(1) if sha_m else None
            return AnalysisResult(
                method="SubQ Savant 4M Full Context",
                execution_mode="live_subq_savant",
                hops_found=[],
                hop_count=0,
                commit_sha_recovered=sha,
                commit_match=bool(bundle.offending_commit_sha and sha and sha.startswith(bundle.offending_commit_sha[:6])),
                context_tokens_used=reported_tokens or bundle.estimated_tokens,
                api_tokens_reported=reported_tokens,
                root_cause=raw_text,
                remediation_diff="(See root_cause explanation)",
                latency_ms=elapsed_ms,
                retrieved_chunks_count=1,
            )

        hops: list[CausalHop] = []
        for idx, h in enumerate(parsed.get("hops") or [], 1):
            if not isinstance(h, dict):
                continue
            try:
                hops.append(
                    CausalHop(
                        hop_index=int(h.get("hop_index") or min(4, idx)),
                        service=str(h.get("service") or "unknown")[:80],
                        timestamp=str(h.get("timestamp") or "unknown")[:40],
                        evidence=str(h.get("evidence") or "")[:400],
                        correlation_id=str(h.get("correlation_id") or "")[:80],
                    )
                )
            except Exception:
                continue

        sha_val = parsed.get("commit_sha")
        sha_str = str(sha_val).strip() if sha_val else None
        commit_match = bool(
            bundle.offending_commit_sha
            and sha_str
            and (sha_str == bundle.offending_commit_sha or sha_str.startswith(bundle.offending_commit_sha[:6]))
        )

        return AnalysisResult(
            method="SubQ Savant 4M Full Context",
            execution_mode="live_subq_savant",
            hops_found=hops,
            hop_count=len(hops),
            commit_sha_recovered=sha_str,
            commit_match=commit_match,
            context_tokens_used=reported_tokens or bundle.estimated_tokens,
            api_tokens_reported=reported_tokens,
            root_cause=str(parsed.get("root_cause") or raw_text).strip(),
            remediation_diff=str(parsed.get("remediation_diff") or "(none returned)").strip(),
            latency_ms=elapsed_ms,
            retrieved_chunks_count=1,
        )
