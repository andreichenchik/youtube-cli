from __future__ import annotations

import time
import urllib.parse

from youtube_cli.auth import (
    OAuthTokenManager,
    build_authorization_url,
    create_pkce_pair,
    is_token_fresh,
)
from youtube_cli.config import ConfigStore

from tests.helpers import DummyResponse, FakeSession


class MemoryConfig(ConfigStore):
    def __init__(self, initial: dict[str, str] | None = None) -> None:
        self._data = initial or {}

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def set(self, key: str, value: str) -> None:
        self._data[key] = value

    def set_many(self, items: dict[str, str]) -> None:
        self._data.update(items)

    def remove(self, keys: list[str]) -> None:
        for key in keys:
            self._data.pop(key, None)


def test_create_pkce_pair() -> None:
    verifier, challenge = create_pkce_pair()
    assert len(verifier) >= 43
    assert len(challenge) >= 43
    assert "=" not in verifier
    assert "=" not in challenge


def test_build_authorization_url_contains_expected_params() -> None:
    url = build_authorization_url(
        client_id="cid",
        redirect_uri="http://127.0.0.1:1234/callback",
        scope="scope1 scope2",
        state="state123",
        code_challenge="challenge123",
    )
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)

    assert params["client_id"] == ["cid"]
    assert params["redirect_uri"] == ["http://127.0.0.1:1234/callback"]
    assert params["scope"] == ["scope1 scope2"]
    assert params["state"] == ["state123"]
    assert params["code_challenge"] == ["challenge123"]
    assert params["code_challenge_method"] == ["S256"]


def test_is_token_fresh() -> None:
    now = time.time()
    assert is_token_fresh(str(int(now) + 300), now=now)
    assert not is_token_fresh(str(int(now) + 10), now=now, skew_seconds=30)
    assert not is_token_fresh(None)


def test_token_manager_uses_cached_token_when_not_expired() -> None:
    config = MemoryConfig(
        {
            "access_token": "cached-token",
            "expires_at": str(int(time.time()) + 1200),
        }
    )
    session = FakeSession([])
    manager = OAuthTokenManager(
        config=config,
        client_id="id",
        client_secret="secret",
        session=session,
    )

    token = manager.get_access_token()

    assert token == "cached-token"
    assert session.requests == []


def test_token_manager_refreshes_access_token() -> None:
    config = MemoryConfig(
        {
            "access_token": "stale",
            "expires_at": str(int(time.time()) - 10),
            "refresh_token": "refresh-1",
        }
    )
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "access_token": "fresh-token",
                    "expires_in": 3600,
                }
            )
        ]
    )

    manager = OAuthTokenManager(
        config=config,
        client_id="id",
        client_secret="secret",
        session=session,
    )

    token = manager.get_access_token()

    assert token == "fresh-token"
    assert config.get("access_token") == "fresh-token"
    assert config.get("refresh_token") == "refresh-1"
    assert len(session.requests) == 1
    assert session.requests[0].method == "POST"
