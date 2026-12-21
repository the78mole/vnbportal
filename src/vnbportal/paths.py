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


def write_private(path: Path, text: str) -> None:
    """Datei nur für den Eigentümer anlegen (0600, Ordner 0700), ohne Moment mit weiteren Rechten."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, 0o600)  # falls die umask strenger/anders war
    os.replace(tmp, path)
