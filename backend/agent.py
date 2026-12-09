"""Gemini 2.5 Flash agentic triage loop and Gmail REST fetcher for FastAPI backend."""

from __future__ import annotations

import base64
import datetime
import html
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types

import database

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SAMPLE_INBOX_PATH = BASE_DIR / "sample_inbox.json"
MODEL_NAME = "gemini-2.5-flash"
FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
)
_CACHED_WORKING_MODEL: str | None = None


class GmailTokenError(Exception):
    """Raised when the user's Google OAuth access_token is invalid or expired."""


class MissingApiKeyError(Exception):
    """Raised when GEMINI_API_KEY is required but not configured in backend/.env."""


@dataclass
class TriageRunResult:
    """Structured outcome returned by run_triage_agent()."""

    new_tasks: list[dict[str, Any]] = field(default_factory=list)
    urgent_alerts: list[dict[str, Any]] = field(default_factory=list)
    ignored_count: int = 0
    emails_scanned: int = 0
    duplicates_skipped: int = 0
    ignored_emails: list[dict[str, str]] = field(default_factory=list)
    model_used: str = MODEL_NAME
    used_fallback: bool = False
    summary: str = ""


def get_gemini_api_key() -> str:
    """Load GEMINI_API_KEY from backend/.env without hardcoding secrets."""
    env_path = BASE_DIR / ".env"
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=True)
    return os.getenv("GEMINI_API_KEY", "").strip()


