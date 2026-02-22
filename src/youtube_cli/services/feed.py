"""Feed and video listing operations."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from youtube_cli.cache import UploadsPlaylistCache
from youtube_cli.errors import APIRequestError
from youtube_cli.mappers import map_feed_video_from_playlist_item, map_feed_video_from_video
from youtube_cli.models import FeedVideo
from youtube_cli.transport import YouTubeTransport

_MAX_PAGE_SIZE = 50
_MAX_PLAYLIST_WORKERS = 16


class FeedService:
    """Service for fetching feed videos and channel uploads."""

    def __init__(
        self,
        transport: YouTubeTransport,
        *,
        uploads_cache: UploadsPlaylistCache,
    ) -> None:
        self._transport = transport
        self._uploads_cache = uploads_cache

    def list_home_uploads(
        self,
        *,
        limit: int = 25,
        days: int | None = None,
        warning_sink: Callable[[str], None] | None = None,
    ) -> list[FeedVideo]:
        """List latest subscription videos from channel uploads playlists."""
        if limit <= 0:
            return []

        threshold = _published_threshold(days)

        channel_ids = self._list_subscription_channel_ids()
        if not channel_ids:
            return []

        upload_playlists = self._list_upload_playlists(channel_ids)
        if not upload_playlists:
            return []

        # Allow pagination past the first page when the caller asks for more
        # than 50 items and only a few playlists are available.
        per_playlist_limit = limit
        playlist_results = self._load_upload_playlists(
            upload_playlists,
            limit=per_playlist_limit,
            threshold=threshold,
        )

        videos: list[FeedVideo] = []
        for channel_id, playlist_id, playlist_videos, error in playlist_results:
            if error is not None:
                if error.status_code == 404:
                    self._uploads_cache.mark_playlist_missing(playlist_id)
                    continue
                if warning_sink is not None:
                    warning_sink(_playlist_error_message(channel_id, playlist_id, error))
                continue
            videos.extend(playlist_videos)

        videos.sort(key=_video_sort_key, reverse=True)

        result: list[FeedVideo] = []
        seen_video_ids: set[str] = set()
        for video in videos:
            if video.video_id in seen_video_ids:
                continue
            seen_video_ids.add(video.video_id)
            result.append(video)
            if len(result) >= limit:
                break
        return result

    def _load_upload_playlists(
        self,
        upload_playlists: list[tuple[str, str]],
        *,
        limit: int,
        threshold: datetime | None,
    ) -> list[tuple[str, str, list[FeedVideo], APIRequestError | None]]:
        if (
            len(upload_playlists) <= 1
            or not self._transport.supports_parallel_requests()
        ):
            return [
                self._load_single_upload_playlist(
                    self._transport,
                    channel_id=channel_id,
                    playlist_id=playlist_id,
                    limit=limit,
                    threshold=threshold,
                )
                for channel_id, playlist_id in upload_playlists
            ]

        workers = min(_MAX_PLAYLIST_WORKERS, len(upload_playlists))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [
                executor.submit(
                    self._load_single_upload_playlist,
                    self._transport.fork(),
                    channel_id=channel_id,
                    playlist_id=playlist_id,
                    limit=limit,
                    threshold=threshold,
                )
                for channel_id, playlist_id in upload_playlists
            ]
            return [future.result() for future in futures]

    def _load_single_upload_playlist(
        self,
        transport: YouTubeTransport,
        *,
        channel_id: str,
        playlist_id: str,
        limit: int,
        threshold: datetime | None,
    ) -> tuple[str, str, list[FeedVideo], APIRequestError | None]:
        try:
            playlist_items = transport.paginate(
                "playlistItems",
                params={"part": "snippet,contentDetails", "playlistId": playlist_id},
                limit=limit,
            )
        except APIRequestError as exc:
            return channel_id, playlist_id, [], exc

        videos: list[FeedVideo] = []
        for item in playlist_items:
            mapped = map_feed_video_from_playlist_item(item)
            if mapped is None:
                continue
            if threshold is not None and not _is_new_enough(mapped.published_at, threshold):
                continue
            videos.append(mapped)
        return channel_id, playlist_id, videos, None

    def list_channel_uploads(
        self,
        channel_id: str,
        *,
        limit: int = 25,
        days: int | None = None,
    ) -> list[FeedVideo]:
        """List latest uploads for an already resolved channel ID."""
        if limit <= 0:
            return []

        params: dict[str, str] = {
            "part": "snippet",
            "channelId": channel_id,
            "order": "date",
            "type": "video",
        }
        if days is not None:
            params["publishedAfter"] = _published_after(days)

        search_items = self._transport.paginate("search", params=params, limit=limit)
        video_ids: list[str] = []
        for item in search_items:
            video_id = item.get("id", {}).get("videoId")
            if video_id:
                video_ids.append(video_id)

        details = self._fetch_video_details(video_ids)
        return [details[video_id] for video_id in video_ids if video_id in details]

    def _fetch_video_details(self, video_ids: list[str]) -> dict[str, FeedVideo]:
        if not video_ids:
            return {}

        result: dict[str, FeedVideo] = {}
        for start in range(0, len(video_ids), _MAX_PAGE_SIZE):
            batch = video_ids[start : start + _MAX_PAGE_SIZE]
            data = self._transport.request(
                "GET",
                "videos",
                params={
                    "part": "snippet",
                    "id": ",".join(batch),
                    "maxResults": str(len(batch)),
                },
            )
            for item in data.get("items", []):
                mapped = map_feed_video_from_video(item)
                if mapped is None:
                    continue
                result[mapped.video_id] = mapped
        return result

    def _list_subscription_channel_ids(self) -> list[str]:
        channel_ids: list[str] = []
        seen_channel_ids: set[str] = set()
        page_token: str | None = None

        while True:
            params = {
                "part": "snippet",
                "mine": "true",
                "maxResults": str(_MAX_PAGE_SIZE),
            }
            if page_token:
                params["pageToken"] = page_token

            data = self._transport.request("GET", "subscriptions", params=params)
            page_items = data.get("items", [])
            for item in page_items:
                channel_id = item.get("snippet", {}).get("resourceId", {}).get("channelId")
                if not channel_id or channel_id in seen_channel_ids:
                    continue
                seen_channel_ids.add(channel_id)
                channel_ids.append(channel_id)

            page_token = data.get("nextPageToken")
            if not page_token or not page_items:
                break

        return channel_ids

    def _list_upload_playlists(self, channel_ids: list[str]) -> list[tuple[str, str]]:
        upload_playlists: list[tuple[str, str]] = []
        seen_playlist_ids: set[str] = set()
        unresolved_channels: list[str] = []

        for channel_id in channel_ids:
            uploads_id = self._uploads_cache.get(channel_id)
            if not uploads_id:
                unresolved_channels.append(channel_id)
                continue
            if self._uploads_cache.is_playlist_marked_missing(uploads_id):
                continue
            if uploads_id in seen_playlist_ids:
                continue
            seen_playlist_ids.add(uploads_id)
            upload_playlists.append((channel_id, uploads_id))

        discovered = self._fetch_upload_playlists(unresolved_channels)
        if discovered:
            self._uploads_cache.set_many(discovered)

        for channel_id in unresolved_channels:
            uploads_id = discovered.get(channel_id)
            if not uploads_id or uploads_id in seen_playlist_ids:
                continue
            if self._uploads_cache.is_playlist_marked_missing(uploads_id):
                continue
            seen_playlist_ids.add(uploads_id)
            upload_playlists.append((channel_id, uploads_id))

        return upload_playlists

    def _fetch_upload_playlists(self, channel_ids: list[str]) -> dict[str, str]:
        if not channel_ids:
            return {}

        result: dict[str, str] = {}
        for start in range(0, len(channel_ids), _MAX_PAGE_SIZE):
            batch = channel_ids[start : start + _MAX_PAGE_SIZE]
            data = self._transport.request(
                "GET",
                "channels",
                params={
                    "part": "contentDetails",
                    "id": ",".join(batch),
                    "maxResults": str(len(batch)),
                },
            )
            for item in data.get("items", []):
                channel_id = item.get("id", "")
                uploads_id = (
                    item.get("contentDetails", {})
                    .get("relatedPlaylists", {})
                    .get("uploads")
                )
                if not channel_id or not uploads_id:
                    continue
                result[channel_id] = uploads_id

        return result


def _published_after(days: int) -> str:
    threshold = datetime.now(timezone.utc) - timedelta(days=days)
    return threshold.isoformat().replace("+00:00", "Z")


def _published_threshold(days: int | None) -> datetime | None:
    if days is None:
        return None
    return datetime.now(timezone.utc) - timedelta(days=days)


def _is_new_enough(published_at: str, threshold: datetime) -> bool:
    published = _parse_timestamp(published_at)
    if published is None:
        return False
    return published >= threshold


def _video_sort_key(video: FeedVideo) -> datetime:
    published = _parse_timestamp(video.published_at)
    if published is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return published


def _parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None

    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _playlist_error_message(channel_id: str, playlist_id: str, exc: APIRequestError) -> str:
    return (
        "Warning: skipped uploads playlist "
        f"{playlist_id} (channel {channel_id}): {exc.status_code}: {exc.message}"
    )
