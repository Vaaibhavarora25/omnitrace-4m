# X Launch Post & 90-Second Demo Script (SubQ Contextmaxxing)

## 90-Second Demo Recording Script
1. **0:00 - 0:20:** Open terminal and run `python eval/context_vs_rag_eval.py --scale scale_1m --live` with your real `SUBQ_API_KEY` showing Chunked BM25 RAG (`k=5`, `k=10`) scoring `0/5` full 4-hop recall while live `subq-savant-1.4` ingests the full unchunked bundle and returns the offending commit SHA + unified patch diff.
2. **0:20 - 0:55:** Open `http://127.0.0.1:8000` (`omnitrace-4m`), select a scenario at `scale_1m` or `full_4m`, run Compare, and show side-by-side how RAG gets flooded by `503` log lines while Savant walks Hop 1 (commit diff) -> Hop 2 (service correlation) -> Hop 3 (DB lock) -> Hop 4 (edge 503).
3. **0:55 - 1:30:** Call `POST /v1/analyze/repo` against a real local Git repository showing real `git log -p` + source files packed cleanly without RAG chunking.

## Suggested X Post Text
Built `omnitrace-4m` for the SubQ Contextmaxxing Competition: comparing Chunked BM25 RAG vs unchunked SubQ Savant full-context reasoning across 4-hop production outages and real Git repo histories.

RAG pulls noisy 503 filler logs and misses the offending commit diff (`0/5` commit match), while unchunked full-context inference connects commit diff -> upstream churn -> DB lock -> edge 503 in one pass.

Repo: https://github.com/Vaaibhavarora25/omnitrace-4m
