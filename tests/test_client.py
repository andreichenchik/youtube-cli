from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from youtube_cli.cache import InMemoryUploadsPlaylistCache
from youtube_cli.client import YouTubeClient
from youtube_cli.errors import APIRequestError, ValidationError

from tests.helpers import DummyResponse, FakeSession


def test_client_retries_once_on_unauthorized() -> None:
    calls: list[bool] = []

    def token_provider(force_refresh: bool) -> str:
        calls.append(force_refresh)
        return "token-2" if force_refresh else "token-1"

    session = FakeSession(
        [
            DummyResponse(status_code=401, text="unauthorized"),
            DummyResponse(payload={"items": []}),
        ]
    )

    client = YouTubeClient(token_provider, session=session)
    items = client.list_playlists(limit=5)

    assert items == []
    assert calls == [False, True]
    assert len(session.requests) == 2
    assert session.requests[0].headers == {"Authorization": "Bearer token-1"}
    assert session.requests[1].headers == {"Authorization": "Bearer token-2"}


def test_add_video_to_playlist_uses_expected_payload() -> None:
    session = FakeSession([DummyResponse(payload={"id": "item123"})])
    client = YouTubeClient(lambda _: "token", session=session)

    playlist_item_id = client.add_video_to_playlist(
        "PLabc",
        "https://youtu.be/dQw4w9WgXcQ",
    )

    assert playlist_item_id == "item123"
    assert len(session.requests) == 1
    sent = session.requests[0]
    assert sent.method == "POST"
    assert sent.params == {"part": "snippet"}
    assert sent.json == {
        "snippet": {
            "playlistId": "PLabc",
            "resourceId": {
                "kind": "youtube#video",
                "videoId": "dQw4w9WgXcQ",
            },
        }
    }


def test_list_feed_uploads_collects_from_upload_playlists_and_sorts() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "resourceId": {"channelId": "UC1"},
                            },
                        },
                        {
                            "snippet": {
                                "resourceId": {"channelId": "UC2"},
                            },
                        },
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {
                                "relatedPlaylists": {
                                    "uploads": "UU1",
                                }
                            }
                        },
                        {
                            "id": "UC2",
                            "contentDetails": {
                                "relatedPlaylists": {
                                    "uploads": "UU2",
                                }
                            }
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "older video",
                                "channelTitle": "Channel One",
                                "resourceId": {"videoId": "video000001a"},
                            },
                            "contentDetails": {
                                "videoId": "video000001a",
                                "videoPublishedAt": "2026-01-01T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "newer video",
                                "channelTitle": "Channel Two",
                                "resourceId": {"videoId": "video000002b"},
                            },
                            "contentDetails": {
                                "videoId": "video000002b",
                                "videoPublishedAt": "2026-01-03T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    videos = client.list_feed_uploads(limit=2)

    assert [video.video_id for video in videos] == ["video000002b", "video000001a"]
    assert [video.title for video in videos] == ["newer video", "older video"]
    assert session.requests[0].params == {
        "part": "snippet",
        "mine": "true",
        "maxResults": "50",
    }
    assert session.requests[1].params == {
        "part": "contentDetails",
        "id": "UC1,UC2",
        "maxResults": "2",
    }
    assert session.requests[2].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU1",
        "maxResults": "2",
    }
    assert session.requests[3].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU2",
        "maxResults": "2",
    }


def test_list_feed_uploads_respects_days_filter() -> None:
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    old = (now - timedelta(days=10)).isoformat().replace("+00:00", "Z")

    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "resourceId": {"channelId": "UC1"},
                            },
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {
                                "relatedPlaylists": {
                                    "uploads": "UU1",
                                }
                            }
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "recent video",
                                "channelTitle": "Channel A",
                                "resourceId": {"videoId": "video_recent"},
                            },
                            "contentDetails": {
                                "videoId": "video_recent",
                                "videoPublishedAt": recent,
                            },
                        },
                        {
                            "snippet": {
                                "title": "old video",
                                "channelTitle": "Channel A",
                                "resourceId": {"videoId": "video_old"},
                            },
                            "contentDetails": {
                                "videoId": "video_old",
                                "videoPublishedAt": old,
                            },
                        },
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    videos = client.list_feed_uploads(limit=10, days=3)

    assert [video.video_id for video in videos] == ["video_recent"]
    assert session.requests[0].params == {
        "part": "snippet",
        "mine": "true",
        "maxResults": "50",
    }
    assert session.requests[1].params == {
        "part": "contentDetails",
        "id": "UC1",
        "maxResults": "1",
    }
    assert session.requests[2].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU1",
        "maxResults": "10",
    }


