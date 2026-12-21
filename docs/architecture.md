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

## Templates und Recording-Prompt

`vnbportal <nb> template <prozess> [-o datei.json]` bzw. die Kurzform
`vnbportal -n <nb> -p <prozess> -t` (Prozess ohne Rücksicht auf Groß-/Kleinschreibung, `E8` =
`e.8`) gibt ein JSON mit Platzhaltern für alle Felder aus:

```json
{
  "_meta": {"nb": "estw", "prozess": "e.8", "quelle": "gebündeltes Schema", "revision": 15,
            "bestaetigungen": ["Einwilligung - Einhaltung Vorgaben VDE", "…"]},
  "vorgang": "<Pflicht: Vorgangsnummer, z. B. ESTW-1234>",
  "<Schritt>": {
    "<Feld-Key>": "<Pflicht: Beschriftung (Zahl in kva)>",
    "<Feld-Key>": "<bedingt Pflicht: Beschriftung (Text; nur falls Art des NA-Schutzes = Zentraler NA-Schutz)>",
    "<Upload-Feld>": ["<optional: Beschriftung (Dateipfad)>"]
  }
}
```

- Präfixe: `Pflicht`, `bedingt Pflicht` (nur wenn der Schritt/Block angezeigt wird),
  `optional`. Vorbefüllte, schreibgeschützte Felder fehlen; änderbare vorbefüllte Felder sind
  `optional`.
- Bestätigungshaken sind keine Felder (nur unter `_meta.bestaetigungen` aufgezählt).
- `submit -f` prüft gegen dieselbe Feldbeschreibung: unbekannte Schritte/Felder, offene
  Pflicht-Platzhalter, Auswahlwerte, Datum `JJJJ-MM-TT`, Zahlen.
- Fehlt Modul oder Template, kommt auf stdout ein **Recording-Prompt** (`vnbportal/recording.py`)
  und Exit-Code 3. `--recording-prompt` erzwingt ihn.

Der Recording-Prompt ist für Claude geschrieben: Aufnahme im **echten Chrome des Menschen über
Claude in Chrome** (nicht der eingebaute Browser der Desktop-App), Login/Captcha macht der
Mensch, Mitschnitt per Fetch/XHR-Hook bzw. `read_network_requests`, Screenshots je Seite nach
dem Namensschema, nie absenden ohne Freigabe, Mitschnitte nur lokal und geschwärzt. Ergebnis:
Modul, Feldbeschreibung, Template, Doku, anonymisierte Tests.

## Vorhaben-Checklisten (`plan`, `check`)

Ein **Vorhaben** liegt eine Ebene über den Prozessen: „PV mit Speicher bei ESTW“ heißt
Anmeldung → Netzanschluss → E.2 → E.3 → Zählermeldung → E.8, dazu Fotos, Messwerte,
Datenblätter und Kundendaten.

- `vnbportal/vorhaben/bausteine.yaml` (Kern, netzbetreiber-neutral): **Datengruppen** (`kunde`,
  `bank`, `zaehler`, `pv`, `wechselrichter`, `speicher`, `na_schutz`, `verbraucher`, …) mit
  Feldern (Label, Typ, Einheit, Auswahl, Pflicht) und **Punkte** (Phase, Text, gelieferte
  Felder). Jede Gruppe bringt ihre Punkte mit (z. B. `zaehler` → Foto Zählerschrank, Zählerstand).
- `operators/<nb>/vorhaben.yaml` (Modul): je Vorhaben Titel, Datengruppen, zusätzliche Punkte,
  Portal-Prozesse mit `nach` (Voraussetzung), `wann` und `optional`, Hinweise. Das Modul gibt
  sie über `Operator.vorhaben()` heraus; `vnbportal.plan.load_vorhaben` prüft beim Laden, dass
  alle Gruppen, Punkte und Prozesse existieren.
- `plan` schreibt `vnbportal.json` (`_meta`, `vorgang`, `hinweise`, `checkliste`, `daten`).
  Platzhalter haben dasselbe Format wie in den Templates (`<Pflicht: … (…)>`). `check` wertet aus:
  offene Punkte je Phase, fehlende Angaben je Punkt, Prozesse, die noch auf andere warten,
  fehlende Pflichtangaben.
- Nächster Schritt: `submit` liest die Angaben aus `daten` und bildet sie über ein Mapping im
  Modul auf die Felder der Journey ab, damit vor Ort Erfasstes nicht noch einmal je Formular
  eingetragen werden muss.

## Transport und Login je Modul

| Einstellung | Werte | Bedeutung |
|---|---|---|
| `transport` | `http` | direkte HTTP-Requests (z. B. ESTW/epilot) |
| | `browser` | Playwright, headless oder mit `--headed` sichtbar; Extra `vnbportal[browser]` |
| `login_mode` | `http` | Login ohne Browser (API, Formular, Cognito) |
| | `interactive` | grafische Anmeldung durch den Menschen (Bot-Schutz wie Cloudflare, Captcha, 2FA) |

Bei `login_mode = "interactive"` öffnet `vnbportal <nb> login` immer ein **sichtbares**
Playwright-Fenster (`vnbportal.browser.interactive_login`). Der Mensch meldet sich an, der
Client speichert Cookies/Storage unter `~/.cache/vnbportal/<nb>/session.json` (0600) und nutzt
die Sitzung danach (`open_session`, headless oder `--headed`). Bot-Schutz wird nie automatisch
gelöst. Claude in Chrome ist nur für die Arbeit von Claude selbst im Portal und für Aufnahmen
gedacht, nicht für den Client.
