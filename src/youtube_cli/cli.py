"""CLI entry-point for youtube-cli."""

from __future__ import annotations

import argparse
from collections.abc import Callable
import os
import pathlib
import sys

from youtube_cli.auth import OAuthTokenManager
from youtube_cli.cache import JsonUploadsPlaylistCache
from youtube_cli.client import YouTubeClient
from youtube_cli.commands import feed, playlists, subscriptions
from youtube_cli.config import ConfigStore, JsonConfigStore, prompt_if_missing
from youtube_cli.errors import YouTubeCLIError

_RESET_KEYS = [
    "client_id",
    "client_secret",
    "access_token",
    "refresh_token",
    "expires_at",
]
_RESET_AUTH_KEYS = ["access_token", "refresh_token", "expires_at"]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="YouTube CLI for subscription feed, playlists and subscriptions management."
    )
    parser.add_argument("--json", action="store_true", help="Print output as JSON.")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print YouTube API requests to stderr.",
    )
    parser.add_argument(
        "--reset-auth",
        action="store_true",
        help="Clear saved OAuth token and run auth again.",
    )
    parser.add_argument(
        "--reset-keys",
        action="store_true",
        help="Clear all saved credentials and re-prompt from scratch.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)
    feed.register(subparsers)
    playlists.register(subparsers)
    subscriptions.register(subparsers)
    return parser


def _bootstrap_client(args: argparse.Namespace, config: ConfigStore) -> YouTubeClient:
    if args.reset_keys:
        config.remove(_RESET_KEYS)
    elif args.reset_auth:
        config.remove(_RESET_AUTH_KEYS)

    _hydrate_credentials_from_env(config)

    if not config.get("client_id"):
        _print_first_time_setup_hint()

    client_id = prompt_if_missing(config, "client_id", "Google OAuth Client ID")
    client_secret = prompt_if_missing(config, "client_secret", "Google OAuth Client Secret")

    token_manager = OAuthTokenManager(
        config=config,
        client_id=client_id,
        client_secret=client_secret,
    )
    cache_path = _cache_path_for_config(config)
    request_logger = _request_logger_for_args(args)
    return YouTubeClient(
        token_manager,
        uploads_cache=JsonUploadsPlaylistCache(cache_path),
        request_logger=request_logger,
    )


def _cache_path_for_config(config: ConfigStore) -> pathlib.Path:
    if isinstance(config, JsonConfigStore):
        return config.path.with_name("cache.json")
    return pathlib.Path.home() / ".config" / "youtube-cli" / "cache.json"


def _request_logger_for_args(
    args: argparse.Namespace,
) -> Callable[[str], None] | None:
    if not args.verbose:
        return None
    return lambda message: print(message, file=sys.stderr)


def _hydrate_credentials_from_env(config: ConfigStore) -> None:
    if not config.get("client_id"):
        env_client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
        if env_client_id:
            config.set("client_id", env_client_id)

    if not config.get("client_secret"):
        env_client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
        if env_client_secret:
            config.set("client_secret", env_client_secret)


def _print_first_time_setup_hint() -> None:
    print(
        "\n"
        "First-time setup\n"
        "================\n"
        "You need Google OAuth credentials with YouTube Data API v3 enabled.\n"
        "\n"
        "1. Open Google Cloud Console\n"
        "2. Enable YouTube Data API v3 in your project\n"
        "3. Create OAuth Client ID credentials (Desktop app)\n"
        "4. Copy Client ID and Client Secret below\n"
    )


def run(argv: list[str] | None = None, *, _config: ConfigStore | None = None) -> int:
    """Execute CLI and return process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    config = _config or JsonConfigStore()
    try:
        client = _bootstrap_client(args, config)
        handler = getattr(args, "_handler", None)
        if handler is None:
            raise RuntimeError("No command handler is registered.")
        return int(handler(args, client))
    except (YouTubeCLIError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


def main(argv: list[str] | None = None, *, _config: ConfigStore | None = None) -> None:
    """Entrypoint used by console script."""
    sys.exit(run(argv, _config=_config))


if __name__ == "__main__":
    main()
