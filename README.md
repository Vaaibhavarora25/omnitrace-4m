# omnitrace-4m

Multi-hop production crash root-cause analysis comparing Chunked BM25 RAG against **SubQ Savant 4M (`subq-savant-1.4`)** unchunked full-context reasoning across real Git repositories and large telemetry bundles.

Built for the **Subquadratic Contextmaxxing Competition**.

## Verified Benchmark (`demo_200k`, 5 Multi-Hop Crash Scenarios)

| Method | Execution Mode | Hops Recovered | Commit Match | 4-Hop Recall |
| :--- | :--- | :---: | :---: | :---: |
| Chunked BM25 RAG (k=5) | `offline_bm25` | 0/20 | 0/5 | 0/5 |
| Chunked BM25 RAG (k=10) | `offline_bm25` | 0/20 | 0/5 | 0/5 |
| Full-Context Reference | `offline_deterministic` | 20/20 | 5/5 | 5/5 |

> Note: Run with `SUBQ_API_KEY` set and `--live` to record real `subq-savant-1.4` API responses (`execution_mode="live_subq_savant"`), which disables offline fallback and parses the live model JSON output and token telemetry directly.

## Problem

Production outages rarely fail at a single line of code. A subtle change in a Git commit causes retry amplification in an upstream service, which saturates a database lock, which stalls a downstream consumer and surfaces as HTTP 503 errors at the edge.

Chunked Top-K RAG searches for alert keywords (`503`, `timeout`, `error`). Those keywords appear thousands of times in noisy filler logs, while the offending commit diff contains zero alert keywords and sits hundreds of thousands of tokens away.

## Features Added

1. **Real Git Repository + Log Packager (`src/omnitrace/repo_ingest.py` + `POST /v1/analyze/repo`):** Packs real `git log -n 20 -p` diffs, source files, and log excerpts into an unchunked full-context bundle for live SubQ analysis.
2. **True Live SubQ Savant JSON Client (`src/omnitrace/savant_client.py`):** Queries `https://api.subq.ai/v1/responses` (`model="subq-savant-1.4"`), parses strict 4-hop JSON + remediation diffs returned by the model, records API-reported token usage, and enforces `--live` mode (`SUBQ_API_KEY` required, zero regex fallback).
3. **3-Scale Evaluation Suite (`eval/context_vs_rag_eval.py`):** Supports `demo_200k`, `scale_1m` (`900K+` chars), and `full_4m` (`2M+` chars) plus `--live` and `--json-out`.

## Quick Start

```bash
pip install -r requirements.txt
pytest -v
python eval/context_vs_rag_eval.py --scale demo_200k
uvicorn omnitrace.api:app --app-dir src --reload
```

### Live SubQ Savant API Run (For Demo & Submission)

```bash
export SUBQ_API_KEY="your_subq_key_here"
python eval/context_vs_rag_eval.py --scale scale_1m --live --json-out live_subq_results.json
```
