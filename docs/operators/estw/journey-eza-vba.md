# Journey „Anmeldung Erzeugungs- und Verbrauchsanlagen“ (EZA & VBA)

Stand: 09.11.2026, erhoben im Installateurportal (Chrome) und aus der Journey-Konfiguration.
Grundlage, um Anlagen-Anmeldungen (PV, Speicher, Wallbox, Wärmepumpe, §14a) später per
`vnbportal` (Modul `estw`, vormals `estw-client`) statt per Browser anzulegen. Noch **nichts davon ist implementiert**. Ein echter Speicher-Antrag wurde am 09.11.2026 im
Portal abgeschickt und gegengelesen (siehe [Referenzfall](#referenzfall-speicher-09112026-abgesendet-im-portal)).
Den Submit-Request selbst haben wir noch nicht mitgeschnitten.

| Eigenschaft | Wert |
|---|---|
| Journey-ID | `c12ddf80-af32-11f0-8266-2305e8c26a79` |
| Name | EA & VB - Portal: Anmeldung Erzeugungs- und Verbrauchsanlagen (Teil 1) |
| Zuletzt geändert | 2026-09-08T06:48:44Z (Feld `lastModifiedAt`) |
| `settings.accessMode` | `PRIVATE` (Konfiguration nur mit Login abrufbar) |
| `settings.runtimeEntities` | `["OPPORTUNITY"]` → Absenden erzeugt einen Antrag (`ESTW-<Nr>`) |
| `settings.entityTags` | Portal, Kunde, Installateur, Erzeugungsanlagen, Verbrauchsanlagen, Anmeldung |
| Schritte | 33 (davon viele per Regel übersprungen) |
| Regeln | 154 (`DspBlock` 97, `SkipStep` 56, `NavStep` 1) |

## Einbettung und Authentifizierung

Das Portal (`installateurportal2-erlangen.ecp.epilot.io`) öffnet die Journey als **iframe**:

```
https://journey.epilot.io/?journeyId=<id>&mode=inline&origin=INSTALLER_PORTAL
    &topBar=false&parentAuthContext=true&contact_id=<uuid>&relation_id=<uuid>
```

- `contact_id` = `relation_id` = Kontakt-Entity des eingeloggten Installateurs
  (entspricht `EstwClient.own_contact_id`).
- `parentAuthContext=true`: Die Journey bekommt den Login **per postMessage vom Portal**. Ohne
  Portal bleibt die Seite weiß.
- Ohne Login liefert `journey-config` **403**, die Journey zeigt „Ups! Die Fragestrecke ist
  nicht verfügbar“.
- `mode` akzeptiert nur `inline` oder `full-screen` (`full` → ZodError, weiße Seite).
- **Mit dem Cognito-`id_token` aus `vnbportal estw login` funktioniert der Abruf direkt**
  (`Authorization: Bearer <id_token>`), getestet mit `EstwClient.tokens.id_token`.

> **Mitschnitt-Grenze:** Claude in Chrome sieht keine Requests aus dem cross-origin iframe.
> Die Endpunkte unten stammen deshalb aus `journey.epilot.io/index.html`
> (`globalThis.import_meta_env`) und dem Bundle `journey-app/stable/chunks/ActionBarControl-*.js`.
> Für einen echten Mitschnitt die DevTools (Network, „Preserve log“) direkt im iframe nutzen.

## Endpunkte

| Zweck | Methode + URL | Auth |
|---|---|---|
| Journey-Konfiguration (Schritte, Felder, Regeln) | `GET https://journey-config.sls.epilot.io/v1/journey/configuration/{journeyId}?source=journey` | Bearer id_token |
| Gespeicherte Zwischenstände („Möchten Sie Ihre Eingaben fortsetzen?“) | `GET …/v1/journey/user-sessions/{journeyId}/session?user_id={userId}` | Bearer |
| Zwischenstand lesen/schreiben/löschen | `…/v1/journey/user-sessions/{journeyId}/session/{sessionId}?user_id={userId}` | Bearer |
| **Absenden** | `POST https://submission.sls.epilot.io/v1/submission/submissions` | `Authorization: Bearer <token>` |
| Datei-Upload (Einwilligung, Datenblätter) | `https://file.sls.epilot.io` | Bearer |
| Adress-Vorschläge | `https://address-suggestions-api.sls.epilot.io` | |
| Analytics (nicht nötig) | `POST https://analytics-api.sls.epilot.io/v1/analytics/session/{sessionId}/events` | |

Die übrigen Basis-URLs aus `import_meta_env` (Entity, Pricing, Metering usw.) braucht diese
Journey nicht.

### Payload beim Absenden (aus dem Bundle rekonstruiert)

```jsonc
{
  "organization_id": "8509716",
  "source_type": "journey",
  "source_id": "c12ddf80-af32-11f0-8266-2305e8c26a79",
  "entities": [{
    "_schema": "submission",
    "journey_name": "EA & VB - Portal: …",
    "steps": [ { /* je Schritt: { "<Feld-Key>": <Wert>, … } in Schrittreihenfolge */ } ],
    "_block_values": { },
    "journey_context": {
      "journey_session_id": "…", "journey_revision": …, "journey_tags": [ … ],
      "contact_id": "…", "relation_id": "…", "origin": "INSTALLER_PORTAL"
    },
    "submission_type": "general_request",     // runtimeEntities = OPPORTUNITY
    "runtime_entities": ["OPPORTUNITY"],
    "files": [ ],                             // vorher hochgeladene Dateien
    "consents": { }, "_displayConditionsStatus": { }, "_historyIndexes": [ ],
    "_choice_texts": { }
  }],
  "opt_ins": [ ]
}
```

Die Feld-Keys in `steps[]` sind die `schema.properties`-Namen unten. So tauchen sie später
auch in `journey_data` des Antrags auf (`vnbportal estw show ESTW-1234`), z. B.
`"Speicher - Nutzbare Speicherkapazität in kWh": {"numberInput": 8.4, "numberUnit": "kWh"}`.

**Offen, vor dem Bau eines `submit()`:** einen echten Request im iframe mitschneiden
(Pflichtfelder in `journey_context`, Format von `steps` bei übersprungenen Schritten, ob das
`id_token` oder ein Journey-Token als Bearer verlangt wird). `settings.publicToken` der
Konfiguration ist ein Journey-Access-Token für `PRIVATE`-Journeys, nicht ins Repo schreiben.

## Referenzfall Speicher (09.11.2026, abgesendet im Portal)

Ein reiner Speicher-Antrag wurde im Portal von Hand durchgeklickt und abgeschickt. Danach
wurde er per `vnbportal -j estw show <Nr>` gegengelesen. Personendaten sind hier durch Platzhalter
ersetzt.

### Klickpfad (welche Schritte die Journey tatsächlich zeigt)

| # | Schritt (Konfig-Index) | Eingabe |
|---|---|---|
| 1 | 0 Startseite | „Der Netzanschluss ist bereits erfolgt.“ → „Antrag beginnen“ |
| 2 | 1 Verfügbarkeitsprüfung | PLZ-Autocomplete (`91056` → „91056 Erlangen“), Liste kommt aus der Konfiguration, kein API-Aufruf |
| 3 | 2 Anlagenanschrift | PLZ/Ort, **Ortsteil** (Dropdown), Straße (Autocomplete), Hausnummer, Adresszusatz, Schalter „Adresse ist unbekannt“, Pin auf Satellitenkarte, Checkbox Pin-Bestätigung |
| 4 | 3 Akteure | Anschlussnutzer: Privat/Geschäft, Anrede, **Titel (Dr./Prof./Prof. Dr.)**, Vor-/Nachname, E-Mail, Telefon; Checkboxen „Adresse = Anlagenanschrift“, „Anschlussnutzer = Anschlussnehmer“. **Die Felder zum Vertragsinstallationsunternehmen erscheinen bei `origin=INSTALLER_PORTAL` nicht**, das Portal setzt den Installateur selbst (siehe `customer`-Relation unten) |
| 5 | 4 Anlagenart | `Speicher / Verbrauchsanlagen`, `Niederspannung` |
| 6 | 9 Verbrauchsanlage | `Speicher` (darunter nur Hinweistext zum Netzanschluss) |
| 7 | 17 Speicher | siehe Werte unten |
| 8 | 22 §14a Information – Speicher | „Ich wähle für alle Anlagen Modul 1“ (vorausgewählt) |
| 9 | 27 Zähler Modul 1/3 | „Nein, es wird ein iMSys Zähler benötigt“ |
| 10 | 29 Upload | „Nein“ |
| 11 | 30 Zusammenfassung | zwei Einwilligungen (siehe `consents`), „Absenden“ |
| 12 | 31 Abschluss | „Vielen Dank! Wir haben Ihre Daten erhalten …“ |

Antragsnummer und Workflow tauchen sofort in `vnbportal estw requests` auf. Bis die ESTW den
Workflow anstößt, stehen Status und Fortschritt dort auf `-`.

### `journey_data` (gespeichert am Antrag, entspricht `steps[]` der Submission)

```yaml
Netzanschluss erfolgt: Der Netzanschluss ist bereits erfolgt.
Verfügbarkeitsprüfung: {countryCode: DE, city: Erlangen, zipCode: "91056", _isValid: true}
Bestätigung Pin - Anlagenanschrift: true
Adresse AnschlussnutzerIn stimmt mit Anlagenanschrift überein: true
AnschlussnutzerIn ist auch AnschlussnehmerIn: true
Hilfe AnschlussnehmerIn: false
Art der Anlage: Speicher / Verbrauchsanlagen          # Multichoice, hier als String
Anschluss an Nieder- oder Mittelspannung: Niederspannung
Verbrauchsanlage - Anlagentyp: Speicher
Neuer Speicher oder Anlagenerweiterung: Neuer Speicher
Speicher - Leistungsaufnahme Wechselrichter in kW: {numberInput: 12, numberUnit: kW}
"Speicher -  Leistungsabgabe Wechselrichter in kW": {numberInput: 12, numberUnit: kW}   # zwei Leerzeichen!
Speicher - mindest Wirkleistung in kW: {numberInput: 8, numberUnit: kW}   # UI: „PEntMax“, nur ganze Zahlen
Speicher - Betriebsweise E1: Bezug und keine Einspeisung
Speicher - Nutzbare Speicherkapazität in kWh:
  numberInput: 15.36
  numberUnit: kWh
  devices: "Speichereinheiten: 3 x 5,12 kWh = 15,36 kWh"   # InputCalculatorControl: Anzahl × Wert
  _isValid: true
Hilfe Paragraph 14a Anlagen: false
Unterschiedliche oder gleiche Module für alle Anlagen: Alle Anlagen Modul 1
Eine oder mehrere Anlagen keine 14a Anlage: false
Modul 1 und 3 - vorhandener iMSys Zähler: Nein, es wird ein iMSys Zähler benötigt
Weitere Dokumente hochladen: Nein
```

**Personen- und Adressblöcke** (`Kontaktdaten …`, `Anlagenanschrift`, `Adresse …`) stehen
**nicht** in `journey_data`. Das Backend legt daraus eigene Entities an und verknüpft sie:

| Antragsfeld | Inhalt |
|---|---|
| `customer.$relation[]` | (1) Installateur-Kontakt mit `_tags: ["Antragsteller", "Vertragsinstallateur"]`; (2) Kunde mit `_tags: ["customer", "Kontaktdaten AnschlussnutzerIn l AnlagenbetreiberIn", "Anlagenbetreiber", "Kontaktdaten AnschlussnehmerIn", "Anschlussnehmer"]` |
| `address` / `billing_address` / `delivery_address` | `$relation_ref` auf `path: address` des Kunden-Kontakts (`address` mit Tag „Adresse Anlagenbetreiber“). Die Rechnungsadresse wird automatisch die Anlagenanschrift |
| `consents` | `Anmeldung Netzbetreiber` („Ich bin berechtigt, die Anlage beim Netzbetreiber anzumelden …“) und `DATA_PRIVACY`, je `{agreed, topic, text, time}` |

### Auf die Opportunity gemappte Attribute

Diese Felder sind über `entity:search` filterbar:

```yaml
opportunity_title: "EA & VB - Portal: Anmeldung Erzeugungs- und Verbrauchsanlagen (Teil 1)"
ursprung_der_anfrage: INSTALLER_PORTAL
ea_vb_art_der_anlage: ["Speicher / Verbrauchsanlagen"]
ea_vb_anschluss_an_die_nieder_oder_mittelspannung: Niederspannung
vb_verbrauchsanlage_anlagentyp: ["Speicher"]
vb_speicher_neuer_speicher_oder_anlagenerweiterung: Neuer Speicher
vb_speicher_wechselrichter_leistungsaufnahme_in_kw: "12"      # Strings!
vb_speicher_wechselrichter_leistungsabgabe_in_kw: "12"
vb_speicher_wirkleistung_in_kw: "8"
speicher_betriebsweise_e1: Bezug und keine Einspeisung
vb_speicher_gesamtwert_nutzbare_speicherkapazitaet_in_kwh: "15.36"
vb_speicher_einzelwerte_nutzbare_speicherkapazitaet_je_anlage_in_kwh: ["Speichereinheiten: 3 x 5,12 kWh = 15,36 kWh"]
vb_14a_abrechnung_nach_dem_gleichen_oder_unterschiedlichen_modulen: Alle Anlagen Modul 1
vb_14a_eine_oder_mehrere_anlagen_sind_keine_14a_anlagen: false
vb_14a_anlage_an_vorhandenen_imsys_zaehler_anschliessen: Nein, es wird ein iMSys Zähler benötigt
_tags: ["Anmeldung durch Installateur", "Anmeldung Speicher"]
_purpose_name: ["Anmeldung Verbrauchsanlage - Speicher", "§14a Anlage - Speicher",
                "Anmeldung Verbrauchsanlage - Ladeeinrichtung"]   # ← Ladeeinrichtung trotz reinem Speicher (ESTW-seitiges Mapping)
```

Die Portal-Ansicht „Details“ zeigt genau diese Attribute. Die **Betriebsweise E1 fehlt dort**,
obwohl sie gespeichert ist. Der Reiter „Dokumente“ ruft
`POST /v2/portal/entity:search` (customer-portal-api) auf, dasselbe wie `vnbportal estw documents`.

## Plan: Anmeldung scripten (`vnbportal estw submit anmeldung`)

Ziel: Speicher-, Wallbox- und WP-Anmeldungen aus einer YAML/JSON-Beschreibung anlegen.
PV-Anlagen (Schritte 5–8, Module/WR mit ZEREZ-ID) kommen mit dem nächsten echten PV-Antrag
dazu.

1. **Konfiguration laden** (`GET journey-config …/configuration/{journeyId}`, Bearer id_token):
   Feld-Keys, Enums und Pflichtfelder daraus ziehen, nicht hart codieren. Die Journey ändert
   sich (`lastModifiedAt`), und Keys haben Tippfallen wie das doppelte Leerzeichen.
2. **Schritte aufbauen:** `steps[i]` = `{key: wert}` je Konfig-Schritt. Für übersprungene
   Schritte (SkipStep-Regeln unten) vermutlich `{}` (siehe `Jn()` im Bundle: `null` wird zu
   `{}`). Zahlen als `{numberInput, numberUnit}`, Rechner als
   `{numberInput, numberUnit, devices, _isValid}`.
3. **Personen/Adressen** als `PersonalInformationControl`-/`AddressControl`-Objekte in den
   Schritten 2/3 mitgeben. **Format noch unbekannt**, aus `_block_values` eines echten
   Submits ablesen.
4. **Einwilligungen** in `consents` setzen (`agreed: true`, Text aus der Konfiguration).
5. **POST** `submission.sls.epilot.io/v1/submission/submissions`. Danach die neue Nummer per
   `list_requests()` holen und `journey_data` gegen die Eingabe prüfen (Round-Trip wie oben).

**Fehlt noch, mit DevTools im iframe einmal mitschneiden** (Network → „Preserve log“, beim
nächsten Antrag):

- [ ] Request-Body des Submits, vor allem Form von `steps[]`, `_block_values`,
  `journey_context` (contact_id/relation_id/origin) und Person/Adresse
- [ ] Welcher Bearer: `id_token` des Portals oder `settings.publicToken` der Journey
  (`accessMode: PRIVATE` → `ln()` holt ein privates Token)
- [ ] Ob `analytics`-/`user-sessions`-Aufrufe für einen gültigen Antrag nötig sind
  (vermutlich nicht)
- [ ] Pin-Koordinaten der Anlagenanschrift: Feldname und Format

## Regel-Syntax (`logics`)

```
conditions: ["$$<Schrittname>/<Feld>$$::<OP>::%%<Wert>%%//VC//", …]
actions:    ["!TRUE!::DspBlock::##<Schritt>/<Block>##", "!FALSE!::SkipStep::$$$$##<stepId>,<stepId>##"]
```

Operatoren u. a. `=`, `IN`, `CONTNOT`. Einziges `NavStep`: Liegt die PLZ nicht in
`allowedPostalCodesCommaSeparated` der Verfügbarkeitsprüfung, springt die Journey zu
„Nichtverfügbarkeit“.

## Schritte und Felder

Typen: `Control` = Auswahl/Checkbox/Text, `NumberInputControl` → `{numberInput, numberUnit}`, `InputCalculatorControl` = Anzahl × Wert, `AddressControl`/`PersonalInformationControl` = Objekte, `UploadPanelControl` = Datei.

### 0. Startseite

Titel: „Willkommen zur Anmeldung Ihrer Erzeugungs- und Verbrauchsanlagen!“ – Bitte nehmen Sie sich ca. 20 Minuten Zeit für den Antrag. 

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Netzanschluss erfolgt | Control | Bevor Sie den Antrag zur Anmeldung Ihre Anlage stellen können, muss ein Netzanschluss erfolgt sein. | ja | `Der Netzanschluss ist bereits erfolgt.`, `Der Netzanschluss ist noch nicht erfolgt.` |
| TAB | SecondaryActionBarControl |  |  |  |

### 1. Erzeugungs- und Verbrauchsanlage - Verfügbarkeitsprüfung

Titel: „Wo soll die Anlage in Betrieb genommen werden?“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Verfügbarkeitsprüfung | AvailabilityCheckControl | Mit der Postleitzahl prüfen wir, ob wir für Ihren Anschluss zuständig sind. | ja |  |

### 2. Erzeugungs- und Verbrauchsanlage - Anlagenanschrift

Titel: „Wo soll die Anlage in Betrieb genommen werden?“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Anlagenanschrift | AddressControl | Bitte geben Sie zunächst Ihre Adresse ein und setzen dann den Pin dort, wo die Anlage installiert werden soll. | ja |  |
| Bestätigung Pin - Anlagenanschrift | Control | Hiermit bestätige ich, dass ich den Pin auf der Karte auf den Standort der Anlage gesetzt habe. | ja |  |

### 3. Erzeugungs- und Verbrauchsanlage - Details zu involvierten Akteuren

Titel: „Details zu den involvierten Akteuren“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Kontaktdaten AnschlussnutzerIn l AnlagenbetreiberIn | PersonalInformationControl | Kundentyp – AnschlussnutzerIn oder auch AnlagenbetreiberIn sind diejenigen, die einen Netzanschluss zur Energieversorgung nutzen. Diese können entweder GrundstückseigentümerIn oder MieterIn sein.  | ja |  |
| Adresse AnschlussnutzerIn stimmt mit Anlagenanschrift überein | Control | Adresse AnschlussnutzerIn stimmt mit Anlagenanschrift überein |  |  |
| Adresse Anschlussnutzerin l AnlagenbetreiberIn | AddressControl | Adresse AnschlussnutzerIn | ja |  |
| AnschlussnutzerIn ist auch AnschlussnehmerIn | Control | AnschlussnutzerIn ist auch AnschlussnehmerIn |  |  |
| Hilfe AnschlussnehmerIn | Control | Wer ist AnschlussnehmerIn? |  |  |
| Kontaktdaten AnschlussnehmerIn | PersonalInformationControl | Kundentyp | ja |  |
| Adresse AnschlussnehmerIn | AddressControl |  | ja |  |
| Upload Einwilligung EigentümerIn | UploadPanelControl |  | ja |  |
| Vertragsinstallationsunternehmen noch nicht bekannt | Control | Das Vertragsinstallationsunternehmen ist noch nicht bekannt. |  |  |
| Hilfe Vertragsinstallationsunternehmen | Control | Was ist das Vertragsinstallationsunternehmen? |  |  |
| Kontaktdaten Vertragsinstallationsunternehmen | PersonalInformationControl | Kundentyp – Bitte geben Sie einen Ansprechpartner für eine juristische Person an. | ja |  |
| Adresse Vertragsinstallationsunternehmen | AddressControl |  | ja |  |

### 4. Erzeugungs- und Verbrauchsanlage - Auswahl der Anlagenart

Titel: „Bitte ALLE von Ihnen geplanten Anlagenarten in diesem Vorgang auswählen!“ – fghgxv

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Art der Anlage | MultichoiceControl | Um welche Anlage handelt es sich? | ja | `Erzeugungsanlage`, `Speicher / Verbrauchsanlagen` |
| Anschluss an Nieder- oder Mittelspannung | Control | Wird die Anlage an das Nieder- oder Mittelspannungsnetz angeschlossen? | ja | `Niederspannung` (Anschluss an die Niederspannung), `Mittelspannung` (Anschluss an die Mittelspannung) |
| Bestätigung Mittelspannung | Control | Hiermit bestätige ich, dass die Anlage an die Mittelspannung angeschlossen werden soll. | ja |  |

### 5. Erzeugungsanlage - Über den Installationsort

Titel: „Über den Installationsort“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Ort Erzeugungsanlage | Control | Wo befindet sich die Erzeugungsanlage? | ja | `auf, an oder in Gebäude` (Die Erzeugungsanlage befindet sich auf, an oder in einem Gebäude.), `Freifläche` (Die Erzeugungsanlage befindet sich auf einer Freifläche.) |
| Weitere Erzeugungsanlagen am gleichen Netzanschluss | Control | Befinden sich weitere Erzeugungsanlagen (Bestandsanlagen) am selben Netzanschluss? (z.B. Balkonkraftwerk) | ja | `Ja, es befinden sich weitere Erzeugungsanlagen am selben Netzanschluss.`, `Nein, es befinden sich keine weiteren Erzeugungsanlagen am selben Netzanschluss.` |
| Vorhandene Leistung Modul- bzw Generatorleistung in kWp | NumberInputControl | Vorhandene Modul- oder Generatorleistung (in kWp) – Wie hoch ist die vorhandene Leistung der Bestandsanlagen in kWp (z.B. Modul- oder Generatorleistung)? | ja |  |
| Vorhandene Leistung Wechselrichter in kVa | NumberInputControl | Vorhandene Leistung Wechselrichter (in kVA) – Wie hoch ist die vorhandene Leistung der Bestandsanlagen in kVA (Wechselrichterleistung)? | ja |  |

### 6. Erzeugungsanlage - Auswahl des Anlagentyps

Titel: „Welche Erzeugungsanlage möchten Sie anmelden?“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Erzeugungsanlage - Anlagentyp | Control |  | ja | `PV-Anlage`, `KWK-Anlage`, `Biomasse-Anlage`, `Windkraft-Anlage`, `Wasserkraft-Anlage`, `Sonstige Anlage` |
| KWK-Anlage - Energieträger | Control | Verwendeter Energieträger – Welcher Energieträger wird genutzt? | ja | `Erdgas`, `Flüssiggas`, `Erdöl`, `Wasserstoff`, `Sonstiges` |
| KWK-Anlage - Sonstiger Energieträger | Control | Sonstiger Energieträger – Bitte tragen Sie den verwendeten Energieträger Ihrer KWK-Anlage hier ein. | ja |  |
| Biomasse-Anlage - Energieträger | Control | Verwendeter Energieträger – Welcher Energieträger wird genutzt? | ja | `Biomasse`, `Biogas`, `Klärgas`, `Deponiegas`, `Grubengas`, `Sonstiges` |
| Biomasse-Anlage - Sonstiger Energieträger | Control | Sonstiger Energieträger – Bitte tragen Sie den verwendeten Energieträger Ihrer Biomasse-Anlage hier ein. | ja |  |
| Windkraftanlage - Nabenhöhe in m | NumberInputControl | Nabenhöhe (in m) – Bitte teilen Sie uns die Nabenhöhe Ihrer Windkraft-Anlage mit. | ja |  |
| Sonstige Erzeugungsanlage | Control | Sonstige Erzeugungsanlage und Energiequelle – Um welche Art der Erzeugungsanlage handelt es sich? Welche Energiequelle nutzt Ihre Anlage? | ja |  |
| Upload Sonstige Anlage | UploadPanelControl | Bitte laden Sie hier Datenblätter und Informationsmaterial Ihrer geplanten Erzeugungsanlage hoch. | ja |  |

### 7. Erzeugungsanlage - PV - Technische Angaben - Leistung

Titel: „Technische Angaben: PV-Anlage und Wechselrichter“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihrer PV-Anlage/Ihres Wechselrichters.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| PV-Anlage - Gesamtleistung in kWp | NumberInputControl | Gesamtleistung (in kWp) – Bitte tragen Sie die Gesamtleistung der PV-Anlage (in kWp) sowie die Gesamtleistung des Wechselrichters (in kVA) ein. | ja |  |
| Wechselrichter - Gesamtleistung in kVA | NumberInputControl | Gesamtleistung (in kVA) | ja |  |
| Erzeugungsanlage - Hinweis iMSys | Control | Ich bestätige, dass meine Zähleranlage durch einen eingetragenen Elektroinstallateur entsprechend den Anforderungen zur Installation eines iMSys mit Steuerungsfunktion gemäß VDE-AR-N 4100 ertüchtigt wird. | ja |  |
| Erzeugungsanlage - Link bNetzA | SecondaryActionBarControl | Weitere Informationen zu Intelligenten Messsystemen erhalten Sie bei der Bundesnetzagentur. |  |  |

### 8. Erzeugungsanlage - Generator - Technische Angaben - Leistung

Titel: „Technische Angaben: Generator“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihres Generators.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Generator - Scheinleistung in kVA | NumberInputControl | Scheinleistung (in kVA) – Bitte tragen Sie die Schein- (in kVA) sowie die Wirkleistung (in kW) ein. | ja |  |
| Generator - Wirkleistung in kW | NumberInputControl | Wirkleistung (in kW) | ja |  |
| Hilfe Schein- und Wirkleistung | Control | Was ist unter Schein- und Wirkleistung zu verstehen? |  |  |
| Erzeugungsanlage - Hinweis iMSys | Control | Ich bestätige, dass meine Zähleranlage durch einen eingetragenen Elektroinstallateur entsprechend den Anforderungen zur Installation eines iMSys mit Steuerungsfunktion gemäß VDE-AR-N 4100 ertüchtigt wird. | ja |  |
| Erzeugungsanlage - Link bNetzA | SecondaryActionBarControl | Weitere Informationen zu Intelligenten Messsystemen erhalten Sie bei der Bundesnetzagentur. |  |  |

### 9. Verbrauchsanlage - Auswahl des Anlagentyps

Titel: „Welche Verbrauchsanlage(n) möchten Sie anmelden?“ – Bitte wählen Sie ein Anlagenkonzept für die Anmeldung aus

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Verbrauchsanlage - Anlagentyp | MultichoiceControl |  | ja | `Ladeeinrichtung`, `Wärmepumpe`, `Anlagen zur Raumkühlung`, `Elektrische Wärmeerzeuger`, `Speicher`, `Sonstige Verbrauchsanlage` |

### 10. Ladeeinrichtungen - Allgemeine Angaben - Bestehende Ladeeinrichtungen

Titel: „Allgemeine Angaben: Bestehende Ladeeinrichtung(en)“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Ladeeinrichtung - Bereits vorhandene Ladeeinrichtungen am Netzanschluss | Control | Sind am Netzanschluss bereits Ladeeinrichtungen installiert/angemeldet? | ja | `Ja` (Ja, es sind bereits Ladeeinrichtungen am Netzanschluss installiert/angemeldet.), `Nein` (Nein, es sind keine weiteren Ladeeinrichtungen am Netzanschluss installiert/angemeldet.) |
| Ladeeinrichtung - Bereits vorhandene Ladeleistung in kVA | InputCalculatorControl | Bitte tragen Sie die bereits vorhandene Netzentnahmescheinleistung (in kVA) ein. Bei "Anzahl" tragen Sie bitte die bereits installierten Ladepunkte ein. | ja |  |

### 11. Ladeeinrichtung - Allgemeine Angaben - Nutzung und Art

Titel: „Allgemeine Angaben: Ladeeinrichtung“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Ladeeinrichtung - Nutzung der Anlage | Control | Wie soll die Ladeeinrichtung genutzt werden? | ja | `Private Nutzung`, `Öffentliche Nutzung` |
| Ladeeinrichtung - Art der Anlage | Control | Was ist die Art der Ladeeinrichtung? | ja | `Wechselstrom (AC)`, `Gleichstrom (DC)`, `Wechselstrom (AC) u. Gleichstrom (DC)` |
| Hilfe Wechselstrom und Gleichstrom | Control | Was versteht man unter Wechselstrom (AC) und Gleichstrom (DC)? |  |  |

### 12. Ladeeinrichtung - Allgemeine Angaben - bidirektionales Laden und Lastmanagement

Titel: „Allgemeine Angaben: Ladeeinrichtung“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Ladeeinrichtung - Bidirektionales Laden | Control | Unterstützt die Ladeeinrichtung bidirektionales Laden (V2G)? | ja | `Ja` (Ja, die Ladeeinrichtung unterstützt bidirektionales Laden.), `Nein` (Nein, die Ladeeinrichtung unterstützt kein bidirektionales Laden.) |
| Hilfe bidirektionales Laden | Control | Was versteht man unter bidirektionalem Laden? |  |  |
| Ladeeinrichtung - Maximale Netzeinspeiseleistung in kW | NumberInputControl | Maximale Netzeinspeiseleistung (in kW) | ja |  |
| Ladeeinrichtung - Veräußerungsform | Control | Wie soll der eingespeiste Strom vergütet bzw. vermarktet werden? | ja | `Einspeisevergütung nach § 21 Abs. 1 EEG`, `Geförderte Direktvermarktung (Marktprämie) nach § 20 EEG`, `Sonstige Direktvermarktung nach § 21 a EEG`, `Vermarktung ohne gesetzliche Vergütung` |
| Ladeeinrichtung - Steuerung über Lastmanagement | Control | Ist die Ladeeinrichtung über ein Lastmanagement gesteuert? | ja | `Statisches Lastmanagement` (Ja, die Ladeeinrichtung wird über ein statisches Lastmanagement gesteuert.), `Dynamisches Lastmanagement` (Ja, die Ladeeinrichtung wird über ein dynamisches Lastmanagement gesteuert.), `Kein Lastmanagement` (Nein, die Ladeeinrichtung besitzt kein Lastmanagement.) |
| Hilfe statisches und dynamisches Lastmanagement | Control | Was ist unter statischem und dynamischem Lastmanagement zu verstehen? |  |  |

### 13. Ladeeinrichtung - Technische Angaben - Leistung

Titel: „Technische Angaben: Ladeeinrichtung“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihrer Ladeeinrichtung.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Unterschiedliche Ladeeinrichtungen - Anzahl | Control | Ausschlaggebend ist hier die Leistung der Ladeeinrichtung. Haben Sie eine Ladeeinrichtung mit 11 kW und zwei weitere mit 22 kW, dann geben Sie bitte 2 an. | ja | `1`, `2`, `3` |
| Ladeeinrichtung - Anzahl 1 Ladepunkte | NumberInputControl | Anzahl Ladepunkte | ja |  |
| Ladeeinrichtung - Anzahl 2 Ladepunkte | NumberInputControl | Anzahl Ladepunkte | ja |  |
| Ladeeinrichtung - Anzahl 3 Ladepunkte | NumberInputControl | Anzahl Ladepunkte | ja |  |
| Ladeeinrichtung - Installierte erste Leistung in kW | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die Leistung (in kW) Ihrer Ladeeinrichtung ein. | ja |  |
| Ladeeinrichtung - Installierte zweite Leistung in kW | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die Leistung (in kW) Ihrer Ladeeinrichtung ein. | ja |  |
| Ladeeinrichtung - Installierte dritte Leistung in kW | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die Leistung (in kW) Ihrer Ladeeinrichtung ein. | ja |  |

### 14. Wärmepumpe - Technische Angaben - Art und Leistung

Titel: „Technische Angaben: Wärmepumpe“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihrer Wärmepumpe.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Wärmepumpe - Art der Anlage | Control |  | ja |  |
| Wärmepumpe - Art der Anlage - Sonstige | Control | Art der Wärmepumpe - Sonstige | ja |  |
| Wärmepumpe - Netzbezugsleistung in KW | InputCalculatorControl | Wie hoch ist die max. Netzbezugsleistung (in kW) am Netzanschlusspunkt? | ja |  |
| Upload WP-Datenblatt | UploadPanelControl | Bitte hier technisches Datenblatt des WP-Herstellers hochladen: | ja |  |
| Hilfe maximale Netzbezugsleistung | Control | Was ist unter der maximalen Netzbezugsleistung zu verstehen? |  |  |
| Hilfe Leistung Wärmepumpe exkl Heizstab | Control | Was ist unter der Leistung Wärmepumpe (exkl. Heizstab) zu verstehen? |  |  |

### 15. Anlagen zur Raumkühlung - Technische Angaben - Art und Leistung

Titel: „Technische Angaben: Anlagen zur Raumkühlung“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihrer Anlage zur Raumkühlung.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Anlagen zur Raumkühlung - Art der Anlage | Control | Art der Anlage | ja |  |
| Anlagen zur Raumkühlung - Elektrische Leistungsaufnahme in kW | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die elektrische Leistungsaufnahme je Anlage (in kW) ein.  | ja |  |

### 16. Elektrische Wärmeerzeuger - Technische Angaben - Art und Leistung

Titel: „Technische Angaben: Elektrischer Wärmeerzeuger“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihres elektrischen Wärmeerzeugers.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Elektrischer Wärmeerzeuger - Art der Anlage | Control | Art der Anlage | ja | `Durchlauferhitzer`, `Elektro-Direktheizung`, `Nachtspeicherheizung`, `Elektrische Fußbodenheizung`, `Sonstige` |
| Elektrischer Wärmeerzeuger - Art der Anlage - Sonstige | Control |  Art der Anlage - Sonstige | ja |  |
| Elektrischer Wärmeerzeuger - Elektrische Leistungsaufnahme in kW | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die elektrische Leistungsaufnahme je Anlage (in kW) ein. | ja |  |
| Elektrischer Wärmeerzeuger - Bemerkung Ausbau bestehender Geräte | Control | Ausbau bestehender elektrischer Wärmeerzeuger – Haben Sie einen bestehenden Verbraucher, den Sie ausbauen und durch die hier angemeldete Anlage ersetzen lassen? Dann teilen Sie uns bitte mit, um welche Art (z.B. Nachtspeicherheizung) es sich handelt und welche Leistung die Anlage hatte. |  |  |

### 17. Speicher - Technische Angaben - Art und Leistung

Titel: „Technische Angaben: Speicher“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihres Speichers.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Neuer Speicher oder Anlagenerweiterung | Control | Wird ein neuer Speicher errichtet oder eine Anlagenerweiterung durchgeführt? | ja | `Neuer Speicher` (Errichtung eines neuen Speichers), `Anlagenerweiterung Speicher` (Erweiterung einer bestehenden Anlage) |
| Speicher - Leistungsaufnahme Wechselrichter in kW | NumberInputControl | Leistungsaufnahme zugehöriger Wechselrichter (in kW) | ja |  |
| Speicher -  Leistungsabgabe Wechselrichter in kW | NumberInputControl | Leistungsabgabe zugehöriger Wechselrichter (in kW) | ja |  |
| Speicher - mindest Wirkleistung in kW | NumberInputControl | Maximale Entladeleistung Speichersystem PEntMax (in kW) | ja |  |
| Speicher - Betriebsweise E1 | Control | Um welche Betriebsweise handelt es sich bei der Speichereinheit? | ja | `Kein Bezug und keine Einspeisung`, `Bezug und keine Einspeisung`, `Kein Bezug aber Einspeisung`, `Bezug und Einspeisung` |
| Speicher - Nutzbare Speicherkapazität in kWh | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die nutzbare Speicherkapazität (in kWh) ein. | ja |  |
| Speicher - Vorhandene Module - Nutzbare Speicherkapazität in kWh | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die nutzbare Speicherkapazität (in kWh) der vorhandenen Speichereinheiten ein. | ja |  |

### 18. Sonstige Verbraucher - Technische Angaben - Art und Leistung

Titel: „Welches sonstige Verbrauchsgerät möchten Sie anmelden?“ – Bitte entnehmen Sie die folgenden Angaben dem Herstellerdatenblatt Ihres sonstigen Verbrauchers.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Sonstige Verbraucher - Art der Anlage | Control | Art des Verbrauchers | ja |  |
| Sonstige Anlagen - Elektrische Leistungsaufnahme in kW | InputCalculatorControl | Bitte geben Sie im folgenden die Anzahl sowie die elektrische Leistungsaufnahme je Anlage (in kW) ein. | ja |  |

### 19. Paragraf 14a Information - Ladeeinrichtung

Titel: „Modulauswahl für §14a Anlagen“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Hilfe Paragraph 14a Anlagen | Control | Ich benötige weitere Informationen zum §14a und den Modulen. |  |  |
| Unterschiedliche oder gleiche Module für alle Anlagen | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module` (Ich möchte unterschiedliche Module für meine Anlagen wählen.) |
| Alle Anlagen Modul 2 - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.), `Keine weitere §14a Anlage` (Keine weitere §14a Anlage anzumelden.) |
| Alle Anlagen Modul 2 - eine keine 14a - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Eine oder mehrere Anlagen keine 14a Anlage | Control | Es handelt sich bei einer oder mehrerer meiner Anlage(n) nicht um eine §14a Anlage. |  |  |
| Begründung - Text keine Paragraph 14a Anlage | Control | Begründung keine §14a Anlage | ja |  |

### 20. Paragraf 14a Information - Wärmepumpe

Titel: „Modulauswahl für §14a Anlagen“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Hilfe Paragraph 14a Anlagen | Control | Ich benötige weitere Informationen zum §14a und den Modulen. |  |  |
| Unterschiedliche oder gleiche Module für alle Anlagen | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.) |
| Alle Anlagen Modul 2 - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.), `Keine weitere §14a Anlage` (Keine weitere §14a Anlage anzumelden.) |
| Alle Anlagen Modul 2 - eine keine 14a - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Eine oder mehrere Anlagen keine 14a Anlage | Control | Es handelt sich bei einer oder mehrerer meiner Anlage(n) nicht um eine §14a Anlage. |  |  |
| Begründung - Text keine Paragraph 14a Anlage | Control | Begründung keine §14a Anlage | ja |  |

### 21. Paragraf 14a Information - Anlagen zur Raumkühlung

Titel: „Modulauswahl für §14a Anlagen“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Hilfe Paragraph 14a Anlagen | Control | Ich benötige weitere Informationen zum §14a und den Modulen. |  |  |
| Unterschiedliche oder gleiche Module für alle Anlagen | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.) |
| Alle Anlagen Modul 2 - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.), `Keine weitere §14a Anlage` (Keine weitere §14a Anlage anzumelden.) |
| Alle Anlagen Modul 2 - eine keine 14a - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Eine oder mehrere Anlagen keine 14a Anlage | Control | Es handelt sich bei einer oder mehrerer meiner Anlage(n) nicht um eine §14a Anlage. |  |  |
| Begründung - Text keine Paragraph 14a Anlage | Control | Begründung keine §14a Anlage | ja |  |

### 22. Paragraf 14a Information - Speicher

Titel: „Modulauswahl für §14a Anlagen“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Hilfe Paragraph 14a Anlagen | Control | Ich benötige weitere Informationen zum §14a und den Modulen. |  |  |
| Unterschiedliche oder gleiche Module für alle Anlagen | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.) |
| Alle Anlagen Modul 2 - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a | Control |  | ja | `Alle Anlagen Modul 1` (Ich wähle für alle Anlagen Modul 1.), `Alle Anlagen Modul 2` (Ich wähle für alle Anlagen Modul 2.), `Alle Anlagen Modul 1 & 3` (Ich wähle für alle Anlagen Modul 1 und Modul 3.), `Unterschiedliche Module je Anlage` (Ich möchte unterschiedliche Module für meine Anlagen wählen.), `Keine weitere §14a Anlage` (Keine weitere §14a Anlage anzumelden.) |
| Alle Anlagen Modul 2 - eine keine 14a - Kenntnisnahme Zähler Modul | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |
| Eine oder mehrere Anlagen keine 14a Anlage | Control | Es handelt sich bei einer oder mehrerer meiner Anlage(n) nicht um eine §14a Anlage. |  |  |
| Begründung - Text keine Paragraph 14a Anlage | Control | Begründung keine §14a Anlage | ja |  |

### 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung

Titel: „Modulauswahl für §14a Anlagen - Ladeeinrichtung“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Ladeeinrichtung - Modulauswahl | Control | Bitte wählen Sie ein Modul für Ihre Ladeeinrichtung aus. | ja | `Modul 1` (Modul 1 - Pauschale Netzentgeltreduzierung), `Modul 2` (Modul 2 - Prozentuale Netzentgeltreduzierung), `Modul 1 & 3` (Modul 1 und Modul 3 - Variable Netzentgeltreduzierung), `Keine §14a Anlage` (Es handelt sich nicht um eine §14a Anlage.) |
| Ladeeinrichtung - Kenntnisnahme Modul 2 | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |

### 24. Paragraf 14a Auswahl Modul - Wärmepumpe

Titel: „Modulauswahl für §14a Anlagen - Wärmepumpe“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Wärmepumpe - Modulauswahl | Control | Bitte wählen Sie ein Modul für Ihre Wärmepumpe aus. | ja | `Modul 1` (Modul 1 - Pauschale Netzentgeltreduzierung), `Modul 2` (Modul 2 - Prozentuale Netzentgeltreduzierung), `Modul 1 & 3` (Modul 1 und Modul 3 - Variable Netzentgeltreduzierung), `Keine §14a Anlage` (Es handelt sich nicht um eine §14a Anlage.) |
| Wärmepumpe - Kenntnisnahme Modul 2 | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |

### 25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung

Titel: „Modulauswahl für §14a Anlagen - Anlagen zur Raumkühlung“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Anlagen zur Raumkühlung - Modulauswahl | Control | Bitte wählen Sie ein Modul für Ihre Anlage zur Raumkühlung aus. | ja | `Modul 1` (Modul 1 - Pauschale Netzentgeltreduzierung), `Modul 2` (Modul 2 - Prozentuale Netzentgeltreduzierung), `Modul 1 & 3` (Modul 1 und Modul 3 - Variable Netzentgeltreduzierung), `Keine §14a Anlage` (Es handelt sich nicht um eine §14a Anlage.) |
| Anlagen zur Raumkühlung - Kenntnisnahme Modul 2 | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |

### 26. Paragraf 14a Auswahl Modul - Speicher

Titel: „Modulauswahl für §14a Anlagen - Speicher“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Speicher - Modulauswahl | Control | Bitte wählen Sie ein Modul für Ihren Speicher aus. | ja | `Modul 1` (Modul 1 - Pauschale Netzentgeltreduzierung), `Modul 2` (Modul 2 - Prozentuale Netzentgeltreduzierung), `Modul 1 & 3` (Modul 1 und Modul 3 - Variable Netzentgeltreduzierung), `Keine §14a Anlage` (Es handelt sich nicht um eine §14a Anlage.) |
| Speicher - Kenntnisnahme Modul 2 | Control | Ich habe zur Kenntnis genommen, dass ich einen separaten Zähler für meine Verbrauchsanlage benötige. | ja |  |

### 27. Netzanschluss Zähler - Auswahl Modul 1 und 3

Titel: „Besitzen Sie bereits einen iMSys Zähler unter den die Anlage angeschlossen werden kann?“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Modul 1 und 3 - vorhandener iMSys Zähler | Control |   | ja | `Ja, Anschluss an vorhandenen iMSys Zähler` (Ja, die Anlage soll an einen vorhandenen iMSys Zähler angeschlossen werden.), `Nein, es wird ein iMSys Zähler benötigt` (Nein, es wird ein iMSys Zähler benötigt.) |
| Modul 3 -  Wie lautet die iMSys Zählernummer | Control | Zählernummer | ja |  |

### 28. Netzanschluss Zähler - nicht 14a

Titel: „Soll die angemeldete Anlage, die nicht von den §14a Regelungen betroffen ist, an einen vorhanden Zähler angeschlossen werden?“ – Nicht §14a Anlage: Anlagen mit einer Leistung kleiner 4,2 kW, Elektrische Wärmeerzeuger (außer Wärmepumpe), sonstige Verbrauchsanlagen sowie Anlagen, die unter eine Sonderregelungen für §14a Anlagen fallen

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Allgemein - Anlage an vorhandenen Zähler | Control |  | ja | `Ja` (Ja, die Anlage soll an einen vorhandenen Zähler angeschlossen werden.), `Nein` (Nein, die Anlage soll an einen separaten Zähler angeschlossen werden.) |
| Keine Paragraph 14 Anlage - Wie lautet die Zählernummer | Control | Zählernummer | ja |  |

### 29. Upload sonstiger Dokumente

Titel: „Upload sonstiger Dokumente“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Weitere Dokumente hochladen | Control | Haben Sie noch weitere Dokumente, die Sie hochladen möchten? |  | `Ja` (Ja, ich möchte weitere Dokumente hochladen.), `Nein` (Nein, ich habe keine weiteren Dokumente zum hochladen. ) |
| Upload sonstiger Dokumente | UploadPanelControl | Sie können hier bis zu 5 weitere Dokumente hochladen. | ja |  |

### 30. Zusammenfassung

Titel: „Zusammenfassung Ihrer Angaben“ – Bitte prüfen Sie Ihre Angaben in der Übersicht auf Richtigkeit. Möchten Sie eine Angabe korrigieren? Über "Bearbeiten" können Sie Ihre Eingaben ändern.

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Zusammenfassung der Eingaben | SummaryControl |  |  |  |
| Einwilligung - Anmeldung Netzbetreiber | ConsentsControl |  | ja |  |
| Einwilligung - Datenschutzerklärung | ConsentsControl |  | ja |  |
| Anmerkung AntragsstellerIn | Control | Ihre Nachricht an uns |  |  |

### 31. Abschluss

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Abschluss | ConfirmationMessageControl | Vielen Dank! |  |  |

### 32. Nichtverfügbarkeit

Titel: „Wir entschuldigen uns!“

| Feld (journey_data-Key) | Typ | Beschriftung | Pflicht | Auswahl |
|---|---|---|---|---|
| Ermittlung Netzbetreiber | SecondaryActionBarControl |  |  |  |

## Übersprungene Schritte (SkipStep-Regeln)

| Bedingung | Übersprungene Schritte |
|---|---|
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::CONTNOT::%%Wärmepumpe%%//VC//` | 14. Wärmepumpe - Technische Angaben - Art und Leistung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>20. Paragraf 14a Information - Wärmepumpe |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::CONTNOT::%%Ladeeinrichtung%%//VC//` | 13. Ladeeinrichtung - Technische Angaben - Leistung<br>11. Ladeeinrichtung - Allgemeine Angaben - Nutzung und Art<br>10. Ladeeinrichtungen - Allgemeine Angaben - Bestehende Ladeeinrichtungen<br>12. Ladeeinrichtung - Allgemeine Angaben - bidirektionales Laden und Lastmanagement<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>19. Paragraf 14a Information - Ladeeinrichtung |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::CONTNOT::%%Sonstige Verbrauchsanlage%%//VC//` | 18. Sonstige Verbraucher - Technische Angaben - Art und Leistung |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::CONTNOT::%%Anlagen zur Raumkühlung%%//VC//` | 15. Anlagen zur Raumkühlung - Technische Angaben - Art und Leistung<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::CONTNOT::%%Elektrische Wärmeerzeuger%%//VC//` | 16. Elektrische Wärmeerzeuger - Technische Angaben - Art und Leistung |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::CONTNOT::%%Speicher%%//VC//` | 17. Speicher - Technische Angaben - Art und Leistung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>22. Paragraf 14a Information - Speicher |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::EXACTMATCH::%%Elektrische Wärmeerzeuger%%//VC//` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>19. Paragraf 14a Information - Ladeeinrichtung<br>20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::EXACTMATCH::%%Sonstige Verbrauchsanlage%%//VC//` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>19. Paragraf 14a Information - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Neuer Schritt/Ladeeinrichtung - Nutzung der Anlage$$::=::%%Öffentliche Nutzung%%//VC//` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>19. Paragraf 14a Information - Ladeeinrichtung<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Willkommen!/Verbrauchsanlage - Anlagentyp$$::EXACTMATCH::%%Elektrische Wärmeerzeuger///Sonstige Verbrauchsanlage%%//VC//` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>19. Paragraf 14a Information - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Neuer Schritt8599/Art der Anlage$$::CONTNOT::%%Erzeugungsanlage%%//VC//` | 6. Erzeugungsanlage - Auswahl des Anlagentyps<br>7. Erzeugungsanlage - PV - Technische Angaben - Leistung<br>8. Erzeugungsanlage - Generator - Technische Angaben - Leistung |
| `$$Neuer Schritt8599/Art der Anlage$$::CONTNOT::%%Speicher / Verbrauchsanlagen%%//VC//` | 9. Verbrauchsanlage - Auswahl des Anlagentyps<br>10. Ladeeinrichtungen - Allgemeine Angaben - Bestehende Ladeeinrichtungen<br>11. Ladeeinrichtung - Allgemeine Angaben - Nutzung und Art<br>12. Ladeeinrichtung - Allgemeine Angaben - bidirektionales Laden und Lastmanagement<br>13. Ladeeinrichtung - Technische Angaben - Leistung<br>14. Wärmepumpe - Technische Angaben - Art und Leistung<br>15. Anlagen zur Raumkühlung - Technische Angaben - Art und Leistung<br>16. Elektrische Wärmeerzeuger - Technische Angaben - Art und Leistung<br>17. Speicher - Technische Angaben - Art und Leistung<br>18. Sonstige Verbraucher - Technische Angaben - Art und Leistung<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>28. Netzanschluss Zähler - nicht 14a<br>19. Paragraf 14a Information - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Neuer Schritt8833/Erzeugungsanlage - Anlagentyp$$::NOTIN::%%PV-Anlage%%//VC//` | 7. Erzeugungsanlage - PV - Technische Angaben - Leistung |
| `$$Neuer Schritt8833/Erzeugungsanlage - Anlagentyp$$::NOTIN::%%KWK-Anlage///Biomasse-Anlage///Windkraft-Anlage///Sonstige Anlage///Wasserkraft-Anlage%%//VC//` | 8. Erzeugungsanlage - Generator - Technische Angaben - Leistung |
| `$$Neuer Schritt 26151/Ladeeinrichtung - Installierte erste Leistung in kW$$::<::%%4.2%%//VC//==numberInput==` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>19. Paragraf 14a Information - Ladeeinrichtung |
| `$$Neuer Schritt4256/Wärmepumpe - Netzbezugsleistung in KW$$::<::%%4.2%%//VC//==numberInput==` | 24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>20. Paragraf 14a Information - Wärmepumpe |
| `$$Neuer Schritt6890/Anlagen zur Raumkühlung - Elektrische Leistungsaufnahme in kW$$::<::%%4.2%%//VC//==numberInput==` | 25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung |
| `$$Kopie von Wärmepumpe Details/Speicher - mindest Wirkleistung in kW$$::<::%%4.2%%//VC//` | 26. Paragraf 14a Auswahl Modul - Speicher<br>22. Paragraf 14a Information - Speicher |
| `$$Neuer Schritt8599/Anschluss an Nieder- oder Mittelspannung$$::=::%%Mittelspannung%%//VC//` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>19. Paragraf 14a Information - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Module für alle Anlagen$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Alle Anlagen Modul 1 & 3%%//VC//` | 21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>20. Paragraf 14a Information - Wärmepumpe<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Keine weitere §14a Anlage%%//` | 20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Module für alle Anlagen$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Alle Anlagen Modul 1 & 3%%//VC//` | 21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Keine weitere §14a Anlag` | 21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Module für alle Anlagen$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Alle Anlagen Modul 1 & 3%%//VC//` | 22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Keine weitere §14a Anl` | 22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Keine weitere §14a Anlage%%//VC//` | 20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Keine weitere §14a Anlage%%//VC//` | 21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Keine weitere §14a Anlage%%//VC//` | 22. Paragraf 14a Information - Speicher<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 2/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Keine weitere §14a Anlage%%//VC//` | 23. Paragraf 14a Auswahl Modul - Ladeeinrichtung<br>24. Paragraf 14a Auswahl Modul - Wärmepumpe<br>25. Paragraf 14a Auswahl Modul - Anlagen zur Raumkühlung<br>26. Paragraf 14a Auswahl Modul - Speicher<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Unterschiedliche Module%%//VC//` | 20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Unterschiedliche Module je Anlage%%//VC//` | 21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Unterschiedliche Module je Anlage%%//VC//` | 22. Paragraf 14a Information - Speicher |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Unterschiedliche Module je Anlage%%//VC//` | 20. Paragraf 14a Information - Wärmepumpe<br>21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Unterschiedliche Module je Anlage%%//VC//` | 21. Paragraf 14a Information - Anlagen zur Raumkühlung<br>22. Paragraf 14a Information - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Unterschiedliche Module je Anlage%%//VC//` | 22. Paragraf 14a Information - Speicher |
| `$$Neuer Schritt4781/Ladeeinrichtung - Modulauswahl$$::IN::%%Keine §14a Anlage///Modul 2%%//VC//` | 27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Auswahl Modul - Ladeeinrichtung3684/Wärmepumpe - Modulauswahl$$::IN::%%Modul 2///Keine §14a Anlage%%//VC//` | 27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Auswahl Modul - WP NEU/Anlagen zur Raumkühlung - Modulauswahl$$::IN::%%Modul 2///Keine §14a Anlage%%//VC//` | 27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Auswahl Modul - WP NEU 1/Speicher - Modulauswahl$$::IN::%%Keine §14a Anlage///Modul 2%%//VC//` | 27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 2/Unterschiedliche oder gleiche Module für alle Anlagen$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 2/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::=::%%Alle Anlagen Modul 2%%//VC//` | 28. Netzanschluss Zähler - nicht 14a<br>27. Netzanschluss Zähler - Auswahl Modul 1 und 3 |
| `$$Kopie von Paragraf 14a Information - Wärmepumpe/Eine oder mehrere Anlagen keine 14a Anlage$$::=::%%false%%//VC//` | 28. Netzanschluss Zähler - nicht 14a |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung/Eine oder mehrere Anlagen keine 14a Anlage$$::=::%%false%%//VC//` | 28. Netzanschluss Zähler - nicht 14a |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 1/Eine oder mehrere Anlagen keine 14a Anlage$$::=::%%false%%//VC//` | 28. Netzanschluss Zähler - nicht 14a |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 2/Eine oder mehrere Anlagen keine 14a Anlage$$::=::%%false%%//VC//` | 28. Netzanschluss Zähler - nicht 14a |
| `$$Neuer Schritt8599/Art der Anlage$$::EXACTMATCH::%%Speicher / Verbrauchsanlagen%%//VC//` | 5. Erzeugungsanlage - Über den Installationsort |
| `$$Neuer Schritt 26151/Ladeeinrichtung - Installierte zweite Leistung in kW$$::<::%%4.2%%//VC//==numberInput==` | 19. Paragraf 14a Information - Ladeeinrichtung<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung |
| `$$Neuer Schritt 26151/Ladeeinrichtung - Installierte dritte Leistung in kW$$::<::%%4.2%%//VC//==numberInput==` | 19. Paragraf 14a Information - Ladeeinrichtung<br>23. Paragraf 14a Auswahl Modul - Ladeeinrichtung |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 2/Unterschiedliche oder gleiche Module für alle Anlagen$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Alle Anlagen Modul 1 & 3%%//VC//` | 26. Paragraf 14a Auswahl Modul - Speicher |
| `$$Kopie von Paragraf 14a Information - Ladeeinrichtung 2/Unterschiedliche oder gleiche Modul - eine oder mehrere nicht 14a$$::IN::%%Alle Anlagen Modul 1///Alle Anlagen Modul 2///Keine weitere §14a Anl` | 26. Paragraf 14a Auswahl Modul - Speicher |