def test_list_feed_uploads_deduplicates_same_video_id() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "resourceId": {"channelId": "UC1"},
                            },
                        },
                        {
                            "snippet": {
                                "resourceId": {"channelId": "UC2"},
                            },
                        },
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {
                                "relatedPlaylists": {
                                    "uploads": "UU1",
                                }
                            },
                        },
                        {
                            "id": "UC2",
                            "contentDetails": {
                                "relatedPlaylists": {
                                    "uploads": "UU2",
                                }
                            }
                        },
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "duplicate newer",
                                "channelTitle": "Channel A",
                                "resourceId": {"videoId": "video_dup"},
                            },
                            "contentDetails": {
                                "videoId": "video_dup",
                                "videoPublishedAt": "2026-01-03T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "duplicate older",
                                "channelTitle": "Channel B",
                                "resourceId": {"videoId": "video_dup"},
                            },
                            "contentDetails": {
                                "videoId": "video_dup",
                                "videoPublishedAt": "2026-01-02T10:00:00Z",
                            },
                        },
                        {
                            "snippet": {
                                "title": "unique video",
                                "channelTitle": "Channel B",
                                "resourceId": {"videoId": "video_unique"},
                            },
                            "contentDetails": {
                                "videoId": "video_unique",
                                "videoPublishedAt": "2026-01-01T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    videos = client.list_feed_uploads(limit=10)

    assert [video.video_id for video in videos] == ["video_dup", "video_unique"]
    assert videos[0].title == "duplicate newer"
    assert session.requests[0].params == {
        "part": "snippet",
        "mine": "true",
        "maxResults": "50",
    }


def test_list_feed_uploads_fetches_at_most_limit_items_per_playlist() -> None:
    playlist_items = [
        {
            "snippet": {
                "title": f"video {index}",
                "channelTitle": "Channel A",
                "resourceId": {"videoId": f"video_{index:02d}"},
            },
            "contentDetails": {
                "videoId": f"video_{index:02d}",
                "videoPublishedAt": f"2026-01-{index:02d}T10:00:00Z",
            },
        }
        for index in range(1, 11)
    ]

    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "resourceId": {"channelId": "UC1"},
                            },
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {
                                "relatedPlaylists": {
                                    "uploads": "UU1",
                                }
                            }
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": playlist_items,
                    "nextPageToken": "page2",
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    videos = client.list_feed_uploads(limit=10)

    assert len(videos) == 10
    assert session.requests[2].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU1",
        "maxResults": "10",
    }
    assert len(session.requests) == 3


def test_list_feed_uploads_fetches_multiple_pages_when_limit_exceeds_50() -> None:
    first_page = [
        {
            "snippet": {
                "title": f"video {index}",
                "channelTitle": "Channel A",
                "resourceId": {"videoId": f"video_{index:03d}"},
            },
            "contentDetails": {
                "videoId": f"video_{index:03d}",
                "videoPublishedAt": f"2026-01-{((index - 1) % 28) + 1:02d}T10:00:00Z",
            },
        }
        for index in range(1, 51)
    ]
    second_page = [
        {
            "snippet": {
                "title": f"video {index}",
                "channelTitle": "Channel A",
                "resourceId": {"videoId": f"video_{index:03d}"},
            },
            "contentDetails": {
                "videoId": f"video_{index:03d}",
                "videoPublishedAt": f"2026-02-{((index - 1) % 28) + 1:02d}T10:00:00Z",
            },
        }
        for index in range(51, 101)
    ]

    session = FakeSession(
        [
            DummyResponse(payload={"items": [{"snippet": {"resourceId": {"channelId": "UC1"}}}]}),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}},
                        }
                    ]
                }
            ),
            DummyResponse(payload={"items": first_page, "nextPageToken": "page2"}),
            DummyResponse(payload={"items": second_page}),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    videos = client.list_feed_uploads(limit=100)

    assert len(videos) == 100
    assert session.requests[2].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU1",
        "maxResults": "50",
    }
    assert session.requests[3].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU1",
        "maxResults": "50",
        "pageToken": "page2",
    }


