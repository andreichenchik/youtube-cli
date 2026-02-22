"""Shared command helpers for input collection and batch execution."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from dataclasses import dataclass
from typing import Any, Callable

from youtube_cli.errors import YouTubeCLIError


@dataclass(frozen=True)
class BatchFailure:
    """One failed batch input."""

    input: str
    error: str


@dataclass(frozen=True)
class BatchResult:
    """Batch execution result."""

    action: str
    ok: list[dict[str, Any]]
    failed: list[BatchFailure]


def emit_json(value: object) -> None:
    """Print value as formatted JSON."""
    print(json.dumps(value, indent=2, ensure_ascii=False))


def read_lines(source: str) -> list[str]:
    """Read non-empty lines from file or stdin, skipping comments."""
    if source == "-":
        content = sys.stdin.read()
    else:
        try:
            content = pathlib.Path(source).read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"Cannot read input file '{source}': {exc.strerror or str(exc)}") from exc

    values: list[str] = []
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        values.append(line)
    return values


def collect_values(*, single: str | None, file_path: str | None, required_name: str) -> list[str]:
    """Collect unique values from inline arg plus file/stdin."""
    values: list[str] = []
    if single:
        values.append(single.strip())
    if file_path:
        values.extend(read_lines(file_path))

    values = [value for value in values if value]
    if not values:
        raise ValueError(
            f"{required_name} is required. Pass inline value or use --file <path> (or - for stdin)."
        )

    # Keep first occurrence order while dropping accidental duplicates.
    unique: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return unique


def run_batch(
    inputs: list[str],
    action_name: str,
    action: Callable[[str], dict[str, Any]],
) -> BatchResult:
    """Run action for each input, collecting successes and failures."""
    ok: list[dict[str, Any]] = []
    failed: list[BatchFailure] = []

    for value in inputs:
        try:
            result = action(value)
        except (YouTubeCLIError, RuntimeError, ValueError) as exc:
            failed.append(BatchFailure(input=value, error=str(exc)))
            continue
        ok.append(result)

    return BatchResult(action=action_name, ok=ok, failed=failed)


def emit_batch(args: argparse.Namespace, result: BatchResult) -> int:
    """Render batch result and return process exit code."""
    if args.json:
        emit_json(
            {
                "action": result.action,
                "ok": result.ok,
                "failed": [
                    {"input": item.input, "error": item.error}
                    for item in result.failed
                ],
            }
        )
    else:
        print(f"{result.action}: {len(result.ok)} ok, {len(result.failed)} failed")
        for item in result.ok:
            rendered = ", ".join(f"{key}={value}" for key, value in item.items())
            print(f"[ok] {rendered}")
        for item in result.failed:
            print(f"[failed] input={item.input}, error={item.error}")

    return 1 if result.failed else 0
