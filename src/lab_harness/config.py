"""Configuration management for Lab Harness."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ENV_PREFIX = "LABHARNESS_"


def _read_env_file(path: Path) -> dict[str, str]:
    """Read ``LABHARNESS_*`` assignments from a ``.env`` file.

    Blank lines, comments and unrelated variables are skipped, and
    ``os.environ`` is not modified. A missing file yields an empty dict.
    """
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        name, value = name.strip(), value.strip()
        if not sep or not name.startswith(ENV_PREFIX):
            continue
        if value[:1] in ("'", '"') and value.find(value[0], 1) > 0:
            value = value[1 : value.find(value[0], 1)]
        elif value.startswith("#"):
            value = ""
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[name] = value
    return values


@dataclass(frozen=True)
class ModelConfig:
    """LLM model configuration."""

    provider: str = "anthropic"
    model: str = "claude-sonnet-4-20250514"
    api_key: str | None = None
    base_url: str | None = None  # For local models (Ollama, vLLM)
    temperature: float = 0.0
    max_tokens: int = 4096


@dataclass(frozen=True)
class Settings:
    """Application settings, loaded from environment and config files."""

    # Model routing
    model: ModelConfig = field(default_factory=ModelConfig)
    fallback_model: str | None = None

    # Data output
    data_dir: Path = field(default_factory=lambda: Path("./data"))

    # MCP server
    server_host: str = "127.0.0.1"
    server_port: int = 8400

    @classmethod
    def load(cls, config_path: Path | None = None) -> Settings:
        """Load settings from models.yaml, ``./.env`` and environment variables.

        Later sources win: config file, then ``.env``, then the environment.
        """
        model_kwargs: dict = {}
        env_file = _read_env_file(Path(".env"))

        def env(name: str) -> str | None:
            return os.getenv(name) or env_file.get(name)

        # Load from config file
        if config_path and config_path.exists():
            with open(config_path, encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            if "model" in raw:
                model_kwargs = raw["model"]

        # .env / environment overrides
        if api_key := env("LABHARNESS_API_KEY"):
            model_kwargs["api_key"] = api_key
        if model := env("LABHARNESS_MODEL"):
            model_kwargs["model"] = model
        if base_url := env("LABHARNESS_BASE_URL"):
            model_kwargs["base_url"] = base_url
        if provider := env("LABHARNESS_PROVIDER"):
            model_kwargs["provider"] = provider

        data_dir = Path(env("LABHARNESS_DATA_DIR") or "./data")

        return cls(
            model=ModelConfig(**model_kwargs) if model_kwargs else ModelConfig(),
            data_dir=data_dir,
        )