def _strip_html(raw_html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _decode_b64_text(data: str) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_gmail_body(payload: dict[str, Any]) -> str:
    if not payload:
        return ""

    mime_type = str(payload.get("mimeType", "")).lower()
    body_data = payload.get("body", {}).get("data", "")

    if mime_type == "text/plain" and body_data:
        return _decode_b64_text(body_data).strip()

    plain_chunks: list[str] = []
    html_chunks: list[str] = []
    for part in payload.get("parts") or []:
        part_mime = str(part.get("mimeType", "")).lower()
        if part_mime == "text/plain":
            decoded = _decode_b64_text(part.get("body", {}).get("data", ""))
            if decoded.strip():
                plain_chunks.append(decoded.strip())
        elif part_mime == "text/html":
            decoded = _decode_b64_text(part.get("body", {}).get("data", ""))
            if decoded.strip():
                html_chunks.append(_strip_html(decoded))
        elif part.get("parts"):
            nested = _extract_gmail_body(part)
            if nested:
                plain_chunks.append(nested)

    if plain_chunks:
        return "\n\n".join(plain_chunks).strip()
    if html_chunks:
        return "\n\n".join(html_chunks).strip()
    if mime_type == "text/html" and body_data:
        return _strip_html(_decode_b64_text(body_data))
    if body_data:
        return _decode_b64_text(body_data).strip()
    return ""


def _header_value(headers: list[dict[str, str]], name: str) -> str:
    target = name.lower()
    for header in headers:
        if str(header.get("name", "")).lower() == target:
            return str(header.get("value", "")).strip()
    return ""


def fetch_unread_emails(
    limit: int = 10,
    *,
    demo_mode: bool = False,
    access_token: str | None = None,
    sample_inbox_path: str | Path = DEFAULT_SAMPLE_INBOX_PATH,
) -> dict[str, Any]:
    """
    Fetch up to `limit` unread emails without marking them as read.

    Uses sample_inbox.json when demo_mode=True, or the Gmail REST API with
    the user's OAuth 2.0 access_token.
    """
    clamped_limit = max(1, min(int(limit), 50))

    if demo_mode:
        path = Path(sample_inbox_path)
        if not path.is_file():
            return {"mode": "demo", "count": 0, "emails": []}
        raw = json.loads(path.read_text(encoding="utf-8"))
        emails = raw[:clamped_limit] if isinstance(raw, list) else []
        return {"mode": "demo", "count": len(emails), "emails": emails}

    token = (access_token or "").strip()
    if not token:
        raise GmailTokenError("Missing Google OAuth access_token for Gmail fetch.")

    headers = {"Authorization": f"Bearer {token}"}
    base_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages"

    with httpx.Client(timeout=20.0) as client:
        list_resp = client.get(
            base_url,
            headers=headers,
            params={"q": "is:unread", "maxResults": clamped_limit},
        )
        if list_resp.status_code == 401:
            raise GmailTokenError("Gmail OAuth access_token expired or invalid. Please reconnect Gmail.")
        if list_resp.status_code >= 400:
            raise RuntimeError(f"Gmail API list failed ({list_resp.status_code}): {list_resp.text}")

        msg_refs = list_resp.json().get("messages", [])
        emails: list[dict[str, Any]] = []

        for ref in msg_refs:
            msg_id = ref.get("id")
            if not msg_id:
                continue
            # Strictly GET only (gmail.readonly) — never modifies UNREAD labels.
            msg_resp = client.get(
                f"{base_url}/{msg_id}",
                headers=headers,
                params={"format": "full"},
            )
            if msg_resp.status_code == 401:
                raise GmailTokenError("Gmail OAuth access_token expired during fetch.")
            if msg_resp.status_code >= 400:
                continue

            msg = msg_resp.json()
            payload = msg.get("payload", {})
            msg_headers = payload.get("headers", [])
            body_text = _extract_gmail_body(payload) or str(msg.get("snippet", "")).strip()
            if len(body_text) > 3000:
                body_text = body_text[:3000] + "\n...[truncated]"

            emails.append(
                {
                    "id": msg_id,
                    "sender": _header_value(msg_headers, "From") or "Unknown Sender",
                    "subject": _header_value(msg_headers, "Subject") or "(No Subject)",
                    "date": _header_value(msg_headers, "Date") or "",
                    "snippet": str(msg.get("snippet", "")).strip(),
                    "body": body_text,
                }
            )

    return {"mode": "gmail", "count": len(emails), "emails": emails}


def get_existing_tasks(
    db_path: str | Path | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """Read existing tasks from SQLite tasks.db to prevent duplicate tasks."""
    tasks = database.get_all_tasks(db_path=db_path, sort_by_urgency=False, source=source)
    return {"count": len(tasks), "tasks": tasks}


def save_task(
    task: str,
    deadline: str,
    priority: str,
    sender: str,
    subject: str,
    *,
    source: str = "gmail",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Insert a verified actionable task into SQLite tasks.db with status='Pending'."""
    return database.insert_task(
        task=task,
        deadline=deadline,
        priority=priority,
        sender=sender,
        subject=subject,
        source=source,
        db_path=db_path,
        deduplicate=True,
    )


def _build_tool_declarations() -> types.Tool:
    fetch_decl = types.FunctionDeclaration(
        name="fetch_unread_emails",
        description=(
            "Fetch up to `limit` unread emails from the connected Gmail inbox "
            "(or sample inbox in Demo Mode) without marking emails as read."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "limit": types.Schema(
                    type=types.Type.INTEGER,
                    description="Maximum unread emails to fetch (default 10).",
                )
            },
            required=["limit"],
        ),
    )

    existing_decl = types.FunctionDeclaration(
        name="get_existing_tasks",
        description="Read existing tasks from SQLite tasks.db to avoid adding duplicates.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    )

    save_decl = types.FunctionDeclaration(
        name="save_task",
        description="Save a verified actionable task into SQLite tasks.db with status='Pending'.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "task": types.Schema(type=types.Type.STRING, description="Concise task title."),
                "deadline": types.Schema(
                    type=types.Type.STRING,
                    description="Deadline converted to YYYY-MM-DD, or 'None' if none.",
                ),
                "priority": types.Schema(
                    type=types.Type.STRING,
                    description="Task priority: 'High', 'Medium', or 'Low'.",
                ),
                "sender": types.Schema(type=types.Type.STRING, description="Email sender."),
                "subject": types.Schema(type=types.Type.STRING, description="Email subject."),
            },
            required=["task", "deadline", "priority", "sender", "subject"],
        ),
    )

    return types.Tool(function_declarations=[fetch_decl, existing_decl, save_decl])


def build_system_instruction(today: datetime.date | None = None) -> str:
    """Build system instructions grounding Gemini with today's exact calendar date."""
    ref_today = today or datetime.date.today()
    today_iso = ref_today.isoformat()
    weekday_name = ref_today.strftime("%A")

    return f"""You are an autonomous Agentic Inbox-to-Task Organizer.
Today's date is {today_iso} ({weekday_name}).

Workflow:
1. Call `fetch_unread_emails(limit=10)` to inspect unread messages (read-only).
2. Call `get_existing_tasks()` to check tasks already saved in SQLite `tasks.db`.
3. Filter out promotional spam, marketing offers, newsletters, and purely informational/FYI emails requiring no action.
4. For each NEW actionable task not already covered in `get_existing_tasks()`:
   - Convert relative dates (e.g. "tomorrow", "by Friday", "within 10 days") into `YYYY-MM-DD` using today ({today_iso}, {weekday_name}). Use "None" if no deadline is mentioned.
   - Assign priority strictly as `High`, `Medium`, or `Low`:
     * `High`: urgent requests, penalties, or deadlines within 48 hours of {today_iso}.
     * `Medium`: important work/deliverables due in 3 to 7 days.
     * `Low`: routine or longer-horizon tasks (>7 days or no deadline).
   - Call `save_task(task, deadline, priority, sender, subject)`.
5. Do NOT list already-tracked actionable tasks under `ignored_emails` (only spam, promos, and FYI updates).
6. Finish with ONLY a valid JSON object:
{{
  "emails_scanned": <int>,
  "ignored_count": <int>,
  "ignored_emails": [{{"subject": "...", "sender": "...", "reason": "..."}}],
  "summary": "<brief 1-2 sentence summary>"
}}"""


def _parse_final_json(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if not text:
        return {}
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        brace = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        if brace:
            text = brace.group(1)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _resolve_relative_deadline(text: str, today: datetime.date) -> str:
    lower = text.lower()
    if "tomorrow" in lower:
        return (today + datetime.timedelta(days=1)).isoformat()
    if "due today" in lower or "by today" in lower:
        return today.isoformat()

    in_days = re.search(r"\b(?:within|in)\s+(\d{1,2})\s+days?\b", lower)
    if in_days:
        return (today + datetime.timedelta(days=int(in_days.group(1)))).isoformat()

    weekdays = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }
    for day_name, target_idx in weekdays.items():
        if re.search(rf"\b(?:by|before|on|next)\s+{day_name}\b", lower):
            delta = (target_idx - today.weekday()) % 7
            if f"next {day_name}" in lower and delta == 0:
                delta = 7
            return (today + datetime.timedelta(days=delta)).isoformat()

    return "None"


def _run_demo_preview_loop(
    *,
    limit: int = 10,
    db_path: str | Path | None = None,
    sample_inbox_path: str | Path = DEFAULT_SAMPLE_INBOX_PATH,
) -> TriageRunResult:
    """Deterministic Demo Mode fallback when backend/.env GEMINI_API_KEY is unset."""
    today = datetime.date.today()
    email_resp = fetch_unread_emails(
        limit=limit,
        demo_mode=True,
        sample_inbox_path=sample_inbox_path,
    )
    emails = email_resp.get("emails", [])
    existing_tasks = get_existing_tasks(db_path=db_path, source="demo").get("tasks", [])
    existing_subjects = {str(t.get("subject", "")).strip().lower() for t in existing_tasks}

    new_tasks: list[dict[str, Any]] = []
    ignored_emails: list[dict[str, str]] = []
    duplicates_skipped = 0

    for email in emails:
        subject = str(email.get("subject", "(No Subject)"))
        sender = str(email.get("sender", "Unknown Sender"))
        body = str(email.get("body", "") or email.get("snippet", ""))
        combined = f"{subject}\n{body}"
        lower = combined.lower()

        if any(kw in lower for kw in ("flash sale", "promo code", "70% off", "unsubscribe", "limited time offer")):
            ignored_emails.append({"subject": subject, "sender": sender, "reason": "Promotional spam / offer"})
            continue

        if any(kw in lower for kw in ("fyi:", "no action needed", "no action is required", "informational update")):
            ignored_emails.append({"subject": subject, "sender": sender, "reason": "Informational FYI notice"})
            continue

        if subject.strip().lower() in existing_subjects:
            duplicates_skipped += 1
            continue

        deadline = _resolve_relative_deadline(combined, today)
        if deadline != "None":
            days_left = (datetime.date.fromisoformat(deadline) - today).days
            if days_left <= 2 or "urgent" in lower:
                priority = "High"
            elif days_left <= 7:
                priority = "Medium"
            else:
                priority = "Low"
        else:
            priority = "High" if "urgent" in lower else "Medium"

        task_title = re.sub(r"^(?:URGENT|Action Required):\s*", "", subject, flags=re.IGNORECASE).strip()
        if "proposal" in lower:
            task_title = "Submit Final Project Proposal PDF and system architecture diagram on Canvas"
        elif "oauth" in lower:
            task_title = "Fix expired OAuth token refresh bug and open pull request"
        elif "resume" in lower:
            task_title = "Complete readiness survey and upload updated resume PDF to Career Portal"

        save_res = save_task(
            task=task_title,
            deadline=deadline,
            priority=priority,
            sender=sender,
            subject=subject,
            source="demo",
            db_path=db_path,
        )
        if save_res.get("added") and save_res.get("task_record"):
            new_tasks.append(save_res["task_record"])
        elif save_res.get("duplicate"):
            duplicates_skipped += 1

    all_tasks = database.get_all_tasks(db_path=db_path, source="demo")
    urgent_alerts = database.compute_urgent_alerts(all_tasks)
    return TriageRunResult(
        new_tasks=new_tasks,
        urgent_alerts=urgent_alerts,
        ignored_count=len(ignored_emails),
        emails_scanned=len(emails),
        duplicates_skipped=duplicates_skipped,
        ignored_emails=ignored_emails,
        model_used="demo-preview",
        used_fallback=True,
        summary=(
            f"Demo Preview scanned {len(emails)} emails: added {len(new_tasks)} task(s), "
            f"skipped {duplicates_skipped} duplicate(s), filtered {len(ignored_emails)} email(s)."
        ),
    )


def run_triage_agent(
    *,
    demo_mode: bool = False,
    access_token: str | None = None,
    limit: int = 10,
    db_path: str | Path | None = None,
    sample_inbox_path: str | Path = DEFAULT_SAMPLE_INBOX_PATH,
) -> TriageRunResult:
    """
    Execute the Gemini 2.5 Flash agentic triage loop over Gmail or Demo Mode.
    """
    api_key = get_gemini_api_key()
    if not api_key:
        if demo_mode:
            return _run_demo_preview_loop(
                limit=limit,
                db_path=db_path,
                sample_inbox_path=sample_inbox_path,
            )
        raise MissingApiKeyError("GEMINI_API_KEY is not configured in backend/.env.")

    global _CACHED_WORKING_MODEL
    today = datetime.date.today()
    try:
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=2),
                timeout=20000,
            ),
        )
    except TypeError:
        client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=build_system_instruction(today=today),
        tools=[_build_tool_declarations()],
        temperature=0.1,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    user_prompt = (
        f"Scan up to {limit} unread emails now, check existing SQLite tasks to avoid duplicates, "
        f"save new actionable tasks with YYYY-MM-DD deadlines relative to {today.isoformat()}, "
        "and return the final JSON summary."
    )
    contents: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)])
    ]

    configured_model = os.getenv("GEMINI_MODEL", "").strip()
    if configured_model:
        candidate_models = [configured_model]
    else:
        ordered = [MODEL_NAME, *FALLBACK_MODELS]
        if _CACHED_WORKING_MODEL and _CACHED_WORKING_MODEL in ordered:
            candidate_models = [_CACHED_WORKING_MODEL, *[m for m in ordered if m != _CACHED_WORKING_MODEL]]
        else:
            candidate_models = list(dict.fromkeys(ordered))
    active_model = candidate_models[0]

    new_tasks: list[dict[str, Any]] = []
    emails_scanned = 0
    duplicates_skipped = 0
    final_json: dict[str, Any] = {}
    source_label = "demo" if demo_mode else "gmail"

    model_idx = 0
    max_turns = 12
    for turn in range(max_turns):
        while True:
            active_model = candidate_models[model_idx]
            try:
                response = client.models.generate_content(
                    model=active_model,
                    contents=contents,
                    config=config,
                )
                if not configured_model:
                    _CACHED_WORKING_MODEL = active_model
                break
            except Exception as api_exc:
                err_str = str(api_exc)
                unavailable = any(
                    tok in err_str
                    for tok in (
                        "404",
                        "NOT_FOUND",
                        "no longer available",
                        "503",
                        "UNAVAILABLE",
                        "high demand",
                        "429",
                        "RESOURCE_EXHAUSTED",
                    )
                )
                if unavailable and model_idx + 1 < len(candidate_models):
                    model_idx += 1
                    continue
                raise

        candidates = response.candidates or []
        if candidates and candidates[0].content:
            contents.append(candidates[0].content)

        function_calls = response.function_calls or []
        if not function_calls:
            final_json = _parse_final_json(response.text or "")
            break

        response_parts: list[types.Part] = []
        for fc in function_calls:
            fn_name = fc.name or ""
            fn_args = dict(fc.args or {})

            if fn_name == "fetch_unread_emails":
                try:
                    req_limit = int(fn_args.get("limit", limit))
                except (TypeError, ValueError):
                    req_limit = limit
                result = fetch_unread_emails(
                    limit=req_limit,
                    demo_mode=demo_mode,
                    access_token=access_token,
                    sample_inbox_path=sample_inbox_path,
                )
                emails_scanned = int(result.get("count", emails_scanned))
            elif fn_name == "get_existing_tasks":
                result = get_existing_tasks(db_path=db_path, source=source_label)
            elif fn_name == "save_task":
                result = save_task(
                    task=str(fn_args.get("task", "")),
                    deadline=str(fn_args.get("deadline", "None")),
                    priority=str(fn_args.get("priority", "Medium")),
                    sender=str(fn_args.get("sender", "Unknown Sender")),
                    subject=str(fn_args.get("subject", "(No Subject)")),
                    source=source_label,
                    db_path=db_path,
                )
                if result.get("added") and result.get("task_record"):
                    new_tasks.append(result["task_record"])
                elif result.get("duplicate"):
                    duplicates_skipped += 1
            else:
                result = {"error": f"Unknown tool: {fn_name}"}

            response_parts.append(
                types.Part.from_function_response(name=fn_name, response={"result": result})
            )

        contents.append(types.Content(role="user", parts=response_parts))

    ignored_raw = final_json.get("ignored_emails", [])
    ignored_emails: list[dict[str, str]] = []
    if isinstance(ignored_raw, list):
        for item in ignored_raw:
            if isinstance(item, dict):
                ignored_emails.append(
                    {
                        "subject": str(item.get("subject", "(No Subject)")),
                        "sender": str(item.get("sender", "")),
                        "reason": str(item.get("reason", "Filtered email")),
                    }
                )

    if "ignored_count" in final_json:
        try:
            ignored_count = max(0, int(final_json["ignored_count"]))
        except (TypeError, ValueError):
            ignored_count = len(ignored_emails)
    else:
        ignored_count = len(ignored_emails)

    all_tasks = database.get_all_tasks(db_path=db_path, source=source_label)
    urgent_alerts = database.compute_urgent_alerts(all_tasks)
    summary = str(final_json.get("summary", "")).strip() or (
        f"Scanned {emails_scanned} unread email(s): added {len(new_tasks)} task(s), "
        f"skipped {duplicates_skipped} duplicate(s), filtered {ignored_count} email(s)."
    )

    return TriageRunResult(
        new_tasks=new_tasks,
        urgent_alerts=urgent_alerts,
        ignored_count=ignored_count,
        emails_scanned=emails_scanned,
        duplicates_skipped=duplicates_skipped,
        ignored_emails=ignored_emails,
        model_used=active_model,
        used_fallback=False,
        summary=summary,
    )
