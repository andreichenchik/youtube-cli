"""Mapping helpers from YouTube API payloads to domain models."""

from __future__ import annotations

from typing import Any

from youtube_cli.models import ChannelResult, FeedVideo, Playlist, PlaylistItem, Subscription


def map_feed_video_from_playlist_item(item: dict[str, Any]) -> FeedVideo | None:
    """Map a playlistItems.list item from channel uploads playlist to FeedVideo."""
    snippet = item.get("snippet", {})
    content_details = item.get("contentDetails", {})
    resource = snippet.get("resourceId", {})
    video_id = content_details.get("videoId") or resource.get("videoId")
    if not video_id:
        return None

    channel_title = snippet.get("videoOwnerChannelTitle") or snippet.get("channelTitle", "")
    published_at = content_details.get("videoPublishedAt") or snippet.get("publishedAt", "")
    return FeedVideo(
        video_id=video_id,
        title=snippet.get("title", "(untitled)"),
        channel_title=channel_title,
        published_at=published_at,
    )


def map_feed_video_from_video(item: dict[str, Any]) -> FeedVideo | None:
    """Map a videos.list item to FeedVideo."""
    video_id = item.get("id", "")
    if not video_id:
        return None

    snippet = item.get("snippet", {})
    return FeedVideo(
        video_id=video_id,
        title=snippet.get("title", "(untitled)"),
        channel_title=snippet.get("channelTitle", ""),
        published_at=snippet.get("publishedAt", ""),
    )


def map_subscription(item: dict[str, Any]) -> Subscription:
    """Map a subscriptions.list item to Subscription."""
    snippet = item.get("snippet", {})
    resource = snippet.get("resourceId", {})
    content_details = item.get("contentDetails", {})
    return Subscription(
        subscription_id=item.get("id", ""),
        channel_id=resource.get("channelId", ""),
        channel_title=snippet.get("title", ""),
        subscribed_at=snippet.get("publishedAt", ""),
        unread_count=int(content_details.get("newItemCount", 0)),
    )


def map_playlist(item: dict[str, Any]) -> Playlist:
    """Map a playlists.list item to Playlist."""
    snippet = item.get("snippet", {})
    status = item.get("status", {})
    content_details = item.get("contentDetails", {})
    return Playlist(
        playlist_id=item.get("id", ""),
        title=snippet.get("title", ""),
        privacy=status.get("privacyStatus", "unknown"),
        item_count=int(content_details.get("itemCount", 0)),
    )


def map_playlist_item(item: dict[str, Any]) -> PlaylistItem:
    """Map a playlistItems.list item to PlaylistItem."""
    snippet = item.get("snippet", {})
    content_details = item.get("contentDetails", {})
    resource = snippet.get("resourceId", {})
    return PlaylistItem(
        playlist_item_id=item.get("id", ""),
        video_id=content_details.get("videoId") or resource.get("videoId", ""),
        title=snippet.get("title", ""),
        channel_title=snippet.get("videoOwnerChannelTitle", ""),
        published_at=content_details.get("videoPublishedAt", ""),
    )


def map_channel_result(item: dict[str, Any]) -> ChannelResult | None:
    """Map a search.list (type=channel) item to ChannelResult."""
    channel_id = item.get("id", {}).get("channelId", "")
    if not channel_id:
        return None

    snippet = item.get("snippet", {})
    return ChannelResult(
        channel_id=channel_id,
        title=snippet.get("title", ""),
        description=snippet.get("description", ""),
    )
