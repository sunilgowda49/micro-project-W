"""Agent tools and CSV persistence helpers for MailPilot."""

from __future__ import annotations

import base64
import datetime
import html
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SAMPLE_INBOX_PATH = BASE_DIR / "sample_inbox.json"
DEFAULT_TASKS_CSV_PATH = BASE_DIR / "tasks.csv"

TASK_COLUMNS = [
    "id",
    "task",
    "deadline",
    "priority",
    "sender",
    "source_subject",
    "status",
    "created_at",
]

VALID_PRIORITIES = ("High", "Medium", "Low")
VALID_STATUSES = ("Pending", "Completed")

_TOOL_CONTEXT: dict[str, Any] = {
    "demo_mode": True,
    "gmail_service": None,
    "sample_inbox_path": DEFAULT_SAMPLE_INBOX_PATH,
    "tasks_csv_path": DEFAULT_TASKS_CSV_PATH,
}


def configure_tools(
    *,
    demo_mode: bool = True,
    gmail_service: Any = None,
    sample_inbox_path: str | Path = DEFAULT_SAMPLE_INBOX_PATH,
    tasks_csv_path: str | Path = DEFAULT_TASKS_CSV_PATH,
) -> None:
    """Configure runtime context used by agent tool functions."""
    _TOOL_CONTEXT["demo_mode"] = bool(demo_mode)
    _TOOL_CONTEXT["gmail_service"] = gmail_service
    _TOOL_CONTEXT["sample_inbox_path"] = Path(sample_inbox_path)
    _TOOL_CONTEXT["tasks_csv_path"] = Path(tasks_csv_path)


def reset_tool_context() -> None:
    """Reset tool runtime context to project defaults."""
    configure_tools(
        demo_mode=True,
        gmail_service=None,
        sample_inbox_path=DEFAULT_SAMPLE_INBOX_PATH,
        tasks_csv_path=DEFAULT_TASKS_CSV_PATH,
    )


def _get_tasks_path(tasks_path: str | Path | None = None) -> Path:
    if tasks_path is not None:
        return Path(tasks_path)
    return Path(_TOOL_CONTEXT["tasks_csv_path"])


def _get_sample_path(sample_path: str | Path | None = None) -> Path:
    if sample_path is not None:
        return Path(sample_path)
    return Path(_TOOL_CONTEXT["sample_inbox_path"])


def _strip_html(raw_html: str) -> str:
    """Convert simple HTML email content into clean readable text."""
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
        raw_bytes = base64.urlsafe_b64decode(padded.encode("ascii"))
        return raw_bytes.decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_gmail_body(payload: dict[str, Any]) -> str:
    """Recursively extract plain-text (or fallback HTML) body from a Gmail message payload."""
    if not payload:
        return ""

    mime_type = str(payload.get("mimeType", "")).lower()
    body_data = payload.get("body", {}).get("data", "")

    if mime_type == "text/plain" and body_data:
        return _decode_b64_text(body_data).strip()

    parts = payload.get("parts") or []
    plain_chunks: list[str] = []
    html_chunks: list[str] = []

    for part in parts:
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


