from __future__ import annotations

from dataclasses import dataclass

from omnitrace.corpus import build_all_scenarios
from omnitrace.rag_baseline import analyze_with_rag
from omnitrace.savant_client import analyze_full_context


@dataclass
class EvalSummary:
    method: str
    hops_recovered: int
    total_hops: int
    commits_matched: int
    total_scenarios: int
    full_chain_recall: int


def run_evaluation(scale: str = "demo_200k") -> list[EvalSummary]:
    bundles = build_all_scenarios(scale=scale)
    total_scenarios = len(bundles)
    total_hops = total_scenarios * 4

    rag5_hops = 0
    rag5_commits = 0
    rag5_full = 0

    rag10_hops = 0
    rag10_commits = 0
    rag10_full = 0

    savant_hops = 0
    savant_commits = 0
    savant_full = 0

    for bundle in bundles:
        r5 = analyze_with_rag(bundle, k=5)
        rag5_hops += r5.hop_count
        rag5_commits += 1 if r5.commit_match else 0
        rag5_full += 1 if (r5.hop_count == 4 and r5.commit_match) else 0

        r10 = analyze_with_rag(bundle, k=10)
        rag10_hops += r10.hop_count
        rag10_commits += 1 if r10.commit_match else 0
        rag10_full += 1 if (r10.hop_count == 4 and r10.commit_match) else 0

        sv = analyze_full_context(bundle)
        savant_hops += sv.hop_count
        savant_commits += 1 if sv.commit_match else 0
        savant_full += 1 if (sv.hop_count == 4 and sv.commit_match) else 0

    return [
        EvalSummary("Chunked BM25 RAG (k=5)", rag5_hops, total_hops, rag5_commits, total_scenarios, rag5_full),
        EvalSummary("Chunked BM25 RAG (k=10)", rag10_hops, total_hops, rag10_commits, total_scenarios, rag10_full),
        EvalSummary("SubQ Savant 4M Full Context", savant_hops, total_hops, savant_commits, total_scenarios, savant_full),
    ]


def main() -> None:
    summaries = run_evaluation(scale="demo_200k")
    print("omnitrace-4m Evaluation: 5 Multi-Hop Production Crash Scenarios")
    print("-" * 78)
    print(f"{'Method':<30} | {'Hop Recovery':<14} | {'Commit Match':<14} | {'Full 4-Hop Recall'}")
    print("-" * 78)
    for s in summaries:
        hop_str = f"{s.hops_recovered}/{s.total_hops}"
        com_str = f"{s.commits_matched}/{s.total_scenarios}"
        rec_str = f"{s.full_chain_recall}/{s.total_scenarios}"
        print(f"{s.method:<30} | {hop_str:<14} | {com_str:<14} | {rec_str}")


if __name__ == "__main__":
    main()
