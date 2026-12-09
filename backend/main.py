"""FastAPI backend server for Agentic Inbox-to-Task Organizer."""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from typing import Any, Literal

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import agent
import database
import oauth_helper


class TriageRequest(BaseModel):
    access_token: str | None = Field(default=None, description="Google OAuth 2.0 access token")
    demo_mode: bool = Field(default=False, description="Run against sample_inbox.json")
    limit: int = Field(default=10, ge=1, le=50)


class TaskToggleRequest(BaseModel):
    status: Literal["Pending", "Completed"] | None = None


class ManualTaskRequest(BaseModel):
    task: str = Field(..., min_length=1, max_length=300)
    deadline: str = Field(default="None")
    priority: Literal["High", "Medium", "Low"] = Field(default="Medium")
    sender: str = Field(default="Manual Entry")
    subject: str = Field(default="Added from Mobile App")
    source: Literal["manual", "demo", "gmail"] = Field(default="manual")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.init_db()
    yield


app = FastAPI(
    title="Agentic Inbox-to-Task Organizer API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root_status() -> dict[str, Any]:
    """Root health endpoint for Render.com deployment checks."""
    return {
        "service": "Agentic Inbox-to-Task Organizer API",
        "status": "ok",
        "gemini_configured": bool(agent.get_gemini_api_key()),
    }


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Basic health and configuration readiness endpoint."""
    return {
        "status": "ok",
        "gemini_configured": bool(agent.get_gemini_api_key()),
        "primary_model": agent.MODEL_NAME,
    }


@app.post("/api/triage")
def triage_inbox(payload: TriageRequest) -> dict[str, Any]:
    """Run the Gemini agentic triage loop over Gmail (or Demo Mode) and store tasks."""
    if not payload.demo_mode and not (payload.access_token and payload.access_token.strip()):
        raise HTTPException(
            status_code=400,
            detail="Provide either demo_mode=true or a valid Google OAuth access_token.",
        )

    try:
        result = agent.run_triage_agent(
            demo_mode=payload.demo_mode,
            access_token=payload.access_token,
            limit=payload.limit,
        )
    except agent.GmailTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except agent.MissingApiKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Triage failed: {exc}") from exc

    return {
        "new_tasks": result.new_tasks,
        "urgent_alerts": result.urgent_alerts,
        "ignored_count": result.ignored_count,
        "emails_scanned": result.emails_scanned,
        "duplicates_skipped": result.duplicates_skipped,
        "ignored_emails": result.ignored_emails,
        "model_used": result.model_used,
        "used_fallback": result.used_fallback,
        "summary": result.summary,
    }


@app.get("/api/tasks")
def list_tasks(source: Literal["demo", "gmail", "manual"] | None = None) -> dict[str, Any]:
    """Return tasks from SQLite sorted by urgency and deadline, optionally filtered by source."""
    tasks = database.get_all_tasks(sort_by_urgency=True, source=source)
    urgent_alerts = database.compute_urgent_alerts(tasks)
    total_active = sum(1 for t in tasks if t.get("status") == "Pending")
    total_completed = sum(1 for t in tasks if t.get("status") == "Completed")
    return {
        "tasks": tasks,
        "urgent_alerts": urgent_alerts,
        "total_active": total_active,
        "total_completed": total_completed,
    }


@app.patch("/api/tasks/{task_id}")
def update_task_status(
    task_id: int,
    payload: TaskToggleRequest | None = Body(default=None),
    source: Literal["demo", "gmail", "manual"] | None = None,
) -> dict[str, Any]:
    """Toggle a task between Pending and Completed (or set an explicit status)."""
    target_status = payload.status if payload is not None else None
    updated = database.toggle_task_status(task_id, new_status=target_status)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

    active_source = source or updated.get("source")
    all_tasks = database.get_all_tasks(sort_by_urgency=True, source=active_source)
    return {
        "task": updated,
        "urgent_alerts": database.compute_urgent_alerts(all_tasks),
    }


@app.post("/api/tasks", status_code=201)
def create_manual_task(payload: ManualTaskRequest) -> dict[str, Any]:
    """Allow manually adding a task from the mobile app."""
    res = database.insert_task(
        task=payload.task,
        deadline=payload.deadline,
        priority=payload.priority,
        sender=payload.sender,
        subject=payload.subject,
        source=payload.source,
        deduplicate=False,
    )
    if not res.get("added"):
        raise HTTPException(status_code=400, detail=res.get("error", "Could not create task."))

    all_tasks = database.get_all_tasks(sort_by_urgency=True, source=payload.source)
    return {
        "task": res["task_record"],
        "urgent_alerts": database.compute_urgent_alerts(all_tasks),
    }


@app.delete("/api/tasks")
def reset_tasks(source: Literal["demo", "gmail", "manual"] | None = None) -> dict[str, str]:
    """Clear tasks from SQLite tasks.db (optionally scoped by source)."""
    database.clear_tasks(source=source)
    return {"status": "cleared"}


@app.post("/api/auth/google/start")
def start_google_oauth(force_new: bool = False) -> dict[str, Any]:
    """Start PC-assisted Gmail OAuth 2.0 flow (used by Expo Go on phones)."""
    return oauth_helper.start_pc_oauth(force_new=force_new)


@app.get("/api/auth/google/status")
def google_oauth_status() -> dict[str, Any]:
    """Check whether the PC-assisted Gmail OAuth flow completed."""
    return oauth_helper.get_pc_oauth_status()


@app.post("/api/auth/google/cancel")
def cancel_google_oauth() -> dict[str, str]:
    """Cancel an in-progress PC-assisted Gmail OAuth flow."""
    return oauth_helper.cancel_pc_oauth()


@app.delete("/api/auth/google")
def clear_google_oauth() -> dict[str, str]:
    """Clear cached backend Gmail token so another account can sign in."""
    return oauth_helper.clear_cached_oauth_token()


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