def fetch_unread_emails(limit: int = 10) -> dict[str, Any]:
    """
    Fetch unread emails without marking them as read.

    In Demo Mode, reads messages from sample_inbox.json.
    In Gmail Mode, queries the Gmail API with q='is:unread' using read-only calls.
    """
    clamped_limit = max(1, min(int(limit), 50))

    if _TOOL_CONTEXT["demo_mode"]:
        sample_path = _get_sample_path()
        if not sample_path.is_file():
            return {
                "mode": "demo",
                "count": 0,
                "emails": [],
                "error": f"Sample inbox file not found: {sample_path}",
            }
        raw_emails = json.loads(sample_path.read_text(encoding="utf-8"))
        emails = raw_emails[:clamped_limit] if isinstance(raw_emails, list) else []
        return {
            "mode": "demo",
            "count": len(emails),
            "emails": emails,
        }

    service = _TOOL_CONTEXT.get("gmail_service")
    if service is None:
        raise RuntimeError(
            "Gmail API service is not connected. Connect Gmail first or switch to Demo Mode."
        )

    list_resp = (
        service.users()
        .messages()
        .list(userId="me", q="is:unread", maxResults=clamped_limit)
        .execute()
    )
    message_refs = list_resp.get("messages", [])
    emails: list[dict[str, Any]] = []

    for ref in message_refs:
        msg_id = ref.get("id")
        if not msg_id:
            continue
        # users.messages.get is strictly read-only and never clears the UNREAD label.
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=msg_id, format="full")
            .execute()
        )
        payload = msg.get("payload", {})
        headers = payload.get("headers", [])
        body_text = _extract_gmail_body(payload) or str(msg.get("snippet", "")).strip()
        if len(body_text) > 3000:
            body_text = body_text[:3000] + "\n...[truncated]"

        emails.append(
            {
                "id": msg_id,
                "sender": _header_value(headers, "From") or "Unknown Sender",
                "subject": _header_value(headers, "Subject") or "(No Subject)",
                "date": _header_value(headers, "Date") or "",
                "snippet": str(msg.get("snippet", "")).strip(),
                "body": body_text,
            }
        )

    return {
        "mode": "gmail",
        "count": len(emails),
        "emails": emails,
    }


def load_tasks_df(tasks_path: str | Path | None = None) -> pd.DataFrame:
    """Load tasks.csv into a normalized pandas DataFrame."""
    path = _get_tasks_path(tasks_path)
    if not path.is_file() or path.stat().st_size == 0:
        return pd.DataFrame(columns=TASK_COLUMNS)

    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in TASK_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[TASK_COLUMNS].copy()

    # Ensure every row has a stable task ID and valid status/priority defaults.
    for idx in df.index:
        if not str(df.at[idx, "id"]).strip():
            df.at[idx, "id"] = f"TSK-{idx + 1:03d}"
        if df.at[idx, "status"] not in VALID_STATUSES:
            df.at[idx, "status"] = "Pending"
        if df.at[idx, "priority"] not in VALID_PRIORITIES:
            df.at[idx, "priority"] = normalize_priority(df.at[idx, "priority"])
    return df


