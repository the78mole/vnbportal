# ESTW: Portal-Prozesse ohne Browser (HTTP-Journeys)

Stand: 21.12.2026. Konzept für das Modul `vnbportal.operators.estw`, das Absenden ist **noch nicht implementiert**. Übernommen aus [estw-client PR #1](https://github.com/the78mole/estw-client/pull/1). Allgemeine Architektur (Kern, Plugins, Ablage, Konfiguration): [../../architecture.md](../../architecture.md). Grundlage sind
[`journey-eza-vba.md`](journey-eza-vba.md) und Browser-Mitschnitte (Zählermeldung 14.12.,
Fertigmeldung und E8 vom 15.12.2026, alle an einem echten Antrag). Die Mitschnitte liegen
nicht im Repo, sie werden erst anonymisiert.

Ziel: Die Portal-Prozesse, die bisher im Browser (von Hand oder per Claude in Chrome)
durchgeklickt werden, sollen sich aus der CLI `vnbportal estw` heraus vorbereiten, prüfen und nach
ausdrücklicher Freigabe absenden lassen. Dafür braucht es nur reine HTTPS-Requests, keinen
Browser und kein Playwright.

## 1. Was wir schon wissen

### 1.1 Alle Prozesse sind epilot-Journeys mit demselben Submit

Jeder Prozess im Installateurportal ist eine **epilot-Journey**, die das Portal als
cross-origin iframe (`journey.epilot.io`) öffnet. Beim Ausfüllen gibt es **keine**
Backend-Requests (außer Datei-Uploads und Analytics). Erst „Absenden“ schreibt etwas. Der
Aufbau ist bei allen mitgeschnittenen Journeys gleich, nur die Schritte und Felder ändern sich.

| Prozess | Journey-ID | Auslöser | Mitschnitt |
|---|---|---|---|
| Anmeldung EZA & VBA (Teil 1) | `c12ddf80-af32-11f0-8266-2305e8c26a79` | „Neuer Antrag“ (keine Task) | nur Bundle-Analyse + Ergebnis (`journey-eza-vba.md`) |
| Gleichzeitig benötigte Leistung am Netzanschluss | `89e16100-af32-11f0-8c65-ad6e96050d95` | Workflow-Task | **fehlt** |
| E.2 Datenblatt Erzeugungsanlage (PV) | `8a4aaa20-af32-11f0-85e8-b36b10aa3dc4` | Workflow-Task | **fehlt** |
| E.3 Datenblatt Speicher | `8a3a5670-af32-11f0-b9d4-0f8028f45c3f` | Workflow-Task | **fehlt** |
| Zählermeldung (Niederspannung) | `c299a480-af32-11f0-b625-7d042aff62ed` | Workflow-Task | Konfiguration + Ergebnis, Submit-Body **nicht** |
| Fertigmeldung Verbrauchsanlage (§14a) | `bde54430-af32-11f0-8266-2305e8c26a79` | Workflow-Task | **vollständig** |
| E.8 Inbetriebnahmeprotokoll EZA/Speicher | `8a45a110-af32-11f0-b064-0d60f38f56ba` | Workflow-Task | **vollständig, mit Uploads** |

Die Journey-IDs der Tasks stehen nicht fest im Code, sondern kommen aus dem Workflow (siehe 1.3).
Die Tabelle dient nur zur Orientierung und als Testdaten-Schlüssel.

### 1.2 Authentifizierung

- `estw login` holt per Cognito-SRP (pycognito) das **id_token**. Das reicht für die
  `customer-portal-api` und für `journey-config` (getestet).
- Der Submit trägt `authorization: Bearer <Portal-Token>`. Im Mitschnitt ist der Header
  entfernt. Die Journey-App bekommt ihn per `postMessage` vom Portal (`parentAuthContext=true`).
  **Annahme:** Das ist dasselbe Cognito-id_token. **Zu prüfen** (siehe Lücken, L1).
- `file.sls.epilot.io/v1/files/public/upload` läuft **ohne** Auth, nur mit
  `x-ivy-org-id: 8509716`.
- Der S3-`PUT` auf die presigned URL braucht keine Auth (Signatur steckt in der URL).
- `settings.publicToken` der Journey-Konfiguration ist ein Journey-Token für
  `PRIVATE`-Journeys. Es wird für unseren Weg vermutlich nicht gebraucht. Es kommt nie ins
  Repo und nicht in Logs.

Tokens, presigned URLs und Signaturen werden nie geloggt oder gespeichert, auch nicht im
Dry-Run-Output (siehe 4.4).

### 1.3 Task und IDs ermitteln

Was das Portal ins iframe gibt und im Submit unter `journey_context` landet:

| Feld | Herkunft ohne Browser |
|---|---|
| `opportunity_id` | `resolve_request_id("ESTW-<Nr>")` (vorhanden) |
| `wf_execution_id` | Workflow aus `get_request_workflow()`: Feld `id`/`wfExecId` der Execution |
| `wf_task_id` | `flow[].steps[].id` des Schritts (Task) |
| `journeyId` | `task.journey.journeyId` desselben Schritts |
| `contact_id`, `relation_id`, `_logged_in_contact` | eigener Kontakt, `custom:contact_entity_id` im id_token (`EstwClient.own_contact_id`) |
| `origin` | fest `INSTALLER_PORTAL` |
| `portal_page`, `portal_block` | IDs der Portal-Seite bzw. des Blocks mit dem „Aufgabe erledigen“-Button. **Herkunft offen** (L3) |
| `journey_session_id` | clientseitig erzeugte Zufalls-ID (16 Zeichen), gleichzeitig `index_tag` der Uploads |
| `journey_revision`, `journey_revision_id`, `journey_tags` | aus der Journey-Konfiguration |
| `fetched_entities` | vorbefüllte Opportunity-Attribute, siehe 1.5 |
| `datadog_session_id`, `journey_app_version`, `journey_engine_version`, `embedded_in`, `journey_url_used` | Telemetrie bzw. Kosmetik, vermutlich optional (L4) |

Eine Task ist für uns bearbeitbar, wenn im Workflow gilt: `type == "STEP"`,
`status == "ASSIGNED"` (bzw. `IN_PROGRESS`), `journey.journeyId` gesetzt und
`installer.enabled`. Der Portal-Text dazu lautet immer „… indem Sie auf ‚Aufgabe erledigen‘
klicken“. **„Aufgabe erledigen“ ist also kein eigener Endpunkt, sondern startet die Journey
der Task.** Das Backend schließt die Task selbst, sobald eine Submission mit passendem
`wf_task_id`/`wf_execution_id` eingeht (beobachtet bei Zählermeldung, Fertigmeldung und E8:
Task danach `COMPLETED`).

Daneben gibt es Tasks **ohne** Journey, die uns zugewiesen sind, z. B. „Terminvereinbarung
durch Elektriker: Auftrag konnte nicht terminiert werden …“. Wie das Portal diese schließt,
wissen wir nicht (L5). Sie bleiben in der ersten Ausbaustufe nur lesbar.

### 1.4 Ablauf beim Absenden (aus Fertigmeldung und E8)

```
(je Datei, schon beim Auswählen)
1. POST https://file.sls.epilot.io/v1/files/public/upload
   Header: x-ivy-org-id: 8509716, content-type: application/json   (ohne Auth)
   Body:   {filename, mime_type, index_tag: <journey_session_id>,
            metadata: {journey_session_id}}
   → 201 {s3ref: {bucket, key: "8509716/temp/<session>/<uuid>/<filename>"}, upload_url}
2. PUT <upload_url>   Body = Dateiinhalt, content-type = mime_type
   → 200

(beim Absenden)
3. POST file.sls.epilot.io/v1/files/public/upload
   Body: {filename: "<YYYY-M-D-H-mm>-fallback.json", mime_type: "application/json"}
4. PUT <upload_url>   Body = Schattenkopie {"step-<i>-<Feld>": Wert, …, referrer, submissionPayload}
5. POST https://submission.sls.epilot.io/v1/submission/submissions
   Header: authorization: Bearer <Token>, content-type: application/json
   → 201, leerer Body
6. (Portal) GET opportunities/{id} und workflows/linearized neu laden
```

Schritt 3/4 (Fallback-Kopie) ist vermutlich nur eine Absicherung der Journey-App. Ob der
Submit ohne `_fallback` angenommen wird, ist offen (L4). Wir bilden ihn zunächst nach.

### 1.5 Aufbau des Submission-Body

```jsonc
{
  "organization_id": "8509716",
  "source_type": "journey",
  "source_id": "<journeyId>",
  "journey_submit_id": "<uuid4, clientseitig>",
  "opt_ins": [],
  "entities": [{
    "_schema": "submission",
    "submission_type": "general_request",
    "journey_name": "<name aus Konfiguration>",
    "language": "de",
    "runtime_entities": ["OPPORTUNITY"],
    "steps": [ {"<Feld-Key>": <Wert>, …}, … ],   // ein Objekt je Konfig-Schritt, auch {} für leere/übersprungene
    "_block_values": { "<blockId>": <Wert>, … },  // dieselben Werte, nach Block-UUID
    "_choice_texts": [ {}, {"<Feld>": "<angezeigter Text>"}, … ],
    "_displayConditionsStatus": { "<i>/<Feld>": {"display": bool, "trigger": "<i>/<Feld>"} },
    "_historyIndexes": [0, 1, …],                   // tatsächlich besuchte Schritte
    "_progressSession": {…},                        // Zwischenstand, vermutlich optional
    "consents": { "<topic>": {"agreed": true, "topic": …, "text": <Markdown aus Konfig>, "time": <ISO>} },
    "files": [ {bucket, key, filename, s3ref, _tags, shared_with_end_customer, relation_tags}, … ],
    "journey_context": { …siehe 1.3… },
    "mapped_entities": {}, "line_items": [], "redeemedPromoCodes": [], "_validation_warnings": [],
    "_fallback": { "s3ref": {…} }
  }]
}
```

Wertformate (Fertigmeldung, E8, Zählermeldung-Ergebnis):

| Control | Format |
|---|---|
| Text, Einfachauswahl | String. Auswahl als **Kurzwert** aus der Konfiguration, der lange UI-Text steht in `_choice_texts` |
| Mehrfachauswahl | Liste von Strings |
| Zahl | `{"numberInput": "4.6", "numberUnit": "kVA"}` (Punkt als Dezimaltrenner, String) |
| Rechner (InputCalculator) | `{numberInput, numberUnit, devices: "<Text>", _isValid: true}` |
| Datum | `{"startDate": "YYYY-MM-DD", "endDate": null, "_isValid": true}` |
| Checkbox | `true`/`false` |
| EntityAttributeControl (vorbefüllt aus der Opportunity) | `{newValue, oldValue, entityId: <opportunity_id>, slug: "opportunity"}` |
| Upload | Liste `{file_name, file_size, original_name, file_type, s3ref, _tags: [<Feldtag>]}` |
| Consent | siehe oben, zusätzlich `_isValid: true` im Schritt |

`fetched_entities.opportunity_id` enthält die Opportunity-Attribute, die die Journey zum
Vorbefüllen liest. Diese Attribute liefert auch `get_request()`. Welche Felder genau
gebraucht werden, steht in den EntityAttributeControls der Konfiguration.

### 1.6 Journey-Konfiguration

`GET https://journey-config.sls.epilot.io/v1/journey/configuration/{journeyId}?source=journey`
(Bearer id_token) liefert Schritte, Blöcke (`uischema`, Block-IDs), JSON-Schema je Schritt
(Feld-Keys, Enums, `required`), Regeln (`logics`: `DspBlock`, `SkipStep`, `NavStep`),
Consent-Texte und `revision`. Daraus lässt sich der Body fast vollständig ableiten. Hart
codiert wird nur, was der Nutzer eingibt.

## 2. Lücken in den Mitschnitten

| # | Lücke | Wie schließen |
|---|---|---|
| L1 | Welcher Bearer beim Submit: Cognito-id_token oder ein eigenes Journey-/Portal-Token? | Beim nächsten Browser-Submit Token-Claims vergleichen (nur `iss`/`aud`/`token_use`, nicht das Token speichern); alternativ JS-Bundle (`parentAuthContext`-Handler) lesen |
| L2 | Submit-Body von **Leistung am Netzanschluss, E.2, E.3** und **Anmeldung** | Bei der nächsten Gelegenheit mit CDP-Logger mitschneiden (wie Fertigmeldung/E8). Vorher: Konfiguration per `journey-config` ziehen und als Fixture ablegen |
| L3 | `portal_page`/`portal_block`: woher, und prüft das Backend sie? | Portal-Konfiguration (`customer-portal-api …/pages`) durchsuchen; Test-Submit ohne beide Felder ist **nicht** erlaubt (würde echte Daten senden), daher nur aus Mitschnitt/Bundle klären |
| L4 | Pflichtfelder des Submits: `_fallback`, `_progressSession`, `_displayConditionsStatus`, Telemetrie-Felder | Bundle (`ActionBarControl-*.js`, `screenEngine-*.js`) lesen. Im Zweifel alles nachbilden |
| L5 | Tasks ohne Journey (z. B. „Auftrag konnte nicht terminiert werden“) schließen | Klick im Portal mitschneiden (vermutlich `customer-portal-api` oder `workflows`-Endpunkt) |
| L6 | Uploads an Antrag/Opportunity, die nicht über eine Journey laufen (Dokumente-Reiter) | später, falls nötig |
| L7 | Bekommt der Submit eine ID zurück (201 mit leerem Body)? | Nein. Erfolg nur über Task-Status prüfbar (Polling `workflows/linearized`) |
| L8 | Wie verhält sich das Backend bei doppeltem Submit derselben Task? | Nicht testen. Clientseitig verhindern (Task muss `ASSIGNED` sein, Lock-Datei je Task) |

Am meisten fehlt also für **E.2, E.3 und Leistung am Netzanschluss**. Davon haben wir nur
Journey-ID und Endergebnis im Workflow, aber weder Konfiguration noch Body. Die Anmeldung ist
aus dem Bundle rekonstruiert, ihr echter Body ist ebenfalls nicht mitgeschnitten.

## 3. Vorschlag: CLI-Befehle

```
vnbportal estw tasks [ESTW-0000]        # offene, uns zugewiesene Aufgaben (alle Vorgänge oder einer)
vnbportal estw show ESTW-0000 -w        # Workflow mit Aufgaben, Journey-IDs, Status
vnbportal estw schema e.8               # Eingabe-Schema bzw. YAML-Vorlage eines Prozesses

vnbportal estw submit e.8 ESTW-0000 -f e8.yaml \
     [--capture <Kundenordner>] [--senden]
```

`tasks`, `show`, `requests`, `documents` und `login` sind umgesetzt, `schema` und `submit`
sind als Befehle vorhanden, melden aber noch „nicht implementiert“. Uploads stehen als Pfade im
YAML (`uploads:`), nicht als eigene Optionen.

`<task>` ist die Task-ID oder ein Kürzel. Kürzel auf Journey-ID abbilden, nicht auf Tasknamen:

| Kürzel | Prozess |
|---|---|
| `anmeldung` | Anmeldung EZA & VBA (ohne Task, erzeugt neuen Antrag) |
| `netzanschluss` | Gleichzeitig benötigte Leistung am Netzanschluss |
| `e2`, `e3`, `e8` | Datenblätter E.2/E.3, Inbetriebnahmeprotokoll E.8 |
| `zaehlermeldung` | Zählermeldung |
| `fertigmeldung` | Fertigmeldung Verbrauchsanlage |

Gibt es für das Kürzel keine offene Task am Antrag, bricht `submit` ab (außer `anmeldung`).
Bei mehreren passenden Tasks muss die Task-ID angegeben werden.

### 3.1 Ablauf von `vnbportal estw submit`

1. Login/Token prüfen. Antrag auflösen, Workflow laden, Task suchen (Status `ASSIGNED`).
2. Journey-Konfiguration laden. Revision mit der Revision vergleichen, für die das Mapping
   getestet ist. Bei Abweichung **Warnung und Abbruch** (Override `--accept-revision N`).
3. YAML validieren: Feld-Keys, Enums, Pflichtfelder, Zahlen/Datumsformat, nach den Regeln
   (`SkipStep`/`DspBlock`) sichtbare Schritte bestimmen. Unbekannte Keys sind ein Fehler.
4. Body bauen (ohne Uploads), Zusammenfassung erzeugen (Text + PDF, siehe 3.3).
5. **Dry-Run** (Standard, ohne `--senden`):
   Body (ohne Tokens) und Zusammenfassung schreiben, nichts hochladen, nichts senden.
6. Sonst: Zusammenfassung zeigen und **interaktiv bestätigen** lassen: alle Consent-Texte
   einzeln anzeigen, je Haken `j/N`, dann „Jetzt verbindlich an ESTW senden? (Vorgangsnummer
   eintippen)“. Ohne Terminal (kein TTY) wird nie gesendet.
7. Uploads (1.4, Schritte 1–2), Fallback (3–4), Submit (5).
8. Erfolgskontrolle: Workflow neu laden, bis die Task `COMPLETED` ist (max. ~60 s). Sonst
   Warnung „Submit angenommen (201), Task noch offen“, **kein** zweiter Versuch.
9. Ablage im Kundenordner (`--capture`, siehe Architektur): Zusammenfassung als PDF, Body als JSON (ohne Tokens und
   presigned URLs), Protokoll. Dateinamen nach dem Schema aus dem Netzbetreiber-Skill:
   `YYYY-MM-DD_HH-mm_estw_<Prozess>_<NN>_<Schritt>.<ext>`, z. B.
   `2026-12-21_19-05_estw_e.8_01_zusammenfassung.pdf`. Das ersetzt bei HTTP-Prozessen die
   Screenshots je Seite, die es bei Browser-Automatisierung gibt.

### 3.2 Eingabeformat (YAML je Prozess)

Feld-Keys sind die Labels der Konfiguration, nicht Python-Namen. So bleiben die Tippfallen
(doppelte Leerzeichen, Leerzeichen am Ende) im Mapping und nicht im YAML. Je Prozess gibt es
ein kleines Mapping `kurzer_name → Feld-Key`, das gegen die Konfiguration geprüft wird.

```yaml
# e8.yaml - Beispiel mit Platzhaltern
prozess: e8
antrag: ESTW-XXXX
anlage:
  scheinleistung_kva: 4.6
  wirkleistung_kw: 4.6
  modulleistung_kwp: 5.5
  netzeinspeiseleistung_unveraendert: true
pruefungen:
  uebereinstimmung_e2_e3: true
  vor_und_inbetriebsetzungspruefung: true
  wirkleistungsbegrenzung_60_prozent: true
  reduzierte_wirkleistung_kw: 3.3
na_schutz:
  art: integriert
  hersteller: <Hersteller>
  typ: <Typ>
  zerez_id: ZE-XXXX-XXXX-XXXX
  u_max_v: 253
symmetrie:
  modus: einphasig_aufteilung
  l1_kva: 0
  l2_kva: 0
  l3_kva: 4.6
blindleistung: "Q(U)"
heimspeicher: true
inbetriebsetzung: 2026-12-10
uploads:
  uebersichtsschaltplan: plaene/<datum>-<kunde>.pdf
  zaehlerschrank: [img/<datum>_Zaehlerschrank.jpg]
  weitere: [img/<datum>_Zaehler-1.8.0.jpg, img/<datum>_Zaehler-2.8.0.jpg]
# Consents werden NICHT im YAML gesetzt, sondern bei der Bestätigung abgefragt.
```

Vorbefüllte Felder (EntityAttributeControl) übernimmt `submit` aus der Opportunity. Wer einen
Wert ändern will, gibt ihn explizit an. Dann ist `newValue != oldValue`, und die Zusammenfassung
markiert die Änderung.

### 3.3 Zusammenfassung als PDF

Die Journey zeigt vor dem Absenden eine Zusammenfassung. Für die Ablage erzeugt `estw` sie
selbst: Schritte mit sichtbaren Feldern (Label + angezeigter Wert aus `_choice_texts`),
Uploads mit Dateiname/Größe, Consent-Texte, Kopf mit Vorgangsnummer, Task, Journey-Revision und
Zeitpunkt. Umsetzung: Markdown → HTML → PDF (`weasyprint`, optionales Extra
`vnbportal[pdf]`), damit die Basis-Installation schlank bleibt.

## 4. Architektur

```
src/vnbportal/operators/estw/
  journeys/
    config.py      # JourneyConfig laden/cachen (~/.cache/estw-client/journeys/<id>-<rev>.json), Regeln auswerten
    values.py      # Wert-Encoder je Control-Typ (Zahl, Datum, Upload, EntityAttribute, Consent)
    builder.py     # SubmissionBuilder: steps, _block_values, _choice_texts, _displayConditionsStatus, files
    files.py       # Upload über file.sls.epilot.io + presigned PUT
    submit.py      # Fallback + POST submissions + Task-Polling
    processes/     # je Prozess: Mapping kurzer_name → Feld-Key, getestete Revision, YAML-Schema
      e8.py, fertigmeldung.py, zaehlermeldung.py, e2.py, e3.py, netzanschluss.py, anmeldung.py
  operator.py      # vorhanden: login, requests, show, tasks (open_tasks), documents
  summary.py       # Zusammenfassung Text/PDF
```

- Ein eigener `httpx.Client` je Host (customer-portal-api, journey-config, file, submission),
  alle aus `EstwClient` heraus, damit Token-Erneuerung (`_renew`) an einer Stelle bleibt.
- Der Builder ist rein funktional (Konfiguration + Eingabe + Opportunity → Body). Das macht ihn
  mit Fixtures testbar, ganz ohne Netz.
- Senden läuft nur über `submit.py`, und der Teil verlangt ein `Confirmation`-Objekt, das nur
  die CLI-Bestätigung erzeugt. Damit ist ein versehentlicher Submit aus Library-Code heraus
  ausgeschlossen.

## 5. Teststrategie

1. **Fixtures anonymisieren, bevor sie ins Repo kommen.** Die Mitschnitte (bisher lokal in
   `estw-client/tests/fixtures/`) sind nicht eingecheckt und enthalten Kundennamen (Dateinamen, Kontakt-Titel,
   Adressen), Opportunity-/Kontakt-UUIDs und Session-IDs. Ein Skript
   `scripts/anonymize_fixture.py` ersetzt sie durch stabile Platzhalter (`Kunde A`,
   `00000000-…-0001`). Erst dann committen.
2. **Golden-Tests für den Builder:** Konfiguration (Fixture) + YAML mit den damals
   eingegebenen Werten + Opportunity-Fixture → erzeugter Body muss mit
   `submission_request_body.json` übereinstimmen, mit Ausnahme der Zufalls- und Zeitfelder
   (`journey_submit_id`, `journey_session_id`, `time`, `_progressSession`, Telemetrie, S3-Keys).
   Zuerst für **Fertigmeldung** und **E8**, die vollständig vorliegen.
3. **Zählermeldung:** Round-Trip gegen `result_opportunity_after_submit.json`
   (`journey_data` + gemappte Attribute), bis ein echter Body vorliegt.
4. **HTTP-Replay mit `respx`:** Upload, PUT, Fallback, Submit und Task-Polling gegen die
   aufgezeichneten Antworten aus `requests.json`/`submit_requests.json`. Prüft Reihenfolge,
   Header (`x-ivy-org-id`, kein Auth beim Upload, Bearer beim Submit) und Fehlerfälle (4xx beim
   Upload → kein Submit; 201 + Task bleibt offen → Warnung, kein Retry).
5. **Regel-Engine:** Tests je `SkipStep`/`DspBlock`-Regel gegen `_displayConditionsStatus` und
   `_historyIndexes` der Mitschnitte.
6. **Konfigurations-Drift:** Ein optionaler Live-Test (`pytest -m live`, nur mit Login) lädt
   die aktuellen Konfigurationen und vergleicht Revision und Feld-Keys mit den Fixtures. Er
   sendet nie etwas.
7. **Kein Test schickt je eine echte Submission.** Der erste echte Submit je Prozess ist ein
   regulärer Kundenvorgang, von Daniel freigegeben und parallel per CDP mitgeschnitten, damit
   Body aus CLI und Browser verglichen werden können.

## 6. Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| epilot ändert Journey-App oder Submit-Format | Build aus Konfiguration statt hart codiert. Revisions-Check mit Abbruch. Drift-Test |
| ESTW ändert die Journey (neue Pflichtfelder, umbenannte Keys; Workflow nennt schon andere „Teil“-Nummern als die Konfiguration) | Revisions-Check, Validierung gegen `required` + Enums vor jedem Submit |
| Unvollständiger Body wird mit 201 angenommen, landet aber falsch in der Opportunity | Nach Submit `journey_data` und gemappte Attribute gegenlesen und Abweichungen melden. Bis ein Prozess so verifiziert ist, bleibt er „experimentell“ (zusätzliche Rückfrage) |
| Pflicht-Haken (Consents, z. B. VDE-Konformität, „Antrag korrekt“) sind rechtlich Erklärungen der verantwortlichen Elektrofachkraft | Nie im YAML oder per Default. Interaktiv, mit vollem Text, einzeln bestätigt. Es gibt keinen Schalter, der die Haken ersetzt |
| Versehentliches oder doppeltes Absenden | Dry-Run als Standard, Bestätigung mit eingetippter Vorgangsnummer, Task muss `ASSIGNED` sein, Lock je Task, kein automatischer Retry nach 201 |
| Daten fremder Kunden in Logs/Fixtures | Anonymisierung vor Commit. Keine Tokens/presigned URLs in Ausgaben. `--capture` schreibt nur in den angegebenen Ordner |
| Nutzungsbedingungen des Portals (inoffizieller Client) | wie bisher: nur eigener Account, eigene Vorgänge, keine Last (ein Submit pro Vorgang) |
| Uploads in `temp/` verfallen, wenn der Submit scheitert | Uploads erst unmittelbar vor dem Submit, nicht beim Validieren |

## 7. Reihenfolge der Umsetzung

1. **Lesen ohne Risiko:** `vnbportal estw tasks/show` (erledigt), `schema`
   (Konfiguration laden, cachen, Felder und Regeln anzeigen). Sofort nützlich zum Vorbereiten
   der Browser-Eingaben.
2. **Fixtures anonymisieren und einchecken**, Konfigurationen für Netzanschluss, E.2, E.3
   per `journey-config` nachladen und ablegen (schließt einen Teil von L2).
3. **Builder + Wert-Encoder + Regel-Engine** mit Golden-Tests für Fertigmeldung und E8.
4. **`vnbportal estw submit` (Dry-Run)** für Fertigmeldung und E8 inkl. Zusammenfassung (Text/PDF) und
   Ablage im Kundenordner.
5. **L1/L3/L4 klären** (Bundle lesen, beim nächsten Browser-Submit mitschneiden).
6. **Erster echter Submit Fertigmeldung** an einem regulären Vorgang (z. B. die nächste
   offene Fertigmeldung), nach Daniels Freigabe, mit parallelem Abgleich. Danach E8.
7. **Zählermeldung** (erst Body mitschneiden, dann wie 3–6).
8. **Netzanschluss, E.2, E.3** (Mitschnitt nötig, L2).
9. **Anmeldung EZA & VBA** (größte Journey, Personen-/Adressblöcke, PV-Daten mit ZEREZ),
   zuletzt.
10. Tasks ohne Journey (L5), falls es dafür einen Bedarf gibt.
