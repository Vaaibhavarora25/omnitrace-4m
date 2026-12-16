# omnitrace-4m

Multi-hop production crash root-cause analysis comparing Chunked BM25 RAG against SubQ Savant 4M full-context reasoning.

Built for the Subquadratic Contextmaxxing Competition.

## Problem

Production outages rarely fail at a single line of code. A subtle configuration or code change in a Git commit triggers retry amplification in an upstream service, which saturates a storage lock or connection pool in a database tier, which stalls a downstream consumer and surfaces as HTTP 503 errors at the edge.

Chunked Top-K RAG searches for surface alert keywords such as "503", "timeout", or "error". Those keywords appear heavily in noisy filler logs, while the offending commit diff contains zero alert keywords and sits hundreds of thousands of tokens away.

Full-context inspection over the entire unchunked telemetry bundle (commits, service logs, database slow queries, and edge spans) preserves the complete 4-hop causal graph:

1. Hop 1: Offending Git commit SHA and diff hunk (no alert keywords).
2. Hop 2: Upstream service amplification log linking the changed symbol to a correlation ID (`req_trace_...`).
3. Hop 3: Storage or database lock symptom linking `req_trace_...` to a span link (`span_blk_...`).
4. Hop 4: Downstream consumer stall / HTTP 503 at the edge referencing `span_blk_...`.

## Quick Start

```bash
pip install -r requirements.txt
```

Run the test suite:

```bash
pytest
```

Run the 5-scenario benchmark comparing RAG (k=5, k=10) vs SubQ Savant Full-Context:

```bash
python eval/context_vs_rag_eval.py
```

Start the FastAPI server and comparison console:

```bash
uvicorn omnitrace.api:app --reload
```

Open `http://127.0.0.1:8000/` in a browser.

## SubQ Savant API Integration

Offline deterministic mode runs with zero API keys set. When `SUBQ_API_KEY` is exported in the environment, `SavantClient` sends full-context telemetry requests to `https://api.subq.ai/v1/responses` using `model="subq-savant-1.4"`.

```bash
export SUBQ_API_KEY="your_key_here"
```

## Project Layout

- `src/omnitrace/models.py`: Pydantic schemas for causal hops, crash bundles, analysis results, and comparison reports.
- `src/omnitrace/corpus.py`: Deterministic generator for 5 multi-service crash scenarios at `demo_200k` and `full_4m` (2M+ chars) scales.
- `src/omnitrace/rag_baseline.py`: Pure-Python chunked BM25 Top-K retriever and analyzer.
- `src/omnitrace/savant_client.py`: `urllib.request` client for SubQ Savant 1.4 plus deterministic full-context causal-graph extractor.
- `src/omnitrace/api.py`: FastAPI application serving `/`, `/health`, `/v1/scenarios`, and `/v1/analyze/compare`.
- `src/omnitrace/static/index.html`: Minimalist dark-mode side-by-side comparison console.
- `eval/context_vs_rag_eval.py`: Evaluation script across all 5 crash scenarios.
- `tests/test_omnitrace.py`: Automated pytest suite.
