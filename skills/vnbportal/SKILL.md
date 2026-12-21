---
name: vnbportal
description: >
  Arbeiten in Installateurportalen von Verteilnetzbetreibern (Netzanschluss, Anlagenanmeldung,
  E.2/E.3/E.8, Zählermeldung, Fertigmeldung, §14a) – per CLI `vnbportal` oder per
  Browser-Automatisierung. Verwende diesen Skill, wenn bei einem Netzbetreiber etwas angemeldet,
  eingereicht, hochgeladen oder der Status eines Vorgangs geprüft werden soll. Detail-Dateien je
  Netzbetreiber: estw.md, bayernwerk.md, n-ergie.md, herzowerke.md, suec.md, sk-baiersdorf.md.
---

# vnbportal – Netzbetreiber-Portale

## Grundregeln (für alle Netzbetreiber)

1. **Zuständigkeit zuerst prüfen.** Welcher Verteilnetzbetreiber für eine Adresse zuständig ist,
   über [vnbdigital](https://www.vnbdigital.de/) ermitteln, nicht nach Ortsnamen raten.
   Gemeindegrenzen und Netzgebiete weichen oft voneinander ab.
2. **Login macht der Mensch.** Passwörter, Installateurkennungen und Einmalcodes gibt die
   verantwortliche Person selbst ein, oder die CLI liest sie aus Konfiguration/Vault.
   Nie Zugangsdaten in Chat, Logs, Screenshots oder Repos schreiben.
3. **Absenden nur nach ausdrücklicher Freigabe.** Formulare bis zur Zusammenfassung ausfüllen
   und dort stehen bleiben. Bestätigungshaken (VDE-Konformität, Datenschutz, „Angaben
   korrekt“) sind Erklärungen der verantwortlichen Elektrofachkraft. Sie werden nur auf deren
   Ansage gesetzt, einzeln und mit gelesenem Text.
4. **Vor dem Start alles bereitlegen:** Zählernummer, Zählerstände (1.8.0/2.8.0 mit Datum und
   Foto), Anlagendaten aus Datenblättern, ZEREZ-IDs der Einheiten, Übersichtsschaltplan,
   Inbetriebsetzungsdatum, Phase einphasiger Wechselrichter.
5. **Nicht raten.** Sicherungsgrößen, Messkonzept, Zählerplatz und Ähnliches aus Fotos oder
   Unterlagen belegen oder nachfragen.
6. **Ergebnis festhalten:** Vorgangs-/Transaktionsnummer, Datum, Prozess und Ablageort der
   Nachweise in der Projektakte notieren.

## CLI `vnbportal`

```bash
vnbportal operators                        # installierte Netzbetreiber-Module
vnbportal <nb> login
vnbportal <nb> requests [-s]               # eigene Vorgänge
vnbportal <nb> show <Vorgang> [-w]         # Stammdaten bzw. Workflow
vnbportal <nb> tasks [<Vorgang>]           # offene, uns zugewiesene Aufgaben
vnbportal <nb> documents
vnbportal -n <nb> -p <prozess> -t [-o datei.json]   # Template mit Platzhaltern
vnbportal <nb> submit <prozess> <Vorgang> -f datei.json [--capture DIR] [--senden]
vnbportal plan | vnbportal <nb> plan        # bekannte Vorhaben (pv, pv-speicher, speicher, wallbox, …)
vnbportal -n <nb> -v <vorhaben>            # Checkliste ./vnbportal.json in der Projektakte anlegen
vnbportal check [--phase vor-ort]          # offene Punkte, fehlende Angaben
vnbportal -j …                             # JSON statt Text
```

- **Vorhaben-Checkliste:** Zu Projektbeginn im Kundenordner `vnbportal -n <nb> -v <vorhaben>`
  ausführen. Beim Ausfüllen nur Platzhalter unter `daten` ersetzen und erledigte Punkte auf
  `"erledigt": true` setzen, dann mit `vnbportal check` prüfen. Die Datei enthält Kundendaten
  und wird nie committet.

- `submit` ist ohne `--senden` immer ein Dry-Run. Mit `--senden` fragt die CLI die
  Vorgangsnummer zur Bestätigung ab; ohne Terminal wird nie gesendet.
- **Ablauf: Template holen → ausfüllen → `submit` als Dry-Run → Freigabe → `submit --senden`.**
  Beim Ausfüllen nur Platzhalter `<…>` ersetzen, Auswahlwerte exakt übernehmen, Zahlen mit
  Punkt, Datum `JJJJ-MM-TT`, Uploads als Dateipfade. Felder mit `nur falls …` nur ausfüllen,
  wenn die Bedingung zutrifft, sonst löschen. Schritte, die das Portal überspringt, auf `null`
  setzen (fehlende Pflichtfelder sind sonst ein Fehler). Bestätigungen nie eintragen.
- Gibt `template` statt JSON einen **Recording-Prompt** aus (Exit-Code 3), gibt es für den
  Netzbetreiber/Prozess noch kein Modul: dem Prompt folgen, um es zu bauen.
- Prozess-Kürzel: `anmeldung`, `netzanschluss`, `e.1`–`e.8`, `zaehlermeldung`, `fertigmeldung`.
  Welches Modul was kann, steht in der jeweiligen Detail-Datei.
- Konfiguration: `~/.config/vnbportal/config.yaml`, Passwörter als
  `vault:<mount>/<pfad>#<feld>` (HashiCorp Vault/OpenBao), siehe `docs/architecture.md`.

## Welcher Browser?

- **Claude arbeitet selbst im Portal oder nimmt einen Prozess auf:** das echte Chrome des
  Menschen über Claude in Chrome, nicht der eingebaute Browser der Desktop-App.
- **Der Client `vnbportal`:** direkte HTTP-Requests (`transport: http`) oder Playwright
  (`transport: browser`, headless oder `--headed`). Bei `login_mode: interactive` (Bot-Schutz,
  Captcha, z. B. Bayernwerk) öffnet `login` ein sichtbares Fenster, der Mensch meldet sich an,
  der Client übernimmt die Sitzung. Bot-Schutz nie umgehen.

## Nachweise ablegen (Screenshots, Zusammenfassung)

Wird ein Prozess **im Browser automatisiert** erledigt (Playwright, Claude in Chrome), von
**jeder Seite** einen ganzseitigen Screenshot erstellen, auch von Zusammenfassung,
Bestätigungsseite und Fehlermeldungen. Bei der CLI übernimmt das `--capture DIR` (bei
HTTP-Modulen Zusammenfassung als PDF und Request als JSON, ohne Tokens).

Dateiname, für Browser und CLI gleich:

```text
YYYY-MM-DD_HH-mm_<nb>_<prozess>_<NN>[_<schritt>].<ext>
2026-12-21_19-42_estw_e.8_03.png
```

- Zeitstempel der Aufnahme bzw. des Laufbeginns (Ortszeit), `<nb>` = Kürzel des Moduls,
  `<prozess>` = Prozess-Kürzel, `<NN>` fortlaufend ab `01` je Durchlauf.
- Ablage im Kundenordner des Vorgangs, z. B. `…/<Kunde>/Netzanmeldung <NB>/Screenshots/`.
- Die Zusammenfassung vor dem Absenden zusätzlich als PDF ablegen.

## Mitschnitte für die Entwicklung

Wer einen Prozess im Browser erledigt, kann die Requests mitschneiden (Chrome mit
`--remote-debugging-port`, Playwright `connect_over_cdp`, `context.on("request"/"response")`
sieht auch cross-origin iframes). Vor dem Ablegen Authorization-Header, Cookies, presigned
URLs und Tokens entfernen. Mitschnitte enthalten Kundendaten: **nie unanonymisiert
committen.**

## Eintragung beim Netzbetreiber (Begriffe)

| Begriff | Bedeutung |
|---|---|
| Heimateintragung | Eintrag ins Installateurverzeichnis des Netzbetreibers am Firmensitz |
| Gasteintragung | Eintrag bei einem weiteren Netzbetreiber auf Basis der Heimateintragung |
| Ausweis beilegen | Manche Netzbetreiber verlangen keine eigene Eintragung, aber eine Kopie des Installateurausweises je Anmeldung |

Ein **Portalzugang** ist auch dort meist separat zu beantragen, wo eine Eintragung gilt.

## Detail-Dateien

| Datei | Netzbetreiber | Weg | Modul in `vnbportal` |
|---|---|---|---|
| [estw.md](estw.md) | ESTW Erlangen | Installateurportal (epilot) | `estw` (lesend) |
| [bayernwerk.md](bayernwerk.md) | Bayernwerk Netz | mein.Auftragsportal (Salesforce) | – |
| [n-ergie.md](n-ergie.md) | N-ERGIE Netz | Kundenportal / Online-Service | – |
| [herzowerke.md](herzowerke.md) | Herzo Werke | Netzportal (§14a) + Mail (PV/Speicher) | – |
| [suec.md](suec.md) | SÜC Coburg | Formulare per Mail | – |
| [sk-baiersdorf.md](sk-baiersdorf.md) | Stadtwerke Baiersdorf | Netzanschlussportal (netzanschluss-digital) | – |
