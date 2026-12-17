"""Real local Git repository + log ingestion into unchunked CrashScenarioBundle."""

from __future__ import annotations

from pathlib import Path
import subprocess

from omnitrace.models import CrashScenarioBundle

_TEXT_EXTS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".sql",
    ".yaml", ".yml", ".json", ".toml", ".md", ".sh", ".ps1", ".env.example",
}
_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist", "build"}


def _git_log_patch(repo_dir: Path, max_commits: int) -> tuple[str, str]:
    try:
        log_out = subprocess.check_output(
            ["git", "-C", str(repo_dir), "log", f"-n{max_commits}", "--stat", "--patch", "--no-color"],
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        head_sha = subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        ).strip()
        return head_sha or "unknown", log_out
    except Exception:
        return "no-git", "(git history unavailable)"


def pack_git_repository(
    repo_path: str | Path,
    *,
    incident_symptom: str = "",
    log_excerpt: str = "",
    max_commits: int = 20,
    max_files: int = 120,
    max_file_bytes: int = 64_000,
) -> CrashScenarioBundle:
    """Packs real Git commits, source files, and logs into a single unchunked context bundle."""
    repo_dir = Path(repo_path).resolve()
    if not repo_dir.exists() or not repo_dir.is_dir():
        raise ValueError(f"Repository path does not exist: {repo_dir}")

    head_sha, git_patch = _git_log_patch(repo_dir, max_commits=max_commits)
    parts = [
        f"=== REPOSITORY SNAPSHOT: {repo_dir.name} (HEAD={head_sha}) ===",
        f"INCIDENT_SYMPTOM: {incident_symptom or 'None provided'}",
        "",
        f"=== GIT COMMIT HISTORY (LAST {max_commits} COMMITS) ===",
        git_patch[:450_000],
        "",
        "=== SOURCE FILES ===",
    ]

    packed = 0
    for fpath in sorted(repo_dir.rglob("*")):
        if packed >= max_files:
            break
        if not fpath.is_file():
            continue
        if any(part in _SKIP_DIRS for part in fpath.parts):
            continue
        if fpath.suffix.lower() not in _TEXT_EXTS and fpath.name not in {"Dockerfile", "Makefile"}:
            continue
        try:
            raw = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if len(raw.encode("utf-8", errors="ignore")) > max_file_bytes:
            raw = raw[:max_file_bytes] + "\n[... truncated ...]"
        rel = fpath.relative_to(repo_dir).as_posix()
        parts.append(f"--- FILE: {rel} ---\n{raw}\n")
        packed += 1

    if log_excerpt.strip():
        parts.extend(["=== INCIDENT LOG EXCERPT ===", log_excerpt.strip()])

    telemetry_text = "\n".join(parts)
    char_count = len(telemetry_text)
    estimated_tokens = max(1, char_count // 4)

    return CrashScenarioBundle(
        scenario_id=f"repo-{repo_dir.name}",
        title=f"Live Repo Analysis: {repo_dir.name} ({packed} files, HEAD {head_sha})",
        scale="real_repo",
        offending_commit_sha=head_sha,
        expected_hops=[],
        telemetry_text=telemetry_text,
        char_count=char_count,
        estimated_tokens=estimated_tokens,
    )
