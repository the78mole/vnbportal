# Architektur von `vnbportal`

> Name: `vnbportal` (entschieden 21.12.2026), auch für Config-Pfad, Cache und
> Umgebungsvariablen.

Ein Client für alle Netzbetreiber, die einzelnen Netzbetreiber als Module:
`vnbportal estw submit e.8 ESTW-0000 -f data.yaml` (oder `-d '<json>'`).

- **Kern `vnbportal`:** CLI, Prozessvokabular und je Prozess ein JSON-Schema nach den
  Vordrucken der VDE-AR-N 4105 (E.1–E.8) sowie für Zählermeldung, Fertigmeldung und
  Leistung am Netzanschluss. Dazu kommen alle Sicherheitsregeln (Dry-Run,
  Haken einzeln bestätigen, Vorgangsnummer eintippen, kein Retry) und die Ablage im
  Kundenordner (`YYYY-MM-DD_HH-mm_<nb>_<prozess>_<NN>_…`, bei Browser-Modulen Screenshots,
  bei HTTP-Modulen Zusammenfassungs-PDF + Request-JSON).
- **Netzbetreiber als Plugins** per Python-Entry-Points (Gruppe `vnbportal.operators`). Ein
  installiertes Modul meldet z. B. `estw` an. Schnittstelle: `login()`,
  `requests()`, `show(vorgang)`, `tasks(vorgang)`, `documents()`, `schema(prozess)`,
  `submit(prozess, vorgang, daten, dry_run, capture, confirm)` (Klasse
  `vnbportal.plugins.Operator`; nicht unterstützte Befehle melden `NotSupportedError`).
  Das ESTW-Modul ist eingebaut (`vnbportal.operators.estw`).
- **Modularten:** HTTP (ESTW/epilot), Browser (Bayernwerk mAP, Salesforce hinter Cloudflare,
  Playwright) und **PDF + Mail** für Netzbetreiber ohne Portal (z. B. SÜC): Vordruck ausfüllen,
  Mail als Entwurf/Compose-Fenster öffnen, nie automatisch senden.
- **Netzbetreiber-Ermittlung** über `vnbdigital-client` (Adresse → Netzbetreiber → Modul), so
  dass `-n` optional wird.
- Laufen weitere Netzbetreiber auf epilot, lohnt ein gemeinsames `epilot`-Basismodul. Ein
  solcher Netzbetreiber ist dann fast nur Konfiguration (Org-ID, Cognito-Pool,
  Journey-Zuordnung).

Für die Module gilt: Die Journey-Logik (z. B. `operators/estw/journeys/`) bleiben frei von
CLI-Code und Ein-/Ausgabe. Eingabe ist ein Dict, das gegen ein JSON-Schema geprüft wird, YAML
ist nur eine Eingabeform. Bestätigung und Ablage sind austauschbar. Reihenfolge: erst ESTW-Fertigmeldung/E8 im Dry-Run, dann Bayernwerk als zweites, sehr
anderes Modul (Browser), um die Schnittstelle zu prüfen.

## Ablage als Option (Screenshots, PDF, Request-JSON)

Die Ablage ist eine Kern-Funktion von `vnbportal`, kein Teil der Module. Eingeschaltet wird sie
per Option, mit Zielordner:

```
vnbportal -n estw -p e.8 -f e8.yaml --capture ~/…/projects/<Projekt>/korrespondenz
```

(oder dauerhaft über `capture.dir` in der Konfiguration, siehe unten, mit Platzhaltern wie
`{date}`, `{nb}`, `{process}`, `{vorgang}`, z. B. `~/Kunden/{vorgang}/portal`). Ohne Option
und ohne `capture.dir` wird nichts abgelegt. Jedes Modul übergibt dem
Kern nur „Artefakte“ (`screenshot(png)`, `summary(pdf)`, `request(json)`, `response(json)`).
Den Dateinamen vergibt der Kern einheitlich:
`YYYY-MM-DD_HH-mm_<nb>_<prozess>_<NN>[_<schritt>].<ext>`, `NN` fortlaufend je Lauf. So
bekommen Browser-Module (Bayernwerk) die Screenshots je Seite und HTTP-Module (ESTW) Zusammenfassung
und Request, über denselben Schalter. Tokens, Cookies und presigned URLs filtert der Kern vor dem
Schreiben heraus.

## Konfiguration und Zugangsdaten

Datei: `~/.config/vnbportal/config.yaml` (XDG, `$XDG_CONFIG_HOME` beachten). JSON wird
ebenfalls gelesen (`config.json`). YAML ist der Standard, weil Kommentare möglich sind.

```yaml
capture:
  dir: null              # Standard-Zielordner für --capture, null = aus
vault:                   # optional, Vault-API (HashiCorp Vault oder OpenBao)
  addr: https://vault.example.org
  namespace: <namespace>
operators:
  estw:
    username: installateur@example.org
    password: vault:secret/netzportale/estw#password    # Verweis statt Klartext
  bayernwerk:
    username: installateur@example.org
    password: vault:secret/netzportale/bayernwerk#password
```

Regeln:
- Ein Wert `vault:<mount>/<pfad>#<feld>` wird beim Bedarf über die Vault-HTTP-API gelesen
  (KV v2, schlanker HTTP-Aufruf mit `httpx`, kein `hvac`; funktioniert mit HashiCorp Vault
  und OpenBao). `VAULT_ADDR`/`BAO_ADDR` und `VAULT_NAMESPACE`/`BAO_NAMESPACE` haben Vorrang vor
  der Datei. Das Token kommt **nur** aus `VAULT_TOKEN`/`BAO_TOKEN` (z. B. per direnv), bewusst
  nicht aus `~/.vault-token`, damit ein dort liegendes, weiter reichendes Token nicht still
  benutzt wird.
- Der Client prüft die Dateirechte. Ist die Datei nicht `0600`, gibt er eine Warnung aus. Enthält
  sie dann Klartext-Passwörter, verweigert er den Start.
- Umgebungsvariablen je Netzbetreiber (`VNBPORTAL_ESTW_PASSWORD`, …) überschreiben alles, für CI
  und Einmal-Aufrufe. Die heutigen `ESTW_EMAIL`/`ESTW_PASSWORD` bleiben im estw-Modul als
  Alias erhalten.
- Gecachte Tokens und Sitzungen liegen getrennt von der Konfiguration unter
  `~/.cache/vnbportal/<nb>/` (`0600`). In den Vault wird nichts zurückgeschrieben.
- Secrets erscheinen nie in Ausgaben, Logs oder Ablage-Artefakten. `vnbportal config show`
  zeigt Verweise und `***`.

Umgesetzt: `vnbportal/config.py`, `vault.py`, `capture.py`, `plugins.py`, `cli.py`.
