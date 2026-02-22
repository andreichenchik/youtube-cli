from __future__ import annotations

import pytest

from youtube_cli.ids import (
    channel_search_query,
    extract_video_id,
    maybe_extract_channel_id,
    maybe_extract_username,
)


def test_extract_video_id_from_plain_id() -> None:
    assert extract_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_video_id_from_watch_url() -> None:
    value = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert extract_video_id(value) == "dQw4w9WgXcQ"


def test_extract_video_id_from_short_url() -> None:
    value = "https://youtu.be/dQw4w9WgXcQ?t=43"
    assert extract_video_id(value) == "dQw4w9WgXcQ"


def test_extract_video_id_from_shorts_url() -> None:
    value = "https://www.youtube.com/shorts/dQw4w9WgXcQ"
    assert extract_video_id(value) == "dQw4w9WgXcQ"


def test_extract_video_id_raises_on_invalid_value() -> None:
    with pytest.raises(ValueError):
        extract_video_id("invalid-video-id")


def test_extract_channel_id_from_plain_value() -> None:
    channel_id = "UC_x5XG1OV2P6uZZ5FSM9Ttw"
    assert maybe_extract_channel_id(channel_id) == channel_id


def test_extract_channel_id_from_url() -> None:
    url = "https://www.youtube.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw"
    assert maybe_extract_channel_id(url) == "UC_x5XG1OV2P6uZZ5FSM9Ttw"


def test_extract_username_from_url() -> None:
    url = "https://www.youtube.com/user/GoogleDevelopers"
    assert maybe_extract_username(url) == "GoogleDevelopers"


def test_channel_search_query_for_handle_url() -> None:
    url = "https://www.youtube.com/@GoogleDevelopers"
    assert channel_search_query(url) == "@GoogleDevelopers"
