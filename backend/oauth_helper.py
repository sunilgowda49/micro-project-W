"""Non-blocking Gmail OAuth 2.0 helper for FastAPI backend (used by Expo Go mobile bridge)."""

from __future__ import annotations

import html as html_lib
import threading
import time
import urllib.parse
import webbrowser
import wsgiref.simple_server
import wsgiref.util
from pathlib import Path
from typing import Any

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
DEFAULT_TOKEN_PATH = BACKEND_DIR / "token.json"


def resolve_credentials_path() -> Path | None:
    """Locate credentials.json in backend/ or project root."""
    for candidate in (BACKEND_DIR / "credentials.json", ROOT_DIR / "credentials.json"):
        if candidate.is_file():
            return candidate
    return None


class _SilentWSGIHandler(wsgiref.simple_server.WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class _BackendOAuthSession:
    """Thread-safe localhost OAuth callback listener for InstalledAppFlow."""

    def __init__(self, flow: Any, server: wsgiref.simple_server.WSGIServer, auth_url: str) -> None:
        self.flow = flow
        self.server = server
        self.auth_url = auth_url
        self.port = int(server.server_port)

        self._lock = threading.Lock()
        self._cancelled = False
        self._timed_out = False
        self._callback_uri: str | None = None
        self._error: str | None = None
        self._access_token: str | None = None
        self._done = threading.Event()

        self._thread = threading.Thread(target=self._run_server, daemon=True)
        self._thread.start()

    def _run_server(self) -> None:
        deadline = time.monotonic() + 180
        self.server.timeout = 0.75
        try:
            while not self._cancelled and not self._done.is_set():
                if time.monotonic() > deadline:
                    with self._lock:
                        self._timed_out = True
                    break
                self.server.handle_request()
        except Exception as exc:
            with self._lock:
                if not self._cancelled:
                    self._error = str(exc)
        finally:
            try:
                self.server.server_close()
            except Exception:
                pass

    def handle_request(self, environ: dict[str, Any], start_response: Any) -> list[bytes]:
        path = str(environ.get("PATH_INFO", "/"))
        query = str(environ.get("QUERY_STRING", ""))
        params = urllib.parse.parse_qs(query)

        if path == "/favicon.ico" or ("code" not in params and "error" not in params):
            if path == "/favicon.ico":
                start_response("204 No Content", [])
                return [b""]
            start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
            return [b"<html><body><h3>Waiting for Google OAuth redirect...</h3></body></html>"]

        request_uri = wsgiref.util.request_uri(environ)
        with self._lock:
            self._callback_uri = request_uri
        self._done.set()

        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
        if "error" in params:
            err = html_lib.escape(params["error"][0])
            return [
                (
                    "<html><body style='font-family:sans-serif;max-width:500px;margin:3rem auto;padding:1.5rem;border:1px solid #fecaca;border-radius:12px;background:#fef2f2;'>"
                    "<h2 style='color:#991b1b;margin-top:0;'>Gmail Authorization Denied</h2>"
                    f"<p>Google returned: <code>{err}</code></p>"
                    "<p>Return to your phone app for details.</p></body></html>"
                ).encode("utf-8")
            ]

        return [
            (
                "<html><body style='font-family:sans-serif;max-width:500px;margin:3rem auto;padding:1.5rem;border:1px solid #a7f3d0;border-radius:12px;background:#ecfdf5;'>"
                "<h2 style='color:#065f46;margin-top:0;'>Gmail Connected!</h2>"
                "<p style='color:#047857;'>Read-only access approved. You can close this tab and check your phone.</p>"
                "</body></html>"
            ).encode("utf-8")
        ]

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
        self._done.set()

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            if self._access_token:
                return {"status": "connected", "access_token": self._access_token}
            if self._cancelled:
                return {"status": "cancelled", "error": "Sign-in cancelled."}
            if self._timed_out:
                return {"status": "error", "error": "Timed out waiting for Google sign-in."}
            if self._error and not self._callback_uri:
                return {"status": "error", "error": self._error}
            callback_uri = self._callback_uri

        if not callback_uri:
            return {"status": "waiting", "auth_url": self.auth_url, "port": self.port}

        parsed = urllib.parse.urlparse(callback_uri)
        params = urllib.parse.parse_qs(parsed.query)
        if "error" in params:
            err = params["error"][0]
            if err == "access_denied":
                return {
                    "status": "error",
                    "error": "Access denied. Ensure your Gmail address is added under Test users in Google Cloud Console.",
                }
            return {"status": "error", "error": f"Google OAuth error: {err}"}

        auth_resp = (
            callback_uri.replace("http://", "https://", 1)
            if callback_uri.startswith("http://")
            else callback_uri
        )
        try:
            self.flow.fetch_token(authorization_response=auth_resp)
            creds = self.flow.credentials
            DEFAULT_TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
            with self._lock:
                self._access_token = creds.token
            return {"status": "connected", "access_token": creds.token}
        except Exception as exc:
            with self._lock:
                self._error = str(exc)
            return {"status": "error", "error": f"Token exchange failed: {exc}"}


_STATE_LOCK = threading.Lock()
_ACTIVE_SESSION: _BackendOAuthSession | None = None


def _get_cached_access_token() -> str | None:
    if not DEFAULT_TOKEN_PATH.is_file():
        return None
    try:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        creds = Credentials.from_authorized_user_file(str(DEFAULT_TOKEN_PATH), SCOPES)
        if creds and creds.valid and creds.token:
            return creds.token
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                DEFAULT_TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
                return creds.token
            except RefreshError as exc:
                err_lower = str(exc).lower()
                if any(m in err_lower for m in ("invalid_grant", "revoked", "invalid_client")):
                    DEFAULT_TOKEN_PATH.unlink(missing_ok=True)
                return None
    except Exception:
        return None
    return None


def start_pc_oauth(force_new: bool = False) -> dict[str, Any]:
    """Return a cached/refreshed access_token or launch Google OAuth on the PC browser."""
    global _ACTIVE_SESSION

    if not force_new:
        cached = _get_cached_access_token()
        if cached:
            return {"status": "connected", "access_token": cached}

    cred_path = resolve_credentials_path()
    if cred_path is None:
        return {
            "status": "error",
            "error": "credentials.json was not found in backend/ or project root.",
        }

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        return {
            "status": "error",
            "error": f"google-auth-oauthlib not installed: {exc}",
        }

    with _STATE_LOCK:
        if _ACTIVE_SESSION is not None:
            _ACTIVE_SESSION.cancel()
            _ACTIVE_SESSION = None

        holder: dict[str, _BackendOAuthSession] = {}

        def wsgi_entry(environ: dict[str, Any], start_response: Any) -> list[bytes]:
            return holder["s"].handle_request(environ, start_response)

        server = wsgiref.simple_server.make_server(
            "localhost",
            0,
            wsgi_entry,
            handler_class=_SilentWSGIHandler,
        )
        flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), SCOPES)
        flow.redirect_uri = f"http://localhost:{server.server_port}/"
        auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")

        session = _BackendOAuthSession(flow=flow, server=server, auth_url=auth_url)
        holder["s"] = session
        _ACTIVE_SESSION = session

    try:
        webbrowser.open(auth_url, new=1, autoraise=True)
    except Exception:
        pass

    return {"status": "waiting", "auth_url": auth_url, "port": session.port}


def get_pc_oauth_status() -> dict[str, Any]:
    """Poll the active PC OAuth session status."""
    with _STATE_LOCK:
        session = _ACTIVE_SESSION
    if session is None:
        cached = _get_cached_access_token()
        if cached:
            return {"status": "connected", "access_token": cached}
        return {"status": "idle"}
    return session.get_status()


def cancel_pc_oauth() -> dict[str, str]:
    """Cancel any active PC OAuth session."""
    global _ACTIVE_SESSION
    with _STATE_LOCK:
        if _ACTIVE_SESSION is not None:
            _ACTIVE_SESSION.cancel()
            _ACTIVE_SESSION = None
    return {"status": "cancelled"}


def clear_cached_oauth_token() -> dict[str, str]:
    """Remove backend/token.json so next sign-in prompts Google account picker."""
    cancel_pc_oauth()
    DEFAULT_TOKEN_PATH.unlink(missing_ok=True)
    return {"status": "cleared"}
