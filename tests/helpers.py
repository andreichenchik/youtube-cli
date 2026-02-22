"""Test helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class RecordedRequest:
    method: str
    url: str
    params: dict[str, Any] | None
    json: dict[str, Any] | None
    headers: dict[str, str] | None
    data: dict[str, Any] | None
    timeout: int | None


class DummyResponse:
    def __init__(
        self,
        *,
        status_code: int = 200,
        payload: dict[str, Any] | None = None,
        text: str | None = None,
    ) -> None:
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text if text is not None else ("" if payload is None else "json")

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeSession:
    def __init__(self, responses: list[DummyResponse]) -> None:
        self._responses = responses
        self.requests: list[RecordedRequest] = []

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
    ) -> DummyResponse:
        self.requests.append(
            RecordedRequest(
                method=method,
                url=url,
                params=params,
                json=json,
                headers=headers,
                data=None,
                timeout=timeout,
            )
        )
        if not self._responses:
            raise AssertionError("No more fake responses configured")
        return self._responses.pop(0)

    def post(
        self,
        url: str,
        *,
        data: dict[str, Any] | None = None,
        timeout: int | None = None,
    ) -> DummyResponse:
        self.requests.append(
            RecordedRequest(
                method="POST",
                url=url,
                params=None,
                json=None,
                headers=None,
                data=data,
                timeout=timeout,
            )
        )
        if not self._responses:
            raise AssertionError("No more fake responses configured")
        return self._responses.pop(0)
