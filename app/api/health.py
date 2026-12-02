"""Health check and diagnostic endpoints."""

import subprocess
from datetime import datetime, timezone
from fastapi import APIRouter

from agents.workflow import INCIDENT_STORE, WORKSPACE_ROOT
from app.config import settings
from tools.sourcegraph import sourcegraph_client

router = APIRouter(tags=["Health"])


def get_live_git_metadata() -> dict:
    """Read real repository slug, active branch, and HEAD commit SHA from git."""
    repo_slug = settings.DEFAULT_REPO
    branch = "main"
    head_sha = "HEAD"

    try:
        r_url = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r_url.returncode == 0 and r_url.stdout.strip():
            url = r_url.stdout.strip().removesuffix(".git")
            if "github.com" in url:
                repo_slug = url.split("github.com")[-1].lstrip(":/")

        r_br = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r_br.returncode == 0 and r_br.stdout.strip():
            branch = r_br.stdout.strip()

        r_sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(WORKSPACE_ROOT),
            capture_output=True,
            text=True,
            timeout=2,
        )
        if r_sha.returncode == 0 and r_sha.stdout.strip():
            head_sha = r_sha.stdout.strip()
    except Exception:
        pass

    return {
        "repo": repo_slug,
        "branch": branch,
        "repo_branch": f"{repo_slug} ({branch})",
        "head_sha": head_sha,
    }


@router.get("/health")
def get_health():
    """Basic health check endpoint for container probes and load balancers."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/api/v1/health")
def get_detailed_health():
    """Detailed diagnostic endpoint checking real git state and subsystem status."""
    git_info = get_live_git_metadata()
    sg_online = sourcegraph_client.is_available(timeout=0.35)
    awaiting_count = sum(
        1 for st in INCIDENT_STORE.values() if st.get("status") == "awaiting_approval"
    )
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": "1.0.0",
        "environment": settings.APP_ENV,
        "llm_provider": settings.DEFAULT_LLM_PROVIDER,
        "git": git_info,
        "active_incidents": len(INCIDENT_STORE),
        "awaiting_approval": awaiting_count,
        "features": {
            "sourcegraph_enabled": bool(settings.SOURCEGRAPH_URL),
            "sourcegraph_reachable": sg_online,
            "sourcegraph_fallback_git": settings.SOURCEGRAPH_FALLBACK_GIT,
            "metrics_enabled": settings.PROMETHEUS_METRICS_ENABLED,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
