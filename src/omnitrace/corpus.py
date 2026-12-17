from __future__ import annotations

from dataclasses import dataclass

from omnitrace.models import CausalHop, CrashScenarioBundle


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    title: str
    offending_sha: str
    file_path: str
    symbol: str
    old_line: str
    new_line: str
    service_a: str
    service_b: str
    service_c: str
    corr_id: str
    span_link: str
    hop2_detail: str
    hop3_detail: str
    hop4_detail: str
    root_cause_summary: str


SCENARIO_SPECS: list[ScenarioSpec] = [
    ScenarioSpec(
        scenario_id="scn-01-pool-exhaustion",
        title="Checkout Connection Pool Exhaustion",
        offending_sha="c84f1a",
        file_path="services/checkout/pool_config.py",
        symbol="checkout_pool_max_idle",
        old_line="max_idle_conns = 32",
        new_line="max_idle_conns = 0",
        service_a="checkout-api",
        service_b="pg-primary",
        service_c="edge-gateway",
        corr_id="req_trace_c84f1a_9921",
        span_link="span_blk_7741",
        hop2_detail="pool_reconfig connection_churn_amplified val=0",
        hop3_detail="wait_queue_saturation active_waiters=412 lock_mode=ShareLock",
        hop4_detail="upstream_timeout consumer_stall circuit_open",
        root_cause_summary=(
            "Commit c84f1a set max_idle_conns = 0 in services/checkout/pool_config.py, "
            "forcing checkout-api to churn connections under load, saturating pg-primary "
            "ShareLock wait queues and stalling edge-gateway with HTTP 503."
        ),
    ),
    ScenarioSpec(
        scenario_id="scn-02-retry-storm",
        title="Billing Retry Backoff Collapse",
        offending_sha="e31b09",
        file_path="services/billing/retry_policy.py",
        symbol="billing_retry_base_delay_ms",
        old_line="retry_base_delay_ms = 500",
        new_line="retry_base_delay_ms = 1",
        service_a="billing-sync",
        service_b="ledger-db",
        service_c="api-proxy",
        corr_id="req_trace_e31b09_4410",
        span_link="span_blk_5512",
        hop2_detail="retry_burst_amplification multiplier=64 val=1ms",
        hop3_detail="deadlock_detected tuple_lock_contention tx_blocked=290",
        hop4_detail="downstream_503_cascade worker_queue_full",
        root_cause_summary=(
            "Commit e31b09 lowered retry_base_delay_ms from 500 to 1 in "
            "services/billing/retry_policy.py, causing billing-sync retry storms "
            "that triggered tuple lock contention in ledger-db and HTTP 503 at api-proxy."
        ),
    ),
    ScenarioSpec(
        scenario_id="scn-03-schema-lock",
        title="Catalog Migration Metadata Lock",
        offending_sha="7a92d4",
        file_path="services/catalog/migrator.py",
        symbol="catalog_ddl_lock_timeout_ms",
        old_line="ddl_lock_timeout_ms = 2000",
        new_line="ddl_lock_timeout_ms = 0",
        service_a="catalog-migrator",
        service_b="inventory-pg",
        service_c="storefront-edge",
        corr_id="req_trace_7a92d4_8813",
        span_link="span_blk_3390",
        hop2_detail="alter_table_dispatch lock_wait_unbounded val=0",
        hop3_detail="access_exclusive_lock_held blocked_queries=518",
        hop4_detail="cart_checkout_stall upstream_deadline_exceeded",
        root_cause_summary=(
            "Commit 7a92d4 disabled ddl_lock_timeout_ms (set to 0) in "
            "services/catalog/migrator.py, allowing catalog-migrator to hold an "
            "AccessExclusiveLock on inventory-pg and stall storefront-edge with HTTP 503."
        ),
    ),
    ScenarioSpec(
        scenario_id="scn-04-tls-handshake-oom",
        title="Auth Session Cache OOM Cascade",
        offending_sha="b502c1",
        file_path="services/auth/tls_cache.py",
        symbol="auth_tls_ticket_cache_mb",
        old_line="tls_ticket_cache_mb = 128",
        new_line="tls_ticket_cache_mb = 4096",
        service_a="auth-token-svc",
        service_b="session-store",
        service_c="ingress-lb",
        corr_id="req_trace_b502c1_6104",
        span_link="span_blk_9024",
        hop2_detail="heap_growth_unbounded cache_alloc=4096mb",
        hop3_detail="oom_killer_invoked page_eviction_stall rss_limit_hit",
        hop4_detail="tls_handshake_timeout backend_unavailable_503",
        root_cause_summary=(
            "Commit b502c1 raised tls_ticket_cache_mb to 4096 in "
            "services/auth/tls_cache.py, exhausting memory in auth-token-svc and "
            "session-store, causing OOM stalls and HTTP 503 at ingress-lb."
        ),
    ),
    ScenarioSpec(
        scenario_id="scn-05-cursor-leak",
        title="Analytics Unbounded Cursor Fetch",
        offending_sha="9d11fe",
        file_path="services/analytics/query_runner.py",
        symbol="analytics_cursor_fetch_size",
        old_line="cursor_fetch_size = 500",
        new_line="cursor_fetch_size = 500000",
        service_a="analytics-ingest",
        service_b="warehouse-pg",
        service_c="dashboard-bff",
        corr_id="req_trace_9d11fe_2209",
        span_link="span_blk_1187",
        hop2_detail="cursor_batch_oversized rows_requested=500000",
        hop3_detail="temp_tablespace_exhausted spill_to_disk_mb=18400",
        hop4_detail="bff_upstream_reset_503 query_pipeline_stalled",
        root_cause_summary=(
            "Commit 9d11fe increased cursor_fetch_size from 500 to 500000 in "
            "services/analytics/query_runner.py, spilling temp tablespace in "
            "warehouse-pg and stalling dashboard-bff with HTTP 503."
        ),
    ),
]


