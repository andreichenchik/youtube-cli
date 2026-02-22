from __future__ import annotations

from youtube_cli.transport import YouTubeTransport

from tests.helpers import DummyResponse, FakeSession


def test_transport_emits_request_log_line_with_params_and_body() -> None:
    logs: list[str] = []
    session = FakeSession([DummyResponse(payload={"id": "PL1"})])
    transport = YouTubeTransport(
        lambda _: "token",
        session=session,
        request_logger=logs.append,
    )

    payload = transport.request(
        "POST",
        "playlists",
        params={"part": "snippet,status"},
        json_body={"snippet": {"title": "Test"}, "status": {"privacyStatus": "private"}},
    )

    assert payload == {"id": "PL1"}
    assert logs == [
        'YouTube API POST /playlists params={"part": "snippet,status"} '
        'body={"snippet": {"title": "Test"}, "status": {"privacyStatus": "private"}}'
    ]


def test_transport_logs_once_for_request_with_token_refresh_retry() -> None:
    logs: list[str] = []
    session = FakeSession(
        [
            DummyResponse(status_code=401, text="unauthorized"),
            DummyResponse(payload={"items": []}),
        ]
    )
    transport = YouTubeTransport(
        lambda _: "token",
        session=session,
        request_logger=logs.append,
    )

    payload = transport.request("GET", "subscriptions", params={"part": "snippet"})

    assert payload == {"items": []}
    assert logs == ['YouTube API GET /subscriptions params={"part": "snippet"}']


def test_transport_parallel_support_depends_on_session_type() -> None:
    with_requests_session = YouTubeTransport(lambda _: "token")
    with_fake_session = YouTubeTransport(lambda _: "token", session=FakeSession([]))

    assert with_requests_session.supports_parallel_requests() is True
    assert with_fake_session.supports_parallel_requests() is False
