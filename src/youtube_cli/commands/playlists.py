"""Playlist command parser and handler."""

from __future__ import annotations

import argparse
from dataclasses import asdict

from youtube_cli.client import YouTubeClient
from youtube_cli.commands.common import collect_values, emit_batch, emit_json, run_batch
from youtube_cli.commands.output import print_playlist_items, print_playlists


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register `playlists` command parser."""
    parser = subparsers.add_parser("playlists", help="Manage your playlists.")
    nested = parser.add_subparsers(dest="playlists_command", required=True)

    list_cmd = nested.add_parser("list", help="List your playlists.")
    list_cmd.add_argument("--limit", type=int, default=50, help="Number of playlists to show.")

    find_cmd = nested.add_parser("find", help="Find playlists by title substring.")
    find_cmd.add_argument("query", help="Case-insensitive title query")
    find_cmd.add_argument("--limit", type=int, default=200, help="Number of playlists to scan.")

    create_cmd = nested.add_parser("create", help="Create a playlist.")
    create_cmd.add_argument("title", help="Playlist title")
    create_cmd.add_argument("--description", default="", help="Playlist description")
    create_cmd.add_argument(
        "--privacy",
        choices=["private", "public", "unlisted"],
        default="private",
        help="Playlist privacy",
    )

    update_cmd = nested.add_parser("update", help="Update a playlist.")
    update_cmd.add_argument("playlist", help="Playlist ID or title")
    update_cmd.add_argument("--title", help="New playlist title")
    update_cmd.add_argument("--description", help="New playlist description")
    update_cmd.add_argument(
        "--privacy",
        choices=["private", "public", "unlisted"],
        help="New playlist privacy",
    )

    delete_cmd = nested.add_parser("delete", help="Delete a playlist.")
    delete_cmd.add_argument("playlist", help="Playlist ID or title")

    videos_cmd = nested.add_parser("videos", help="List videos in a playlist.")
    videos_cmd.add_argument("playlist", help="Playlist ID or title")
    videos_cmd.add_argument("--limit", type=int, default=50, help="Number of videos to show.")

    add_cmd = nested.add_parser("add", help="Add a video to a playlist.")
    add_cmd.add_argument("playlist", help="Playlist ID or title")
    add_cmd.add_argument("video", nargs="?", help="Video ID or YouTube URL")
    add_cmd.add_argument(
        "--file",
        dest="videos_file",
        help="Path to file with video IDs/URLs (one per line, or '-' for stdin)",
    )

    remove_cmd = nested.add_parser("remove", help="Remove a video/item from a playlist.")
    remove_cmd.add_argument("playlist", help="Playlist ID or title")
    remove_group = remove_cmd.add_mutually_exclusive_group(required=True)
    remove_group.add_argument("--item", dest="playlist_item_id", help="Playlist item ID")
    remove_group.add_argument("--video", help="Video ID or YouTube URL")
    remove_group.add_argument(
        "--item-file",
        dest="playlist_item_ids_file",
        help="Path to file with playlist item IDs (one per line, or '-' for stdin)",
    )
    remove_group.add_argument(
        "--video-file",
        dest="videos_file",
        help="Path to file with video IDs/URLs (one per line, or '-' for stdin)",
    )

    parser.set_defaults(_handler=handle)


def handle(args: argparse.Namespace, client: YouTubeClient) -> int:
    """Execute playlists command."""
    command = args.playlists_command
    if command == "list":
        return _handle_list(args, client)
    if command == "find":
        return _handle_find(args, client)
    if command == "create":
        return _handle_create(args, client)
    if command == "update":
        return _handle_update(args, client)
    if command == "delete":
        return _handle_delete(args, client)
    if command == "videos":
        return _handle_videos(args, client)
    if command == "add":
        return _handle_add(args, client)
    return _handle_remove(args, client)


def _handle_list(args: argparse.Namespace, client: YouTubeClient) -> int:
    items = client.list_playlists(limit=args.limit)
    if args.json:
        emit_json([asdict(item) for item in items])
    else:
        print_playlists(items)
    return 0


def _handle_find(args: argparse.Namespace, client: YouTubeClient) -> int:
    items = client.find_playlists(args.query, limit=args.limit)
    if args.json:
        emit_json([asdict(item) for item in items])
    else:
        print_playlists(items)
    return 0


def _handle_create(args: argparse.Namespace, client: YouTubeClient) -> int:
    playlist = client.create_playlist(
        args.title,
        description=args.description,
        privacy=args.privacy,
    )
    if args.json:
        emit_json(asdict(playlist))
    else:
        print("Playlist created!")
        print(f"ID: {playlist.playlist_id}")
        print(f"Title: {playlist.title}")
        print(f"Privacy: {playlist.privacy}")
    return 0


def _handle_update(args: argparse.Namespace, client: YouTubeClient) -> int:
    if args.title is None and args.description is None and args.privacy is None:
        raise ValueError("Nothing to update. Pass at least one of: --title, --description, --privacy.")

    playlist_id = client.resolve_playlist_id(args.playlist)
    playlist = client.update_playlist(
        playlist_id,
        title=args.title,
        description=args.description,
        privacy=args.privacy,
    )
    if args.json:
        emit_json(asdict(playlist))
    else:
        print("Playlist updated!")
        print(f"ID: {playlist.playlist_id}")
        print(f"Title: {playlist.title}")
        print(f"Privacy: {playlist.privacy}")
    return 0


def _handle_delete(args: argparse.Namespace, client: YouTubeClient) -> int:
    playlist_id = client.resolve_playlist_id(args.playlist)
    client.delete_playlist(playlist_id)
    if args.json:
        emit_json({"deleted": True, "playlist_id": playlist_id})
    else:
        print(f"Playlist deleted: {playlist_id}")
    return 0


def _handle_videos(args: argparse.Namespace, client: YouTubeClient) -> int:
    playlist_id = client.resolve_playlist_id(args.playlist)
    items = client.list_playlist_items(playlist_id, limit=args.limit)
    if args.json:
        emit_json({"playlist_id": playlist_id, "items": [asdict(item) for item in items]})
    else:
        print(f"Playlist ID: {playlist_id}")
        print_playlist_items(items)
    return 0


def _handle_add(args: argparse.Namespace, client: YouTubeClient) -> int:
    playlist_id = client.resolve_playlist_id(args.playlist)
    videos = collect_values(
        single=args.video,
        file_path=args.videos_file,
        required_name="video",
    )

    if len(videos) == 1 and not args.videos_file:
        playlist_item_id = client.add_video_to_playlist(playlist_id, videos[0])
        if args.json:
            emit_json({"playlist_id": playlist_id, "playlist_item_id": playlist_item_id})
        else:
            print("Video added to playlist!")
            print(f"Playlist ID: {playlist_id}")
            print(f"Playlist item ID: {playlist_item_id}")
        return 0

    result = run_batch(
        videos,
        f"playlists.add ({playlist_id})",
        lambda video: {
            "input": video,
            "playlist_id": playlist_id,
            "playlist_item_id": client.add_video_to_playlist(playlist_id, video),
        },
    )
    return emit_batch(args, result)


def _handle_remove(args: argparse.Namespace, client: YouTubeClient) -> int:
    playlist_id = client.resolve_playlist_id(args.playlist)

    if args.playlist_item_id or args.playlist_item_ids_file:
        item_ids = collect_values(
            single=args.playlist_item_id,
            file_path=args.playlist_item_ids_file,
            required_name="playlist item id",
        )

        if len(item_ids) == 1 and not args.playlist_item_ids_file:
            playlist_item_id = item_ids[0]
            client.remove_playlist_item_from_playlist(playlist_id, playlist_item_id)
            if args.json:
                emit_json(
                    {
                        "removed": True,
                        "playlist_id": playlist_id,
                        "playlist_item_id": playlist_item_id,
                    }
                )
            else:
                print(f"Playlist ID: {playlist_id}")
                print(f"Removed playlist item: {playlist_item_id}")
            return 0

        result = run_batch(
            item_ids,
            f"playlists.remove-item ({playlist_id})",
            lambda item_id: _remove_item(client, playlist_id, item_id),
        )
        return emit_batch(args, result)

    videos = collect_values(single=args.video, file_path=args.videos_file, required_name="video")

    if len(videos) == 1 and not args.videos_file:
        playlist_item_id = client.remove_video_from_playlist(playlist_id, videos[0])
        if args.json:
            emit_json(
                {
                    "removed": True,
                    "playlist_id": playlist_id,
                    "playlist_item_id": playlist_item_id,
                }
            )
        else:
            print(f"Playlist ID: {playlist_id}")
            print(f"Removed playlist item: {playlist_item_id}")
        return 0

    result = run_batch(
        videos,
        f"playlists.remove-video ({playlist_id})",
        lambda video: {
            "input": video,
            "playlist_id": playlist_id,
            "playlist_item_id": client.remove_video_from_playlist(playlist_id, video),
        },
    )
    return emit_batch(args, result)


def _remove_item(client: YouTubeClient, playlist_id: str, item_id: str) -> dict[str, str]:
    client.remove_playlist_item_from_playlist(playlist_id, item_id)
    return {
        "input": item_id,
        "playlist_id": playlist_id,
        "playlist_item_id": item_id,
    }
