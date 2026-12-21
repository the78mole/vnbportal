"""Konfiguration `~/.config/vnbportal/config.yaml` (oder `config.json`).

```yaml
capture:
  dir: ~/Kunden/{vorgang}/portal   # optional, Standard für --capture
vault:
  addr: https://vault.example.org
  namespace: <namespace>
operators:
  estw:
    username: installateur@example.org
    password: vault:secret/netzportale/estw#password
```

Vorrang je Wert: `VNBPORTAL_<NB>_<KEY>` > modulspezifische Alias-Variablen (z. B. `ESTW_EMAIL`)
> Konfigurationsdatei. `vault:`-Verweise werden erst beim Zugriff aufgelöst.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from vnbportal import vault
from vnbportal.exceptions import ConfigError
from vnbportal.paths import config_dir

SECRET_KEYS = ("password", "token", "secret", "kennung")


def default_config_path() -> Path:
    base = config_dir()
    for name in ("config.yaml", "config.yml", "config.json"):
        if (base / name).exists():
            return base / name
    return base / "config.yaml"


def _is_secret_key(key: str) -> bool:
    return any(part in key.lower() for part in SECRET_KEYS)


def _has_plaintext_secret(operators: dict[str, Any]) -> bool:
    for section in operators.values():
        if not isinstance(section, dict):
            continue
        for key, value in section.items():
            if _is_secret_key(key) and isinstance(value, str) and value and not vault.is_reference(value):
                return True
    return False


@dataclass
class Config:
    path: Path | None = None
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | str | None = None) -> Config:
        path = Path(path).expanduser() if path else default_config_path()
        if not path.exists():
            return cls(path=None, data={})
        text = path.read_text()
        try:
            data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
        except (json.JSONDecodeError, yaml.YAMLError) as exc:
            raise ConfigError(f"{path}: ungültiges Format ({exc.__class__.__name__})") from exc
        data = data or {}
        if not isinstance(data, dict):
            raise ConfigError(f"{path}: Wurzel muss ein Objekt sein")

        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            if _has_plaintext_secret(data.get("operators") or {}):
                raise ConfigError(
                    f"{path} enthält Klartext-Passwörter und ist für andere lesbar ({oct(mode)}). "
                    f"Bitte 'chmod 600 {path}' oder vault:-Verweise verwenden."
                )
            print(f"Warnung: {path} hat die Rechte {oct(mode)}, empfohlen ist 0600.", file=sys.stderr)
        return cls(path=path, data=data)

    @property
    def vault_settings(self) -> dict[str, Any]:
        return self.data.get("vault") or {}

    @property
    def capture_dir(self) -> str | None:
        return (self.data.get("capture") or {}).get("dir")

    def operator(self, name: str) -> OperatorConfig:
        section = (self.data.get("operators") or {}).get(name) or {}
        return OperatorConfig(name=name, values=section, vault_settings=self.vault_settings)


@dataclass
class OperatorConfig:
    name: str
    values: dict[str, Any] = field(default_factory=dict)
    vault_settings: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, *aliases: str, default: Any = None) -> Any:
        """Wert für `key`, Umgebung vor Datei, `vault:`-Verweise aufgelöst."""
        env_names = (f"VNBPORTAL_{self.name.upper().replace('-', '_')}_{key.upper()}", *aliases)
        for env_name in env_names:
            if os.environ.get(env_name):
                return os.environ[env_name]
        value = self.values.get(key, default)
        if vault.is_reference(value):
            return vault.read_secret(value, self.vault_settings)
        return value

    def describe(self) -> dict[str, Any]:
        """Für `config show`: Verweise sichtbar, Klartext-Secrets maskiert."""
        out = {}
        for key, value in self.values.items():
            if _is_secret_key(key) and not vault.is_reference(value):
                out[key] = "***"
            else:
                out[key] = value
        return out
