"""Gemini 2.5 Flash agentic triage loop for MailPilot."""

from __future__ import annotations

import datetime
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from google import genai
from google.genai import types

import tools

BASE_DIR = Path(__file__).resolve().parent
MODEL_NAME = "gemini-2.5-flash"
FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash")


@dataclass
class TriageResult:
    """Structured result returned by an inbox triage run."""

    success: bool
    mode: str
    used_fallback: bool = False
    model_used: str = MODEL_NAME
    emails_scanned: int = 0
    tasks_added: int = 0
    duplicates_skipped: int = 0
    ignored_count: int = 0
    ignored_emails: list[dict[str, str]] = field(default_factory=list)
    added_tasks: list[dict[str, Any]] = field(default_factory=list)
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""
    error: str | None = None
    error_instructions: list[str] = field(default_factory=list)
    scanned_at: str = field(
        default_factory=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )


def get_gemini_api_key() -> str:
    """Load .env if present and return GEMINI_API_KEY without hardcoding secrets."""
    env_path = BASE_DIR / ".env"
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=True)
    else:
        load_dotenv(override=False)
    return os.getenv("GEMINI_API_KEY", "").strip()


def has_gemini_api_key() -> bool:
    """Return True if a non-empty GEMINI_API_KEY is configured."""
    return bool(get_gemini_api_key())


def _build_tool_declarations() -> types.Tool:
    """Create explicit Gemini function declarations matching tools.py signatures."""
    fetch_decl = types.FunctionDeclaration(
        name="fetch_unread_emails",
        description=(
            "Fetch up to `limit` unread emails from the connected Gmail inbox "
            "(or sample inbox in Demo Mode) without marking any email as read."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "limit": types.Schema(
                    type=types.Type.INTEGER,
                    description="Maximum number of unread emails to retrieve (default 10).",
                )
            },
            required=["limit"],
        ),
    )

    existing_decl = types.FunctionDeclaration(
        name="get_existing_tasks",
        description=(
            "Read existing tasks stored in tasks.csv so duplicate tasks are not added "
            "during triage or inbox re-scans."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={},
        ),
    )

    add_decl = types.FunctionDeclaration(
        name="add_task_to_csv",
        description=(
            "Append a verified actionable task extracted from an email to tasks.csv "
            "with status='Pending'."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "task": types.Schema(
                    type=types.Type.STRING,
                    description="Clear, concise action item description.",
                ),
                "deadline": types.Schema(
                    type=types.Type.STRING,
                    description="Deadline converted to YYYY-MM-DD, or 'None' if no deadline.",
                ),
                "priority": types.Schema(
                    type=types.Type.STRING,
                    description="Priority level: 'High', 'Medium', or 'Low'.",
                ),
                "sender": types.Schema(
                    type=types.Type.STRING,
                    description="Email sender name and/or email address.",
                ),
                "source_subject": types.Schema(
                    type=types.Type.STRING,
                    description="Original email subject line.",
                ),
            },
            required=["task", "deadline", "priority", "sender", "source_subject"],
        ),
    )

    return types.Tool(function_declarations=[fetch_decl, existing_decl, add_decl])


