"""Ablage von Screenshots, Zusammenfassungen und Request-Mitschnitten (`--capture DIR`).

Dateiname: `YYYY-MM-DD_HH-mm_<nb>_<prozess>_<NN>[_<schritt>].<ext>`, `NN` fortlaufend je Lauf.
Der Zielordner darf Platzhalter enthalten: `{date}`, `{nb}`, `{process}`, `{vorgang}`.
Ohne `--capture` und ohne `capture.dir` in der Konfiguration wird nichts abgelegt.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

REDACTED = "***"
_SENSITIVE_KEY = re.compile(r"authorization|token|password|passwort|cookie|secret|upload_url|signature", re.I)
_SENSITIVE_VALUE = re.compile(r"X-Amz-(Signature|Credential|Security-Token)=|^Bearer\s", re.I)


def redact(obj: Any) -> Any:
    """Kopie von `obj` ohne Tokens, Cookies, Passwörter und presigned URLs."""
    if isinstance(obj, dict):
        return {k: (REDACTED if _SENSITIVE_KEY.search(str(k)) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str) and _SENSITIVE_VALUE.search(obj):
        return REDACTED
    return obj


def _slug(text: str) -> str:
    return re.sub(r"[^\w.\-]+", "-", text).strip("-")


class Capture:
    def __init__(
        self,
        directory: str | Path,
        *,
        operator: str,
        process: str,
        vorgang: str | None = None,
        now: datetime | None = None,
    ) -> None:
        self.operator = operator
        self.process = process
        self.started = now or datetime.now()
        template = str(directory)
        resolved = template.format(
            date=self.started.strftime("%Y-%m-%d"), nb=operator, process=process, vorgang=vorgang or "ohne-vorgang"
        )
        self.directory = Path(resolved).expanduser()
        self._counter = 0
        self.written: list[Path] = []

    def next_path(self, ext: str, step: str | None = None) -> Path:
        self._counter += 1
        stamp = self.started.strftime("%Y-%m-%d_%H-%M")
        name = f"{stamp}_{self.operator}_{_slug(self.process)}_{self._counter:02d}"
        if step:
            name += f"_{_slug(step)}"
        return self.directory / f"{name}.{ext.lstrip('.')}"

    def write_bytes(self, data: bytes, ext: str, step: str | None = None) -> Path:
        path = self.next_path(ext, step)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.written.append(path)
        return path

    def write_json(self, data: Any, step: str | None = None) -> Path:
        text = json.dumps(redact(data), indent=2, ensure_ascii=False)
        return self.write_bytes(text.encode(), "json", step)