def test_list_feed_uploads_uses_cached_uploads_playlist_ids() -> None:
    cache = InMemoryUploadsPlaylistCache()
    cache.set_many({"UC1": "UU1", "UC2": "UU2"})
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {"snippet": {"resourceId": {"channelId": "UC1"}}},
                        {"snippet": {"resourceId": {"channelId": "UC2"}}},
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "video one",
                                "channelTitle": "Channel One",
                                "resourceId": {"videoId": "video_1"},
                            },
                            "contentDetails": {
                                "videoId": "video_1",
                                "videoPublishedAt": "2026-01-02T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "video two",
                                "channelTitle": "Channel Two",
                                "resourceId": {"videoId": "video_2"},
                            },
                            "contentDetails": {
                                "videoId": "video_2",
                                "videoPublishedAt": "2026-01-03T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session, uploads_cache=cache)

    videos = client.list_feed_uploads(limit=10)

    assert [video.video_id for video in videos] == ["video_2", "video_1"]
    assert all(not req.url.endswith("/channels") for req in session.requests)
    assert session.requests[1].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU1",
        "maxResults": "10",
    }
    assert session.requests[2].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU2",
        "maxResults": "10",
    }


def test_list_feed_uploads_populates_cache_for_missing_channels() -> None:
    cache = InMemoryUploadsPlaylistCache()
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {"snippet": {"resourceId": {"channelId": "UC1"}}},
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}},
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "video one",
                                "channelTitle": "Channel One",
                                "resourceId": {"videoId": "video_1"},
                            },
                            "contentDetails": {
                                "videoId": "video_1",
                                "videoPublishedAt": "2026-01-03T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session, uploads_cache=cache)

    videos = client.list_feed_uploads(limit=10)

    assert [video.video_id for video in videos] == ["video_1"]
    assert cache.get("UC1") == "UU1"


def test_list_feed_uploads_marks_broken_cached_playlist_id_as_missing() -> None:
    cache = InMemoryUploadsPlaylistCache()
    cache.set_many({"UC1": "UU404"})
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {"snippet": {"resourceId": {"channelId": "UC1"}}},
                    ]
                }
            ),
            DummyResponse(
                status_code=404,
                payload={"error": {"message": "playlist not found"}},
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session, uploads_cache=cache)

    warnings: list[str] = []
    videos = client.list_feed_uploads(limit=10, warning_sink=warnings.append)

    assert videos == []
    assert cache.get("UC1") == "UU404"
    assert cache.is_playlist_marked_missing("UU404") is True
    assert warnings == []
    assert all(not req.url.endswith("/channels") for req in session.requests)


def test_list_feed_uploads_skips_broken_upload_playlist_and_continues() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {"snippet": {"resourceId": {"channelId": "UC1"}}},
                        {"snippet": {"resourceId": {"channelId": "UC2"}}},
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC1",
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "UU404"},
                            },
                        },
                        {
                            "id": "UC2",
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "UU2"},
                            },
                        },
                    ]
                }
            ),
            DummyResponse(
                status_code=404,
                payload={
                    "error": {
                        "message": "The playlist identified with the request's playlistId parameter cannot be found."
                    }
                },
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "working video",
                                "channelTitle": "Channel Two",
                                "resourceId": {"videoId": "video_ok"},
                            },
                            "contentDetails": {
                                "videoId": "video_ok",
                                "videoPublishedAt": "2026-01-03T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    warnings: list[str] = []
    videos = client.list_feed_uploads(limit=10, warning_sink=warnings.append)

    assert [video.video_id for video in videos] == ["video_ok"]
    assert warnings == []
    assert session.requests[2].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU404",
        "maxResults": "10",
    }
    assert session.requests[3].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU2",
        "maxResults": "10",
    }