def build_system_instruction(today: datetime.date | None = None) -> str:
    """Build system instructions grounding Gemini with today's exact calendar date."""
    ref_today = today or datetime.date.today()
    weekday_name = ref_today.strftime("%A")
    today_iso = ref_today.isoformat()

    return f"""You are MailPilot, an autonomous email & task triage agent.
Today's date is {today_iso} ({weekday_name}).

Your job is to inspect unread emails, filter out noise, deduplicate against existing tasks, and record genuine action items into tasks.csv using your tools.

Follow this exact workflow:
1. Call `fetch_unread_emails(limit=10)` to retrieve unread emails (read-only).
2. Call `get_existing_tasks()` to check all existing tasks in `tasks.csv`.
3. Analyze every fetched email carefully:
   - IGNORE promotional emails, sales/discount offers, marketing newsletters, spam, and purely informational/FYI updates that require no action.
   - EXTRACT only concrete, actionable tasks, assignments, deliverables, or requests directed at the user.
   - SKIP any actionable email that is already represented in `get_existing_tasks()` (avoid duplicates; do NOT list already-tracked actionable tasks under `ignored_emails`).
4. For each NEW actionable task:
   - Convert relative dates (such as "tomorrow", "by Friday", "next Monday", "within 5 days") into an exact `YYYY-MM-DD` date relative to today ({today_iso}, {weekday_name}). Use "None" only if there is no deadline at all.
   - Assign priority strictly as one of `High`, `Medium`, or `Low`:
     * `High`: urgent requests, explicit urgency/penalties, or deadlines due within 48 hours of {today_iso}.
     * `Medium`: important work/assignments due in 3 to 7 days.
     * `Low`: routine/longer-horizon tasks due in more than 7 days or with no tight deadline.
   - Call `add_task_to_csv(task, deadline, priority, sender, source_subject)`.
5. After all tool calls complete, respond ONLY with a valid JSON object (no markdown fences) with this exact schema:
{{
  "emails_scanned": <int>,
  "tasks_added": <int>,
  "ignored_count": <int>,
  "ignored_emails": [
    {{"subject": "<subject>", "sender": "<sender>", "reason": "<short reason ignored>"}}
  ],
  "summary": "<concise 1-2 sentence summary of triage results>"
}}"""


def _execute_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute a declared tool safely by name."""
    if name == "fetch_unread_emails":
        raw_limit = args.get("limit", 10)
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            limit = 10
        return tools.fetch_unread_emails(limit=limit)

    if name == "get_existing_tasks":
        return tools.get_existing_tasks()

    if name == "add_task_to_csv":
        return tools.add_task_to_csv(
            task=str(args.get("task", "")),
            deadline=str(args.get("deadline", "None")),
            priority=str(args.get("priority", "Medium")),
            sender=str(args.get("sender", "Unknown Sender")),
            source_subject=str(args.get("source_subject", "(No Subject)")),
        )

    return {"error": f"Unknown tool requested: {name}"}


def _format_tool_start_message(name: str, args: dict[str, Any]) -> str:
    if name == "fetch_unread_emails":
        return f"Calling `fetch_unread_emails(limit={args.get('limit', 10)})`..."
    if name == "get_existing_tasks":
        return "Calling `get_existing_tasks()` to check `tasks.csv` for duplicates..."
    if name == "add_task_to_csv":
        task_preview = str(args.get("task", ""))[:65]
        priority = args.get("priority", "Medium")
        deadline = args.get("deadline", "None")
        return f"Calling `add_task_to_csv` — [{priority}] {task_preview} (Due: {deadline})"
    return f"Calling `{name}`..."


def _format_tool_result_message(name: str, result: dict[str, Any]) -> str:
    if name == "fetch_unread_emails":
        count = result.get("count", 0)
        mode_label = "sample_inbox.json" if result.get("mode") == "demo" else "Gmail API (read-only)"
        return f"Fetched {count} unread email(s) from {mode_label}."
    if name == "get_existing_tasks":
        count = result.get("count", 0)
        return f"Loaded {count} existing task(s) from `tasks.csv`."
    if name == "add_task_to_csv":
        if result.get("added"):
            rec = result.get("task_record", {})
            return (
                f"Saved `{rec.get('id', 'task')}`: {rec.get('task', '')} "
                f"(Due {rec.get('deadline', 'None')} • {rec.get('priority', 'Medium')})"
            )
        if result.get("duplicate"):
            return result.get("message", "Skipped duplicate task.")
        return f"Skipped invalid task: {result.get('error', 'unknown error')}"
    return f"Completed `{name}`."


def _parse_final_json(raw_text: str) -> dict[str, Any]:
    """Extract JSON summary from Gemini's final response text."""
    text = (raw_text or "").strip()
    if not text:
        return {}
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(1)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _emit(
    callback: Callable[[dict[str, Any]], None] | None,
    event: dict[str, Any],
) -> None:
    if callback is not None:
        callback(event)