def save_tasks_df(df: pd.DataFrame, tasks_path: str | Path | None = None) -> None:
    """Persist the tasks DataFrame to tasks.csv."""
    path = _get_tasks_path(tasks_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    for col in TASK_COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out = out[TASK_COLUMNS]
    out.to_csv(path, index=False, encoding="utf-8")


def clear_tasks_csv(tasks_path: str | Path | None = None) -> None:
    """Reset tasks.csv to an empty table with header columns."""
    save_tasks_df(pd.DataFrame(columns=TASK_COLUMNS), tasks_path=tasks_path)


def update_task_status(
    task_id: str,
    new_status: str,
    tasks_path: str | Path | None = None,
) -> bool:
    """Update a single task's status ('Pending' or 'Completed') in tasks.csv."""
    if new_status not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{new_status}'. Expected one of {VALID_STATUSES}.")
    df = load_tasks_df(tasks_path=tasks_path)
    mask = df["id"].astype(str) == str(task_id)
    if not mask.any():
        return False
    df.loc[mask, "status"] = new_status
    save_tasks_df(df, tasks_path=tasks_path)
    return True


def get_existing_tasks() -> dict[str, Any]:
    """Read tasks.csv and return all stored tasks so duplicates can be avoided."""
    df = load_tasks_df()
    records = df.to_dict(orient="records")
    return {
        "count": len(records),
        "tasks": records,
    }


def normalize_priority(priority: str) -> str:
    """Normalize priority label to High, Medium, or Low."""
    cleaned = str(priority or "").strip().lower()
    if cleaned in ("high", "urgent", "critical", "p0", "p1"):
        return "High"
    if cleaned in ("low", "minor", "p3"):
        return "Low"
    return "Medium"


def normalize_deadline(deadline: str) -> str:
    """Normalize deadline to YYYY-MM-DD when valid, otherwise 'None'."""
    cleaned = str(deadline or "").strip()
    if not cleaned or cleaned.lower() in ("none", "n/a", "na", "null", "no deadline"):
        return "None"
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", cleaned)
    if match:
        candidate = match.group(1)
        try:
            datetime.date.fromisoformat(candidate)
            return candidate
        except ValueError:
            return "None"
    return "None"


def _normalize_text(value: str) -> str:
    return re.sub(r"\W+", " ", str(value or "").lower()).strip()


def _token_jaccard(a: str, b: str) -> float:
    tokens_a = set(_normalize_text(a).split())
    tokens_b = set(_normalize_text(b).split())
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def _is_duplicate_task(
    df: pd.DataFrame,
    task: str,
    sender: str,
    source_subject: str,
) -> bool:
    """Detect whether an equivalent task already exists in tasks.csv."""
    if df.empty:
        return False

    norm_task = _normalize_text(task)
    norm_subject = _normalize_text(source_subject)
    norm_sender = _normalize_text(sender)

    for _, row in df.iterrows():
        existing_task = _normalize_text(row.get("task", ""))
        existing_subject = _normalize_text(row.get("source_subject", ""))
        existing_sender = _normalize_text(row.get("sender", ""))

        if norm_task and existing_task == norm_task:
            return True

        if (
            norm_subject
            and existing_subject == norm_subject
            and (not norm_sender or existing_sender == norm_sender)
            and _token_jaccard(task, row.get("task", "")) >= 0.55
        ):
            return True

    return False


def _next_task_id(df: pd.DataFrame) -> str:
    """Generate the next sequential TSK-XXX identifier."""
    max_num = 0
    if not df.empty and "id" in df.columns:
        for val in df["id"]:
            match = re.search(r"(\d+)$", str(val))
            if match:
                max_num = max(max_num, int(match.group(1)))
    return f"TSK-{max_num + 1:03d}"


def add_task_to_csv(
    task: str,
    deadline: str,
    priority: str,
    sender: str,
    source_subject: str,
) -> dict[str, Any]:
    """
    Append a verified actionable task to tasks.csv with status='Pending'.

    Performs defensive deduplication against existing tasks in tasks.csv.
    """
    task_clean = " ".join(str(task or "").split()).strip()
    if not task_clean:
        return {
            "added": False,
            "duplicate": False,
            "error": "Task description cannot be empty.",
        }

    deadline_clean = normalize_deadline(deadline)
    priority_clean = normalize_priority(priority)
    sender_clean = " ".join(str(sender or "").split()).strip() or "Unknown Sender"
    subject_clean = " ".join(str(source_subject or "").split()).strip() or "(No Subject)"

    df = load_tasks_df()
    if _is_duplicate_task(df, task_clean, sender_clean, subject_clean):
        return {
            "added": False,
            "duplicate": True,
            "message": f"Skipped duplicate task for '{subject_clean}'.",
        }

    new_row = {
        "id": _next_task_id(df),
        "task": task_clean,
        "deadline": deadline_clean,
        "priority": priority_clean,
        "sender": sender_clean,
        "source_subject": subject_clean,
        "status": "Pending",
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    updated_df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    save_tasks_df(updated_df)

    return {
        "added": True,
        "duplicate": False,
        "task_record": new_row,
    }


def evaluate_deadline_urgency(
    deadline_str: str,
    today: datetime.date | None = None,
) -> tuple[bool, str]:
    """
    Return (due_within_48h, human_label) for a YYYY-MM-DD deadline string.
    """
    ref_today = today or datetime.date.today()
    normalized = normalize_deadline(deadline_str)
    if normalized == "None":
        return False, "No deadline"

    due_date = datetime.date.fromisoformat(normalized)
    days_left = (due_date - ref_today).days

    if days_left < 0:
        overdue_days = abs(days_left)
        unit = "day" if overdue_days == 1 else "days"
        return True, f"Overdue by {overdue_days} {unit}"
    if days_left == 0:
        return True, "Due today"
    if days_left == 1:
        return True, "Due tomorrow (<24h)"
    if days_left == 2:
        return True, "Due in 48 hours"
    return False, f"Due in {days_left} days"
