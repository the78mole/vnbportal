"""Ablageorte nach XDG: Konfiguration unter `~/.config/vnbportal/`, Cache unter `~/.cache/vnbportal/<nb>/`."""

from __future__ import annotations

import os
from pathlib import Path

APP = "vnbportal"


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP


def cache_dir(operator: str | None = None) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / APP
    return base / operator if operator else base
