"""Incident Ingestion, Triage, and Human Approval Gate API Endpoints."""

import html
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from agents.workflow import (
    INCIDENT_STORE,
    WORKSPACE_ROOT,
    apply_approval_decision,
    run_incident_workflow,
)
from app.api.health import get_live_git_metadata
from security.hmac_auth import verify_hmac_signature

router = APIRouter(prefix="/api/v1", tags=["Incidents & Remediation"])

DEMO_SCENARIOS: Dict[str, str] = {
    "discounts": "ci_tests/test_discounts.py",
    "checkout": "ci_tests/test_checkout.py",
    "orders": "ci_tests/test_orders.py",
    "flaky_lock": "ci_tests/test_flaky_lock.py",
}


class IncidentInvestigateRequest(BaseModel):
    incident_id: Optional[str] = Field(None, description="Unique incident identifier")
    source: Literal["github_actions", "prometheus", "manual"] = "github_actions"
    repo: str = Field("desirao/flakyguard", description="Repository name")
    commit_sha: str = Field("c8f2a17", description="Head commit SHA")
    category: Optional[str] = Field(None, description="Optional category override (auto|sre|flaky_test|security|cloud_infra)")
    log_text: Optional[str] = Field(None, description="Plaintext CI failure trace")
    log_base64: Optional[str] = Field(None, description="Base64 encoded CI failure log")


class ApprovalRequest(BaseModel):
    action: Literal["approve", "quarantine", "reject"] = Field(
        ..., description="Human reviewer gate decision"
    )
    reviewer_notes: Optional[str] = Field("", description="Optional justification note")


class DemoCIRunRequest(BaseModel):
    scenario: Literal["discounts", "checkout", "orders", "flaky_lock"] = "discounts"


@router.post("/demo/run-ci")
def run_demo_ci_failure(body: DemoCIRunRequest):
    """Execute a real failing pytest suite in demo_target_repo and return the live CI trace."""
    demo_root = WORKSPACE_ROOT / "demo_target_repo"
    rel_test = DEMO_SCENARIOS[body.scenario]
    if not (demo_root / rel_test).exists():
        raise HTTPException(status_code=404, detail=f"Demo test '{rel_test}' not found.")

    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-v", "--tb=short", rel_test],
        cwd=str(demo_root),
        capture_output=True,
        text=True,
        timeout=15,
    )
    raw_trace = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
    git_info = get_live_git_metadata()
    return {
        "scenario": body.scenario,
        "repo": git_info["repo_branch"],
        "commit_sha": git_info["head_sha"],
        "exit_code": res.returncode,
        "log_text": raw_trace.strip(),
    }


@router.get("/incidents")
def list_incidents():
    """List all investigated incidents currently stored in the blackboard."""
    return {
        "count": len(INCIDENT_STORE),
        "incidents": list(INCIDENT_STORE.values()),
    }


pr_router = APIRouter(tags=["Draft PR Preview"])