def _resolve_relative_deadline(text: str, today: datetime.date) -> str:
    """Resolve common relative date phrases into YYYY-MM-DD relative to today."""
    lower = text.lower()
    if "tomorrow" in lower:
        return (today + datetime.timedelta(days=1)).isoformat()
    if "today" in lower and ("due today" in lower or "by today" in lower):
        return today.isoformat()

    in_days = re.search(r"\b(?:within|in)\s+(\d{1,2})\s+days?\b", lower)
    if in_days:
        days = int(in_days.group(1))
        return (today + datetime.timedelta(days=days)).isoformat()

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
    on_event: Callable[[dict[str, Any]], None] | None = None,
    step_delay: float = 0.12,
) -> TriageResult:
    """
    Deterministic Demo Mode fallback using the exact same tools.py toolset
    when GEMINI_API_KEY is not configured in .env yet.
    """
    today = datetime.date.today()
    trace: list[dict[str, Any]] = []
    added_tasks: list[dict[str, Any]] = []
    ignored_emails: list[dict[str, str]] = []
    duplicates_skipped = 0

    def run_step(tool_name: str, args: dict[str, Any], progress: float) -> dict[str, Any]:
        _emit(
            on_event,
            {
                "type": "tool_start",
                "tool": tool_name,
                "args": args,
                "message": _format_tool_start_message(tool_name, args),
                "progress": progress,
            },
        )
        if step_delay > 0:
            time.sleep(step_delay)
        result = _execute_tool(tool_name, args)
        msg = _format_tool_result_message(tool_name, result)
        trace.append({"tool": tool_name, "args": args, "result_summary": msg})
        _emit(
            on_event,
            {
                "type": "tool_end",
                "tool": tool_name,
                "result": result,
                "message": msg,
                "progress": min(progress + 0.12, 0.95),
            },
        )
        return result

    _emit(
        on_event,
        {
            "type": "phase",
            "message": "Offline Demo Preview: starting inbox triage pipeline...",
            "progress": 0.1,
        },
    )

    email_resp = run_step("fetch_unread_emails", {"limit": limit}, 0.2)
    emails = email_resp.get("emails", [])
    existing_resp = run_step("get_existing_tasks", {}, 0.4)
    existing_tasks = existing_resp.get("tasks", [])
    existing_subjects = {
        str(t.get("source_subject", "")).strip().lower() for t in existing_tasks
    }

    total_emails = max(len(emails), 1)
    for idx, email in enumerate(emails):
        subject = str(email.get("subject", "(No Subject)"))
        sender = str(email.get("sender", "Unknown Sender"))
        body = str(email.get("body", "") or email.get("snippet", ""))
        combined = f"{subject}\n{body}"
        lower = combined.lower()
        base_progress = 0.5 + 0.4 * ((idx + 1) / total_emails)

        if any(kw in lower for kw in ("flash sale", "promo code", "70% off", "unsubscribe", "limited time offer")):
            ignored_emails.append(
                {
                    "subject": subject,
                    "sender": sender,
                    "reason": "Promotional offer / marketing spam",
                }
            )
            continue

        if any(kw in lower for kw in ("fyi:", "no action needed", "no action is required", "informational update")):
            ignored_emails.append(
                {
                    "subject": subject,
                    "sender": sender,
                    "reason": "Informational FYI notice (no action required)",
                }
            )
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

        clean_task = re.sub(r"^(?:URGENT|Action Required):\s*", "", subject, flags=re.IGNORECASE).strip()
        if "capstone" in lower:
            clean_task = "Submit 3-page Capstone Project Proposal PDF and system architecture diagram on Canvas"
        elif "oauth" in lower:
            clean_task = "Fix expired OAuth token refresh bug and open pull request"
        elif "resume" in lower:
            clean_task = "Complete 5-minute readiness survey and upload updated resume PDF to Career Portal"

        add_res = run_step(
            "add_task_to_csv",
            {
                "task": clean_task,
                "deadline": deadline,
                "priority": priority,
                "sender": sender,
                "source_subject": subject,
            },
            min(base_progress, 0.92),
        )
        if add_res.get("added"):
            added_tasks.append(add_res["task_record"])
        elif add_res.get("duplicate"):
            duplicates_skipped += 1

    _emit(
        on_event,
        {
            "type": "complete",
            "message": "Demo triage complete!",
            "progress": 1.0,
        },
    )

    return TriageResult(
        success=True,
        mode="demo",
        used_fallback=True,
        emails_scanned=len(emails),
        tasks_added=len(added_tasks),
        duplicates_skipped=duplicates_skipped,
        ignored_count=len(ignored_emails),
        ignored_emails=ignored_emails,
        added_tasks=added_tasks,
        tool_trace=trace,
        summary=(
            f"Scanned {len(emails)} sample emails in Demo Preview: "
            f"added {len(added_tasks)} task(s), skipped {duplicates_skipped} duplicate(s), "
            f"and filtered {len(ignored_emails)} non-actionable email(s)."
        ),
    )


