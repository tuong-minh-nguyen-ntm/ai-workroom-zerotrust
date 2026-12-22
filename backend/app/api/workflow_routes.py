"""FastAPI routes for Phase 4 Standardized Action Primitives & Background Task Queue."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core import workflow_engine as wf

router = APIRouter(prefix="/api/v1/workflows", tags=["workflows-phase4"])


class EnqueueJobReq(BaseModel):
    action: str = Field(..., min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    title: str | None = None
    actor: str = "macOS_WebUI"


@router.get("/primitives")
async def list_action_primitives():
    """Returns standardized SME action primitives and their Face ID / parameter requirements."""
    return {"primitives": wf.ACTION_PRIMITIVES}


@router.post("/jobs")
async def enqueue_background_job(body: EnqueueJobReq):
    """Non-blocking enqueue: returns job_id immediately while the background worker processes heavy tasks."""
    queue = wf.get_workflow_queue()
    try:
        return queue.enqueue(
            action=body.action,
            params=body.params,
            title=body.title,
            actor=body.actor,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/jobs")
async def list_background_jobs(limit: int = 30):
    queue = wf.get_workflow_queue()
    return {"jobs": queue.list_jobs(limit=limit)}


@router.get("/jobs/{job_id}")
async def get_background_job(job_id: str):
    queue = wf.get_workflow_queue()
    job = queue.get_job(job_id)
    if not job:
        raise HTTPException(404, f"Job '{job_id}' not found.")
    return job


@router.post("/jobs/{job_id}/cancel")
async def cancel_background_job(job_id: str, actor: str = "macOS_WebUI"):
    queue = wf.get_workflow_queue()
    try:
        return queue.cancel_job(job_id, actor=actor)
    except ValueError as e:
        raise HTTPException(400, str(e))
