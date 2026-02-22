"""Helpers for extracting YouTube IDs from user input."""

from __future__ import annotations

import re
import urllib.parse

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")

_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}


def extract_video_id(value: str) -> str:
    """Extract a video ID from a raw ID or supported YouTube URL."""
    candidate = value.strip()
    if _VIDEO_ID_RE.fullmatch(candidate):
        return candidate

    parsed = _parse_url(candidate)
    if parsed is None:
        raise ValueError(f"Could not parse video ID from: {value}")

    host = (parsed.hostname or "").lower()
    path = parsed.path.strip("/")

    if host in {"youtu.be", "www.youtu.be"} and path:
        return _validate_video_id(path.split("/")[0], value)

    if path == "watch":
        query = urllib.parse.parse_qs(parsed.query)
        if "v" in query and query["v"]:
            return _validate_video_id(query["v"][0], value)

    for prefix in ("shorts/", "live/", "embed/"):
        if path.startswith(prefix):
            parts = path.split("/")
            if len(parts) >= 2:
                return _validate_video_id(parts[1], value)
            break

    raise ValueError(f"Could not parse video ID from: {value}")


def maybe_extract_channel_id(value: str) -> str | None:
    """Return a channel ID if it is explicitly provided in the input."""
    candidate = value.strip()
    if _CHANNEL_ID_RE.fullmatch(candidate):
        return candidate

    parsed = _parse_url(candidate)
    if parsed is None:
        return None

    parts = [segment for segment in parsed.path.split("/") if segment]
    if len(parts) >= 2 and parts[0] == "channel" and _CHANNEL_ID_RE.fullmatch(parts[1]):
        return parts[1]
    return None


def maybe_extract_username(value: str) -> str | None:
    """Return legacy YouTube username from /user/<name> URLs."""
    parsed = _parse_url(value.strip())
    if parsed is None:
        return None

    parts = [segment for segment in parsed.path.split("/") if segment]
    if len(parts) >= 2 and parts[0] == "user":
        return parts[1]
    return None


def channel_search_query(value: str) -> str:
    """Convert channel input to a query string for search.list."""
    text = value.strip()
    parsed = _parse_url(text)
    if parsed is None:
        return text

    parts = [segment for segment in parsed.path.split("/") if segment]
    if not parts:
        return text

    first = parts[0]
    if first.startswith("@"):
        return first

    if first in {"c", "user"} and len(parts) >= 2:
        return parts[1]

    if first == "channel" and len(parts) >= 2:
        return parts[1]

    return first


def _validate_video_id(candidate: str, original: str) -> str:
    if _VIDEO_ID_RE.fullmatch(candidate):
        return candidate
    raise ValueError(f"Could not parse video ID from: {original}")


def _parse_url(value: str) -> urllib.parse.ParseResult | None:
    if "://" not in value:
        return None

    parsed = urllib.parse.urlparse(value)
    host = (parsed.hostname or "").lower()
    if host not in _YOUTUBE_HOSTS:
        return None
    return parsed
