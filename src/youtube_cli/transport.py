"""Low-level HTTP transport for YouTube Data API v3."""

from __future__ import annotations

from collections.abc import Callable
import json
import threading
from typing import Any

import requests

from youtube_cli.auth import TokenProvider
from youtube_cli.errors import APIRequestError

_API_BASE = "https://www.googleapis.com/youtube/v3"
_REQUEST_TIMEOUT_SECONDS = 30
_MAX_PAGE_SIZE = 50


class YouTubeTransport:
    """HTTP transport with token refresh and pagination helpers."""

    def __init__(
        self,
        token_provider: TokenProvider | Callable[[bool], str],
        *,
        session: requests.Session | None = None,
        request_logger: Callable[[str], None] | None = None,
        token_lock: threading.Lock | None = None,
    ) -> None:
        self._session = session or requests.Session()
        self._request_logger = request_logger
        self._token_lock = token_lock or threading.Lock()
        if hasattr(token_provider, "get_access_token"):
            self._token_provider = token_provider.get_access_token
        else:
            self._token_provider = token_provider

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send a request to YouTube API and return parsed JSON payload."""
        url = f"{_API_BASE}/{path}"
        if self._request_logger is not None:
            self._request_logger(_request_log_line(method, path, params, json_body))
        response: requests.Response | None = None

        for attempt in range(2):
            with self._token_lock:
                token = self._token_provider(attempt == 1)
            response = self._session.request(
                method,
                url,
                params=params,
                json=json_body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=_REQUEST_TIMEOUT_SECONDS,
            )
            if response.status_code == 401 and attempt == 0:
                continue
            break

        assert response is not None
        if not response.ok:
            raise APIRequestError(response.status_code, _error_message(response))

        if response.status_code == 204 or not response.text:
            return {}

        return response.json()

    def paginate(
        self,
        path: str,
        *,
        params: dict[str, str],
        limit: int | None,
    ) -> list[dict[str, Any]]:
        """Collect items from list endpoint with pageToken until *limit*."""
        if limit is not None and limit <= 0:
            return []

        page_token: str | None = None
        items: list[dict[str, Any]] = []

        while True:
            if limit is None:
                page_size = _MAX_PAGE_SIZE
            else:
                remaining = limit - len(items)
                if remaining <= 0:
                    break
                page_size = min(_MAX_PAGE_SIZE, remaining)

            page_params = dict(params)
            page_params["maxResults"] = str(page_size)
            if page_token:
                page_params["pageToken"] = page_token

            payload = self.request("GET", path, params=page_params)
            page_items = payload.get("items", [])
            items.extend(page_items)

            page_token = payload.get("nextPageToken")
            if not page_token or not page_items:
                break

        if limit is None:
            return items
        return items[:limit]

    def supports_parallel_requests(self) -> bool:
        """Return True when the backing session supports concurrent requests."""
        return isinstance(self._session, requests.Session)

    def fork(self) -> YouTubeTransport:
        """Create a transport clone for concurrent work."""
        if self.supports_parallel_requests():
            session: requests.Session | None = None
        else:
            session = self._session
        return YouTubeTransport(
            self._token_provider,
            session=session,
            request_logger=self._request_logger,
            token_lock=self._token_lock,
        )


def _error_message(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text or "request failed"

    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message:
                return message
    return response.text or "request failed"


def _request_log_line(
    method: str,
    path: str,
    params: dict[str, str] | None,
    json_body: dict[str, Any] | None,
) -> str:
    parts = [f"YouTube API {method.upper()} /{path}"]
    if params:
        parts.append(f"params={json.dumps(params, sort_keys=True)}")
    if json_body:
        parts.append(f"body={json.dumps(json_body, sort_keys=True)}")
    return " ".join(parts)
