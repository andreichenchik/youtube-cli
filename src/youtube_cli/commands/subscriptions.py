"""Subscription command parser and handler."""

from __future__ import annotations

import argparse
from dataclasses import asdict

from youtube_cli.client import YouTubeClient
from youtube_cli.commands.common import collect_values, emit_batch, emit_json, run_batch
from youtube_cli.commands.output import print_channels, print_feed, print_subscriptions
from youtube_cli.errors import NotFoundError


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register `subscriptions` command parser."""
    parser = subparsers.add_parser("subscriptions", help="Manage subscriptions.")
    _configure_subcommands(parser)
    parser.set_defaults(_handler=handle)


def _configure_subcommands(parser: argparse.ArgumentParser) -> None:
    """Attach shared subcommands for the subscriptions command namespace."""
    nested = parser.add_subparsers(dest="subs_command", required=True)

    list_cmd = nested.add_parser("list", help="List channels you are subscribed to.")
    list_cmd.add_argument(
        "--limit",
        type=int,
        help="Maximum number of subscriptions to show (default: all).",
    )

    find_cmd = nested.add_parser("find", help="Search channels by query.")
    find_cmd.add_argument("query", help="Channel query")
    find_cmd.add_argument("--limit", type=int, default=10, help="Number of channels to show.")

    add_cmd = nested.add_parser("add", help="Subscribe to a channel.")
    add_cmd.add_argument("channel", nargs="?", help="Channel ID, URL, @handle or query")
    add_cmd.add_argument(
        "--file",
        dest="channels_file",
        help="Path to file with channels (one per line, or '-' for stdin)",
    )

    remove_cmd = nested.add_parser("remove", help="Unsubscribe from a channel.")
    remove_cmd.add_argument("channel", nargs="?", help="Channel ID, URL, @handle or query")
    remove_cmd.add_argument(
        "--file",
        dest="channels_file",
        help="Path to file with channels (one per line, or '-' for stdin)",
    )

    videos_cmd = nested.add_parser("videos", help="Show latest videos for a specific channel.")
    videos_cmd.add_argument("channel", help="Channel ID, URL, @handle or query")
    videos_cmd.add_argument("--limit", type=int, default=25, help="Number of videos to show.")
    videos_cmd.add_argument("--days", type=int, help="Show videos newer than N days.")


def handle(args: argparse.Namespace, client: YouTubeClient) -> int:
    """Execute subscriptions command."""
    command = args.subs_command
    if command == "list":
        return _handle_list(args, client)
    if command == "find":
        return _handle_find(args, client)
    if command == "videos":
        return _handle_videos(args, client)
    if command == "add":
        return _handle_add(args, client)
    return _handle_remove(args, client)


def _handle_list(args: argparse.Namespace, client: YouTubeClient) -> int:
    items = client.list_subscriptions(limit=args.limit)
    if args.json:
        emit_json([asdict(item) for item in items])
    else:
        print_subscriptions(items)
    return 0


def _handle_find(args: argparse.Namespace, client: YouTubeClient) -> int:
    items = client.search_channels(args.query, limit=args.limit)
    if args.json:
        emit_json([asdict(item) for item in items])
    else:
        print_channels(items)
    return 0


def _handle_videos(args: argparse.Namespace, client: YouTubeClient) -> int:
    channel_id, items = client.list_channel_uploads(
        args.channel,
        limit=args.limit,
        days=args.days,
    )
    if args.json:
        emit_json({"channel_id": channel_id, "videos": [asdict(item) for item in items]})
    else:
        print(f"Channel ID: {channel_id}")
        print_feed(items)
    return 0


def _handle_add(args: argparse.Namespace, client: YouTubeClient) -> int:
    channels = collect_values(
        single=args.channel,
        file_path=args.channels_file,
        required_name="channel",
    )

    if len(channels) == 1 and not args.channels_file:
        channel_id = client.resolve_channel_id(channels[0])
        subscription_id = client.add_subscription(channel_id)
        payload = {"channel_id": channel_id, "subscription_id": subscription_id}
        if args.json:
            emit_json(payload)
        else:
            print("Subscribed!")
            print(f"Channel ID: {channel_id}")
            print(f"Subscription ID: {subscription_id}")
        return 0

    result = run_batch(
        channels,
        "subscriptions.add",
        lambda channel: _add_subscription(client, channel),
    )
    return emit_batch(args, result)


def _handle_remove(args: argparse.Namespace, client: YouTubeClient) -> int:
    channels = collect_values(
        single=args.channel,
        file_path=args.channels_file,
        required_name="channel",
    )

    if len(channels) == 1 and not args.channels_file:
        channel_id = client.resolve_channel_id(channels[0])
        subscription_id = client.find_subscription_id(channel_id)
        if not subscription_id:
            raise NotFoundError(f"You are not subscribed to channel {channel_id}.")

        client.remove_subscription(subscription_id)
        payload = {
            "unsubscribed": True,
            "channel_id": channel_id,
            "subscription_id": subscription_id,
        }
        if args.json:
            emit_json(payload)
        else:
            print("Unsubscribed!")
            print(f"Channel ID: {channel_id}")
        return 0

    result = run_batch(
        channels,
        "subscriptions.remove",
        lambda channel: _remove_subscription(client, channel),
    )
    return emit_batch(args, result)


def _add_subscription(client: YouTubeClient, channel_input: str) -> dict[str, str]:
    channel_id = client.resolve_channel_id(channel_input)
    return {
        "input": channel_input,
        "channel_id": channel_id,
        "subscription_id": client.add_subscription(channel_id),
    }


def _remove_subscription(client: YouTubeClient, channel_input: str) -> dict[str, str]:
    channel_id = client.resolve_channel_id(channel_input)
    subscription_id = client.find_subscription_id(channel_id)
    if not subscription_id:
        raise NotFoundError(f"You are not subscribed to channel {channel_id}.")
    client.remove_subscription(subscription_id)
    return {
        "input": channel_input,
        "channel_id": channel_id,
        "subscription_id": subscription_id,
    }
