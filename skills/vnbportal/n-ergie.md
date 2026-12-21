# N-ERGIE Netz – Kundenportal (Online-Service Installateure)

Detail-Datei zum Skill `vnbportal`. Kürzel: `n-ergie`. Noch kein Modul in `vnbportal`.

Anmeldungen und Inbetriebsetzungen **nur über das Portal**, nicht per Mail oder Fax.
Portal: <https://www.n-ergie-netz.de/startseite/kundenkonto/meine-uebersicht/>
(Backend `/installateur3-services/api/`).

- Zuständigkeit vorher über vnbdigital prüfen. Orte im Umland großer Städte gehören oft zur
  N-ERGIE, nicht zu den örtlichen Stadtwerken.
- Login über „Zur Anmeldung“ durch den Menschen. Für Mitschnitte genügt ein Hook auf
  Fetch/XHR im Portal (kein cross-origin iframe).

## Geräteanmeldung §14a (Wallbox, 5 Schritte)

1. Formular „Geräteanmeldung“: Strom, Niederspannung, Bezug. „Weiter ohne separaten
   Zähler“, wenn für Modul 2 kein eigener Zähler vorhanden ist.
2. Zähler über die Zählernummer suchen (Marktlokations-ID nicht nötig). Das Portal zeigt die
   Adresse zur Kontrolle. Anschlussnehmer aus der Liste wählen, dann Kundenart
   (Privat, Haushalt) und Gerät (Ladestation).
3. Sicherungen als Auswahl: **Netzanschlusssicherung (HAK)** und **Zählervorsicherung**
   (3x35 / 3x50 / 3x63 A). Nicht raten, sondern per Foto belegen.
4. Gerätedaten: Leistung, AC dreiphasig, öffentlich ja/nein, Lastmanagement, IBN-Datum,
   Betriebsart, Entgeltmodul (Standard Modul 1), Steuerung (Direktansteuerung), wer die
   Steuerbarkeit herstellt (Messstellenbetreiber oder Netzbetreiber), Jahresverbrauch,
   Zählerstand 1.8.0 (NT/HT = 0 bei Eintarif).
5. Uploads (Foto Zählerschrank, Foto Steuerbox-Anschluss/RJ45, kurze Notiz), Erklärungen im
   Namen des Betreibers, Zusammenfassung.

Das Portal speichert einen **Entwurf mit Nummer**. Die Nummer in der Projektakte notieren.
