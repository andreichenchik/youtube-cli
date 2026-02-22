from __future__ import annotations

import pytest

from youtube_cli.config import JsonConfigStore, prompt_if_missing


def test_json_config_store_roundtrip(tmp_path) -> None:
    store = JsonConfigStore(tmp_path / "config.json")

    store.set("client_id", "abc")
    assert store.get("client_id") == "abc"

    store.set_many({"client_secret": "def", "token": "ghi"})
    assert store.get("client_secret") == "def"
    assert store.get("token") == "ghi"

    store.remove(["token"])
    assert store.get("token") is None


def test_prompt_if_missing_persists_value(tmp_path) -> None:
    store = JsonConfigStore(tmp_path / "config.json")

    prompted: list[str] = []

    def fake_prompt(prompt: str) -> str:
        prompted.append(prompt)
        return "  value123  "

    value = prompt_if_missing(store, "key", "My Key", prompt_fn=fake_prompt)

    assert value == "value123"
    assert store.get("key") == "value123"
    assert prompted == ["My Key: "]


def test_prompt_if_missing_uses_existing_value(tmp_path) -> None:
    store = JsonConfigStore(tmp_path / "config.json")
    store.set("key", "already")

    value = prompt_if_missing(store, "key", "Ignored")
    assert value == "already"


def test_json_config_store_raises_on_invalid_json(tmp_path) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text("{invalid", encoding="utf-8")
    store = JsonConfigStore(config_path)

    with pytest.raises(ValueError, match="not valid JSON"):
        store.get("client_id")
