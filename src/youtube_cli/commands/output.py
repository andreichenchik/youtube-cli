"""Terminal output helpers for command handlers."""

from __future__ import annotations

from youtube_cli.models import ChannelResult, FeedVideo, Playlist, PlaylistItem, Subscription


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    """Print a simple aligned text table."""
    if not rows:
        print("No items found.")
        return

    widths = [len(header) for header in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    header_line = " | ".join(headers[idx].ljust(widths[idx]) for idx in range(len(headers)))
    divider = "-+-".join("-" * widths[idx] for idx in range(len(headers)))
    print(header_line)
    print(divider)

    for row in rows:
        print(" | ".join(row[idx].ljust(widths[idx]) for idx in range(len(headers))))


def format_iso(ts: str) -> str:
    """Render YouTube ISO timestamp in a friendlier form."""
    if not ts:
        return ""
    return ts.replace("T", " ").replace("Z", " UTC")


def print_feed(items: list[FeedVideo]) -> None:
    """Render feed videos as a table."""
    rows = [
        [
            format_iso(item.published_at),
            item.channel_title,
            item.title,
            f"https://www.youtube.com/watch?v={item.video_id}",
        ]
        for item in items
    ]
    print_table(["Published", "Channel", "Title", "URL"], rows)


def print_playlists(items: list[Playlist]) -> None:
    """Render playlists as a table."""
    rows = [
        [item.playlist_id, item.privacy, str(item.item_count), item.title]
        for item in items
    ]
    print_table(["Playlist ID", "Privacy", "Items", "Title"], rows)


def print_playlist_items(items: list[PlaylistItem]) -> None:
    """Render playlist videos as a table."""
    rows = [
        [
            item.playlist_item_id,
            item.video_id,
            format_iso(item.published_at),
            item.channel_title,
            item.title,
            f"https://www.youtube.com/watch?v={item.video_id}",
        ]
        for item in items
    ]
    print_table(["Item ID", "Video ID", "Published", "Channel", "Title", "URL"], rows)


def print_subscriptions(items: list[Subscription]) -> None:
    """Render subscriptions as a table."""
    rows = [
        [
            item.channel_id,
            str(item.unread_count),
            format_iso(item.subscribed_at),
            item.channel_title,
            f"https://www.youtube.com/channel/{item.channel_id}",
        ]
        for item in items
    ]
    print_table(["Channel ID", "New", "Subscribed", "Title", "URL"], rows)


def print_channels(items: list[ChannelResult]) -> None:
    """Render found channels as a table."""
    rows = [
        [
            item.channel_id,
            item.title,
            item.description.replace("\n", " ").strip(),
            f"https://www.youtube.com/channel/{item.channel_id}",
        ]
        for item in items
    ]
    print_table(["Channel ID", "Title", "Description", "URL"], rows)
