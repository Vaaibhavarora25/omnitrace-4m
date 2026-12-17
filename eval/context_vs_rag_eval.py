"""Evaluation runner comparing Chunked BM25 RAG against SubQ Savant Full Context."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

from omnitrace.corpus import build_all_scenarios
from omnitrace.rag_baseline import analyze_with_rag
from omnitrace.savant_client import SavantClient


@dataclass
class EvalSummary:
    method: str
    execution_mode: str
    hops_recovered: int
    total_hops: int
    commits_matched: int
    total_scenarios: int
    full_chain_recall: int
    avg_latency_ms: float
    avg_context_tokens: int


def run_evaluation(scale: str = "demo_200k", *, live: bool = False) -> list[EvalSummary]:
    bundles = build_all_scenarios(scale=scale)
    total_scenarios = len(bundles)
    total_hops = total_scenarios * 4
    client = SavantClient()

    buckets: dict[str, dict] = {
        "rag5": {"method": "Chunked BM25 RAG (k=5)", "mode": "offline_bm25", "hops": 0, "commits": 0, "full": 0, "lat": [], "tok": []},
        "rag10": {"method": "Chunked BM25 RAG (k=10)", "mode": "offline_bm25", "hops": 0, "commits": 0, "full": 0, "lat": [], "tok": []},
        "savant": {"method": "SubQ Savant 4M Full Context", "mode": "offline_deterministic", "hops": 0, "commits": 0, "full": 0, "lat": [], "tok": []},
    }

    for bundle in bundles:
        for key, res in (
            ("rag5", analyze_with_rag(bundle, k=5)),
            ("rag10", analyze_with_rag(bundle, k=10)),
            ("savant", client.analyze(bundle, force_live=live)),
        ):
            b = buckets[key]
            b["mode"] = res.execution_mode
            b["hops"] += res.hop_count
            b["commits"] += 1 if res.commit_match else 0
            b["full"] += 1 if (res.hop_count == 4 and res.commit_match) else 0
            b["lat"].append(res.latency_ms)
            b["tok"].append(res.context_tokens_used)

    out: list[EvalSummary] = []
    for key in ("rag5", "rag10", "savant"):
        b = buckets[key]
        out.append(
            EvalSummary(
                method=b["method"],
                execution_mode=b["mode"],
                hops_recovered=b["hops"],
                total_hops=total_hops,
                commits_matched=b["commits"],
                total_scenarios=total_scenarios,
                full_chain_recall=b["full"],
                avg_latency_ms=round(sum(b["lat"]) / max(1, len(b["lat"])), 3),
                avg_context_tokens=int(sum(b["tok"]) / max(1, len(b["tok"]))),
            )
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Chunked BM25 RAG vs SubQ Savant Full Context")
    parser.add_argument("--scale", default="demo_200k", choices=["demo_200k", "scale_1m", "full_4m"])
    parser.add_argument("--live", action="store_true", help="Require live SUBQ_API_KEY calls (no offline fallback)")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path to save benchmark JSON")
    args = parser.parse_args()

    summaries = run_evaluation(scale=args.scale, live=args.live)
    print(f"omnitrace-4m Evaluation ({args.scale}): 5 Multi-Hop Production Crash Scenarios")
    print("-" * 102)
    print(f"| {'Method':<28} | {'Mode':<21} | {'Hops':<8} | {'Commits':<7} | {'4-Hop':<5} | {'Avg ms':<8} | {'Ctx Toks':<8} |")
    print("-" * 102)
    for s in summaries:
        print(
            f"| {s.method:<28} | {s.execution_mode:<21} | "
            f"{f'{s.hops_recovered}/{s.total_hops}':<8} | "
            f"{f'{s.commits_matched}/{s.total_scenarios}':<7} | "
            f"{f'{s.full_chain_recall}/{s.total_scenarios}':<5} | "
            f"{s.avg_latency_ms:<8} | {s.avg_context_tokens:<8} |"
        )
    if args.json_out:
        args.json_out.write_text(json.dumps([asdict(s) for s in summaries], indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
