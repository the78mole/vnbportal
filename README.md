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

> **Status:** im Aufbau. Eingebaut ist das Modul `estw` (ESTW Erlangen) mit den lesenden
> Befehlen. Einreichen (`submit`) ist als Befehl vorhanden, aber noch für keinen
> Netzbetreiber umgesetzt.

`vnbportal` löst [estw-client](https://github.com/the78mole/estw-client) ab. Dessen Code
steckt jetzt in `vnbportal.operators.estw`.

## Installation

```bash
uv tool install git+https://github.com/the78mole/vnbportal
```

## Benutzung

```bash
vnbportal operators                          # installierte Netzbetreiber-Module
vnbportal config show                        # Konfiguration (Secrets maskiert)
vnbportal estw login
vnbportal estw requests [-s]
vnbportal estw show ESTW-0000 [-w]
vnbportal estw tasks [ESTW-0000]             # offene Aufgaben
vnbportal estw documents
vnbportal estw submit e.8 ESTW-0000 -f e8.yaml --capture ~/Kunden/{vorgang}/portal   # Dry-Run
vnbportal -j estw requests                   # JSON statt Text
```

`submit` ist ohne `--senden` immer ein Dry-Run. Mit `--senden` muss die Vorgangsnummer
eingetippt werden, ohne Terminal wird nie gesendet.

## Konfiguration

`~/.config/vnbportal/config.yaml` (beachtet `XDG_CONFIG_HOME`, `config.json` geht auch):

```yaml
capture:
  dir: ~/Kunden/{vorgang}/portal          # optional, Standard für --capture
vault:                                    # optional: HashiCorp Vault / OpenBao (KV v2)
  addr: https://vault.example.org
  namespace: <namespace>
operators:
  estw:
    username: installateur@example.org
    password: vault:secret/netzportale/estw#password
```

- Umgebungsvariablen haben Vorrang: `VNBPORTAL_<NB>_<KEY>` (z. B. `VNBPORTAL_ESTW_PASSWORD`),
  für ESTW auch `ESTW_EMAIL`/`ESTW_PASSWORD`.
- Das Vault-Token kommt nur aus `VAULT_TOKEN`/`BAO_TOKEN`.
- Ist die Datei nicht `0600`, gibt es eine Warnung; mit Klartext-Passwörtern startet der Client
  dann nicht.
- Tokens liegen unter `~/.cache/vnbportal/<nb>/`.

## Aufbau

- **Kern:** CLI, Plugin-Schnittstelle (`vnbportal.plugins.Operator`), Konfiguration/Vault,
  Ablage (`--capture`), Bestätigung. Siehe [docs/architecture.md](docs/architecture.md).
- **Netzbetreiber-Module** über die Entry-Point-Gruppe `vnbportal.operators`. Eingebaut:
  `estw` ([Konzept HTTP-Journeys](docs/operators/estw/http-journeys.md),
  [Feldliste Anmeldung](docs/operators/estw/journey-eza-vba.md)).
- **Skill** für Claude/Copilot: [skills/vnbportal/](skills/vnbportal/SKILL.md), mit einer
  Detail-Datei je Netzbetreiber (Portal-Mechanik, Abläufe, Fallen).

## Entwicklung

```bash
uv sync
uv run pytest
uv run vnbportal operators
```