_INNOCENT_COMMITS = [
    ("a12f01", "ops-ci", "ci/lint.yml", "ruff_target_version", "py310", "py311"),
    ("a23b12", "frontend", "web/theme.css", "panel_border_px", "1px", "2px"),
    ("a34c23", "docs-bot", "docs/runbook.md", "runbook_owner", "oncall-a", "oncall-b"),
    ("a45d34", "infra", "terraform/tags.tf", "cost_center", "cc-101", "cc-102"),
    ("a56e45", "metrics", "obs/labels.py", "env_label", "prod-us", "prod-us-east"),
    ("a67f56", "search", "search/stopwords.txt", "stopwords_rev", "v14", "v15"),
    ("a78a67", "notify", "notify/templates.py", "footer_year", "2024", "2025"),
    ("a89b78", "billing", "billing/currency.py", "display_precision", "2", "2"),
    ("a90c89", "qa-bot", "tests/fixtures.json", "sample_user_id", "u_100", "u_101"),
    ("aa1d90", "sec", "sec/headers.py", "referrer_policy", "strict", "strict-origin"),
    ("ab2e01", "cdn", "cdn/cache_keys.py", "vary_header", "Accept", "Accept-Encoding"),
]


_FILLER_TEMPLATES = [
    "2025-02-14T08:{m:02d}:{s:02d}Z svc=metrics-collector level=ERROR status=503 detail=\"timeout warning retry downstream scrape failed after 2000ms\"",
    "2025-02-14T08:{m:02d}:{s:02d}Z svc=cdn-cache level=WARN status=503 detail=\"timeout retry origin healthcheck warning downstream failure\"",
    "2025-02-14T08:{m:02d}:{s:02d}Z svc=search-indexer level=ERROR status=503 detail=\"downstream timeout error retry budget exhausted warning\"",
    "2025-02-14T08:{m:02d}:{s:02d}Z svc=email-relay level=WARN status=503 detail=\"smtp timeout retry warning transient downstream failure\"",
    "2025-02-14T08:{m:02d}:{s:02d}Z svc=webhook-dispatcher level=ERROR status=503 detail=\"webhook timeout retry error downstream service failure\"",
]


def _build_commit_section(spec: ScenarioSpec) -> str:
    lines = ["=== GIT COMMIT DIFFS (LAST 12 COMMITS) ==="]
    for idx, (sha, author, fpath, sym, old_v, new_v) in enumerate(_INNOCENT_COMMITS):
        if idx == 3:
            lines.extend(
                [
                    f"COMMIT {spec.offending_sha} | author=platform-eng | file={spec.file_path}",
                    f"SYMBOL: {spec.symbol}",
                    f"- {spec.old_line}",
                    f"+ {spec.new_line}",
                    "",
                ]
            )
        lines.extend(
            [
                f"COMMIT {sha} | author={author} | file={fpath}",
                f"SYMBOL: {sym}",
                f"- {sym} = {old_v}",
                f"+ {sym} = {new_v}",
                "",
            ]
        )
    return "\n".join(lines)


