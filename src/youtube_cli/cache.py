"""Uploads playlist cache for subscription feed."""

from __future__ import annotations

import json
import os
import pathlib
from typing import Protocol

_DEFAULT_PATH = pathlib.Path.home() / ".config" / "youtube-cli" / "cache.json"
_UPLOADS_BY_CHANNEL_KEY = "uploads_playlist_by_channel"
_MISSING_PLAYLISTS_KEY = "missing_uploads_playlist_ids"


class UploadsPlaylistCache(Protocol):
    """Read/write access to uploads-playlist cache."""

    def get(self, channel_id: str) -> str | None: ...
    def is_playlist_marked_missing(self, playlist_id: str) -> bool: ...
    def set_many(self, items: dict[str, str]) -> None: ...
    def mark_playlist_missing(self, playlist_id: str) -> None: ...
    def remove(self, channel_id: str) -> None: ...


class InMemoryUploadsPlaylistCache:
    """Non-persistent uploads playlist cache."""

    def __init__(self) -> None:
        self._data: dict[str, str] = {}
        self._missing_playlists: set[str] = set()

    def get(self, channel_id: str) -> str | None:
        return self._data.get(channel_id)

    def is_playlist_marked_missing(self, playlist_id: str) -> bool:
        return playlist_id in self._missing_playlists

    def set_many(self, items: dict[str, str]) -> None:
        self._data.update(items)
        for playlist_id in items.values():
            self._missing_playlists.discard(playlist_id)

    def mark_playlist_missing(self, playlist_id: str) -> None:
        self._missing_playlists.add(playlist_id)

    def remove(self, channel_id: str) -> None:
        playlist_id = self._data.pop(channel_id, None)
        if not playlist_id:
            return
        if playlist_id in self._data.values():
            return
        self._missing_playlists.discard(playlist_id)


class JsonUploadsPlaylistCache:
    """Uploads-playlist cache backed by JSON file."""

    def __init__(self, path: pathlib.Path = _DEFAULT_PATH) -> None:
        self._path = path

    def get(self, channel_id: str) -> str | None:
        uploads_by_channel, _missing_playlists = self._read_state()
        return uploads_by_channel.get(channel_id)

    def is_playlist_marked_missing(self, playlist_id: str) -> bool:
        _uploads_by_channel, missing_playlists = self._read_state()
        return playlist_id in missing_playlists

    def set_many(self, items: dict[str, str]) -> None:
        if not items:
            return
        uploads_by_channel, missing_playlists = self._read_state()
        uploads_by_channel.update(items)
        for playlist_id in items.values():
            missing_playlists.discard(playlist_id)
        self._write_state(uploads_by_channel, missing_playlists)

    def mark_playlist_missing(self, playlist_id: str) -> None:
        uploads_by_channel, missing_playlists = self._read_state()
        missing_playlists.add(playlist_id)
        self._write_state(uploads_by_channel, missing_playlists)

    def remove(self, channel_id: str) -> None:
        uploads_by_channel, missing_playlists = self._read_state()
        playlist_id = uploads_by_channel.pop(channel_id, None)
        if playlist_id is None:
            return
        if playlist_id in uploads_by_channel.values():
            self._write_state(uploads_by_channel, missing_playlists)
            return
        missing_playlists.discard(playlist_id)
        self._write_state(uploads_by_channel, missing_playlists)

    def _read_state(self) -> tuple[dict[str, str], set[str]]:
        if not self._path.exists():
            return {}, set()

        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}, set()

        if not isinstance(payload, dict):
            return {}, set()

        raw_map = payload.get(_UPLOADS_BY_CHANNEL_KEY, {})
        if not isinstance(raw_map, dict):
            raw_map = {}

        result: dict[str, str] = {}
        missing_playlists: set[str] = set()
        for channel_id, playlist_id in raw_map.items():
            if isinstance(channel_id, str) and isinstance(playlist_id, str):
                result[channel_id] = playlist_id

        raw_missing = payload.get(_MISSING_PLAYLISTS_KEY, [])
        if isinstance(raw_missing, list):
            for item in raw_missing:
                if isinstance(item, str):
                    missing_playlists.add(item)

        return result, missing_playlists

    def _write_state(
        self,
        uploads_by_channel: dict[str, str],
        missing_playlists: set[str],
    ) -> None:
        payload = {
            _UPLOADS_BY_CHANNEL_KEY: uploads_by_channel,
            _MISSING_PLAYLISTS_KEY: sorted(missing_playlists),
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.chmod(self._path, 0o600)
