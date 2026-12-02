"""Incident Ingestion, Triage, and Human Approval Gate API Endpoints."""

import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from agents.workflow import (
    INCIDENT_STORE,
    WORKSPACE_ROOT,
    apply_approval_decision,
    run_incident_workflow,
)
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
    sha_res = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=str(WORKSPACE_ROOT),
        capture_output=True,
        text=True,
        timeout=4,
    )
    head_sha = sha_res.stdout.strip() if sha_res.returncode == 0 and sha_res.stdout.strip() else "HEAD"
    return {
        "scenario": body.scenario,
        "repo": "desirao/flakyguard (demo_target_repo)",
        "commit_sha": head_sha,
        "exit_code": res.returncode,
        "log_text": raw_trace.strip(),
    }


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
