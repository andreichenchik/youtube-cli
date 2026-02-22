"""Facade client that coordinates youtube-cli service modules."""

from __future__ import annotations

from collections.abc import Callable

import requests

from youtube_cli.auth import TokenProvider
from youtube_cli.cache import InMemoryUploadsPlaylistCache, UploadsPlaylistCache
from youtube_cli.models import ChannelResult, FeedVideo, Playlist, PlaylistItem, Subscription
from youtube_cli.services import ChannelsService, FeedService, PlaylistsService, SubscriptionsService
from youtube_cli.transport import YouTubeTransport


class YouTubeClient:
    """High-level client used by CLI handlers.

    The class keeps a stable public API while delegating implementation details
    to focused service modules.
    """

    def __init__(
        self,
        token_provider: TokenProvider | Callable[[bool], str],
        *,
        session: requests.Session | None = None,
        uploads_cache: UploadsPlaylistCache | None = None,
        request_logger: Callable[[str], None] | None = None,
    ) -> None:
        self._transport = YouTubeTransport(
            token_provider,
            session=session,
            request_logger=request_logger,
        )
        self._channels = ChannelsService(self._transport)
        self._feed = FeedService(
            self._transport,
            uploads_cache=uploads_cache or InMemoryUploadsPlaylistCache(),
        )
        self._playlists = PlaylistsService(self._transport)
        self._subscriptions = SubscriptionsService(self._transport)

    def list_feed_uploads(
        self,
        *,
        limit: int = 25,
        days: int | None = None,
        warning_sink: Callable[[str], None] | None = None,
    ) -> list[FeedVideo]:
        """List latest videos from subscriptions uploads playlists."""
        return self._feed.list_home_uploads(
            limit=limit,
            days=days,
            warning_sink=warning_sink,
        )

    def list_subscriptions(self, *, limit: int | None = None) -> list[Subscription]:
        """List channels the authenticated user is subscribed to."""
        return self._subscriptions.list_subscriptions(limit=limit)

    def search_channels(self, query: str, *, limit: int = 10) -> list[ChannelResult]:
        """Search channels by query string."""
        return self._channels.search_channels(query, limit=limit)

    def add_subscription(self, channel_id: str) -> str:
        """Subscribe the authenticated user to *channel_id*."""
        return self._subscriptions.add_subscription(channel_id)

    def remove_subscription(self, subscription_id: str) -> None:
        """Unsubscribe using subscription resource ID."""
        self._subscriptions.remove_subscription(subscription_id)

    def find_subscription_id(self, channel_id: str) -> str | None:
        """Find subscription resource ID for a given channel ID."""
        return self._subscriptions.find_subscription_id(channel_id)

    def resolve_channel_id(self, value: str) -> str:
        """Resolve channel input (id/url/@handle/query) to a channel ID."""
        return self._channels.resolve_channel_id(value)

    def list_channel_uploads(
        self,
        channel_input: str,
        *,
        limit: int = 25,
        days: int | None = None,
    ) -> tuple[str, list[FeedVideo]]:
        """List latest uploads for a specific channel."""
        channel_id = self.resolve_channel_id(channel_input)
        videos = self._feed.list_channel_uploads(channel_id, limit=limit, days=days)
        return channel_id, videos

    def list_playlists(self, *, limit: int = 50) -> list[Playlist]:
        """List playlists owned by the authenticated user."""
        return self._playlists.list_playlists(limit=limit)

    def find_playlists(self, query: str, *, limit: int = 200) -> list[Playlist]:
        """Find playlists by title substring (case-insensitive)."""
        return self._playlists.find_playlists(query, limit=limit)

    def resolve_playlist_id(self, value: str, *, limit: int = 200) -> str:
        """Resolve playlist reference (ID/title) to playlist ID."""
        return self._playlists.resolve_playlist_id(value, limit=limit)

    def create_playlist(
        self,
        title: str,
        *,
        description: str = "",
        privacy: str = "private",
    ) -> Playlist:
        """Create a playlist and return its metadata."""
        return self._playlists.create_playlist(
            title,
            description=description,
            privacy=privacy,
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
        return self._playlists.update_playlist(
            playlist_id,
            title=title,
            description=description,
            privacy=privacy,
        )

    def delete_playlist(self, playlist_id: str) -> None:
        """Delete a playlist by ID."""
        self._playlists.delete_playlist(playlist_id)

    def list_playlist_items(self, playlist_id: str, *, limit: int = 50) -> list[PlaylistItem]:
        """List videos in a playlist."""
        return self._playlists.list_playlist_items(playlist_id, limit=limit)

    def add_video_to_playlist(self, playlist_id: str, video_input: str) -> str:
        """Add a video to a playlist and return created playlist item ID."""
        return self._playlists.add_video_to_playlist(playlist_id, video_input)

    def remove_playlist_item(self, playlist_item_id: str) -> None:
        """Remove a playlist item by playlist item ID."""
        self._playlists.remove_playlist_item(playlist_item_id)

    def remove_playlist_item_from_playlist(self, playlist_id: str, playlist_item_id: str) -> None:
        """Remove playlist item only when it belongs to the specified playlist."""
        self._playlists.remove_playlist_item_from_playlist(playlist_id, playlist_item_id)

    def find_playlist_item_id(self, playlist_id: str, video_input: str) -> str | None:
        """Find playlist item ID by video ID/URL inside a playlist."""
        return self._playlists.find_playlist_item_id(playlist_id, video_input)

    def remove_video_from_playlist(self, playlist_id: str, video_input: str) -> str:
        """Remove video from playlist and return removed playlist item ID."""
        return self._playlists.remove_video_from_playlist(playlist_id, video_input)
