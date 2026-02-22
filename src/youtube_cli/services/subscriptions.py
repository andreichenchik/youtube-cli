"""Subscription-related operations."""

from __future__ import annotations

from youtube_cli.mappers import map_subscription
from youtube_cli.models import Subscription
from youtube_cli.transport import YouTubeTransport


class SubscriptionsService:
    """Service for subscription CRUD operations."""

    def __init__(self, transport: YouTubeTransport) -> None:
        self._transport = transport

    def list_subscriptions(self, *, limit: int | None = None) -> list[Subscription]:
        """List channels the authenticated user is subscribed to."""
        items = self._transport.paginate(
            "subscriptions",
            params={
                "part": "snippet,contentDetails",
                "mine": "true",
                "order": "unread",
            },
            limit=limit,
        )
        return [map_subscription(item) for item in items]

    def add_subscription(self, channel_id: str) -> str:
        """Subscribe to channel ID and return subscription resource ID."""
        data = self._transport.request(
            "POST",
            "subscriptions",
            params={"part": "snippet"},
            json_body={
                "snippet": {
                    "resourceId": {
                        "kind": "youtube#channel",
                        "channelId": channel_id,
                    }
                }
            },
        )
        return data.get("id", "")

    def remove_subscription(self, subscription_id: str) -> None:
        """Unsubscribe using subscription resource ID."""
        self._transport.request(
            "DELETE",
            "subscriptions",
            params={"id": subscription_id},
        )

    def find_subscription_id(self, channel_id: str) -> str | None:
        """Find subscription resource ID for channel ID."""
        data = self._transport.request(
            "GET",
            "subscriptions",
            params={
                "part": "id",
                "mine": "true",
                "forChannelId": channel_id,
                "maxResults": "1",
            },
        )
        items = data.get("items", [])
        if not items:
            return None
        return items[0].get("id")
