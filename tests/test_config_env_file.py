"""Tests for reading ``LABHARNESS_*`` settings from a ``.env`` file."""

from __future__ import annotations

import argparse
import builtins
import os
from pathlib import Path

import pytest

from lab_harness import cli
from lab_harness.config import ModelConfig, Settings
from lab_harness.llm import router as router_mod


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run in an empty directory without ambient LABHARNESS_* variables."""
    for name in [n for n in os.environ if n.startswith("LABHARNESS_")]:
        monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)


def _write_env(text: str) -> None:
    Path(".env").write_text(text, encoding="utf-8")


def test_env_file_populates_settings_without_touching_environ():
    _write_env(
        "LABHARNESS_PROVIDER=ollama\n"
        "LABHARNESS_MODEL=qwen3:32b\n"
        "LABHARNESS_BASE_URL=http://localhost:11434\n"
        "LABHARNESS_DATA_DIR=./lab-output\n"
    )
    s = Settings.load()
    assert (s.model.provider, s.model.model) == ("ollama", "qwen3:32b")
    assert s.model.base_url == "http://localhost:11434"
    assert s.data_dir == Path("./lab-output")
    assert "LABHARNESS_MODEL" not in os.environ


def test_precedence_config_file_then_env_file_then_environment(monkeypatch):
    Path("models.yaml").write_text(
        "model:\n  provider: from-yaml\n  model: from-yaml\n  base_url: from-yaml\n", encoding="utf-8"
    )
    _write_env("LABHARNESS_PROVIDER=from-dotenv\nLABHARNESS_MODEL=from-dotenv\n")
    monkeypatch.setenv("LABHARNESS_MODEL", "from-environ")
    s = Settings.load(Path("models.yaml"))
    assert (s.model.base_url, s.model.provider, s.model.model) == ("from-yaml", "from-dotenv", "from-environ")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("LABHARNESS_MODEL=gpt-4o", "gpt-4o"),
        ("export LABHARNESS_MODEL = gpt-4o  # fast", "gpt-4o"),
        ("LABHARNESS_MODEL='my model #1' # quoted", "my model #1"),
        ('LABHARNESS_MODEL="gpt-4o"', "gpt-4o"),
        ("LABHARNESS_MODEL=a=b#c", "a=b#c"),
        ("\ufeffLABHARNESS_MODEL=gpt-4o", "gpt-4o"),
        ("# LABHARNESS_MODEL=gpt-4o", ModelConfig().model),
        ("LABHARNESS_MODEL=", ModelConfig().model),
        ("LABHARNESS_MODEL= # unset", ModelConfig().model),
        ("LABHARNESS_MODEL", ModelConfig().model),
        ("OTHER_MODEL=gpt-4o", ModelConfig().model),
    ],
)
def test_env_file_line_syntax(line, expected):
    _write_env(f"\n{line}\n" if not line.startswith("\ufeff") else line)
    assert Settings.load().model.model == expected


def test_env_file_in_a_legacy_code_page_does_not_crash():
    Path(".env").write_bytes("# démo\nLABHARNESS_MODEL=gpt-4o\n".encode("cp1252"))
    assert Settings.load().model.model == "gpt-4o"


def test_setup_wizard_connection_test_uses_the_saved_answers(monkeypatch):
    """The wizard must test, and later commands must load, what it just wrote."""
    seen = {}

    class FakeRouter:
        def __init__(self, config):
            seen["config"] = config

        def complete(self, messages):
            return {"choices": [{"message": {"content": "hello"}}]}

    answers = iter(["2", "not-a-real-key"])
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(answers))
    monkeypatch.setattr(router_mod, "LLMRouter", FakeRouter)
    cli.cmd_setup(argparse.Namespace(), Settings())

    assert seen["config"] == ModelConfig(provider="openai", model="gpt-4o", api_key="not-a-real-key")
    assert Settings.load().model == seen["config"]
