# vnbportal

[![Tests](https://github.com/the78mole/vnbportal/actions/workflows/test.yml/badge.svg)](https://github.com/the78mole/vnbportal/actions/workflows/test.yml)
[![Release](https://github.com/the78mole/vnbportal/actions/workflows/release.yml/badge.svg)](https://github.com/the78mole/vnbportal/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Renovate](https://img.shields.io/badge/renovate-enabled-brightgreen.svg)](https://renovatebot.com)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

Einheitlicher, **inoffizieller** Client für die Installateurportale von
Verteilnetzbetreibern (Anmeldung, E.2/E.3/E.8, Zählermeldung, Fertigmeldung, …).
Die einzelnen Netzbetreiber kommen als Module (Plugins) dazu. Nicht von den
Netzbetreibern unterstützt oder autorisiert. Nutzung nur mit eigenem, berechtigtem Account.

> **Status:** im Aufbau. Es gibt noch keine Netzbetreiber-Module.

## Idee

```bash
vnbportal estw tasks ESTW-1234
vnbportal estw submit e.8 ESTW-1234 -f e8.yaml --dry-run --capture ~/Kunden/{vorgang}/portal
```

- **Kern:** CLI, Prozessvokabular mit Eingabe-Schema je Prozess, Sicherheitsregeln
  (Dry-Run als Standard, Erklärungen einzeln bestätigen, Absenden nur nach Eingabe der
  Vorgangsnummer), Ablage von Screenshots/PDF/Request-JSON (`--capture`), Konfiguration
  unter `~/.config/vnbportal/config.yaml` mit optionalem Vault/OpenBao für Zugangsdaten.
- **Netzbetreiber-Module** per Entry-Point-Gruppe `vnbportal.operators`: HTTP (z. B. ESTW,
  epilot), Browser (z. B. Bayernwerk), PDF + Mail (Netzbetreiber ohne Portal).

Das Konzept dazu steht in
[estw-client PR #1](https://github.com/the78mole/estw-client/pull/1), Abschnitt 8.
`vnbportal` löst [estw-client](https://github.com/the78mole/estw-client) ab. Der ESTW-Teil
wird als erstes Modul übernommen.

## Entwicklung

```bash
uv sync
uv run pytest
uv run vnbportal operators
```
