"""SQLite task storage and urgency helpers for Agentic Inbox-to-Task Organizer."""

from __future__ import annotations

from contextlib import contextmanager
import datetime
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "tasks.db"

VALID_PRIORITIES = ("High", "Medium", "Low")
VALID_STATUSES = ("Pending", "Completed")


def normalize_priority(priority: str) -> str:
    """Normalize priority label into High, Medium, or Low."""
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


def evaluate_deadline_urgency(
    deadline_str: str,
    today: datetime.date | None = None,
) -> tuple[bool, str]:
    """Return (due_within_48h, human_label) for a YYYY-MM-DD deadline string."""
    ref_today = today or datetime.date.today()
    normalized = normalize_deadline(deadline_str)
    if normalized == "None":
        return False, "No deadline"

    due_date = datetime.date.fromisoformat(normalized)
    days_left = (due_date - ref_today).days

    if days_left < 0:
        overdue = abs(days_left)
        unit = "day" if overdue == 1 else "days"
        return True, f"Overdue by {overdue} {unit}"
    if days_left == 0:
        return True, "Due today"
    if days_left == 1:
        return True, "Due tomorrow (<24h)"
    if days_left == 2:
        return True, "Due in 48 hours"
    return False, f"Due in {days_left} days"


def _resolve_db_path(db_path: str | Path | None = None) -> Path:
    return Path(db_path) if db_path is not None else Path(DEFAULT_DB_PATH)


@contextmanager
def _connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = _resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Ensure the SQLite tasks table exists and includes the `source` column."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task TEXT NOT NULL,
                deadline TEXT NOT NULL DEFAULT 'None',
                priority TEXT NOT NULL DEFAULT 'Medium',
                sender TEXT NOT NULL DEFAULT 'Unknown Sender',
                subject TEXT NOT NULL DEFAULT '(No Subject)',
                status TEXT NOT NULL DEFAULT 'Pending',
                source TEXT NOT NULL DEFAULT 'gmail',
                created_at TEXT NOT NULL
            )
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
        if "source" not in cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN source TEXT NOT NULL DEFAULT 'demo'")
        conn.commit()


def _enrich_row(row: sqlite3.Row, today: datetime.date | None = None) -> dict[str, Any]:
    item = dict(row)
    due_soon, due_label = evaluate_deadline_urgency(item.get("deadline", "None"), today=today)
    item["due_within_48h"] = due_soon
    item["deadline_label"] = due_label
    item["is_urgent"] = item.get("status") == "Pending" and (
        item.get("priority") == "High" or due_soon
    )
    return item


def _sort_key(item: dict[str, Any]) -> tuple[int, int, int, str, int]:
    status_rank = 0 if item.get("status") == "Pending" else 1
    urgent_rank = 0 if item.get("is_urgent") else 1
    prio_map = {"High": 0, "Medium": 1, "Low": 2}
    prio_rank = prio_map.get(str(item.get("priority")), 9)
    dl = str(item.get("deadline", "None"))
    dl_key = "9999-99-99" if dl == "None" else dl
    return (status_rank, urgent_rank, prio_rank, dl_key, -int(item.get("id", 0)))


def get_all_tasks(
    db_path: str | Path | None = None,
    sort_by_urgency: bool = True,
    source: str | None = None,
) -> list[dict[str, Any]]:
    """Return tasks from SQLite optionally filtered by source ('demo' or 'gmail')."""
    init_db(db_path)
    today = datetime.date.today()
    with _connect(db_path) as conn:
        if source in ("demo", "gmail"):
            rows = conn.execute(
                "SELECT * FROM tasks WHERE source IN (?, 'manual')",
                (source,),
            ).fetchall()
        elif source == "manual":
            rows = conn.execute("SELECT * FROM tasks WHERE source = 'manual'").fetchall()
        else:
            rows = conn.execute("SELECT * FROM tasks").fetchall()
    tasks = [_enrich_row(row, today=today) for row in rows]
    if sort_by_urgency:
        tasks.sort(key=_sort_key)
    return tasks


def compute_urgent_alerts(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter active tasks that are High priority or due within 48 hours."""
    return [t for t in tasks if t.get("is_urgent")]


def _normalize_text(value: str) -> str:
    return re.sub(r"\W+", " ", str(value or "").lower()).strip()


def _token_jaccard(a: str, b: str) -> float:
    tokens_a = set(_normalize_text(a).split())
    tokens_b = set(_normalize_text(b).split())
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def _is_duplicate_task(
    existing: list[dict[str, Any]],
    task: str,
    sender: str,
    subject: str,
) -> bool:
    norm_task = _normalize_text(task)
    norm_subject = _normalize_text(subject)
    norm_sender = _normalize_text(sender)

    for row in existing:
        existing_task = _normalize_text(row.get("task", ""))
        existing_subject = _normalize_text(row.get("subject", ""))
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


def insert_task(
    task: str,
    deadline: str,
    priority: str,
    sender: str,
    subject: str,
    *,
    source: str = "gmail",
    db_path: str | Path | None = None,
    deduplicate: bool = True,
) -> dict[str, Any]:
    """Insert a task into SQLite tasks.db with status='Pending'."""
    init_db(db_path)
    task_clean = " ".join(str(task or "").split()).strip()
    if not task_clean:
        return {"added": False, "duplicate": False, "error": "Task description cannot be empty."}

    deadline_clean = normalize_deadline(deadline)
    priority_clean = normalize_priority(priority)
    sender_clean = " ".join(str(sender or "").split()).strip() or "Unknown Sender"
    subject_clean = " ".join(str(subject or "").split()).strip() or "(No Subject)"
    source_clean = source if source in ("demo", "gmail", "manual") else "gmail"

    if deduplicate:
        existing = get_all_tasks(db_path=db_path, sort_by_urgency=False, source=source_clean)
        if _is_duplicate_task(existing, task_clean, sender_clean, subject_clean):
            return {
                "added": False,
                "duplicate": True,
                "message": f"Skipped duplicate task for '{subject_clean}'.",
            }

    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (task, deadline, priority, sender, subject, status, source, created_at)
            VALUES (?, ?, ?, ?, ?, 'Pending', ?, ?)
            """,
            (
                task_clean,
                deadline_clean,
                priority_clean,
                sender_clean,
                subject_clean,
                source_clean,
                created_at,
            ),
        )
        task_id = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    enriched = _enrich_row(row)
    return {
        "added": True,
        "duplicate": False,
        "task_record": enriched,
    }


def toggle_task_status(
    task_id: int,
    new_status: str | None = None,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Toggle or set a task's status ('Pending' / 'Completed') in SQLite."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None

        current = str(row["status"])
        if new_status is None:
            target = "Completed" if current == "Pending" else "Pending"
        else:
            if new_status not in VALID_STATUSES:
                raise ValueError(f"Invalid status '{new_status}'. Expected {VALID_STATUSES}.")
            target = new_status

        conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (target, task_id))
        conn.commit()
        updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    return _enrich_row(updated)


def clear_tasks(db_path: str | Path | None = None, source: str | None = None) -> None:
    """Delete rows from tasks.db (optionally scoped to 'demo' or 'gmail')."""
    init_db(db_path)
    with _connect(db_path) as conn:
        if source in ("demo", "gmail", "manual"):
            conn.execute("DELETE FROM tasks WHERE source = ?", (source,))
        else:
            conn.execute("DELETE FROM tasks")
        conn.commit()
