# ESTW – Installateurportal (epilot)

Detail-Datei zum Skill `vnbportal`. Modul-Kürzel: `estw`.

| Portal | URL |
|--------|-----|
| Installateurportal | <https://installateurportal2-erlangen.ecp.epilot.io/> |
| Kundenportal (Anlagenbetreiber) | <https://kundenportal-erlangen.ecp.epilot.io/> |

Vorgangsnummern: `ESTW-<laufende Nummer>`. Technik und Endpunkte:
[docs/operators/estw/http-journeys.md](../../docs/operators/estw/http-journeys.md),
Feldliste der Anmeldung: [journey-eza-vba.md](../../docs/operators/estw/journey-eza-vba.md).

## CLI

```bash
vnbportal estw login                    # Cognito-Login per HTTP, kein Browser
vnbportal estw requests                 # alle Vorgänge mit Aufgaben-Checkliste
vnbportal estw show ESTW-0000 -w        # Workflow mit Schritten und Zuständigkeit
vnbportal estw tasks ESTW-0000          # offene Aufgaben, mit/ohne Journey
vnbportal estw documents                # Dokumente (z. B. Anschlusszusage), Download-URL ~15 min gültig
vnbportal estw plan                     # Vorhaben: pv, pv-speicher, speicher, wallbox, waermepumpe
vnbportal estw plan pv-speicher         # Checkliste ./vnbportal.json
```

Zugangsdaten: `operators.estw.username`/`password` in der Konfiguration, alternativ
`ESTW_EMAIL`/`ESTW_PASSWORD`. Einreichen per CLI ist noch nicht umgesetzt. Bis dahin
im Browser, nach den Regeln aus `SKILL.md`.

## Prozesse (Journeys)

| Kürzel | Aufgabe im Portal | Wann |
|--------|-------------------|------|
| `anmeldung` | Neue Anmeldung, Journey „EZA & VBA“ | Projektstart |
| `netzanschluss` | Gleichzeitig benötigte Leistung am Netzanschluss einreichen | nach der Anschlusszusage |
| `e.2` | E2 Datenblatt Erzeugungsanlage einreichen | nach der Anschlusszusage, nur mit PV/EZA |
| `e.3` | E3 Datenblatt Speicher einreichen | nach der Anschlusszusage, nur mit Speicher |
| `zaehlermeldung` | Zählermeldung einreichen | IBS-Workflow, nach Fertigstellung |
| `fertigmeldung` | Fertigmeldung der Verbrauchsanlage einreichen | IBS-Workflow, nicht immer verlangt |
| `e.8` | E8 Inbetriebnahmeprotokoll Erzeugungsanlage einreichen | IBS-Workflow, nur mit EZA |

Jede Aufgabe wird über **„Aufgabe erledigen“** als eigene Journey (iframe
`journey.epilot.io`) eingereicht. Die Aufgabe schließt sich danach von selbst.

### Typischer Ablauf eines Vorgangs

1. Anmeldung: entweder der Kunde über das Kundenportal mit dem Installateur als Beteiligtem
   (Annahme per Button in der ESTW-Mail) oder der Installateur über das Installateurportal.
2. ESTW: Vollständigkeits- und Netzverträglichkeitsprüfung, **Anschlusszusage** per Mail
   (6 Monate gültig, im Portal als PDF abrufbar).
3. **Erst danach** werden Leistung am Netzanschluss, E.2 und E.3 freigeschaltet.
4. ESTW: „Sammeln aller Daten & Dokumente“ (braucht u. a. die **Bankverbindung des Kunden**),
   dann „IBS-Prozess starten“. Damit ist der Anmelde-Workflow abgeschlossen.
5. Folge-Workflow „Nachreichen weiterer Unterlagen“: Zählermeldung, ggf. Fertigmeldung,
   ggf. E.8, mit Fälligkeitsdatum.
6. ESTW: Prüfung, Neusetzung iMSys, Terminvereinbarung mit dem Kunden.

### Hinweise zu den Feldern

- Leistungsfelder erlauben teils nur ganze Zahlen (z. B. PEntMax 7,68 → 8 kW).
- Zahlen werden intern mit Punkt gespeichert, im UI mit Komma eingegeben.
- Zählermeldung: Das Inbetriebnahme-Wunschdatum ist frühestens +1 Woche und nur Mo–Fr. Bei
  einem Zählerwechsel fragt die Journey keinen Zählerstand ab, daher den Stand des Altzählers
  als Freitext in die Anmerkung schreiben.
- Uploads werden schon beim Auswählen hochgeladen, nicht erst beim Absenden.
- Hochgeladene Formulare (PDF): Unterschrift und Stempel in Originalgröße, nicht verkleinern.
- Die Portal-Ansicht „Details“ zeigt nicht alle gespeicherten Felder (z. B. fehlt die
  Betriebsweise E1). Im Zweifel `vnbportal -j estw show <Nr>` lesen.
