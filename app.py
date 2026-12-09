"""MailPilot — Autonomous Email & Task Triage Agent (Streamlit 3-Screen UI)."""

from __future__ import annotations

import datetime
import html
import os
import time
from typing import Any

import streamlit as st

import agent
import gmail_auth
import tools

st.set_page_config(
    page_title="MailPilot — Autonomous Email & Task Triage Agent",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 1180px;
    }
    .mp-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.24rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }
    .mp-badge-readonly {
        background: #ECFDF5;
        color: #065F46;
        border: 1px solid #A7F3D0;
    }
    .mp-badge-demo {
        background: #EEF2FF;
        color: #3730A3;
        border: 1px solid #C7D2FE;
    }
    .mp-badge-model {
        background: #F1F5F9;
        color: #334155;
        border: 1px solid #CBD5E1;
    }
    .mp-badge-warn {
        background: #FFFBEB;
        color: #92400E;
        border: 1px solid #FDE68A;
    }
    .mp-hero-title {
        font-size: 2.05rem;
        font-weight: 800;
        color: #0F172A;
        margin: 0.4rem 0 0.25rem 0;
        letter-spacing: -0.02em;
    }
    .mp-hero-sub {
        font-size: 1rem;
        color: #475569;
        margin-bottom: 1.15rem;
        line-height: 1.5;
    }
    .mp-step-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.85rem 0.95rem;
        height: 100%;
    }
    .mp-step-num {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        color: #4F46E5;
        letter-spacing: 0.05em;
    }
    .mp-step-title {
        font-size: 0.95rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0.18rem 0;
    }
    .mp-step-desc {
        font-size: 0.82rem;
        color: #64748B;
        line-height: 1.4;
    }
    .mp-urgent-banner {
        background: #FEF2F2;
        border: 1px solid #FECACA;
        border-left: 5px solid #DC2626;
        border-radius: 10px;
        padding: 0.9rem 1.1rem;
        margin-bottom: 0.65rem;
    }
    .mp-urgent-title {
        font-size: 1rem;
        font-weight: 700;
        color: #991B1B;
        margin-bottom: 0.25rem;
    }
    .mp-urgent-meta {
        font-size: 0.85rem;
        color: #7F1D1D;
    }
    .mp-calm-banner {
        background: #ECFDF5;
        border: 1px solid #A7F3D0;
        border-left: 5px solid #059669;
        border-radius: 10px;
        padding: 0.85rem 1.1rem;
        color: #065F46;
        font-weight: 600;
        margin-bottom: 1rem;
    }
    .mp-metric-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .mp-metric-label {
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B;
    }
    .mp-metric-value {
        font-size: 2rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.15;
        margin-top: 0.25rem;
    }
    .mp-metric-sub {
        font-size: 0.8rem;
        color: #64748B;
        margin-top: 0.2rem;
    }
    .mp-priority {
        display: inline-block;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 700;
        text-align: center;
    }
    .mp-prio-high {
        background: #FEE2E2;
        color: #B91C1C;
        border: 1px solid #FCA5A5;
    }
    .mp-prio-medium {
        background: #FEF3C7;
        color: #B45309;
        border: 1px solid #FCD34D;
    }
    .mp-prio-low {
        background: #ECFDF5;
        color: #047857;
        border: 1px solid #A7F3D0;
    }
    .mp-status-pending {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        border-radius: 6px;
        font-size: 0.75rem;
        font-weight: 600;
        background: #EEF2FF;
        color: #3730A3;
    }
    .mp-status-completed {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        border-radius: 6px;
        font-size: 0.75rem;
        font-weight: 600;
        background: #DCFCE7;
        color: #166534;
    }
    .mp-table-header {
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B;
        padding-bottom: 0.35rem;
    }
