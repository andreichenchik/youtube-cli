"""Domain models for youtube-cli."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FeedVideo:
    """A feed video item."""

    video_id: str
    title: str
    channel_title: str
    published_at: str


@dataclass(frozen=True)
class Playlist:
    """A playlist owned by the authenticated user."""

    playlist_id: str
    title: str
    privacy: str
    item_count: int


@dataclass(frozen=True)
class PlaylistItem:
    """A video item in a playlist."""

    playlist_item_id: str
    video_id: str
    title: str
    channel_title: str
    published_at: str


@dataclass(frozen=True)
class Subscription:
    """A subscription entry."""

    subscription_id: str
    channel_id: str
    channel_title: str
    subscribed_at: str
    unread_count: int


@dataclass(frozen=True)
class ChannelResult:
    """A channel search result."""

    channel_id: str
    title: str
    description: str
