"""OAuth helpers for YouTube Data API."""

from __future__ import annotations

import base64
import hashlib
import http.server
import secrets
import socket
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass
from typing import Protocol

import requests

from youtube_cli.config import ConfigStore

_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_OAUTH_TIMEOUT_SECONDS = 600
_REQUEST_TIMEOUT_SECONDS = 30

YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube"


@dataclass
class TokenBundle:
    """OAuth token bundle."""

    access_token: str
    expires_at: int
    refresh_token: str | None = None


class TokenProvider(Protocol):
    """Token provider interface used by API clients."""

    def get_access_token(self, force_refresh: bool = False) -> str:
        """Return an access token, optionally forcing refresh."""


def is_token_fresh(
    expires_at: str | None,
    *,
    now: float | None = None,
    skew_seconds: int = 60,
) -> bool:
    """Return True if token expiration is still sufficiently in the future."""
    if not expires_at:
        return False
    try:
        expiry = int(expires_at)
    except ValueError:
        return False

    current = int(now if now is not None else time.time())
    return expiry - skew_seconds > current


def create_pkce_pair() -> tuple[str, str]:
    """Create PKCE code_verifier and code_challenge pair."""
    verifier = _base64url(secrets.token_bytes(64))
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = _base64url(digest)
    return verifier, challenge


def build_authorization_url(
    *,
    client_id: str,
    redirect_uri: str,
    scope: str,
    state: str,
    code_challenge: str,
) -> str:
    """Build Google OAuth authorization URL for installed apps."""
    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scope,
            "access_type": "offline",
            "include_granted_scopes": "true",
            "prompt": "consent",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{_AUTH_URL}?{params}"


class OAuthTokenManager:
    """Persisted OAuth token manager for YouTube CLI."""

    def __init__(
        self,
        config: ConfigStore,
        client_id: str,
        client_secret: str,
        *,
        scope: str = YOUTUBE_SCOPE,
        session: requests.Session | None = None,
    ) -> None:
        self._config = config
        self._client_id = client_id
        self._client_secret = client_secret
        self._scope = scope
        self._session = session or requests.Session()

    def get_access_token(self, force_refresh: bool = False) -> str:
        """Return a valid access token."""
        access_token = self._config.get("access_token")

        if access_token and not force_refresh and is_token_fresh(self._config.get("expires_at")):
            return access_token

        refresh_token = self._config.get("refresh_token")
        if refresh_token:
            try:
                bundle = self._refresh_access_token(refresh_token)
                if bundle.refresh_token is None:
                    bundle.refresh_token = refresh_token
                self._store_tokens(bundle)
                return bundle.access_token
            except requests.HTTPError:
                # Fall through to full browser auth when refresh token is revoked/expired.
                pass

        bundle = self._run_browser_auth_flow()
        if bundle.refresh_token is None and refresh_token:
            bundle.refresh_token = refresh_token
        self._store_tokens(bundle)
        return bundle.access_token

    def _refresh_access_token(self, refresh_token: str) -> TokenBundle:
        data = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        resp = self._session.post(_TOKEN_URL, data=data, timeout=_REQUEST_TIMEOUT_SECONDS)
        if not resp.ok:
            raise requests.HTTPError(f"{resp.status_code}: {resp.text}", response=resp)

        payload = resp.json()
        return TokenBundle(
            access_token=payload["access_token"],
            expires_at=_compute_expiry(payload.get("expires_in", 3600)),
            refresh_token=payload.get("refresh_token"),
        )

    def _run_browser_auth_flow(self) -> TokenBundle:
        redirect_port = _pick_unused_port()
        redirect_uri = f"http://127.0.0.1:{redirect_port}/callback"
        state = secrets.token_urlsafe(24)
        code_verifier, code_challenge = create_pkce_pair()

        result: dict[str, str | None] = {"code": None, "error": None}
        server_ready = threading.Event()

        class _CallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if params.get("state", [""])[0] != state:
                    result["error"] = "state_mismatch"
                elif "code" in params and params["code"]:
                    result["code"] = params["code"][0]
                else:
                    result["error"] = params.get("error", ["authorization_failed"])[0]

                if result["error"]:
                    message = f"Authorization failed: {result['error']}"
                else:
                    message = "Authorization successful. You can close this tab."

                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(f"<html><body><h2>{message}</h2></body></html>".encode("utf-8"))

                threading.Thread(target=self.server.shutdown, daemon=True).start()

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

        server = http.server.HTTPServer(("127.0.0.1", redirect_port), _CallbackHandler)

        def _serve() -> None:
            server_ready.set()
            server.serve_forever()

        thread = threading.Thread(target=_serve, daemon=True)
        thread.start()
        server_ready.wait()

        auth_url = build_authorization_url(
            client_id=self._client_id,
            redirect_uri=redirect_uri,
            scope=self._scope,
            state=state,
            code_challenge=code_challenge,
        )

        print("Opening browser for Google authorization...")
        print(auth_url)
        webbrowser.open(auth_url)

        thread.join(timeout=_OAUTH_TIMEOUT_SECONDS)
        if thread.is_alive():
            server.shutdown()
            thread.join()
            raise RuntimeError("Timed out waiting for OAuth callback.")

        if result["error"] or not result["code"]:
            raise RuntimeError(f"Authorization failed: {result['error'] or 'unknown_error'}")

        payload = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "code": result["code"],
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        resp = self._session.post(_TOKEN_URL, data=payload, timeout=_REQUEST_TIMEOUT_SECONDS)
        if not resp.ok:
            raise requests.HTTPError(f"{resp.status_code}: {resp.text}", response=resp)

        data = resp.json()
        return TokenBundle(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token"),
            expires_at=_compute_expiry(data.get("expires_in", 3600)),
        )

    def _store_tokens(self, bundle: TokenBundle) -> None:
        values = {
            "access_token": bundle.access_token,
            "expires_at": str(bundle.expires_at),
        }
        if bundle.refresh_token:
            values["refresh_token"] = bundle.refresh_token
        self._config.set_many(values)


def _compute_expiry(expires_in: int | str) -> int:
    return int(time.time()) + int(expires_in)


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _pick_unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