@pr_router.get("/pr/{incident_id}", response_class=HTMLResponse, include_in_schema=False)
def view_draft_pr_preview(incident_id: str):
    """Render an interactive GitHub-style Draft PR Preview page for approved incidents."""
    manifest_file = WORKSPACE_ROOT / "data" / "pull_requests" / f"pr_{incident_id}.json"
    record: Dict[str, Any] = {}
    if manifest_file.exists():
        try:
            record = json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception:
            record = {}

    state = INCIDENT_STORE.get(incident_id, {})
    if not record and not state:
        raise HTTPException(status_code=404, detail=f"Draft PR for '{incident_id}' not found.")

    repo = html.escape(str(record.get("repo") or state.get("repo") or "desirao/flakyguard").split(" (")[0])
    branch = html.escape(str(record.get("branch") or f"flakyguard/fix-{incident_id}"))
    title = html.escape(str(record.get("title") or f"[Draft Fix] Fix regression in {incident_id}"))
    rca = html.escape(str(state.get("root_cause") or "Verified automated remediation via FlakyGuard-AI."))
    diff_raw = str(state.get("patch_diff") or "")
    test_raw = str(state.get("generated_test") or "")
    body_raw = str(record.get("body") or "")

    diff_html_lines = []
    for line in diff_raw.splitlines():
        esc = html.escape(line)
        if line.startswith(("+++", "---", "@@")):
            diff_html_lines.append(f'<div style="color:#7dd3fc;">{esc}</div>')
        elif line.startswith("+"):
            diff_html_lines.append(f'<div style="background:rgba(16,185,129,0.14);color:#6ee7b7;">{esc}</div>')
        elif line.startswith("-"):
            diff_html_lines.append(f'<div style="background:rgba(244,63,94,0.14);color:#fda4af;">{esc}</div>')
        else:
            diff_html_lines.append(f'<div style="color:#cbd5e1;">{esc}</div>')

    diff_block = "".join(diff_html_lines) if diff_html_lines else f"<pre>{html.escape(body_raw)}</pre>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Draft PR: {title} &bull; {repo}</title>
  <style>
    body {{ font-family: Inter, system-ui, sans-serif; background:#0d1117; color:#e6edf3; margin:0; padding:2rem; }}
    .wrap {{ max-width:960px; margin:0 auto; }}
    .card {{ background:#161b22; border:1px solid #30363d; border-radius:8px; padding:1.25rem; margin-bottom:1rem; }}
    .badge {{ display:inline-block; background:#6e7681; color:#fff; padding:3px 10px; border-radius:999px; font-size:0.8rem; font-weight:600; }}
    .branch {{ font-family:monospace; background:#1f6feb26; color:#58a6ff; padding:2px 8px; border-radius:4px; }}
    .diff {{ font-family:'Fira Code',monospace; font-size:0.85rem; background:#0d1117; border:1px solid #30363d; border-radius:6px; padding:0.75rem; overflow-x:auto; }}
    .btn {{ display:inline-block; background:#238636; color:#fff; text-decoration:none; padding:8px 14px; border-radius:6px; font-weight:600; }}
  </style>
</head>
<body>
  <div class="wrap">
    <p><a href="/" style="color:#58a6ff;text-decoration:none;">&larr; Back to FlakyGuard-AI Console</a></p>
    <div class="card">
      <div style="display:flex;align-items:center;gap:0.75rem;flex-wrap:wrap;">
        <span class="badge">DRAFT PR</span>
        <h1 style="margin:0;font-size:1.35rem;">{title}</h1>
      </div>
      <p style="color:#8b949e;margin-top:0.75rem;">
        Repository: <strong>{repo}</strong> &bull; Merge <span class="branch">{branch}</span> into <span class="branch">main</span>
      </p>
      <p style="color:#d29922;font-size:0.875rem;margin-bottom:0;">
        Local Draft PR Preview (add a real <code>GITHUB_TOKEN</code> in <code>.env</code> to push this branch &amp; open directly on GitHub.com).
      </p>
    </div>
    <div class="card">
      <h2 style="margin-top:0;font-size:1rem;">Root Cause Analysis</h2>
      <p style="color:#c9d1d9;line-height:1.6;">{rca}</p>
    </div>
    <div class="card">
      <h2 style="margin-top:0;font-size:1rem;">Surgical Unified Patch (git apply --check verified)</h2>
      <div class="diff">{diff_block}</div>
    </div>
    {f'<div class="card"><h2 style="margin-top:0;font-size:1rem;">Synthesized Regression Test</h2><pre class="diff">{html.escape(test_raw)}</pre></div>' if test_raw else ''}
  </div>
</body>
</html>"""


@router.post("/incidents/investigate")
async def investigate_incident(
    request: Request,
    body: IncidentInvestigateRequest,
    x_hub_signature_256: Optional[str] = Header(None),
):
    """Ingest CI failure or alert and trigger LangGraph ReAct investigation."""
    payload_dict = body.model_dump()

    # If signature is present, verify HMAC
    if x_hub_signature_256:
        raw_bytes = await request.body()
        is_valid = verify_hmac_signature(raw_bytes, x_hub_signature_256)
        if not is_valid:
            raise HTTPException(status_code=401, detail="Invalid HMAC-SHA256 signature.")

    # Execute LangGraph Multi-Agent Workflow
    final_state = run_incident_workflow(payload_dict)
    return final_state


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: str):
    """Retrieve full blackboard state of an ongoing or completed incident."""
    state = INCIDENT_STORE.get(incident_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return state


@router.post("/approvals/{incident_id}")
def approve_incident(incident_id: str, body: ApprovalRequest):
    """Human-in-the-loop review gate: Approve PR opening, quarantine test, or reject patch."""
    updated_state = apply_approval_decision(incident_id, body.action)
    if not updated_state:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return updated_state
