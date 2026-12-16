from __future__ import annotations

import math
import re
import time
from collections import Counter

from omnitrace.models import AnalysisResult, CausalHop, CrashScenarioBundle

_TOKEN_RE = re.compile(r"[a-z0-9_]+")

_COMMIT_BLOCK_RE = re.compile(
    r"COMMIT\s+(?P<sha>[a-f0-9]{6,12})\s+\|\s+author=[^|]+\|\s+file=(?P<file>\S+)\n"
    r"SYMBOL:\s+(?P<symbol>\S+)\n"
    r"-\s+(?P<old>.+)\n"
    r"\+\s+(?P<new>.+)"
)
_HOP2_RE = re.compile(
    r"^(?P<ts>\S+)\s+svc=(?P<svc>\S+)\s+.*?key=(?P<key>\S+)\s+corr_id=(?P<corr>\S+).*$",
    re.MULTILINE,
)
_HOP3_RE = re.compile(
    r"^(?P<ts>\S+)\s+svc=(?P<svc>\S+)\s+.*?corr_id=(?P<corr>\S+)\s+span_link=(?P<span_link>\S+).*$",
    re.MULTILINE,
)
_HOP4_RE = re.compile(
    r"^(?P<ts>\S+)\s+svc=(?P<svc>\S+)\s+level=ERROR\s+status=503\s+span_link=(?P<span_link>\S+).*$",
    re.MULTILINE,
)


def chunk_text(text: str, chunk_size: int = 600) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def retrieve_top_k(
    text: str,
    query: str,
    chunk_size: int = 600,
    k: int = 5,
) -> list[tuple[int, float, str]]:
    chunks = chunk_text(text, chunk_size=chunk_size)
    if not chunks:
        return []

    tokenized_docs = [_tokenize(c) for c in chunks]
    doc_freqs: Counter[str] = Counter()
    for tokens in tokenized_docs:
        for tok in set(tokens):
            doc_freqs[tok] += 1

    n_docs = len(tokenized_docs)
    avg_dl = sum(len(d) for d in tokenized_docs) / max(1, n_docs)
    k1 = 1.5
    b = 0.75
    query_tokens = _tokenize(query)

    scored: list[tuple[int, float, str]] = []
    for idx, doc_tokens in enumerate(tokenized_docs):
        tf = Counter(doc_tokens)
        dl = len(doc_tokens)
        score = 0.0
        for q_tok in query_tokens:
            df = doc_freqs.get(q_tok, 0)
            if df == 0:
                continue
            idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            freq = tf.get(q_tok, 0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * ((freq * (k1 + 1.0)) / max(1e-9, denom))
        scored.append((idx, score, chunks[idx]))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:k]


def extract_causal_from_text(
    text: str,
) -> tuple[list[CausalHop], str | None, str, str]:
    commits = list(_COMMIT_BLOCK_RE.finditer(text))
    hop2_matches = list(_HOP2_RE.finditer(text))
    hop3_matches = list(_HOP3_RE.finditer(text))
    hop4_matches = list(_HOP4_RE.finditer(text))

    # Backward-capable structural walk: collect any linked hops present in text
    hops: list[CausalHop] = []
    recovered_sha: str | None = None
    remediation = "Insufficient context to synthesize remediation diff."
    root_cause = "Incomplete causal chain: missing upstream commit or trace correlation."

    selected_hop4 = hop4_matches[0] if hop4_matches else None
    selected_hop3 = None
    selected_hop2 = None
    selected_commit = None

    if selected_hop4 is not None:
        target_span = selected_hop4.group("span_link")
        for m3 in hop3_matches:
            if m3.group("span_link") == target_span:
                selected_hop3 = m3
                break
    elif hop3_matches:
        selected_hop3 = hop3_matches[0]

    if selected_hop3 is not None:
        target_corr = selected_hop3.group("corr")
        for m2 in hop2_matches:
            if m2.group("corr") == target_corr:
                selected_hop2 = m2
                break
    elif hop2_matches:
        selected_hop2 = hop2_matches[0]

    if selected_hop2 is not None:
        target_key = selected_hop2.group("key")
        for mc in commits:
            if mc.group("symbol") == target_key:
                selected_commit = mc
                break

    if selected_commit is not None:
        recovered_sha = selected_commit.group("sha")
        hops.append(
            CausalHop(
                hop_index=1,
                service="git-commit-diff",
                timestamp="2025-02-14T07:55:00Z",
                evidence=(
                    f"COMMIT {recovered_sha} ({selected_commit.group('file')}): "
                    f"{selected_commit.group('symbol')} -> {selected_commit.group('new')}"
                ),
                correlation_id=selected_commit.group("symbol"),
            )
        )
        remediation = (
            f"--- a/{selected_commit.group('file')}\n"
            f"+++ b/{selected_commit.group('file')}\n"
            f"- {selected_commit.group('new')}\n"
            f"+ {selected_commit.group('old')}"
        )

    if selected_hop2 is not None:
        hops.append(
            CausalHop(
                hop_index=2,
                service=selected_hop2.group("svc"),
                timestamp=selected_hop2.group("ts"),
                evidence=selected_hop2.group(0),
                correlation_id=selected_hop2.group("corr"),
            )
        )

    if selected_hop3 is not None:
        hops.append(
            CausalHop(
                hop_index=3,
                service=selected_hop3.group("svc"),
                timestamp=selected_hop3.group("ts"),
                evidence=selected_hop3.group(0),
                correlation_id=selected_hop3.group("span_link"),
            )
        )

    if selected_hop4 is not None:
        hops.append(
            CausalHop(
                hop_index=4,
                service=selected_hop4.group("svc"),
                timestamp=selected_hop4.group("ts"),
                evidence=selected_hop4.group(0),
                correlation_id=selected_hop4.group("span_link"),
            )
        )

    if len(hops) == 4 and recovered_sha is not None and selected_commit is not None:
        root_cause = (
            f"Commit {recovered_sha} modified {selected_commit.group('symbol')} in "
            f"{selected_commit.group('file')}, propagating via {selected_hop2.group('svc')} "
            f"({selected_hop2.group('corr')}) to {selected_hop3.group('svc')} "
            f"({selected_hop3.group('span_link')}), causing 503 stall at {selected_hop4.group('svc')}."
        )

    return hops, recovered_sha, root_cause, remediation


def analyze_with_rag(
    bundle: CrashScenarioBundle,
    k: int = 5,
    chunk_size: int = 600,
) -> AnalysisResult:
    start = time.perf_counter()
    query = "503 timeout error retry warning downstream failure"
    top_chunks = retrieve_top_k(bundle.telemetry_text, query=query, chunk_size=chunk_size, k=k)
    combined_context = "\n".join(chunk for _, _, chunk in top_chunks)

    hops, recovered_sha, root_cause, remediation = extract_causal_from_text(combined_context)
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
    tokens_used = max(1, len(combined_context) // 4)

    return AnalysisResult(
        method=f"Chunked BM25 RAG (k={k}, chunk_size={chunk_size})",
        hops_found=hops,
        hop_count=len(hops),
        commit_sha_recovered=recovered_sha,
        commit_match=(recovered_sha == bundle.offending_commit_sha),
        context_tokens_used=tokens_used,
        root_cause=root_cause,
        remediation_diff=remediation,
        latency_ms=elapsed_ms,
        retrieved_chunks_count=len(top_chunks),
    )
