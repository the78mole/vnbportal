import base64
import json

import pytest

from vnbportal.config import OperatorConfig
from vnbportal.exceptions import NotSupportedError, VnbportalError
from vnbportal.operators.estw import operator as estw_operator
from vnbportal.operators.estw.journeys.fields import build_template, extract_spec, validate
from vnbportal.operators.estw.operator import EstwOperator, bundled_spec
from vnbportal.operators.estw.tokens import TokenSet, TokenStore
from vnbportal.plugins import Context


def _rich(text):
    tree = {"root": {"children": [{"type": "text", "text": text}]}}
    return base64.b64encode(json.dumps(tree).encode("utf-16-le")).decode()


# Kleine, erfundene Journey-Konfiguration im epilot-Format.
CONFIG = {
    "journeyId": "j-test",
    "name": "Test-Journey",
    "revisions": 3,
    "lastModifiedAt": "2026-12-01T00:00:00Z",
    "logics": [
        {
            "conditions": ["$$Neuer Schritt/Art$$::=::%%Zentral%%||VC||"],
            "actions": ["!TRUE!::DspBlock::##Neuer Schritt2/Gruppe Zentral##"],
        }
    ],
    "steps": [
        {
            "name": "Anlage",
            "schema": {
                "properties": {
                    "Art": {"type": "string", "enum": ["Integriert", "Zentral"]},
                    "Leistung": {"type": "object"},
                    "Typ": {"type": "object"},
                    "Weiter": {"type": "object"},
                },
                "required": ["Art", "Leistung"],
            },
            "uischema": {
                "type": "MainLinearLayout",
                "elements": [
                    [{"type": "Label", "scope": "#/properties/Info"}],
                    {"type": "Control", "scope": "#/properties/Art", "options": {"label": "Art des Schutzes"}},
                    {
                        "type": "NumberInputControl",
                        "scope": "#/properties/Leistung",
                        "options": {"fields": {"numberInput": {"label": "Leistung", "unit": {"label": "kW"}}}},
                    },
                    {
                        "type": "EntityAttributeControl",
                        "scope": "#/properties/Typ",
                        "options": {
                            "readOnly": True,
                            "additionalOptions": {"uischema": {"options": {"options": ["PV", "Wind"]}}},
                        },
                    },
                    {"type": "ActionBarControl", "scope": "#/properties/Weiter"},
                ],
            },
        },
        {
            "name": "Details",
            "schema": {"properties": {"Datum": {"type": "object"}, "Zentral Typ": {"type": "string"}}},
            "uischema": {
                "type": "MainLinearLayout",
                "elements": [
                    {
                        "type": "DatePickerControl",
                        "scope": "#/properties/Datum",
                        "options": {"required": True, "subtitle": _rich("Datum der Inbetriebsetzung")},
                    },
                    {
                        "type": "GroupLayout",
                        "scope": "#/properties/Gruppe Zentral",
                        "elements": [
                            {"type": "Control", "scope": "#/properties/Zentral Typ", "options": {"required": True}},
                        ],
                    },
                    {"type": "UploadPanelControl", "scope": "#/properties/Plan", "options": {"label": "Schaltplan"}},
                    {"type": "BooleanControl", "scope": "#/properties/Speicher"},
                    {"type": "ConsentsControl", "scope": "#/properties/Einwilligung"},
                ],
            },
        },
        {"name": "Danke", "schema": {}, "uischema": {"type": "MainLinearLayout", "elements": []}},
    ],
}


def spec():
    s = extract_spec(CONFIG)
    # BooleanControl hat kein Schema-Property im Test: Typ von Hand ergänzen
    return s


def test_extract_spec():
    s = spec()
    assert s["journey_id"] == "j-test" and s["revision"] == 3
    anlage, details, danke = s["steps"]
    assert [f["key"] for f in anlage["fields"]] == ["Art", "Leistung", "Typ"]
    assert anlage["fields"][0]["choices"] == ["Integriert", "Zentral"]
    assert anlage["fields"][1]["unit"] == "kW"
    assert anlage["fields"][2]["read_only"] is True
    datum, zentral, plan, _speicher = details["fields"]
    assert datum["label"] == "Datum der Inbetriebsetzung"
    assert zentral["condition"] == "Art = Zentral"
    assert plan["control"] == "UploadPanelControl"
    assert details["consents"] == ["Einwilligung"]
    assert danke["fields"] == []


def test_template():
    t = build_template(spec(), operator="estw", process="e.8", source="test", example_vorgang="ESTW-1234")
    assert t["_meta"]["bestaetigungen"] == ["Einwilligung"]
    assert t["vorgang"].startswith("<Pflicht: Vorgangsnummer")
    assert t["Anlage"] == {
        "Art": "<Pflicht: Art des Schutzes (Auswahl: Integriert | Zentral)>",
        "Leistung": "<Pflicht: Leistung (Zahl in kW)>",
    }
    assert t["Details"]["Datum"] == "<Pflicht: Datum der Inbetriebsetzung (Datum JJJJ-MM-TT)>"
    assert t["Details"]["Zentral Typ"] == "<bedingt Pflicht: Zentral Typ (Text; nur falls Art = Zentral)>"
    assert t["Details"]["Plan"] == ["<optional: Schaltplan (Dateipfad)>"]
    assert "Einwilligung" not in t["Details"]
    assert "Danke" not in t


