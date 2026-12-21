"""Prompt für eine Aufnahme („Recording“), wenn für Netzbetreiber oder Prozess noch kein Modul existiert.

Der Prompt ist für Claude (oder einen anderen Agenten) gedacht. Er beschreibt, wie ein Prozess
einmal im Browser mit Mitschnitt durchgeführt wird, um daraus ein `vnbportal`-Modul, ein
Eingabe-Schema und ein Template zu bauen.
"""

from __future__ import annotations

from vnbportal.plugins import PROCESSES

PROMPT = """\
# Aufnahme für vnbportal: Netzbetreiber `{nb}`, Prozess `{process}`

Für diesen Netzbetreiber bzw. Prozess hat `vnbportal` noch kein Modul oder kein Template{reason}.
Ziel: den Prozess einmal im echten Portal durchspielen, dabei alles mitschneiden und daraus ein
Modul für `vnbportal` bauen.

Prozess: {process_title}
Vorgang/Kunde: <Vorgangsnummer oder Kunde eintragen>
Ablageordner für Nachweise: {capture}

## Regeln

- **Browser für diese Aufnahme: das echte Chrome des Menschen über Claude in Chrome**
  (`mcp__claude-in-chrome__*`), nicht den eingebauten Browser der Desktop-App und nicht
  Playwright. (Das spätere Modul selbst nutzt direkte HTTP-Requests oder, wo nötig, Playwright.)
- **Login macht der Mensch**, grafisch im Chrome-Fenster, inklusive Captcha/Bot-Prüfung (z. B.
  Cloudflare) und Zwei-Faktor. Keine Passwörter, Kennungen oder Einmalcodes eingeben, nicht im
  Chat oder in Dateien speichern. Bot-Schutz nie umgehen; Claude wartet und arbeitet danach in
  der bestehenden Sitzung weiter.
- **Niemals absenden** ohne ausdrückliche Freigabe des Menschen im Chat. Bis zur
  Zusammenfassung ausfüllen und dort anhalten. Bestätigungshaken nur auf Ansage setzen.
- Mitschnitte enthalten Kundendaten und Tokens: nur lokal ablegen, **nicht committen**.
  Authorization-Header, Cookies, presigned URLs und Tokens vor dem Speichern entfernen.

## Ablauf

1. **Portal bestimmen:** URL aus `~/.config/vnbportal/config.yaml` (`operators.{nb}.portal_url`),
   aus `skills/vnbportal/{nb}.md` oder über vnbdigital (Zuständigkeit für die Anlagenadresse
   prüfen). Laut Modul: {login_mode}.
2. **Neuen Tab in Claude in Chrome öffnen** und das Portal aufrufen.
3. **Den Menschen bitten, sich einzuloggen** (Login, Captcha, 2FA), und warten, bis er Bescheid
   gibt.
4. **Mitschnitt einschalten**, bevor der Prozess beginnt:
   - Hook auf `fetch` und `XMLHttpRequest` per JavaScript im Tab, der Methode, URL,
     Request-/Response-Body je Request in `window.__vnbRecording` sammelt (Header
     `authorization`/`cookie` dabei gar nicht erst speichern), und/oder
   - `read_network_requests` von Claude in Chrome für URLs, Status und Antworten.
   - Achtung: Formulare in **iframes anderer Herkunft** (z. B. `journey.epilot.io`) erfasst
     der Hook im Hauptfenster nicht. Dann den Hook im iframe setzen, `read_network_requests`
     nutzen oder die Lücke notieren (Endpunkte ggf. aus dem JS-Bundle ablesen).
5. **Prozess bis zur Zusammenfassung durchklicken** und mit den echten Werten ausfüllen.
   Von **jeder Seite** einen ganzseitigen Screenshot ablegen:
   `YYYY-MM-DD_HH-mm_{nb}_{process_slug}_<NN>.png` (NN fortlaufend ab 01), auch von
   Fehlermeldungen, Zusammenfassung und (nach Freigabe) der Bestätigungsseite.
   Je Seite notieren: Seitentitel, Felder (Beschriftung, Typ, Pflicht, Auswahlwerte, Einheit,
   Format), Abhängigkeiten („Feld X erscheint nur, wenn …“), Uploads (welche Dateien, wann
   hochgeladen).
6. **An der Zusammenfassung anhalten** und den Menschen fragen. Erst nach ausdrücklicher
   Freigabe absenden, danach Bestätigungsseite und eine eventuell vergebene Nummer festhalten.
7. **Mitschnitt speichern** (lokal, geschwärzt) und auswerten:
   - Login-Verfahren (Formular, OAuth/OIDC, Cognito, Cookies, CSRF) und ob es ohne Browser geht.
     Daraus zwei Einstellungen für das Modul ableiten:
     - `transport = "http"`, wenn sich alles mit direkten Requests nachbauen lässt, sonst
       `transport = "browser"` (Playwright, Extra `vnbportal[browser]`, headless oder `--headed`).
     - `login_mode = "interactive"`, wenn das Portal eine grafische Anmeldung verlangt
       (Bot-Schutz wie Cloudflare, Captcha, 2FA): `vnbportal <nb> login` öffnet dann ein
       sichtbares Playwright-Fenster, der Mensch meldet sich an, der Client übernimmt
       Cookies/Session und legt sie im Cache ab (`vnbportal.browser.interactive_login`). Nie
       automatisch lösen. Sonst `login_mode = "http"`.
   - Endpunkte, Methoden, Header, Payload-Struktur, Datei-Upload-Ablauf (presigned URLs?),
     wie Vorgangs-/Aufgaben-IDs ermittelt werden, Antwort beim Absenden
   - ob die Formularstruktur als Konfiguration vom Server kommt (dann daraus ableiten statt
     hart codieren)

## Ergebnis für vnbportal

- `docs/operators/{nb}/{process_slug}.md`: Ablauf, Endpunkte, Felder, Lücken
- Modul `vnbportal.operators.{module}` (Unterklasse von `vnbportal.plugins.Operator`,
  Entry-Point in `pyproject.toml`, `transport` und `login_mode` gesetzt) mit `template("{process}")` und Validierung derselben
  Felder; Absenden nur über `submit(..., dry_run, capture, confirm)`
- Tests mit **anonymisierten** Daten (Namen, Adressen, Zählernummern, IDs ersetzt), ohne Netz
- `skills/vnbportal/{nb}.md` um die Portal-Mechanik ergänzen (ohne Kundendaten)
- Vor jedem Commit nach Kundendaten und Tokens suchen
"""


LOGIN_MODES = {
    "http": "Login per HTTP ohne Browser",
    "interactive": "grafische Anmeldung durch den Menschen nötig (Bot-Schutz/Captcha), Sitzung übernehmen",
}


def recording_prompt(
    nb: str, process: str, *, reason: str = "", capture: str | None = None, login_mode: str | None = None
) -> str:
    slug = process.replace("/", "-")
    return PROMPT.format(
        nb=nb,
        process=process,
        process_slug=slug,
        process_title=PROCESSES.get(process, process),
        module=nb.replace("-", "_"),
        reason=f" ({reason})" if reason else "",
        capture=capture or "<Kundenordner>/Netzanmeldung/Screenshots",
        login_mode=LOGIN_MODES.get(login_mode or "", "Login-Art unbekannt, beim Recording ermitteln"),
    )
