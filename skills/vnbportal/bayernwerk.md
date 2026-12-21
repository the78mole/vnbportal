# Bayernwerk Netz – mein.Auftragsportal (mAP) und e-fix

Detail-Datei zum Skill `vnbportal`. Kürzel: `bayernwerk`. Noch kein Modul in `vnbportal`;
das Portal läuft auf Salesforce hinter einer Cloudflare-Prüfung. Ein Modul wird daher
`login_mode: interactive` (sichtbares Fenster, der Mensch meldet sich an) und vermutlich
`transport: browser` (Playwright).

| Portal | Zweck | URL |
|--------|-------|-----|
| **mAP** (mein.Auftragsportal) | Netzanschlussanträge, §14a-Anmeldungen, Status | <https://www.bayernwerk-netz.de/de/meinauftragsportal.html> |
| **e-fix** (Installateur-Informationsportal) | Technische Infos, Normen, Prozessdokumente | <https://bayernwerk.e-fix.info> |

Beide Portale haben eigene Logins (gleiche Zugangsdaten, getrennte Sitzungen).

## mAP

Plattform: Salesforce Experience Cloud (`account.bayernwerk-netz.de/iconnect/`).

### Login (Browser-Automatisierung)

1. `https://www.bayernwerk-netz.de/de/meinauftragsportal.html` öffnen → Weiterleitung auf
   `https://account.bayernwerk-netz.de/iconnect/s/login/?language=de&appid=601036&…`
2. Feld „E-Mail-Adresse“ und „Passwort“ ausfüllen (durch den Menschen).
3. Der Anmelden-Button ist anfangs deaktiviert und wird erst aktiv, wenn beide Felder
   befüllt sind. Enter drücken ist zuverlässiger als der Klick.
4. Nach dem Login Rückleitung auf `…meinauftragsportal.html?code=…`, die Überschrift
   „Herzlich willkommen …“ bestätigt den Erfolg.

> **Reload-Falle:** Ein direkter Reload einer `?component=…`-URL ohne vorherigen
> Login-Redirect zeigt eine leere Seite. Immer erst die Basis-URL aufrufen, dann navigieren.

### Aufträge

- Übersicht: „Meine Aufträge“ oder `…meinauftragsportal.html?component=orderoverview`.
  Spalten: Status, Datum, A-Nr., Kunde, Produkt, Adresse.
- Detail: Zeile anklicken oder `…?component=space&orderId=<A-Nr.>`.

### Prozessschritte (§14a / Anlagenveränderung Strom)

| Schritt | Bezeichnung |
|---------|-------------|
| 1 | Anlage gewählt |
| 2 | Messkonzept erstellt |
| 3 | Angaben finalisiert |
| 4 | Anlage fertiggemeldet |

Sind alle vier erledigt, steht dort „Der Auftrag ist für Sie abgeschlossen“. Danach arbeitet
der Netzbetreiber intern weiter (z. B. „Warten auf technische Planung“), für den Installateur
ist nichts mehr zu tun.

## e-fix

Login mit E-Mail und Passwort auf <https://bayernwerk.e-fix.info>, danach Kacheln
(Technische Anschlussbedingungen, Prozesse, …). Der Button **„Portalwechsel“** öffnet das mAP.
Die Bestätigung der Gasteintragung wird nicht verschickt, sondern im e-fix-Portal bereitgestellt.
