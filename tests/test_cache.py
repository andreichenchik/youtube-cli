from __future__ import annotations

import json

from youtube_cli.cache import JsonUploadsPlaylistCache


def test_json_uploads_playlist_cache_roundtrip(tmp_path) -> None:
    cache_path = tmp_path / "cache.json"
    cache = JsonUploadsPlaylistCache(cache_path)

    cache.set_many({"UC1": "UU1", "UC2": "UU2"})

    assert cache.get("UC1") == "UU1"
    assert cache.get("UC2") == "UU2"

    cache.remove("UC1")
    assert cache.get("UC1") is None
    assert cache.get("UC2") == "UU2"

    cache.mark_playlist_missing("UU2")
    assert cache.is_playlist_marked_missing("UU2") is True

    cache.set_many({"UC2": "UU2"})
    assert cache.is_playlist_marked_missing("UU2") is False


def test_json_uploads_playlist_cache_handles_invalid_file_content(tmp_path) -> None:
    cache_path = tmp_path / "cache.json"
    cache_path.write_text("not-json", encoding="utf-8")
    cache = JsonUploadsPlaylistCache(cache_path)

    assert cache.get("UC1") is None

    cache.set_many({"UC1": "UU1"})
    payload = json.loads(cache_path.read_text(encoding="utf-8"))

    assert payload == {
        "uploads_playlist_by_channel": {"UC1": "UU1"},
        "missing_uploads_playlist_ids": [],
    }
