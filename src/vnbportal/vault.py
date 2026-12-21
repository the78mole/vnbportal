"""Secrets aus einem Vault-kompatiblen Store (HashiCorp Vault, OpenBao) lesen, KV v2.

Verweis-Syntax in der Konfiguration: `vault:<mount>/<pfad>#<feld>`, z. B.
`vault:secret/netzportale/estw#password`.

Adresse, Namespace und Token kommen aus `VAULT_ADDR`/`BAO_ADDR`, `VAULT_NAMESPACE`/`BAO_NAMESPACE`,
`VAULT_TOKEN`/`BAO_TOKEN` (Vorrang) oder aus dem Abschnitt `vault:` der Konfiguration (ohne Token).

Bewusst **kein** Rückgriff auf `~/.vault-token`: Dort liegt auf manchen Rechnern ein
weitreichendes Token, das per Verzeichnis (direnv) auf ein eingeschränktes Token umgestellt wird.
Ein stilles Fallback würde diese Einschränkung umgehen.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from vnbportal.exceptions import ConfigError

PREFIX = "vault:"


def is_reference(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def parse_reference(ref: str) -> tuple[str, str, str]:
    """`vault:<mount>/<pfad>#<feld>` → (mount, pfad, feld)."""
    body = ref[len(PREFIX) :]
    location, sep, field = body.partition("#")
    mount, slash, path = location.partition("/")
    if not (sep and field and slash and mount and path):
        raise ConfigError(f"Ungültiger Vault-Verweis {ref!r}, erwartet vault:<mount>/<pfad>#<feld>")
    return mount, path, field


def _env(*names: str) -> str | None:
    for name in names:
        if os.environ.get(name):
            return os.environ[name]
    return None


def read_secret(ref: str, settings: dict[str, Any] | None = None, *, http: httpx.Client | None = None) -> str:
    settings = settings or {}
    mount, path, field = parse_reference(ref)
    addr = _env("VAULT_ADDR", "BAO_ADDR") or settings.get("addr")
    namespace = _env("VAULT_NAMESPACE", "BAO_NAMESPACE") or settings.get("namespace")
    token = _env("VAULT_TOKEN", "BAO_TOKEN")
    if not addr:
        raise ConfigError("Vault-Adresse fehlt (VAULT_ADDR/BAO_ADDR oder vault.addr in der Konfiguration)")
    if not token:
        raise ConfigError("Vault-Token fehlt (VAULT_TOKEN/BAO_TOKEN setzen, z. B. per direnv)")

    headers = {"X-Vault-Token": token}
    if namespace:
        headers["X-Vault-Namespace"] = namespace
    url = f"{addr.rstrip('/')}/v1/{mount}/data/{path}"
    client = http or httpx.Client(timeout=15.0)
    try:
        response = client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise ConfigError(f"Vault nicht erreichbar ({exc.__class__.__name__})") from exc
    finally:
        if http is None:
            client.close()
    if response.status_code != 200:
        # Antworttext nicht ausgeben: könnte Teile des Secrets oder Policies enthalten.
        raise ConfigError(f"Vault-Abruf {mount}/{path} fehlgeschlagen (HTTP {response.status_code})")
    try:
        data = (response.json().get("data") or {}).get("data") or {}
    except (ValueError, AttributeError) as exc:
        raise ConfigError(f"Vault-Antwort für {mount}/{path} ist kein KV-v2-Secret") from exc
    if field not in data:
        raise ConfigError(f"Feld {field!r} fehlt in {mount}/{path}")
    return str(data[field])