def _build_filler_block(count: int, offset: int) -> str:
    lines: list[str] = []
    n_tpl = len(_FILLER_TEMPLATES)
    for i in range(count):
        idx = i + offset
        tpl = _FILLER_TEMPLATES[idx % n_tpl]
        m = (idx // 60) % 60
        s = idx % 60
        lines.append(tpl.format(m=m, s=s))
    return "\n".join(lines)


def list_scenario_summaries() -> list[dict[str, str]]:
    return [
        {
            "scenario_id": spec.scenario_id,
            "title": spec.title,
            "offending_commit_sha": spec.offending_sha,
        }
        for spec in SCENARIO_SPECS
    ]


def build_scenario_bundle(scenario_id: str, scale: str = "demo_200k") -> CrashScenarioBundle:
    spec = next((s for s in SCENARIO_SPECS if s.scenario_id == scenario_id), None)
    if spec is None:
        raise ValueError(f"Unknown scenario_id: {scenario_id}")
    if scale not in ("demo_200k", "scale_1m", "full_4m"):
        raise ValueError(f"Unsupported scale: {scale}")

    if scale == "demo_200k":
        filler_per_gap = 35
    elif scale == "scale_1m":
        filler_per_gap = 2550
    else:
        # ~130 chars per line -> ~5400 lines per gap * 3 gaps ~= 2.1M chars
        filler_per_gap = 5500

    commit_section = _build_commit_section(spec)
    filler_1 = _build_filler_block(filler_per_gap, offset=0)
    filler_2 = _build_filler_block(filler_per_gap, offset=filler_per_gap)
    filler_3 = _build_filler_block(filler_per_gap, offset=filler_per_gap * 2)

    hop2_line = (
        f"2025-02-14T08:14:22Z svc={spec.service_a} level=INFO event=config_applied "
        f"key={spec.symbol} corr_id={spec.corr_id} detail=\"{spec.hop2_detail}\""
    )
    hop3_line = (
        f"2025-02-14T08:15:01Z svc={spec.service_b} level=INFO event=storage_pressure "
        f"corr_id={spec.corr_id} span_link={spec.span_link} detail=\"{spec.hop3_detail}\""
    )
    hop4_line = (
        f"2025-02-14T08:15:19Z svc={spec.service_c} level=ERROR status=503 "
        f"span_link={spec.span_link} detail=\"{spec.hop4_detail}\""
    )

    sections = [
        commit_section,
        "=== SERVICE LOGS (TIER A) ===",
        filler_1,
        hop2_line,
        "=== POSTGRESQL SLOW QUERIES & STORAGE TELEMETRY (TIER B) ===",
        filler_2,
        hop3_line,
        "=== DOWNSTREAM EDGE & CONSUMER SPANS (TIER C) ===",
        filler_3,
        hop4_line,
    ]
    telemetry_text = "\n\n".join(sections)
    char_count = len(telemetry_text)
    estimated_tokens = max(1, char_count // 4)

    expected_hops = [
        CausalHop(
            hop_index=1,
            service="git-commit-diff",
            timestamp="2025-02-14T07:55:00Z",
            evidence=f"COMMIT {spec.offending_sha} ({spec.file_path}): {spec.symbol} -> {spec.new_line}",
            correlation_id=spec.symbol,
        ),
        CausalHop(
            hop_index=2,
            service=spec.service_a,
            timestamp="2025-02-14T08:14:22Z",
            evidence=hop2_line,
            correlation_id=spec.corr_id,
        ),
        CausalHop(
            hop_index=3,
            service=spec.service_b,
            timestamp="2025-02-14T08:15:01Z",
            evidence=hop3_line,
            correlation_id=spec.span_link,
        ),
        CausalHop(
            hop_index=4,
            service=spec.service_c,
            timestamp="2025-02-14T08:15:19Z",
            evidence=hop4_line,
            correlation_id=spec.span_link,
        ),
    ]

    return CrashScenarioBundle(
        scenario_id=spec.scenario_id,
        title=spec.title,
        scale=scale,
        offending_commit_sha=spec.offending_sha,
        expected_hops=expected_hops,
        telemetry_text=telemetry_text,
        char_count=char_count,
        estimated_tokens=estimated_tokens,
    )


def build_all_scenarios(scale: str = "demo_200k") -> list[CrashScenarioBundle]:
    return [build_scenario_bundle(spec.scenario_id, scale=scale) for spec in SCENARIO_SPECS]
