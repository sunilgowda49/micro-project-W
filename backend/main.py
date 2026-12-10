"""FastAPI backend server for Agentic Inbox-to-Task Organizer."""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from typing import Any, Literal
import urllib.parse

from dotenv import load_dotenv
from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
import httpx
from pydantic import BaseModel, Field

import agent
import database
import oauth_helper

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DEFAULT_OAUTH_REDIRECT_URI = "https://agentic-inbox-backend.onrender.com/auth/callback"
DEEP_LINK_AUTH_URL = "agenticinbox://auth"


def _get_google_oauth_config() -> tuple[str, str, str]:
    """Load Web OAuth credentials and redirect URI from environment / backend/.env."""
    env_path = agent.BASE_DIR / ".env"
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=False)
    client_id = os.getenv("GOOGLE_WEB_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_WEB_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", DEFAULT_OAUTH_REDIRECT_URI).strip()
    if not redirect_uri:
        redirect_uri = DEFAULT_OAUTH_REDIRECT_URI
    return client_id, client_secret, redirect_uri


def _deep_link_redirect(**params: str) -> RedirectResponse:
    query = urllib.parse.urlencode(params)
    return RedirectResponse(url=f"{DEEP_LINK_AUTH_URL}?{query}", status_code=302)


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
    client_id, client_secret, _ = _get_google_oauth_config()
    return {
        "status": "ok",
        "gemini_configured": bool(agent.get_gemini_api_key()),
        "oauth_configured": bool(client_id and client_secret),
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


@app.get("/auth/login")
def google_oauth_login() -> RedirectResponse:
    """Redirect the mobile browser to Google OAuth 2.0 consent screen."""
    client_id, client_secret, redirect_uri = _get_google_oauth_config()
    if not client_id or not client_secret:
        return _deep_link_redirect(
            error=(
                "Backend OAuth is not configured: set GOOGLE_WEB_CLIENT_ID and "
                "GOOGLE_WEB_CLIENT_SECRET environment variables on the server."
            )
        )

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_READONLY_SCOPE,
        "access_type": "offline",
        "prompt": "select_account consent",
        "include_granted_scopes": "true",
    }
    auth_url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"
    return RedirectResponse(url=auth_url, status_code=302)


@app.get("/auth/callback")
def google_oauth_callback(
    code: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> RedirectResponse:
    """Exchange Google authorization code for access_token and deep-link back to Flutter app."""
    if error:
        message = f"{error}: {error_description}" if error_description else error
        return _deep_link_redirect(error=message)

    if not code or not code.strip():
        return _deep_link_redirect(
            error="Google OAuth callback did not return an authorization code."
        )

    client_id, client_secret, redirect_uri = _get_google_oauth_config()
    if not client_id or not client_secret:
        return _deep_link_redirect(
            error=(
                "Backend OAuth is not configured: set GOOGLE_WEB_CLIENT_ID and "
                "GOOGLE_WEB_CLIENT_SECRET environment variables on the server."
            )
        )

    try:
        resp = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code.strip(),
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=20.0,
        )
    except Exception as exc:
        return _deep_link_redirect(error=f"Token exchange request failed: {exc}")

    try:
        token_data = resp.json()
    except Exception:
        return _deep_link_redirect(
            error=f"Google token endpoint returned HTTP {resp.status_code}: {resp.text[:300]}"
        )

    access_token = token_data.get("access_token") if isinstance(token_data, dict) else None
    if resp.status_code != 200 or not access_token:
        err_code = (
            token_data.get("error")
            if isinstance(token_data, dict) and token_data.get("error")
            else f"HTTP {resp.status_code}"
        )
        err_desc = (
            token_data.get("error_description")
            if isinstance(token_data, dict) and token_data.get("error_description")
            else resp.text[:300]
        )
        message = f"{err_code}: {err_desc}" if err_desc else str(err_code)
        return _deep_link_redirect(error=message)

    granted_scope = str(token_data.get("scope", ""))
    if granted_scope and GMAIL_READONLY_SCOPE not in granted_scope.split():
        return _deep_link_redirect(
            error=(
                f"Gmail read-only permission ({GMAIL_READONLY_SCOPE}) was not granted. "
                f"Granted scopes: {granted_scope}"
            )
        )

    return _deep_link_redirect(access_token=str(access_token))


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
