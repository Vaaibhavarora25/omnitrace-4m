We built omnitrace-4m for the Subquadratic Contextmaxxing Competition to measure where chunked RAG breaks on real multi-service outages.

Each scenario embeds a 4-hop causal chain across Git commit diffs, upstream service logs, database lock telemetry, and edge 503 spans, surrounded by noisy filler logs.

Top-K BM25 RAG (k=5 and k=10) gets distracted by surface error terms in filler logs and misses the offending commit SHA.

SubQ Savant 4M full-context inspection walks the entire unchunked bundle end-to-end: 20/20 hops recovered, 5/5 offending commits matched, 5/5 full chains reconstructed.

Run it locally with zero keys or connect SUBQ_API_KEY to https://api.subq.ai/v1/responses (subq-savant-1.4).