def test_list_feed_uploads_skips_playlist_marked_missing_regardless_of_channel() -> None:
    cache = InMemoryUploadsPlaylistCache()
    cache.set_many({"UC1": "UU404", "UC2": "UU404", "UC3": "UU3"})
    cache.mark_playlist_missing("UU404")
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {"snippet": {"resourceId": {"channelId": "UC1"}}},
                        {"snippet": {"resourceId": {"channelId": "UC2"}}},
                        {"snippet": {"resourceId": {"channelId": "UC3"}}},
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "snippet": {
                                "title": "video ok",
                                "channelTitle": "Channel Three",
                                "resourceId": {"videoId": "video_ok"},
                            },
                            "contentDetails": {
                                "videoId": "video_ok",
                                "videoPublishedAt": "2026-01-03T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session, uploads_cache=cache)

    warnings: list[str] = []
    videos = client.list_feed_uploads(limit=10, warning_sink=warnings.append)

    assert [video.video_id for video in videos] == ["video_ok"]
    assert warnings == []
    assert len(session.requests) == 2
    assert session.requests[1].params == {
        "part": "snippet,contentDetails",
        "playlistId": "UU3",
        "maxResults": "10",
    }


def test_list_subscriptions_fetches_all_pages_by_default() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "sub1",
                            "snippet": {
                                "title": "Channel One",
                                "publishedAt": "2026-01-01T10:00:00Z",
                                "resourceId": {"channelId": "UC1"},
                            },
                            "contentDetails": {"newItemCount": 2},
                        }
                    ],
                    "nextPageToken": "page2",
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "sub2",
                            "snippet": {
                                "title": "Channel Two",
                                "publishedAt": "2026-01-02T10:00:00Z",
                                "resourceId": {"channelId": "UC2"},
                            },
                            "contentDetails": {"newItemCount": 0},
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    subscriptions = client.list_subscriptions()

    assert [item.subscription_id for item in subscriptions] == ["sub1", "sub2"]
    assert [item.channel_id for item in subscriptions] == ["UC1", "UC2"]
    assert session.requests[0].params == {
        "part": "snippet,contentDetails",
        "mine": "true",
        "order": "unread",
        "maxResults": "50",
    }
    assert session.requests[1].params == {
        "part": "snippet,contentDetails",
        "mine": "true",
        "order": "unread",
        "maxResults": "50",
        "pageToken": "page2",
    }


def test_resolve_channel_id_from_search() -> None:
    session = FakeSession(
        [
            DummyResponse(payload={"items": []}),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": {
                                "channelId": "UC_x5XG1OV2P6uZZ5FSM9Ttw",
                            }
                        }
                    ]
                }
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    channel_id = client.resolve_channel_id("@GoogleDevelopers")

    assert channel_id == "UC_x5XG1OV2P6uZZ5FSM9Ttw"
    assert session.requests[0].params == {
        "part": "id",
        "forHandle": "@GoogleDevelopers",
        "maxResults": "1",
    }
    assert session.requests[1].params == {
        "part": "snippet",
        "type": "channel",
        "q": "@GoogleDevelopers",
        "maxResults": "1",
    }


def test_list_channel_uploads_returns_channel_and_videos() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "UC_x5XG1OV2P6uZZ5FSM9Ttw",
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": {"videoId": "dQw4w9WgXcQ"},
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "dQw4w9WgXcQ",
                            "snippet": {
                                "title": "real title",
                                "channelTitle": "Real channel",
                                "publishedAt": "2026-01-01T10:00:00Z",
                            },
                        }
                    ]
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    channel_id, videos = client.list_channel_uploads("@GoogleDevelopers", limit=1)

    assert channel_id == "UC_x5XG1OV2P6uZZ5FSM9Ttw"
    assert len(videos) == 1
    assert videos[0].video_id == "dQw4w9WgXcQ"
    assert videos[0].title == "real title"


def test_request_surfaces_api_error_message() -> None:
    session = FakeSession(
        [
            DummyResponse(
                status_code=403,
                payload={"error": {"message": "quota exceeded"}},
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    with pytest.raises(APIRequestError) as exc:
        client.list_playlists(limit=1)

    assert "quota exceeded" in str(exc.value)


def test_resolve_playlist_id_by_exact_title() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "PL123",
                            "snippet": {"title": "AI links"},
                            "status": {"privacyStatus": "private"},
                            "contentDetails": {"itemCount": 2},
                        }
                    ]
                }
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    playlist_id = client.resolve_playlist_id("AI links")

    assert playlist_id == "PL123"