def run_triage_agent(
    *,
    demo_mode: bool = True,
    limit: int = 10,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    step_delay: float = 0.12,
) -> TriageResult:
    """
    Run the Gemini 2.5 Flash agentic triage loop (or Demo Preview if GEMINI_API_KEY
    is unset during Demo Mode).
    """
    mode_str = "demo" if demo_mode else "gmail"
    api_key = get_gemini_api_key()

    if not api_key:
        if demo_mode:
            return _run_demo_preview_loop(
                limit=limit,
                on_event=on_event,
                step_delay=step_delay,
            )
        return TriageResult(
            success=False,
            mode=mode_str,
            error="GEMINI_API_KEY is not configured in .env.",
            error_instructions=[
                "Copy '.env.example' to '.env' in the project root directory.",
                "Add your Google Gemini API key: GEMINI_API_KEY=your_api_key_here",
                "Restart or click 'Re-scan Inbox' to run Gemini 2.5 Flash triage.",
            ],
        )

    today = datetime.date.today()
    system_instruction = build_system_instruction(today=today)
    tool_spec = _build_tool_declarations()

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=[tool_spec],
        temperature=0.1,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    user_prompt = (
        f"Scan up to {limit} unread emails now, check existing tasks in tasks.csv to "
        "prevent duplicates, add all new actionable tasks with YYYY-MM-DD deadlines "
        f"relative to {today.isoformat()}, and return the final JSON summary."
    )
    contents: list[types.Content] = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_prompt)],
        )
    ]

    trace: list[dict[str, Any]] = []
    added_tasks: list[dict[str, Any]] = []
    emails_scanned = 0
    duplicates_skipped = 0
    final_json: dict[str, Any] = {}

    configured_model = os.getenv("GEMINI_MODEL", "").strip()
    candidate_models: list[str] = (
        [configured_model]
        if configured_model
        else [MODEL_NAME, *[m for m in FALLBACK_MODELS if m != MODEL_NAME]]
    )
    active_model = candidate_models[0]

    _emit(
        on_event,
        {
            "type": "phase",
            "message": f"Starting {active_model} autonomous email triage...",
            "progress": 0.1,
        },
    )

    max_turns = 12
    try:
        model_idx = 0
        for turn in range(max_turns):
            progress = min(0.15 + turn * 0.12, 0.9)
            while True:
                active_model = candidate_models[model_idx]
                try:
                    response = client.models.generate_content(
                        model=active_model,
                        contents=contents,
                        config=config,
                    )
                    break
                except Exception as api_exc:
                    err_str = str(api_exc)
                    is_model_unavailable = any(
                        token in err_str
                        for token in ("404", "NOT_FOUND", "no longer available", "503", "UNAVAILABLE")
                    )
                    if turn == 0 and is_model_unavailable and model_idx + 1 < len(candidate_models):
                        next_model = candidate_models[model_idx + 1]
                        _emit(
                            on_event,
                            {
                                "type": "phase",
                                "message": (
                                    f"Model '{active_model}' unavailable for this key; "
                                    f"switching to '{next_model}'..."
                                ),
                                "progress": 0.12,
                            },
                        )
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

                _emit(
                    on_event,
                    {
                        "type": "tool_start",
                        "tool": fn_name,
                        "args": fn_args,
                        "message": _format_tool_start_message(fn_name, fn_args),
                        "progress": progress,
                    },
                )

                result = _execute_tool(fn_name, fn_args)
                summary_msg = _format_tool_result_message(fn_name, result)
                trace.append(
                    {
                        "tool": fn_name,
                        "args": fn_args,
                        "result_summary": summary_msg,
                    }
                )

                if fn_name == "fetch_unread_emails":
                    emails_scanned = int(result.get("count", emails_scanned))
                elif fn_name == "add_task_to_csv":
                    if result.get("added") and result.get("task_record"):
                        added_tasks.append(result["task_record"])
                    elif result.get("duplicate"):
                        duplicates_skipped += 1

                _emit(
                    on_event,
                    {
                        "type": "tool_end",
                        "tool": fn_name,
                        "result": result,
                        "message": summary_msg,
                        "progress": min(progress + 0.08, 0.95),
                    },
                )

                response_parts.append(
                    types.Part.from_function_response(
                        name=fn_name,
                        response={"result": result},
                    )
                )

            contents.append(types.Content(role="user", parts=response_parts))

    except Exception as exc:
        return TriageResult(
            success=False,
            mode=mode_str,
            emails_scanned=emails_scanned,
            tasks_added=len(added_tasks),
            duplicates_skipped=duplicates_skipped,
            added_tasks=added_tasks,
            tool_trace=trace,
            error=f"Gemini agent error: {exc}",
            error_instructions=[
                "Verify your GEMINI_API_KEY in .env is valid and has quota available.",
                "Ensure your internet connection is active when calling the Gemini API.",
            ],
        )

    ignored_emails_raw = final_json.get("ignored_emails", [])
    ignored_emails: list[dict[str, str]] = []
    if isinstance(ignored_emails_raw, list):
        for item in ignored_emails_raw:
            if isinstance(item, dict):
                ignored_emails.append(
                    {
                        "subject": str(item.get("subject", "(No Subject)")),
                        "sender": str(item.get("sender", "")),
                        "reason": str(item.get("reason", "Non-actionable email")),
                    }
                )

    if "ignored_count" in final_json:
        try:
            ignored_count = max(0, int(final_json["ignored_count"]))
        except (TypeError, ValueError):
            ignored_count = len(ignored_emails)
    else:
        ignored_count = len(ignored_emails)

    summary_text = str(final_json.get("summary", "")).strip()
    if not summary_text:
        summary_text = (
            f"Scanned {emails_scanned} unread email(s): added {len(added_tasks)} new task(s), "
            f"skipped {duplicates_skipped} duplicate(s), and filtered {ignored_count} non-actionable email(s)."
        )

    _emit(
        on_event,
        {
            "type": "complete",
            "message": f"{active_model} inbox triage complete!",
            "progress": 1.0,
        },
    )

    return TriageResult(
        success=True,
        mode=mode_str,
        used_fallback=False,
        model_used=active_model,
        emails_scanned=emails_scanned,
        tasks_added=len(added_tasks),
        duplicates_skipped=duplicates_skipped,
        ignored_count=ignored_count,
        ignored_emails=ignored_emails,
        added_tasks=added_tasks,
        tool_trace=trace,
        summary=summary_text,
    )
