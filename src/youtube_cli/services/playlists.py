"""Playlist operations."""

from __future__ import annotations

import re

from youtube_cli.errors import AmbiguousReferenceError, NotFoundError, ValidationError
from youtube_cli.ids import extract_video_id
from youtube_cli.mappers import map_playlist, map_playlist_item
from youtube_cli.models import Playlist, PlaylistItem
from youtube_cli.transport import YouTubeTransport

_PLAYLIST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,}$")
_MAX_PAGE_SIZE = 50


class PlaylistsService:
    """Service for playlist management."""

    def __init__(self, transport: YouTubeTransport) -> None:
        self._transport = transport

    def list_playlists(self, *, limit: int = 50) -> list[Playlist]:
        """List playlists owned by the authenticated user."""
        items = self._transport.paginate(
            "playlists",
            params={"part": "snippet,status,contentDetails", "mine": "true"},
            limit=limit,
        )
        return [map_playlist(item) for item in items]

    def find_playlists(self, query: str, *, limit: int = 200) -> list[Playlist]:
        """Find playlists by title substring, case-insensitive."""
        needle = query.strip().lower()
        if not needle:
            return []

        playlists = self.list_playlists(limit=limit)
        return [playlist for playlist in playlists if needle in playlist.title.lower()]

    def resolve_playlist_id(self, value: str, *, limit: int = 200) -> str:
        """Resolve playlist reference (ID/title)."""
        ref = value.strip()
        normalized = ref.lower()

        playlists = self.list_playlists(limit=limit)

        for playlist in playlists:
            if playlist.title == ref:
                return playlist.playlist_id

        case_insensitive = [
            playlist for playlist in playlists if playlist.title.lower() == normalized
        ]
        if len(case_insensitive) == 1:
            return case_insensitive[0].playlist_id
        if len(case_insensitive) > 1:
            raise AmbiguousReferenceError(
                f"Multiple playlists have the title '{value}'. Use playlist ID instead."
            )

        partial = [
            playlist for playlist in playlists if normalized in playlist.title.lower()
        ]
        if len(partial) == 1:
            return partial[0].playlist_id
        if len(partial) > 1:
            names = ", ".join(playlist.title for playlist in partial[:5])
            raise AmbiguousReferenceError(
                f"Playlist reference is ambiguous: {value}. Matches: {names}. "
                "Use playlist ID instead."
            )

        if _PLAYLIST_ID_RE.fullmatch(ref):
            return ref

        raise NotFoundError(f"Playlist not found: {value}")

    def create_playlist(
        self,
        title: str,
        *,
        description: str = "",
        privacy: str = "private",
    ) -> Playlist:
        """Create a playlist and return metadata."""
        _validate_privacy(privacy)

        data = self._transport.request(
            "POST",
            "playlists",
            params={"part": "snippet,status"},
            json_body={
                "snippet": {"title": title, "description": description},
                "status": {"privacyStatus": privacy},
            },
        )

        snippet = data.get("snippet", {})
        status = data.get("status", {})
        return Playlist(
            playlist_id=data.get("id", ""),
            title=snippet.get("title", title),
            privacy=status.get("privacyStatus", privacy),
            item_count=0,
        )

    def update_playlist(
        self,
        playlist_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        privacy: str | None = None,
    ) -> Playlist:
        """Update playlist fields and return updated metadata."""
        if privacy is not None:
            _validate_privacy(privacy)

        current = self._transport.request(
            "GET",
            "playlists",
            params={
                "part": "snippet,status,contentDetails",
                "id": playlist_id,
                "maxResults": "1",
            },
        )
        items = current.get("items", [])
        if not items:
            raise NotFoundError(f"Playlist not found: {playlist_id}")

        current_item = items[0]
        current_snippet = current_item.get("snippet", {})
        current_status = current_item.get("status", {})
        current_content = current_item.get("contentDetails", {})

        new_title = title if title is not None else current_snippet.get("title", "")
        new_description = (
            description
            if description is not None
            else current_snippet.get("description", "")
        )
        new_privacy = (
            privacy
            if privacy is not None
            else current_status.get("privacyStatus", "private")
        )

        data = self._transport.request(
            "PUT",
            "playlists",
            params={"part": "snippet,status"},
            json_body={
                "id": playlist_id,
                "snippet": {"title": new_title, "description": new_description},
                "status": {"privacyStatus": new_privacy},
            },
        )

        updated_snippet = data.get("snippet", {})
        updated_status = data.get("status", {})
        return Playlist(
            playlist_id=data.get("id", playlist_id),
            title=updated_snippet.get("title", new_title),
            privacy=updated_status.get("privacyStatus", new_privacy),
            item_count=int(current_content.get("itemCount", 0)),
        )

    def delete_playlist(self, playlist_id: str) -> None:
        """Delete playlist by ID."""
        self._transport.request("DELETE", "playlists", params={"id": playlist_id})

    def list_playlist_items(self, playlist_id: str, *, limit: int = 50) -> list[PlaylistItem]:
        """List videos in playlist."""
        items = self._transport.paginate(
            "playlistItems",
            params={"part": "snippet,contentDetails", "playlistId": playlist_id},
            limit=limit,
        )
        return [map_playlist_item(item) for item in items]

    def add_video_to_playlist(self, playlist_id: str, video_input: str) -> str:
        """Add video to playlist and return playlist item ID."""
        video_id = extract_video_id(video_input)
        data = self._transport.request(
            "POST",
            "playlistItems",
            params={"part": "snippet"},
            json_body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        )
        return data.get("id", "")

    def remove_playlist_item(self, playlist_item_id: str) -> None:
        """Remove playlist item by ID."""
        self._transport.request("DELETE", "playlistItems", params={"id": playlist_item_id})

    def remove_playlist_item_from_playlist(self, playlist_id: str, playlist_item_id: str) -> None:
        """Remove playlist item only if it belongs to *playlist_id*."""
        data = self._transport.request(
            "GET",
            "playlistItems",
            params={
                "part": "snippet",
                "id": playlist_item_id,
                "maxResults": "1",
            },
        )
        items = data.get("items", [])
        if not items:
            raise NotFoundError(f"Playlist item not found: {playlist_item_id}")

        item_playlist_id = items[0].get("snippet", {}).get("playlistId", "")
        if item_playlist_id != playlist_id:
            raise ValidationError(
                f"Playlist item {playlist_item_id} does not belong to playlist {playlist_id}."
            )

        self.remove_playlist_item(playlist_item_id)

    def find_playlist_item_id(self, playlist_id: str, video_input: str) -> str | None:
        """Find playlist item by video ID/URL inside playlist."""
        video_id = extract_video_id(video_input)
        page_token: str | None = None

        while True:
            params = {
                "part": "contentDetails",
                "playlistId": playlist_id,
                "maxResults": str(_MAX_PAGE_SIZE),
            }
            if page_token:
                params["pageToken"] = page_token

            data = self._transport.request("GET", "playlistItems", params=params)
            for item in data.get("items", []):
                content = item.get("contentDetails", {})
                if content.get("videoId") == video_id:
                    return item.get("id")

            page_token = data.get("nextPageToken")
            if not page_token:
                return None

    def remove_video_from_playlist(self, playlist_id: str, video_input: str) -> str:
        """Remove video from playlist and return removed playlist item ID."""
        playlist_item_id = self.find_playlist_item_id(playlist_id, video_input)
        if not playlist_item_id:
            raise NotFoundError("Video not found in playlist.")
        self.remove_playlist_item(playlist_item_id)
        return playlist_item_id


def _validate_privacy(privacy: str) -> None:
    if privacy not in {"private", "public", "unlisted"}:
        raise ValidationError("privacy must be one of: private, public, unlisted")
