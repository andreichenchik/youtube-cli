"""Feed command parser and handler."""

from __future__ import annotations

import argparse
import sys
from dataclasses import asdict

from youtube_cli.client import YouTubeClient
from youtube_cli.commands.common import emit_json
from youtube_cli.commands.output import print_feed


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register `feed` command parser."""
    parser = subparsers.add_parser(
        "feed",
        help="Show latest uploaded videos from your subscriptions feed.",
    )
    parser.add_argument("--limit", type=int, default=25, help="Number of videos to show.")
    parser.add_argument("--days", type=int, help="Show videos newer than N days.")
    parser.set_defaults(_handler=handle)


def handle(args: argparse.Namespace, client: YouTubeClient) -> int:
    """Execute feed command."""
    warnings: list[str] = []
    items = client.list_feed_uploads(
        limit=args.limit,
        days=args.days,
        warning_sink=warnings.append,
    )
    if args.json:
        emit_json([asdict(item) for item in items])
    else:
        print_feed(items)
    for message in warnings:
        print(message, file=sys.stderr)
    return 0
