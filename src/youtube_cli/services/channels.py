"""Channel-related operations."""

from __future__ import annotations

from youtube_cli.errors import NotFoundError
from youtube_cli.ids import channel_search_query, maybe_extract_channel_id, maybe_extract_username
from youtube_cli.mappers import map_channel_result
from youtube_cli.models import ChannelResult
from youtube_cli.transport import YouTubeTransport


class ChannelsService:
    """Service for channel search and resolution."""

    def __init__(self, transport: YouTubeTransport) -> None:
        self._transport = transport

    def resolve_channel_id(self, value: str) -> str:
        """Resolve channel input (id/url/@handle/query) to channel ID."""
        direct = maybe_extract_channel_id(value)
        if direct:
            return direct

        username = maybe_extract_username(value)
        if username:
            data = self._transport.request(
                "GET",
                "channels",
                params={"part": "id", "forUsername": username, "maxResults": "1"},
            )
            items = data.get("items", [])
            if items:
                return items[0].get("id", "")

        query = channel_search_query(value)
        if query.startswith("@"):
            data = self._transport.request(
                "GET",
                "channels",
                params={"part": "id", "forHandle": query, "maxResults": "1"},
            )
            items = data.get("items", [])
            if items:
                return items[0].get("id", "")

        data = self._transport.request(
            "GET",
            "search",
            params={
                "part": "snippet",
                "type": "channel",
                "q": query,
                "maxResults": "1",
            },
        )
        items = data.get("items", [])
        if not items:
            raise NotFoundError(f"Channel not found: {value}")

        channel_id = items[0].get("id", {}).get("channelId")
        if not channel_id:
            raise NotFoundError(f"Channel not found: {value}")
        return channel_id

    def search_channels(self, query: str, *, limit: int = 10) -> list[ChannelResult]:
        """Search channels by query string."""
        text = query.strip()
        if not text or limit <= 0:
            return []

        items = self._transport.paginate(
            "search",
            params={"part": "snippet", "type": "channel", "q": text},
            limit=limit,
        )

        result: list[ChannelResult] = []
        seen: set[str] = set()
        for item in items:
            mapped = map_channel_result(item)
            if mapped is None or mapped.channel_id in seen:
                continue
            seen.add(mapped.channel_id)
            result.append(mapped)
        return result
