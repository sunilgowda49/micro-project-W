"""Google OAuth 2.0 authentication helpers for MailPilot (Read-Only Gmail access)."""

from __future__ import annotations

import html as html_lib
import json
import threading
import time
import urllib.parse
import webbrowser
import wsgiref.simple_server
import wsgiref.util
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CREDENTIALS_PATH = BASE_DIR / "credentials.json"
DEFAULT_TOKEN_PATH = BASE_DIR / "token.json"


@dataclass
class GmailAuthError(Exception):
    """Structured authentication error with user-friendly recovery instructions."""

    code: str
    message: str
    instructions: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return self.message


def has_credentials_file(credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH) -> bool:
    """Return True if the OAuth client secrets file exists."""
    return Path(credentials_path).is_file()


def has_token_file(token_path: str | Path = DEFAULT_TOKEN_PATH) -> bool:
    """Return True if a cached OAuth token file exists."""
    return Path(token_path).is_file()


def clear_saved_token(token_path: str | Path = DEFAULT_TOKEN_PATH) -> bool:
    """Delete the cached OAuth token file if it exists."""
    path = Path(token_path)
    if path.is_file():
        path.unlink()
        return True
    return False


def _validate_credentials_json(credentials_path: Path) -> None:
    """Verify credentials.json is a valid Google OAuth client secret file."""
    try:
        data = json.loads(credentials_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GmailAuthError(
            code="invalid_credentials",
            message=f"Could not parse '{credentials_path.name}' as valid JSON: {exc}",
            instructions=[
                "Download a fresh OAuth 2.0 Client ID JSON file from Google Cloud Console.",
                "Select Application type: Desktop app.",
                f"Save it as '{credentials_path.name}' in the project root directory.",
            ],
        ) from exc

    if not isinstance(data, dict) or ("installed" not in data and "web" not in data):
        if isinstance(data, dict) and data.get("type") == "service_account":
            detail = (
                "Found a Service Account JSON key, but Gmail personal inbox OAuth "
                "requires an OAuth 2.0 Client ID (Desktop app)."
            )
        else:
            detail = (
                f"'{credentials_path.name}' does not look like a Google OAuth 2.0 "
                "Client ID JSON file (expected an 'installed' or 'web' key)."
            )
        raise GmailAuthError(
            code="invalid_credentials",
            message=detail,
            instructions=[
                "Open Google Cloud Console -> APIs & Services -> Credentials.",
                "Click '+ CREATE CREDENTIALS' -> 'OAuth client ID' -> 'Desktop app'.",
                f"Download the JSON file and replace '{credentials_path.name}'.",
            ],
        )


def get_auth_status(
    credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
    token_path: str | Path = DEFAULT_TOKEN_PATH,
) -> dict[str, Any]:
    """Inspect local OAuth credentials and token state without starting a browser flow."""
    cred_file = Path(credentials_path)
    tok_file = Path(token_path)

    status: dict[str, Any] = {
        "has_credentials": cred_file.is_file(),
        "has_token": tok_file.is_file(),
        "token_valid": False,
        "token_expired": False,
        "has_refresh_token": False,
        "scope_readonly": True,
        "error": None,
    }

    if not tok_file.is_file():
        return status

    try:
        from google.oauth2.credentials import Credentials

        creds = Credentials.from_authorized_user_file(str(tok_file), SCOPES)
        status["token_valid"] = bool(creds.valid)
        status["token_expired"] = bool(creds.expired)
        status["has_refresh_token"] = bool(creds.refresh_token)
    except Exception as exc:  # pragma: no cover - defensive guard for malformed tokens
        status["error"] = str(exc)

    return status


def get_cached_credentials(
    credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
    token_path: str | Path = DEFAULT_TOKEN_PATH,
):
    """
    Return valid or refreshed cached credentials from token.json, or None if
    interactive user authorization is needed.
    """
    cred_file = Path(credentials_path)
    tok_file = Path(token_path)

    try:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise GmailAuthError(
            code="missing_dependency",
            message=f"Missing Google auth libraries: {exc}",
            instructions=[
                "Install all required dependencies by running:",
                "pip install -r requirements.txt",
            ],
        ) from exc

    if not tok_file.is_file():
        return None

    try:
        creds = Credentials.from_authorized_user_file(str(tok_file), SCOPES)
    except Exception as exc:
        if not cred_file.is_file():
            raise GmailAuthError(
                code="expired_token",
                message=f"Saved 'token.json' is invalid or unreadable ({exc}).",
                instructions=[
                    "Delete the corrupted 'token.json' file.",
                    "Add a valid 'credentials.json' file and click 'Connect Gmail' again.",
                ],
            ) from exc
        clear_saved_token(tok_file)
        return None

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            tok_file.write_text(creds.to_json(), encoding="utf-8")
            return creds
        except RefreshError as exc:
            err_lower = str(exc).lower()
            is_revoked_grant = any(
                marker in err_lower
                for marker in (
                    "invalid_grant",
                    "expired or revoked",
                    "token has been revoked",
                    "invalid_client",
                    "unauthorized_client",
                )
            )
            if not is_revoked_grant:
                raise GmailAuthError(
                    code="refresh_failed",
                    message=f"Could not refresh Gmail token (network or temporary error): {exc}",
                    instructions=[
                        "Check your internet connection and click 'Connect Gmail' or 'Retry Scan'.",
                        "Your saved token.json was preserved.",
                    ],
                ) from exc

            clear_saved_token(tok_file)
            if not cred_file.is_file():
                raise GmailAuthError(
                    code="expired_token",
                    message=f"Your saved Gmail OAuth token expired or was revoked ({exc}).",
                    instructions=[
                        "Ensure 'credentials.json' is present in the project directory.",
                        "Click 'Connect Gmail' again to complete a fresh Google sign-in.",
                        "If your OAuth app is in 'Testing' status in Google Cloud Console, verify your Google account is listed under Test Users (tokens in Testing mode expire after 7 days).",
                    ],
                ) from exc
            return None
        except Exception as exc:
            raise GmailAuthError(
                code="refresh_failed",
                message=f"Failed to refresh the expired Gmail OAuth token: {exc}",
                instructions=[
                    "Check your internet connection and try again.",
                    "If the issue persists, remove 'token.json' and reconnect Gmail.",
                ],
            ) from exc

    return None


class _SilentWSGIHandler(wsgiref.simple_server.WSGIRequestHandler):
    """Suppress noisy stderr HTTP access logs from local OAuth callback server."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class OAuthSession:
    """
    Non-blocking OAuth 2.0 session with a local loopback callback server.

    Provides `auth_url` immediately so Streamlit can render a direct clickable
    Google Sign-In link while waiting cleanly for the localhost callback.
    """

    def __init__(
        self,
        flow: Any,
        token_path: Path,
        server: wsgiref.simple_server.WSGIServer,
        auth_url: str,
        timeout_seconds: int = 180,
    ) -> None:
        self._flow = flow
        self._token_path = token_path
        self._server = server
        self.auth_url = auth_url
        self.port = int(server.server_port)
        self._timeout_seconds = timeout_seconds

        self._lock = threading.Lock()
        self._cancelled = False
        self._timed_out = False
        self._callback_uri: str | None = None
        self._thread_error: str | None = None
        self._credentials: Any = None
        self._done_event = threading.Event()

        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()

    def _listen_loop(self) -> None:
        deadline = time.monotonic() + self._timeout_seconds
        self._server.timeout = 0.75
        try:
            while not self._cancelled and not self._done_event.is_set():
                if time.monotonic() > deadline:
                    with self._lock:
                        self._timed_out = True
                    break
                self._server.handle_request()
        except Exception as exc:
            with self._lock:
                if not self._cancelled:
                    self._thread_error = str(exc)
        finally:
            try:
                self._server.server_close()
            except Exception:
                pass

    def handle_wsgi_request(self, environ: dict[str, Any], start_response: Any) -> list[bytes]:
        path = str(environ.get("PATH_INFO", "/"))
        query = str(environ.get("QUERY_STRING", ""))
        params = urllib.parse.parse_qs(query)

        if path == "/favicon.ico" or ("code" not in params and "error" not in params):
            if path == "/favicon.ico":
                start_response("204 No Content", [])
                return [b""]
            start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
            return [
                b"<html><body style='font-family:sans-serif;padding:2rem;'>"
                b"<h3>MailPilot OAuth Listener Ready</h3>"
                b"<p>Waiting for Google sign-in redirect...</p>"
                b"</body></html>"
            ]

        request_uri = wsgiref.util.request_uri(environ)
        with self._lock:
            self._callback_uri = request_uri
        self._done_event.set()

        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
        if "error" in params:
            err = html_lib.escape(params["error"][0])
            body = (
                "<html><body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1.5rem;border:1px solid #fecaca;border-radius:12px;background:#fef2f2;'>"
                "<h2 style='color:#991b1b;margin-top:0;'>Gmail Authorization Not Completed</h2>"
                f"<p style='color:#7f1d1d;'>Google returned: <code>{err}</code></p>"
                "<p>Return to the <strong>MailPilot</strong> browser tab to see setup instructions.</p>"
                "</body></html>"
            )
            return [body.encode("utf-8")]

        body = (
            "<html><body style='font-family:sans-serif;max-width:520px;margin:3rem auto;padding:1.5rem;border:1px solid #a7f3d0;border-radius:12px;background:#ecfdf5;'>"
            "<h2 style='color:#065f46;margin-top:0;'>MailPilot Connected!</h2>"
            "<p style='color:#047857;'>Read-only Gmail access was approved. You can close this tab and return to MailPilot.</p>"
            "</body></html>"
        )
        return [body.encode("utf-8")]

    def poll_status(self) -> str:
        """Return 'waiting', 'callback_received', 'cancelled', 'timeout', or 'error'."""
        with self._lock:
            if self._credentials is not None:
                return "authorized"
            if self._cancelled:
                return "cancelled"
            if self._callback_uri:
                return "callback_received"
            if self._timed_out:
                return "timeout"
            if self._thread_error:
                return "error"
            return "waiting"

    def submit_manual_redirect(self, redirect_url: str) -> None:
        """Allow manual completion if the user pastes the localhost redirect URL."""
        cleaned = (redirect_url or "").strip()
        if not cleaned or ("code=" not in cleaned and "error=" not in cleaned):
            raise GmailAuthError(
                code="oauth_failed",
                message="The pasted URL does not contain a Google authorization 'code=' parameter.",
                instructions=[
                    "Copy the full URL from your browser address bar after approving access (starting with http://localhost:...).",
                    "Paste it into the fallback box and click 'Complete Sign-In'.",
                ],
            )
        with self._lock:
            self._callback_uri = cleaned
        self._done_event.set()

    def cancel(self) -> None:
        """Cancel waiting and close the local OAuth callback socket."""
        with self._lock:
            self._cancelled = True
        self._done_event.set()

    def finalize(self):
        """Exchange the captured OAuth authorization code for credentials and save token.json."""
        with self._lock:
            if self._credentials is not None:
                return self._credentials
            callback_uri = self._callback_uri
            timed_out = self._timed_out
            thread_error = self._thread_error

        if timed_out:
            raise GmailAuthError(
                code="oauth_timeout",
                message="Timed out waiting for Google sign-in callback.",
                instructions=[
                    "Click 'Connect Gmail' again and use the 'Open Google Sign-In Page' button.",
                    "Make sure to approve access within 3 minutes.",
                ],
            )

        if thread_error and not callback_uri:
            raise GmailAuthError(
                code="oauth_failed",
                message=f"Local OAuth callback listener failed: {thread_error}",
                instructions=[
                    "Ensure localhost ports are not blocked by a firewall.",
                    "Try clicking 'Connect Gmail' again.",
                ],
            )

        if not callback_uri:
            raise GmailAuthError(
                code="oauth_failed",
                message="No authorization response was received from Google.",
                instructions=["Click 'Connect Gmail' and complete Google sign-in."],
            )

        parsed = urllib.parse.urlparse(callback_uri)
        params = urllib.parse.parse_qs(parsed.query)
        if "error" in params:
            err_code = params["error"][0]
            if err_code == "access_denied":
                raise GmailAuthError(
                    code="access_denied",
                    message="Google sign-in was denied or blocked (access_denied).",
                    instructions=[
                        "In Google Cloud Console -> Google Auth Platform / OAuth consent screen -> Audience / Test users, make sure the Gmail account you signed in with is listed under Test users.",
                        "Also verify 'https://www.googleapis.com/auth/gmail.readonly' is enabled and click Allow on the consent screen.",
                    ],
                )
            raise GmailAuthError(
                code="oauth_failed",
                message=f"Google OAuth returned error: {err_code}",
                instructions=[
                    "Verify your Google Cloud Console OAuth consent screen and Gmail API settings.",
                    "Click 'Connect Gmail' to retry.",
                ],
            )

        auth_response = (
            callback_uri.replace("http://", "https://", 1)
            if callback_uri.startswith("http://")
            else callback_uri
        )
        try:
            self._flow.fetch_token(authorization_response=auth_response)
            creds = self._flow.credentials
            self._token_path.write_text(creds.to_json(), encoding="utf-8")
            with self._lock:
                self._credentials = creds
            return creds
        except Exception as exc:
            raise GmailAuthError(
                code="oauth_failed",
                message=f"Failed to exchange Google authorization code for token: {exc}",
                instructions=[
                    "Verify your 'credentials.json' is a valid Desktop app OAuth 2.0 Client ID from Google Cloud Console.",
                    "Ensure the Gmail API is enabled in your Google Cloud project.",
                    "Click 'Connect Gmail' to start a fresh sign-in.",
                ],
            ) from exc


def start_oauth_session(
    credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
    token_path: str | Path = DEFAULT_TOKEN_PATH,
    open_browser: bool = True,
    timeout_seconds: int = 180,
) -> OAuthSession:
    """
    Prepare a non-blocking OAuth 2.0 flow on localhost and attempt to open the browser.
    """
    cred_file = Path(credentials_path)
    tok_file = Path(token_path)

    if not cred_file.is_file():
        raise GmailAuthError(
            code="missing_credentials",
            message="'credentials.json' was not found in the MailPilot project folder.",
            instructions=[
                "Go to Google Cloud Console (https://console.cloud.google.com/) and create or select a project.",
                "Enable the Gmail API under 'APIs & Services -> Library'.",
                "Configure the OAuth consent screen and add the 'https://www.googleapis.com/auth/gmail.readonly' scope (plus your email as a Test User if in Testing mode).",
                "Create an OAuth 2.0 Client ID (Application type: Desktop app), download the JSON, and save it as 'credentials.json' next to app.py.",
                "Alternatively, click 'Try Demo Mode (Sample Inbox)' to test MailPilot immediately without Google Cloud setup.",
            ],
        )

    _validate_credentials_json(cred_file)

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise GmailAuthError(
            code="missing_dependency",
            message="The 'google-auth-oauthlib' package is not installed.",
            instructions=[
                "Install the required OAuth library by running:",
                "pip install -r requirements.txt",
            ],
        ) from exc

    session_holder: dict[str, OAuthSession] = {}

    def wsgi_entry(environ: dict[str, Any], start_response: Any) -> list[bytes]:
        return session_holder["session"].handle_wsgi_request(environ, start_response)

    try:
        server = wsgiref.simple_server.make_server(
            "localhost",
            0,
            wsgi_entry,
            handler_class=_SilentWSGIHandler,
        )
    except Exception as exc:
        raise GmailAuthError(
            code="oauth_failed",
            message=f"Could not bind a local OAuth callback port on localhost: {exc}",
            instructions=["Check firewall settings and try again."],
        ) from exc

    flow = InstalledAppFlow.from_client_secrets_file(str(cred_file), SCOPES)
    flow.redirect_uri = f"http://localhost:{server.server_port}/"
    auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")

    session = OAuthSession(
        flow=flow,
        token_path=tok_file,
        server=server,
        auth_url=auth_url,
        timeout_seconds=timeout_seconds,
    )
    session_holder["session"] = session

    if open_browser:
        try:
            webbrowser.open(auth_url, new=1, autoraise=True)
        except Exception:
            pass

    return session


def authenticate_gmail(
    credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
    token_path: str | Path = DEFAULT_TOKEN_PATH,
    interactive: bool = True,
):
    """
    Authenticate with Google OAuth 2.0 using gmail.readonly scope.

    Loads token.json if present, refreshes expired tokens automatically when a
    refresh_token is available, or runs the Desktop InstalledAppFlow if needed.
    """
    cred_file = Path(credentials_path)
    tok_file = Path(token_path)

    cached = get_cached_credentials(credentials_path=cred_file, token_path=tok_file)
    if cached is not None:
        return cached

    if not cred_file.is_file():
        raise GmailAuthError(
            code="missing_credentials",
            message="'credentials.json' was not found in the MailPilot project folder.",
            instructions=[
                "Go to Google Cloud Console (https://console.cloud.google.com/) and create or select a project.",
                "Enable the Gmail API under 'APIs & Services -> Library'.",
                "Configure the OAuth consent screen and add the 'https://www.googleapis.com/auth/gmail.readonly' scope (plus your email as a Test User if in Testing mode).",
                "Create an OAuth 2.0 Client ID (Application type: Desktop app), download the JSON, and save it as 'credentials.json' next to app.py.",
                "Alternatively, click 'Try Demo Mode (Sample Inbox)' to test MailPilot immediately without Google Cloud setup.",
            ],
        )

    _validate_credentials_json(cred_file)

    if not interactive:
        raise GmailAuthError(
            code="auth_required",
            message="Gmail authentication is required before scanning your live inbox.",
            instructions=[
                "Return to the landing screen and click 'Connect Gmail' to sign in via Google OAuth 2.0.",
            ],
        )

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise GmailAuthError(
            code="missing_dependency",
            message="The 'google-auth-oauthlib' package is not installed.",
            instructions=[
                "Install the required OAuth library by running:",
                "pip install -r requirements.txt",
            ],
        ) from exc

    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(cred_file), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent", timeout_seconds=180)
    except Exception as exc:
        raise GmailAuthError(
            code="oauth_failed",
            message=f"Google OAuth sign-in did not complete: {exc}",
            instructions=[
                "Make sure you granted read-only Gmail permission in the browser popup.",
                "If your Google Cloud OAuth consent screen is in Testing mode, verify your Gmail address is added to Test Users.",
                "Try clicking 'Connect Gmail' again, or use Demo Mode to explore immediately.",
            ],
        ) from exc

    tok_file.write_text(creds.to_json(), encoding="utf-8")
    return creds


def build_gmail_service_from_credentials(creds: Any):
    """Build a Gmail API v1 client from authorized Credentials."""
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise GmailAuthError(
            code="missing_dependency",
            message=f"Missing Google API client library: {exc}",
            instructions=["Run: pip install -r requirements.txt"],
        ) from exc

    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def get_gmail_service(
    credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
    token_path: str | Path = DEFAULT_TOKEN_PATH,
    interactive: bool = True,
):
    """Build and return an authenticated read-only Gmail API v1 service client."""
    creds = authenticate_gmail(
        credentials_path=credentials_path,
        token_path=token_path,
        interactive=interactive,
    )
    return build_gmail_service_from_credentials(creds)
