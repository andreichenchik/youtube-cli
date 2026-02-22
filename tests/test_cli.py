from __future__ import annotations

import io
from argparse import Namespace

import pytest

from youtube_cli.cli import run
from youtube_cli.commands import feed as feed_command
from youtube_cli.commands import playlists as playlists_command
from youtube_cli.commands.common import collect_values, read_lines, run_batch
from youtube_cli.config import JsonConfigStore
from youtube_cli.models import FeedVideo


def test_read_lines_from_file_ignores_comments_and_blanks(tmp_path) -> None:
    path = tmp_path / "items.txt"
    path.write_text(
        "\n# comment\nhttps://youtu.be/dQw4w9WgXcQ\n\n  # another\nvideo2\n",
        encoding="utf-8",
    )

    items = read_lines(str(path))

    assert items == ["https://youtu.be/dQw4w9WgXcQ", "video2"]


def test_read_lines_from_stdin(monkeypatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("a\n\n#b\nc\n"))

    items = read_lines("-")

    assert items == ["a", "c"]


def test_read_lines_raises_value_error_when_file_is_unreadable(tmp_path) -> None:
    path = tmp_path / "missing.txt"
    with pytest.raises(ValueError, match="Cannot read input file"):
        read_lines(str(path))


def test_collect_values_combines_and_deduplicates(tmp_path) -> None:
    path = tmp_path / "items.txt"
    path.write_text("v2\nv1\n", encoding="utf-8")

    values = collect_values(single="v1", file_path=str(path), required_name="video")

    assert values == ["v1", "v2"]


def test_collect_values_raises_when_empty() -> None:
    with pytest.raises(ValueError):
        collect_values(single=None, file_path=None, required_name="video")


def test_run_batch_collects_failures() -> None:
    def action(value: str) -> dict[str, str]:
        if value == "bad":
            raise ValueError("boom")
        return {"input": value, "result": "ok"}

    result = run_batch(["good", "bad"], "test", action)

    assert result.ok == [{"input": "good", "result": "ok"}]
    assert len(result.failed) == 1
    assert result.failed[0].input == "bad"
    assert result.failed[0].error == "boom"


def test_feed_handle_writes_non_fatal_warnings_to_stderr(monkeypatch, capsys) -> None:
    class FakeClient:
        def list_feed_uploads(self, *, limit: int, days: int | None, warning_sink=None):
            if warning_sink is not None:
                warning_sink("Warning: skipped uploads playlist UU404 (channel UC1): 404: missing")
            return [
                FeedVideo(
                    video_id="video1",
                    title="Video One",
                    channel_title="Channel A",
                    published_at="2026-01-01T10:00:00Z",
                )
            ]

    monkeypatch.setattr(feed_command, "print_feed", lambda items: print(f"rows={len(items)}"))
    args = Namespace(limit=10, days=None, json=False)

    exit_code = feed_command.handle(args, FakeClient())

    output = capsys.readouterr()
    assert exit_code == 0
    assert output.out.strip() == "rows=1"
    assert "UU404" in output.err


def test_playlists_remove_item_uses_playlist_scoped_delete(capsys) -> None:
    class FakeClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str]] = []

        def resolve_playlist_id(self, value: str) -> str:
            assert value == "Queue"
            return "PLtarget"

        def remove_playlist_item_from_playlist(self, playlist_id: str, playlist_item_id: str) -> None:
            self.calls.append((playlist_id, playlist_item_id))

    args = Namespace(
        playlists_command="remove",
        playlist="Queue",
        playlist_item_id="item123",
        playlist_item_ids_file=None,
        video=None,
        videos_file=None,
        json=False,
    )
    client = FakeClient()

    exit_code = playlists_command.handle(args, client)

    output = capsys.readouterr()
    assert exit_code == 0
    assert client.calls == [("PLtarget", "item123")]
    assert "Removed playlist item: item123" in output.out


def test_run_returns_error_for_invalid_config_json(tmp_path, capsys) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text("{invalid", encoding="utf-8")

    exit_code = run(["feed"], _config=JsonConfigStore(config_path))

    output = capsys.readouterr()
    assert exit_code == 1
    assert "not valid JSON" in output.err