</style>
"""


def init_session_state() -> None:
    """Initialize required Streamlit session state keys."""
    defaults: dict[str, Any] = {
        "screen": "connect",
        "mode": None,  # "demo" | "gmail"
        "auth_error": None,
        "oauth_session": None,
        "triage_result": None,
        "triage_error": None,
        "gmail_connected": False,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _priority_badge_html(priority: str) -> str:
    norm = tools.normalize_priority(priority)
    cls_map = {
        "High": "mp-prio-high",
        "Medium": "mp-prio-medium",
        "Low": "mp-prio-low",
    }
    cls = cls_map.get(norm, "mp-prio-medium")
    return f'<span class="mp-priority {cls}">{html.escape(norm)}</span>'


def _status_badge_html(status: str) -> str:
    if status == "Completed":
        return '<span class="mp-status-completed">Completed</span>'
    return '<span class="mp-status-pending">Pending</span>'


def _handle_task_toggle(task_id: str) -> None:
    """Persist checkbox completion toggles immediately to tasks.csv."""
    checked = bool(st.session_state.get(f"task_chk_{task_id}", False))
    new_status = "Completed" if checked else "Pending"
    tools.update_task_status(task_id, new_status)


def _render_auth_error_card(err: dict[str, Any]) -> None:
    """Display friendly guidance when credentials.json or OAuth tokens fail."""
    st.error(err.get("message", "Unable to authenticate with Gmail."))
    instructions = err.get("instructions") or []
    if instructions:
        with st.container(border=True):
            st.markdown("**How to fix this:**")
            for idx, step in enumerate(instructions, start=1):
                st.markdown(f"{idx}. {step}")


def _finalize_oauth_session(oauth_session: gmail_auth.OAuthSession) -> None:
    """Exchange OAuth callback code for token.json and transition to Screen 2."""
    try:
        creds = oauth_session.finalize()
        gmail_auth.build_gmail_service_from_credentials(creds)
    except gmail_auth.GmailAuthError as exc:
        st.session_state["oauth_session"] = None
        st.session_state["auth_error"] = {
            "code": exc.code,
            "message": exc.message,
            "instructions": exc.instructions,
        }
    except Exception as exc:
        st.session_state["oauth_session"] = None
        st.session_state["auth_error"] = {
            "code": "unexpected_error",
            "message": f"Unexpected Gmail connection error: {exc}",
            "instructions": [
                "Verify 'credentials.json' and '.env' are properly configured.",
                "Or click 'Try Demo Mode (Sample Inbox)' to test immediately.",
            ],
        }
    else:
        st.session_state["oauth_session"] = None
        st.session_state["auth_error"] = None
        st.session_state["triage_error"] = None
        st.session_state["gmail_connected"] = True
        st.session_state["mode"] = "gmail"
        st.session_state["screen"] = "processing"


@st.fragment(run_every=2)
def _oauth_callback_poller() -> None:
    """Poll the background localhost OAuth server every 2s without resetting widgets."""
    oauth_session: gmail_auth.OAuthSession | None = st.session_state.get("oauth_session")
    if oauth_session is None:
        return
    status = oauth_session.poll_status()
    if status == "waiting":
        st.caption(
            f"⏳ Listening for Google redirect on `http://localhost:{oauth_session.port}/`... "
            "Approve access in the Google tab and MailPilot will advance automatically."
        )
    else:
        st.rerun(scope="app")


def _render_oauth_waiting_card(oauth_session: gmail_auth.OAuthSession) -> None:
    """Show clickable Google Sign-In URL, auto-polling status, and manual fallback."""
    status = oauth_session.poll_status()
    if status != "waiting":
        _finalize_oauth_session(oauth_session)
        st.rerun()
        return

    with st.container(border=True):
        st.markdown("#### 🔐 Complete Google Sign-In (Read-Only)")
        st.markdown(
            "Click the button below if the Google sign-in page did not open automatically. "
            "After you click **Allow**, return to this tab."
        )
        st.link_button(
            "🔑 Open Google Sign-In Page",
            oauth_session.auth_url,
            type="primary",
            use_container_width=True,
        )

        _oauth_callback_poller()

        c1, c2 = st.columns(2, gap="small")
        with c1:
            if st.button("Check Connection Now", use_container_width=True, key="btn_oauth_check"):
                if oauth_session.poll_status() != "waiting":
                    _finalize_oauth_session(oauth_session)
                    st.rerun()
                else:
                    st.info("Still waiting for Google redirect. Approve access in the Google sign-in tab first.")
        with c2:
            if st.button("Cancel Sign-In", use_container_width=True, key="btn_oauth_cancel"):
                oauth_session.cancel()
                st.session_state["oauth_session"] = None
                st.rerun()

        with st.expander("Didn't redirect automatically? Paste the localhost callback URL", expanded=False):
            pasted_url = st.text_input(
                "Redirect URL from browser address bar",
                placeholder="http://localhost:.../ ?code=...",
                key="oauth_manual_url",
            )
            if st.button("Complete Sign-In", key="btn_oauth_manual_submit"):
                try:
                    oauth_session.submit_manual_redirect(pasted_url)
                    _finalize_oauth_session(oauth_session)
                    st.rerun()
                except gmail_auth.GmailAuthError as exc:
                    st.error(exc.message)
                    for step in exc.instructions:
                        st.caption(f"• {step}")


def render_connect_screen() -> None:
    """Screen 1: Connect Gmail (Read-Only OAuth 2.0) or Launch Demo Mode."""
    _, center_col, _ = st.columns([0.8, 2.6, 0.8])
    with center_col:
        with st.container(border=True):
            api_configured = agent.has_gemini_api_key()
            auth_status = gmail_auth.get_auth_status()

            model_badge = (
                '<span class="mp-badge mp-badge-model">Gemini Ready</span>'
                if api_configured
                else '<span class="mp-badge mp-badge-warn">No GEMINI_API_KEY in .env (Demo Preview Available)</span>'
            )

            st.markdown(
                f"""
                <div style="display:flex; flex-wrap:wrap; gap:0.5rem; align-items:center; margin-bottom:0.4rem;">
                    <span class="mp-badge mp-badge-readonly">🔒 Read-Only Access (gmail.readonly)</span>
                    {model_badge}
                </div>
                <div class="mp-hero-title">✈️ MailPilot Agent</div>
                <div class="mp-hero-sub">
                    Autonomous email triage and deadline tracker. MailPilot scans unread messages
                    without marking them as read, filters promotional spam and FYI noise, resolves
                    relative deadlines, and builds your prioritized action board.
                </div>
                """,
                unsafe_allow_html=True,
            )

            btn_col1, btn_col2 = st.columns(2, gap="medium")
            with btn_col1:
                connect_clicked = st.button(
                    "Connect Gmail",
                    type="primary",
                    use_container_width=True,
                    key="btn_connect_gmail",
                )
            with btn_col2:
                demo_clicked = st.button(
                    "Try Demo Mode (Sample Inbox)",
                    type="secondary",
                    use_container_width=True,
                    key="btn_demo_mode",
                )

            if connect_clicked:
                old_session = st.session_state.get("oauth_session")
                if old_session is not None:
                    old_session.cancel()
                    st.session_state["oauth_session"] = None

                try:
                    cached_creds = gmail_auth.get_cached_credentials()
                    if cached_creds is not None:
                        gmail_auth.build_gmail_service_from_credentials(cached_creds)
                        st.session_state["auth_error"] = None
                        st.session_state["triage_error"] = None
                        st.session_state["gmail_connected"] = True
                        st.session_state["mode"] = "gmail"
                        st.session_state["screen"] = "processing"
                        st.rerun()
                    else:
                        st.session_state["auth_error"] = None
                        st.session_state["oauth_session"] = gmail_auth.start_oauth_session(
                            open_browser=True
                        )
                        st.rerun()
                except gmail_auth.GmailAuthError as exc:
                    st.session_state["auth_error"] = {
                        "code": exc.code,
                        "message": exc.message,
                        "instructions": exc.instructions,
                    }
                except Exception as exc:
                    st.session_state["auth_error"] = {
                        "code": "unexpected_error",
                        "message": f"Unexpected Gmail connection error: {exc}",
                        "instructions": [
                            "Verify 'credentials.json' and '.env' are properly configured.",
                            "Or click 'Try Demo Mode (Sample Inbox)' to test immediately.",
                        ],
                    }

            if demo_clicked:
                old_session = st.session_state.get("oauth_session")
                if old_session is not None:
                    old_session.cancel()
                    st.session_state["oauth_session"] = None
                st.session_state["auth_error"] = None
                st.session_state["triage_error"] = None
                st.session_state["mode"] = "demo"
                st.session_state["screen"] = "processing"
                st.rerun()

            active_oauth: gmail_auth.OAuthSession | None = st.session_state.get("oauth_session")
            if active_oauth is not None:
                st.markdown("")
                _render_oauth_waiting_card(active_oauth)

            if st.session_state.get("auth_error"):
                st.markdown("")
                _render_auth_error_card(st.session_state["auth_error"])

            if not auth_status["has_credentials"] and not st.session_state.get("auth_error"):
                st.caption(
                    "Tip: `credentials.json` is not present yet — click **Try Demo Mode (Sample Inbox)** "
                    "to test the complete 3-screen workflow immediately with 5 realistic sample emails."
                )

            st.divider()
            s1, s2, s3 = st.columns(3, gap="small")
            with s1:
                st.markdown(
                    """
                    <div class="mp-step-card">
                        <div class="mp-step-num">Step 1</div>
                        <div class="mp-step-title">Read-Only Inbox</div>
                        <div class="mp-step-desc">Connects with <code>gmail.readonly</code> or loads <code>sample_inbox.json</code> without altering email states.</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with s2:
                st.markdown(
                    """
                    <div class="mp-step-card">
                        <div class="mp-step-num">Step 2</div>
                        <div class="mp-step-title">Gemini 2.5 Triage</div>
                        <div class="mp-step-desc">Runs tool calls to extract tasks, convert relative dates to <code>YYYY-MM-DD</code>, and prevent duplicates.</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with s3:
                st.markdown(
                    """
                    <div class="mp-step-card">
                        <div class="mp-step-num">Step 3</div>
                        <div class="mp-step-title">Live Task Alerts</div>
                        <div class="mp-step-desc">Highlights urgent &lt;48h deadlines in red and syncs completion checkboxes back to <code>tasks.csv</code>.</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def render_processing_screen() -> None:
    """Screen 2: Auto-Triage AI Agent Processing Screen with live tool-call status."""
    mode = st.session_state.get("mode") or "demo"
    is_demo = mode == "demo"

    top_left, top_right = st.columns([3, 1])
    with top_left:
        mode_badge = (
            '<span class="mp-badge mp-badge-demo">🧪 Demo Mode (sample_inbox.json)</span>'
            if is_demo
            else '<span class="mp-badge mp-badge-readonly">🔒 Gmail Connected (Read-Only)</span>'
        )
        st.markdown(
            f"""
            <div style="margin-bottom:0.25rem;">{mode_badge}</div>
            <h2 style="margin:0; color:#0F172A;">Auto-Triage AI Agent Processing</h2>
            <p style="color:#475569; margin-top:0.2rem;">
                Inspecting unread emails, deduplicating against <code>tasks.csv</code>, and extracting prioritized deadlines.
            </p>
            """,
            unsafe_allow_html=True,
        )
    with top_right:
        if st.button("Back to Landing", use_container_width=True, key="btn_back_from_proc"):
            st.session_state["screen"] = "connect"
            st.rerun()

    if is_demo:
        tools.configure_tools(demo_mode=True, gmail_service=None)
    else:
        try:
            service = gmail_auth.get_gmail_service(interactive=False)
            tools.configure_tools(demo_mode=False, gmail_service=service)
        except gmail_auth.GmailAuthError as exc:
            st.session_state["auth_error"] = {
                "code": exc.code,
                "message": exc.message,
                "instructions": exc.instructions,
            }
            _render_auth_error_card(st.session_state["auth_error"])
            if st.button("Return to Connect Gmail", type="primary"):
                st.session_state["screen"] = "connect"
                st.rerun()
            return

    fast_mode = os.getenv("MAILPILOT_FAST_TEST", "").strip() == "1"
    step_delay = 0.0 if fast_mode else 0.15

    progress_bar = st.progress(0.05, text="Initializing MailPilot triage agent...")
    status_box = st.status("Running MailPilot autonomous email triage...", expanded=True)

    def handle_agent_event(event: dict[str, Any]) -> None:
        ev_type = event.get("type", "")
        msg = str(event.get("message", ""))
        prog = float(event.get("progress", 0.5))
        prog = max(0.0, min(1.0, prog))

        if ev_type == "phase":
            progress_bar.progress(prog, text=msg)
            status_box.write(f"🤖 {msg}")
        elif ev_type == "tool_start":
            progress_bar.progress(prog, text=msg)
            status_box.write(f"🔧 {msg}")
        elif ev_type == "tool_end":
            progress_bar.progress(prog, text=msg)
            status_box.write(f"✅ {msg}")
        elif ev_type == "complete":
            progress_bar.progress(1.0, text=msg)

    with status_box:
        result = agent.run_triage_agent(
            demo_mode=is_demo,
            limit=10,
            on_event=handle_agent_event,
            step_delay=step_delay,
        )

    if result.success:
        status_box.update(
            label=f"Triage Complete — Added {result.tasks_added} new task(s), filtered {result.ignored_count} email(s)",
            state="complete",
            expanded=False,
        )
        st.session_state["triage_result"] = result
        st.session_state["triage_error"] = None
        st.session_state["screen"] = "dashboard"
        if not fast_mode:
            time.sleep(0.35)
        st.rerun()
    else:
        status_box.update(
            label="Triage could not complete",
            state="error",
            expanded=True,
        )
        st.error(result.error or "Unknown agent error.")
        if result.error_instructions:
            with st.container(border=True):
                st.markdown("**Next steps:**")
                for idx, step in enumerate(result.error_instructions, start=1):
                    st.markdown(f"{idx}. {step}")

        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("Retry Scan", type="primary", use_container_width=True):
                st.rerun()
        with c2:
            if not is_demo and st.button("Switch to Demo Mode", use_container_width=True):
                st.session_state["mode"] = "demo"
                st.rerun()
        with c3:
            if st.button("Back to Landing", use_container_width=True):
                st.session_state["screen"] = "connect"
                st.rerun()


def render_dashboard_screen() -> None:
    """Screen 3: Live Alerts, Summary Metrics, and Interactive Task Table."""
    mode = st.session_state.get("mode") or "demo"
    is_demo = mode == "demo"
    triage_result: agent.TriageResult | None = st.session_state.get("triage_result")

    tools.configure_tools(demo_mode=is_demo, gmail_service=None)

    # Top Header Bar
    h_left, h_right = st.columns([2.5, 1.8])
    with h_left:
        mode_pill = (
            '<span class="mp-badge mp-badge-demo">🧪 Demo Mode (Sample Inbox)</span>'
            if is_demo
            else '<span class="mp-badge mp-badge-readonly">🔒 Gmail Read-Only Connected</span>'
        )
        active_model_label = html.escape(triage_result.model_used) if triage_result else "gemini-2.5-flash"
        engine_pill = (
            '<span class="mp-badge mp-badge-warn">Offline Demo Preview (No GEMINI_API_KEY)</span>'
            if (triage_result and triage_result.used_fallback)
            else f'<span class="mp-badge mp-badge-model">Powered by {active_model_label}</span>'
        )
        st.markdown(
            f"""
            <div style="display:flex; flex-wrap:wrap; gap:0.45rem; margin-bottom:0.3rem;">
                {mode_pill}
                {engine_pill}
            </div>
            <h2 style="margin:0; color:#0F172A;">✈️ MailPilot — Live Alerts & Task Dashboard</h2>
            """,
            unsafe_allow_html=True,
        )

    with h_right:
        b1, b2 = st.columns(2, gap="small")
        with b1:
            if st.button("🔄 Re-scan Inbox", type="primary", use_container_width=True, key="btn_rescan"):
                st.session_state["screen"] = "processing"
                st.rerun()
        with b2:
            switch_label = "Disconnect" if not is_demo else "Landing Page"
            if st.button(switch_label, use_container_width=True, key="btn_switch_mode"):
                if not is_demo:
                    gmail_auth.clear_saved_token()
                    st.session_state["gmail_connected"] = False
                st.session_state["screen"] = "connect"
                st.rerun()

    if triage_result and triage_result.used_fallback:
        st.info(
            "Running in **Offline Demo Preview** because `GEMINI_API_KEY` is not set in `.env`. "
            "Add your key to `.env` (see `.env.example`) and click **Re-scan Inbox** to run live "
            "`gemini-2.5-flash` tool calling."
        )

    df = tools.load_tasks_df()
    today = datetime.date.today()

    # Compute urgency metadata for every task
    urgent_rows: list[dict[str, Any]] = []
    due_meta: dict[str, tuple[bool, str]] = {}

    for _, row in df.iterrows():
        task_id = str(row["id"])
        due_soon, due_label = tools.evaluate_deadline_urgency(str(row["deadline"]), today=today)
        due_meta[task_id] = (due_soon, due_label)
        is_pending = str(row["status"]) == "Pending"
        is_high = str(row["priority"]) == "High"
        if is_pending and (is_high or due_soon):
            reasons = []
            if is_high:
                reasons.append("HIGH PRIORITY")
            if due_soon:
                reasons.append(due_label.upper())
            urgent_rows.append(
                {
                    "id": task_id,
                    "task": str(row["task"]),
                    "deadline": str(row["deadline"]),
                    "priority": str(row["priority"]),
                    "sender": str(row["sender"]),
                    "source_subject": str(row["source_subject"]),
                    "reasons": " • ".join(reasons),
                }
            )

    # 1. Urgent Alert Banners at top
    st.markdown("### 🚨 Urgent Alerts")
    if urgent_rows:
        for alert in urgent_rows:
            st.markdown(
                f"""
                <div class="mp-urgent-banner">
                    <div class="mp-urgent-title">
                        ⚠️ {html.escape(alert['reasons'])} — {html.escape(alert['task'])}
                    </div>
                    <div class="mp-urgent-meta">
                        <strong>Deadline:</strong> {html.escape(alert['deadline'])}
                        &nbsp;|&nbsp;
                        <strong>From:</strong> {html.escape(alert['sender'])}
                        &nbsp;|&nbsp;
                        <strong>Subject:</strong> {html.escape(alert['source_subject'])}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.markdown(
            '<div class="mp-calm-banner">✅ No urgent High-priority or &lt;48-hour tasks pending right now.</div>',
            unsafe_allow_html=True,
        )

    # 2. Summary Metrics Row
    total_active = int((df["status"] == "Pending").sum()) if not df.empty else 0
    total_completed = int((df["status"] == "Completed").sum()) if not df.empty else 0
    urgent_count = len(urgent_rows)
    ignored_count = triage_result.ignored_count if triage_result else 0
    scanned_count = triage_result.emails_scanned if triage_result else 0

    m1, m2, m3 = st.columns(3, gap="medium")
    with m1:
        st.markdown(
            f"""
            <div class="mp-metric-card">
                <div class="mp-metric-label">Total Active Tasks</div>
                <div class="mp-metric-value">{total_active}</div>
                <div class="mp-metric-sub">{total_completed} completed in tasks.csv</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m2:
        urgent_color = "#DC2626" if urgent_count > 0 else "#059669"
        st.markdown(
            f"""
            <div class="mp-metric-card">
                <div class="mp-metric-label">Urgent Alerts</div>
                <div class="mp-metric-value" style="color:{urgent_color};">{urgent_count}</div>
                <div class="mp-metric-sub">High priority or due within 48h</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"""
            <div class="mp-metric-card">
                <div class="mp-metric-label">Ignored / Filtered Emails</div>
                <div class="mp-metric-value">{ignored_count}</div>
                <div class="mp-metric-sub">Out of {scanned_count} unread email(s) scanned</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("")

    # 3. Interactive Task Table & Filters
    st.markdown("### 📋 Action Items (`tasks.csv`)")

    f1, f2, f3, f4 = st.columns([1.4, 1.0, 1.5, 1.1], gap="small")
    with f1:
        selected_priorities = st.multiselect(
            "Filter by Priority",
            options=["High", "Medium", "Low"],
            default=["High", "Medium", "Low"],
            key="filter_priority",
        )
    with f2:
        selected_status = st.selectbox(
            "Filter by Status",
            options=["All", "Pending", "Completed"],
            index=0,
            key="filter_status",
        )
    with f3:
        search_query = st.text_input(
            "Search Tasks",
            placeholder="Search task, sender, or subject...",
            key="filter_search",
        ).strip().lower()
    with f4:
        st.markdown("<div style='height:1.72rem;'></div>", unsafe_allow_html=True)
        btn_sub1, btn_sub2 = st.columns(2, gap="small")
        with btn_sub1:
            csv_bytes = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Export",
                data=csv_bytes,
                file_name="tasks.csv",
                mime="text/csv",
                use_container_width=True,
                help="Download tasks.csv",
            )
        with btn_sub2:
            if st.button(
                "Reset",
                use_container_width=True,
                help="Clear tasks.csv and re-run triage",
                key="btn_reset_tasks",
            ):
                tools.clear_tasks_csv()
                for key in list(st.session_state.keys()):
                    if key.startswith("task_chk_"):
                        del st.session_state[key]
                st.session_state["screen"] = "processing"
                st.rerun()

    filtered_df = df.copy()
    if not filtered_df.empty:
        if selected_priorities:
            filtered_df = filtered_df[filtered_df["priority"].isin(selected_priorities)]
        else:
            filtered_df = filtered_df.iloc[0:0]

        if selected_status != "All":
            filtered_df = filtered_df[filtered_df["status"] == selected_status]

        if search_query:
            mask = (
                filtered_df["task"].str.lower().str.contains(search_query, regex=False)
                | filtered_df["sender"].str.lower().str.contains(search_query, regex=False)
                | filtered_df["source_subject"].str.lower().str.contains(search_query, regex=False)
            )
            filtered_df = filtered_df[mask]

        # Sort: Pending first, then High -> Medium -> Low, then earliest deadline
        prio_rank = {"High": 0, "Medium": 1, "Low": 2}
        status_rank = {"Pending": 0, "Completed": 1}
        filtered_df = filtered_df.assign(
            _s=filtered_df["status"].map(lambda s: status_rank.get(s, 9)),
            _p=filtered_df["priority"].map(lambda p: prio_rank.get(p, 9)),
            _d=filtered_df["deadline"].map(lambda d: "9999-99-99" if d == "None" else d),
        ).sort_values(["_s", "_p", "_d", "id"])

    with st.container(border=True):
        if filtered_df.empty:
            st.info("No tasks match the current filters. Try adjusting filters or clicking **Re-scan Inbox**.")
        else:
            hdr_cols = st.columns([0.55, 0.9, 3.2, 1.35, 1.6, 0.95])
            hdr_cols[0].markdown('<div class="mp-table-header">Done</div>', unsafe_allow_html=True)
            hdr_cols[1].markdown('<div class="mp-table-header">Priority</div>', unsafe_allow_html=True)
            hdr_cols[2].markdown('<div class="mp-table-header">Task & Email Source</div>', unsafe_allow_html=True)
            hdr_cols[3].markdown('<div class="mp-table-header">Deadline</div>', unsafe_allow_html=True)
            hdr_cols[4].markdown('<div class="mp-table-header">Sender</div>', unsafe_allow_html=True)
            hdr_cols[5].markdown('<div class="mp-table-header">Status</div>', unsafe_allow_html=True)
            st.divider()

            for idx, (_, row) in enumerate(filtered_df.iterrows()):
                task_id = str(row["id"])
                is_completed = str(row["status"]) == "Completed"
                due_soon, due_label = due_meta.get(task_id, (False, ""))

                row_cols = st.columns([0.55, 0.9, 3.2, 1.35, 1.6, 0.95], vertical_alignment="center")
                with row_cols[0]:
                    st.checkbox(
                        "Done",
                        value=is_completed,
                        key=f"task_chk_{task_id}",
                        on_change=_handle_task_toggle,
                        args=(task_id,),
                        label_visibility="collapsed",
                    )
                with row_cols[1]:
                    st.markdown(_priority_badge_html(str(row["priority"])), unsafe_allow_html=True)
                with row_cols[2]:
                    task_escaped = html.escape(str(row["task"]))
                    subj_escaped = html.escape(str(row["source_subject"]))
                    if is_completed:
                        task_html = f'<div style="text-decoration:line-through; color:#94A3B8; font-weight:600;">{task_escaped}</div>'
                    else:
                        task_html = f'<div style="color:#0F172A; font-weight:600;">{task_escaped}</div>'
                    st.markdown(
                        f'{task_html}<div style="font-size:0.78rem; color:#64748B;">📧 {subj_escaped}</div>',
                        unsafe_allow_html=True,
                    )
                with row_cols[3]:
                    dl_escaped = html.escape(str(row["deadline"]))
                    due_color = "#DC2626" if (due_soon and not is_completed) else "#475569"
                    st.markdown(
                        f'<div style="font-weight:600; color:#0F172A;">{dl_escaped}</div>'
                        f'<div style="font-size:0.76rem; color:{due_color}; font-weight:600;">{html.escape(due_label)}</div>',
                        unsafe_allow_html=True,
                    )
                with row_cols[4]:
                    st.markdown(
                        f'<div style="font-size:0.84rem; color:#334155;">{html.escape(str(row["sender"]))}</div>',
                        unsafe_allow_html=True,
                    )
                with row_cols[5]:
                    st.markdown(_status_badge_html(str(row["status"])), unsafe_allow_html=True)

                if idx < len(filtered_df) - 1:
                    st.markdown('<hr style="margin:0.45rem 0; border:none; border-top:1px solid #F1F5F9;">', unsafe_allow_html=True)

    # 4. Expandable Filtered Emails & Tool Trace Panels
    if triage_result:
        exp1, exp2 = st.columns(2, gap="medium")
        with exp1:
            with st.expander(f"🧹 Ignored / Filtered Emails ({triage_result.ignored_count})", expanded=False):
                if not triage_result.ignored_emails:
                    st.caption("No emails were filtered out in the latest scan.")
                else:
                    for item in triage_result.ignored_emails:
                        st.markdown(
                            f"- **{item.get('subject', '(No Subject)')}**  \n"
                            f"  From: `{item.get('sender', '')}` — _{item.get('reason', 'Filtered')}_"
                        )
        with exp2:
            with st.expander(f"🛠️ Agent Tool-Call Trace ({len(triage_result.tool_trace)} calls)", expanded=False):
                if not triage_result.tool_trace:
                    st.caption("No tool calls recorded.")
                else:
                    for idx, step in enumerate(triage_result.tool_trace, start=1):
                        st.markdown(f"**{idx}. `{step['tool']}`** — {step['result_summary']}")


def main() -> None:
    """Entrypoint rendering the active MailPilot screen."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    init_session_state()

    screen = st.session_state.get("screen", "connect")
    if screen == "connect":
        render_connect_screen()
    elif screen == "processing":
        render_processing_screen()
    elif screen == "dashboard":
        render_dashboard_screen()
    else:
        st.session_state["screen"] = "connect"
        render_connect_screen()


if __name__ == "__main__":
    main()
