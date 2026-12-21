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
vnbportal -n estw -p E.8 -t -o e8.json       # Template: JSON mit Platzhaltern für alle Felder
vnbportal estw template e.8                  # dasselbe als Unterbefehl
vnbportal estw submit e.8 ESTW-0000 -f e8.json --capture ~/Kunden/{vorgang}/portal   # Dry-Run: prüft die Eingaben
vnbportal plan                               # Vorhaben aller Module (pv, pv-speicher, wallbox, …)
vnbportal -n estw -v pv-speicher             # Checkliste ./vnbportal.json für ein Vorhaben anlegen
vnbportal check [--phase vor-ort]            # offene Punkte und fehlende Angaben
vnbportal -j estw requests                   # JSON statt Text
```

`submit` ist ohne `--senden` immer ein Dry-Run. Mit `--senden` muss die Vorgangsnummer
eingetippt werden, ohne Terminal wird nie gesendet.

### Templates und Recording

Ablauf: **Template holen → ausfüllen (z. B. durch Claude) → `submit` als Dry-Run → Freigabe.**
Das Template enthält je Schritt alle Felder mit Platzhaltern wie
`"<Pflicht: Maximale Scheinleistung (in kVA) (Zahl in kva)>"`, Auswahlwerte, Einheiten,
Datumsformat und Bedingungen (`nur falls …`). Bestätigungshaken stehen nicht darin, die werden
beim Absenden einzeln abgefragt. `submit` prüft gegen dieselbe Feldbeschreibung. Für ESTW
kommt sie live aus der Journey-Konfiguration (wenn eingeloggt), sonst aus dem Cache oder dem
gebündelten Stand (E.8, Fertigmeldung, Zählermeldung).

Gibt es für Netzbetreiber oder Prozess noch kein Modul bzw. Template, gibt der Befehl stattdessen
einen **Recording-Prompt** aus (Exit-Code 3): eine Anleitung für Claude, den Prozess einmal mit
Mitschnitt im Portal durchzuspielen und daraus ein Modul zu bauen. Mit `--recording-prompt`
lässt er sich auch für vorhandene Module erzwingen.

### Vorhaben-Checklisten

`vnbportal <nb> plan <vorhaben>` (Kurzform `vnbportal -n <nb> -v <vorhaben>`) schreibt im
aktuellen Ordner, also in der Projektakte des Kunden, eine `vnbportal.json`. Sie enthält eine
Checkliste in den Phasen *vorbereiten*, *vor Ort*, *Unterlagen*, *Portal* und *Abschluss*
sowie unter `daten` alle benötigten Angaben als Platzhalter, je Wert nur einmal und
portalneutral (Zählernummer, Wechselrichter, Speicher, Bankverbindung, …). Die Portal-Punkte
folgen der Reihenfolge des Netzbetreibers, mit Abhängigkeiten. `plan` ohne Vorhaben listet die
bekannten Vorhaben. `vnbportal check` zeigt, was noch offen ist und welche Angaben fehlen.
Eine vorhandene Datei wird nur mit `--force` überschrieben. Die Datei enthält Kundendaten und
gehört nicht in ein Repo.

### Transport und Login

Jedes Modul gibt `transport` (`http` = direkte Requests, `browser` = Playwright) und
`login_mode` (`http` oder `interactive`) an, `vnbportal operators` zeigt beides. Bei
`interactive` (Bot-Schutz, Captcha, 2FA, z. B. Bayernwerk) öffnet `login` ein sichtbares
Fenster, der Mensch meldet sich an, der Client übernimmt die Sitzung. `--headed` zeigt
Browser-Module sichtbar. Playwright ist optional: `uv tool install 'vnbportal[browser]'`.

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
