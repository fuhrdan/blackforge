from __future__ import annotations

import os
import secrets
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _home() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "blackforge"


class Settings(BaseSettings):
    """All configuration is env-overridable with the BF_ prefix."""

    model_config = SettingsConfigDict(env_prefix="BF_", env_file=".env", extra="ignore")

    home: Path = Field(default_factory=_home)
    host: str = "127.0.0.1"
    port: int = 8787
    api_token: str = ""

    # LLM: "auto" probes ollama then openai-compatible, else falls back to none
    llm_provider: str = "auto"
    ollama_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen2.5-coder:7b"
    openai_base_url: str = ""
    openai_api_key: str = ""
    llm_timeout: int = 120

    sandbox: str = "auto"  # auto | bwrap | docker | job | bare
    max_concurrency: int = 3
    step_timeout: int = 900
    max_output_bytes: int = 262_144
    network_default: bool = False
    max_step_retries: int = 2
    approval_timeout: int = 600

    @property
    def db_path(self) -> Path:
        return self.home / "db.sqlite3"

    @property
    def workspace(self) -> Path:
        return self.home / "workspace"

    @property
    def samples(self) -> Path:
        return self.home / "samples"

    @property
    def logs(self) -> Path:
        return self.home / "logs"

    @property
    def plugin_dir(self) -> Path:
        return self.home / "plugins"

    def ensure(self) -> None:
        for d in (self.home, self.workspace, self.samples, self.logs, self.plugin_dir):
            d.mkdir(parents=True, exist_ok=True)
        token_file = self.home / "token"
        if not self.api_token:
            if token_file.exists():
                self.api_token = token_file.read_text().strip()
            else:
                self.api_token = secrets.token_urlsafe(32)
                token_file.write_text(self.api_token)
                if os.name != "nt":
                    token_file.chmod(0o600)
        if os.name != "nt":
            self.home.chmod(0o700)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure()
    return s


def reset_settings() -> None:
    get_settings.cache_clear()