def test_resolve_playlist_id_prefers_exact_title_even_if_title_looks_like_id() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "PL123",
                            "snippet": {"title": "favorites2026"},
                            "status": {"privacyStatus": "private"},
                            "contentDetails": {"itemCount": 2},
                        }
                    ]
                }
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    playlist_id = client.resolve_playlist_id("favorites2026")

    assert playlist_id == "PL123"


def test_find_playlists_by_query() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "PL1",
                            "snippet": {"title": "AI links"},
                            "status": {"privacyStatus": "private"},
                            "contentDetails": {"itemCount": 1},
                        },
                        {
                            "id": "PL2",
                            "snippet": {"title": "Cooking"},
                            "status": {"privacyStatus": "private"},
                            "contentDetails": {"itemCount": 1},
                        },
                    ]
                }
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    playlists = client.find_playlists("ai")

    assert [p.playlist_id for p in playlists] == ["PL1"]


def test_remove_video_from_playlist() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "item1",
                            "contentDetails": {"videoId": "dQw4w9WgXcQ"},
                        }
                    ]
                }
            ),
            DummyResponse(status_code=204, payload=None, text=""),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    removed_item_id = client.remove_video_from_playlist("PLabc", "dQw4w9WgXcQ")

    assert removed_item_id == "item1"
    assert session.requests[0].params == {
        "part": "contentDetails",
        "playlistId": "PLabc",
        "maxResults": "50",
    }
    assert session.requests[1].method == "DELETE"
    assert session.requests[1].params == {"id": "item1"}


def test_remove_playlist_item_from_playlist_checks_membership() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "item1",
                            "snippet": {"playlistId": "PLabc"},
                        }
                    ]
                }
            ),
            DummyResponse(status_code=204, payload=None, text=""),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    client.remove_playlist_item_from_playlist("PLabc", "item1")

    assert session.requests[0].params == {
        "part": "snippet",
        "id": "item1",
        "maxResults": "1",
    }
    assert session.requests[1].method == "DELETE"
    assert session.requests[1].params == {"id": "item1"}


def test_remove_playlist_item_from_playlist_rejects_other_playlist() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "item1",
                            "snippet": {"playlistId": "PLother"},
                        }
                    ]
                }
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    with pytest.raises(ValidationError):
        client.remove_playlist_item_from_playlist("PLabc", "item1")

    assert len(session.requests) == 1


def test_search_channels() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": {"channelId": "UC1"},
                            "snippet": {"title": "Ch 1", "description": "Desc 1"},
                        },
                        {
                            "id": {"channelId": "UC2"},
                            "snippet": {"title": "Ch 2", "description": "Desc 2"},
                        },
                    ]
                }
            )
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    channels = client.search_channels("test", limit=2)

    assert [channel.channel_id for channel in channels] == ["UC1", "UC2"]
    assert channels[0].title == "Ch 1"


def test_update_playlist() -> None:
    session = FakeSession(
        [
            DummyResponse(
                payload={
                    "items": [
                        {
                            "id": "PL1",
                            "snippet": {"title": "Old", "description": "Old desc"},
                            "status": {"privacyStatus": "private"},
                            "contentDetails": {"itemCount": 5},
                        }
                    ]
                }
            ),
            DummyResponse(
                payload={
                    "id": "PL1",
                    "snippet": {"title": "New", "description": "New desc"},
                    "status": {"privacyStatus": "public"},
                }
            ),
        ]
    )
    client = YouTubeClient(lambda _: "token", session=session)

    playlist = client.update_playlist(
        "PL1",
        title="New",
        description="New desc",
        privacy="public",
    )

    assert playlist.playlist_id == "PL1"
    assert playlist.title == "New"
    assert playlist.privacy == "public"
    assert playlist.item_count == 5
    assert session.requests[1].method == "PUT"
    assert session.requests[1].json == {
        "id": "PL1",
        "snippet": {
            "title": "New",
            "description": "New desc",
        },
        "status": {"privacyStatus": "public"},
    }