def test_validate_template_and_filled():
    s = spec()
    t = build_template(s, operator="estw", process="e.8", source="test", example_vorgang="ESTW-1234")
    errors = validate(t, s)
    assert "vorgang: Vorgangsnummer fehlt" in errors
    assert "Anlage / Art: Pflichtfeld noch nicht ausgefüllt" in errors
    assert not any("Zentral Typ" in e for e in errors)  # nur bedingt Pflicht

    filled = {
        "vorgang": "ESTW-1234",
        "Anlage": {"Art": "Integriert", "Leistung": "4,6"},
        "Details": {"Datum": "2026-12-10", "Plan": ["plan.pdf"]},
    }
    assert validate(filled, s) == []

    # Pflichtfelder dürfen nicht einfach fehlen; ein übersprungener Schritt wird auf null gesetzt
    missing = {"vorgang": "ESTW-1234", "Anlage": {"Art": "Integriert"}}
    errors = validate(missing, s)
    assert "Anlage / Leistung: Pflichtfeld fehlt" in errors
    assert "Details / Datum: Pflichtfeld fehlt" in errors
    assert validate({**missing, "Anlage": {"Art": "Integriert", "Leistung": 4}, "Details": None}, s) == []

    bad = {
        "vorgang": "ESTW-1234",
        "Anlage": {"Art": "Sonstwas", "Leistung": "viel", "Neu": 1},
        "Details": {"Datum": "10.12.2026"},
        "Unbekannt": {},
        "Danke": "x",
    }
    errors = validate(bad, s)
    assert "Anlage / Art: 'Sonstwas' ist keine erlaubte Auswahl" in errors
    assert "Anlage / Leistung: keine Zahl" in errors
    assert "Anlage: unbekanntes Feld 'Neu'" in errors
    assert "Details / Datum: Datum als JJJJ-MM-TT angeben" in errors
    assert "Unbekannter Schritt 'Unbekannt'" in errors
    assert "Danke: erwartet ein Objekt mit Feldern" in errors


def test_bundled_specs_exist_for_known_bodies():
    for process in ("e.8", "fertigmeldung", "zaehlermeldung"):
        assert bundled_spec(process)["steps"]
    assert bundled_spec("e.2") is None


@pytest.fixture
def ctx(tmp_path):
    return Context(config=OperatorConfig(name="estw"), cache_dir=tmp_path, interactive=False)


def test_template_offline_uses_bundled(ctx):
    data = EstwOperator().template(ctx, "e.8").data
    assert data["_meta"]["quelle"] == "gebündeltes Schema"
    assert data["_meta"]["journey_id"] == estw_operator.JOURNEYS["e.8"]
    assert "Inbetriebsetzungsdatum" in json.dumps(data, ensure_ascii=False)


def test_template_unknown_without_bundle(ctx):
    with pytest.raises(NotSupportedError, match="login"):
        EstwOperator().template(ctx, "e.2")
    with pytest.raises(NotSupportedError):
        EstwOperator().load_spec(ctx, "e.9")


class LiveClient:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def get_journey_config(self, journey_id):
        assert journey_id == estw_operator.JOURNEYS["e.2"]
        return CONFIG


def test_template_live_and_cache(ctx, monkeypatch):
    TokenStore(ctx.cache_dir / "tokens.json").save(TokenSet(access_token="t"))
    op = EstwOperator()
    monkeypatch.setattr(op, "_client", lambda c: LiveClient())
    assert op.template(ctx, "e.2").data["_meta"]["quelle"].startswith("live")

    def broken(c):
        raise VnbportalError("offline")

    monkeypatch.setattr(op, "_client", broken)
    meta = op.template(ctx, "e.2").data["_meta"]
    assert meta["quelle"].startswith("Cache vom") and "offline" in meta["quelle"]
    assert op.schema(ctx, "e.2").data["journey_id"] == "j-test"


def test_submit_dry_run_validates(ctx, tmp_path):
    op = EstwOperator()
    data = {s["name"]: None for s in bundled_spec("fertigmeldung")["steps"]}
    result = op.submit(ctx, "fertigmeldung", "ESTW-1234", data, dry_run=True, capture=None, confirm=None)
    assert result.data["gueltig"] is True
    assert "Nichts gesendet" in result.text
    with pytest.raises(VnbportalError, match="noch nicht implementiert"):
        op.submit(ctx, "fertigmeldung", "ESTW-1234", data, dry_run=False, capture=None, confirm=None)
    with pytest.raises(VnbportalError, match="ungültig"):
        op.submit(ctx, "fertigmeldung", None, {"Gibtsnicht": {}}, dry_run=True, capture=None, confirm=None)


def test_submit_writes_capture(ctx, tmp_path):
    from vnbportal.capture import Capture

    cap = Capture(tmp_path / "ablage", operator="estw", process="e.8")
    data = {s["name"]: None for s in bundled_spec("e.8")["steps"]}
    EstwOperator().submit(ctx, "e.8", "ESTW-1234", data, dry_run=True, capture=cap, confirm=None)
    assert cap.written[0].name.endswith("_estw_e.8_01_eingabe.json")
