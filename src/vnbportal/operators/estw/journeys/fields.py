"""Felder einer epilot-Journey aus ihrer Konfiguration ableiten, Template bauen, Eingaben prüfen.

Die Konfiguration kommt von
`GET https://journey-config.sls.epilot.io/v1/journey/configuration/{journeyId}?source=journey`.
Daraus wird eine schlanke Feldbeschreibung („Spec“) erzeugt: Schritte mit Feld-Key, Control-Typ,
Beschriftung, Pflicht, Auswahlwerten und Einheit. Die Spec ist gebündelt (`specs/<prozess>.json`)
oder wird live erzeugt; Template und Validierung arbeiten nur auf der Spec.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Any

from vnbportal.exceptions import VnbportalError

LAYOUTS = {
    "GroupLayout",
    "VerticalLayout",
    "HorizontalLayout",
    "MainLinearLayout",
    "MainContentCartLayout",
    "GridLayout",
}
"""Container ohne eigenen Wert."""

NO_VALUE = {
    "Label",
    "ParagraphControl",
    "ImageControl",
    "AccordionControl",
    "ActionBarControl",
    "SecondaryActionBarControl",
    "LinkControl",
    "SummaryControl",
    "ConfirmationMessageControl",
}
"""Anzeige- und Navigationselemente."""

CONSENT = "ConsentsControl"
PLACEHOLDER = re.compile(r"^<(Pflicht|bedingt Pflicht|optional): .*>$", re.DOTALL)


def _rich_text(value: Any) -> Any:
    """Manche Labels sind base64-kodiertes Lexical-JSON (UTF-16LE). Daraus den Klartext holen."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9+/=]{40,}", value):
        return value
    try:
        tree = json.loads(base64.b64decode(value).decode("utf-16-le"))
    except (ValueError, UnicodeDecodeError):
        return value
    parts: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "text":
                parts.append(node.get("text", ""))
            for child in node.get("children") or []:
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(tree.get("root", tree) if isinstance(tree, dict) else tree)
    return " ".join(p.strip() for p in parts if p.strip())


def _label(options: dict[str, Any], fallback: str) -> str:
    fields = options.get("fields") or {}
    for value in fields.values() if isinstance(fields, dict) else fields:
        if isinstance(value, dict) and isinstance(value.get("label"), str) and value["label"]:
            return _rich_text(value["label"])
    for key in ("label", "attributeLabel", "subtitle", "title"):
        if isinstance(options.get(key), str) and options[key]:
            return _rich_text(options[key])
    return fallback


def _field(element: dict[str, Any], key: str, step_schema: dict[str, Any]) -> dict[str, Any]:
    control = element.get("type")
    options = element.get("options") or {}
    prop = (step_schema.get("properties") or {}).get(key) or {}
    required = key in set(step_schema.get("required") or []) or bool(options.get("required"))
    field: dict[str, Any] = {"key": key, "control": control, "label": _label(options, key), "required": required}

    choices = options.get("options") or prop.get("enum") or ((prop.get("items") or {}).get("enum"))
    if control == "EntityAttributeControl":
        inner = ((options.get("additionalOptions") or {}).get("uischema") or {}).get("options") or {}
        choices = inner.get("options") or choices
        field["prefilled"] = True
        field["read_only"] = bool(options.get("readOnly"))
    if choices and isinstance(choices, list) and all(isinstance(c, str) for c in choices):
        field["choices"] = choices
    if prop.get("type") == "array" and control != "UploadPanelControl":
        field["multiple"] = True
    if prop.get("type") == "boolean":
        field["boolean"] = True

    number = (options.get("fields") or {}).get("numberInput") if isinstance(options.get("fields"), dict) else None
    if control == "NumberInputControl" and isinstance(number, dict):
        unit = (number.get("unit") or {}).get("label")
        if unit:
            field["unit"] = unit
    return field


_DSP = re.compile(r"DspBlock::##[^/#]*/([^#]+)##")
_COND = re.compile(r"\$\$[^/$]*/([^$]+)\$\$::([^:]+)::%%(.*?)%%")


def display_conditions(config: dict[str, Any]) -> dict[str, str]:
    """Block-/Gruppenname → lesbare Bedingung, unter der er angezeigt wird (aus `logics`/DspBlock)."""
    result: dict[str, str] = {}
    for logic in config.get("logics") or []:
        conditions = []
        for cond in logic.get("conditions") or []:
            match = _COND.search(cond)
            if match:
                field, op, value = match.groups()
                conditions.append(f"{field} {op} {value}".replace("///", " oder "))
        for action in logic.get("actions") or []:
            match = _DSP.search(action)
            if match and conditions:
                text = " und ".join(conditions)
                name = match.group(1)
                result[name] = f"{result[name]} oder {text}" if name in result else text
    return result


def extract_spec(config: dict[str, Any]) -> dict[str, Any]:
    conditions = display_conditions(config)
    steps = []
    for index, step in enumerate(config.get("steps") or []):
        schema = step.get("schema") or {}
        fields: list[dict[str, Any]] = []
        consents: list[str] = []

        def walk(
            element: Any,
            inherited: str | None = None,
            schema: dict[str, Any] = schema,
            fields=fields,
            consents=consents,
        ) -> None:
            if isinstance(element, list):
                for child in element:
                    walk(child, inherited)
                return
            if not isinstance(element, dict):
                return
            control = element.get("type")
            key = (element.get("scope") or "").replace("#/properties/", "")
            group_name = (element.get("options") or {}).get("name") or key
            condition = conditions.get(group_name) or conditions.get(key) or inherited
            if key and control and control not in LAYOUTS and control not in NO_VALUE:
                if control == CONSENT:
                    consents.append(key)
                elif not any(f["key"] == key for f in fields):
                    field = _field(element, key, schema)
                    if condition:
                        field["condition"] = condition
                    fields.append(field)
            for child in element.get("elements") or []:
                walk(child, condition)

        walk(step.get("uischema") or {})
        steps.append(
            {"index": index, "name": step.get("name") or f"Schritt {index}", "fields": fields, "consents": consents}
        )
    return {
        "journey_id": config.get("journeyId"),
        "journey_name": config.get("name"),
        "revision": config.get("revisions"),
        "last_modified": config.get("lastModifiedAt"),
        "steps": steps,
    }


def _describe(field: dict[str, Any]) -> str:
    kind = field["control"]
    if field.get("choices"):
        what = "Auswahl: " + " | ".join(field["choices"])
        if field.get("multiple"):
            what = "Liste, " + what
    elif kind == "NumberInputControl":
        what = f"Zahl in {field['unit']}" if field.get("unit") else "Zahl"
    elif kind == "DatePickerControl":
        what = "Datum JJJJ-MM-TT"
    elif kind == "UploadPanelControl":
        what = "Dateipfad"
    elif field.get("boolean"):
        what = "true/false"
    else:
        what = "Text"
    if field.get("prefilled"):
        what += ", vorbefüllt aus dem Vorgang, nur bei Änderung angeben"
    if field.get("condition"):
        what += f"; nur falls {field['condition']}"
    if _strictly_required(field):
        prefix = "Pflicht"
    elif field["required"] and not field.get("prefilled"):
        prefix = "bedingt Pflicht"
    else:
        prefix = "optional"
    return f"<{prefix}: {field['label']} ({what})>"


def _strictly_required(field: dict[str, Any]) -> bool:
    """Pflicht im Template/bei der Prüfung: required, nicht vorbefüllt, nicht nur bedingt sichtbar."""
    return field["required"] and not field.get("prefilled") and not field.get("condition")


def build_template(spec: dict[str, Any], *, operator: str, process: str, source: str, example_vorgang: str) -> dict:
    template: dict[str, Any] = {
        "_meta": {
            "nb": operator,
            "prozess": process,
            "quelle": source,
            "journey_id": spec.get("journey_id"),
            "journey_name": spec.get("journey_name"),
            "revision": spec.get("revision"),
            "stand": spec.get("last_modified"),
            "hinweis": (
                "Platzhalter <…> ersetzen. Optionale Felder dürfen entfernt werden. Einen Schritt, "
                "den das Portal überspringt, auf null setzen. Bestätigungen werden beim Absenden "
                "einzeln abgefragt."
            ),
            "bestaetigungen": [c for step in spec["steps"] for c in step["consents"]],
        },
        "vorgang": f"<Pflicht: Vorgangsnummer, z. B. {example_vorgang}>",
    }
    for step in spec["steps"]:
        fields = [f for f in step["fields"] if not f.get("read_only")]
        if not fields:
            continue
        values: dict[str, Any] = {}
        for field in fields:
            placeholder = _describe(field)
            values[field["key"]] = [placeholder] if field["control"] == "UploadPanelControl" else placeholder
        template[step["name"]] = values
    return template


def validate(data: dict[str, Any], spec: dict[str, Any]) -> list[str]:
    """Fehlerliste für ausgefüllte Daten (leer = gültig). Gleiche Grundlage wie `build_template`."""
    errors: list[str] = []
    steps = {step["name"]: step for step in spec["steps"]}

    def is_placeholder(value: Any) -> bool:
        return isinstance(value, str) and bool(PLACEHOLDER.match(value))

    for name, values in data.items():
        if name in ("_meta", "vorgang"):
            continue
        if name not in steps:
            errors.append(f"Unbekannter Schritt {name!r}")
            continue
        if values is None:  # bewusst übersprungen
            continue
        if not isinstance(values, dict):
            errors.append(f"{name}: erwartet ein Objekt mit Feldern")
            continue
        fields = {f["key"]: f for f in steps[name]["fields"]}
        for key, value in values.items():
            field = fields.get(key)
            if field is None:
                errors.append(f"{name}: unbekanntes Feld {key!r}")
                continue
            items = value if isinstance(value, list) else [value]
            if any(is_placeholder(v) for v in items):
                if _strictly_required(field):
                    errors.append(f"{name} / {key}: Pflichtfeld noch nicht ausgefüllt")
                continue
            if field.get("choices"):
                bad = [v for v in items if v not in field["choices"]]
                if bad:
                    errors.append(f"{name} / {key}: {bad[0]!r} ist keine erlaubte Auswahl")
            if field["control"] == "DatePickerControl" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
                errors.append(f"{name} / {key}: Datum als JJJJ-MM-TT angeben")
            if field["control"] == "NumberInputControl" and not isinstance(value, int | float):
                try:
                    float(str(value).replace(",", "."))
                except ValueError:
                    errors.append(f"{name} / {key}: keine Zahl")
    for step in spec["steps"]:
        name = step["name"]
        if name in data and data[name] is None:
            continue
        given = data.get(name) if isinstance(data.get(name), dict) else {}
        for field in step["fields"]:
            if _strictly_required(field) and not field.get("read_only") and field["key"] not in given:
                errors.append(f"{name} / {field['key']}: Pflichtfeld fehlt")
    vorgang = data.get("vorgang")
    if vorgang is None or is_placeholder(vorgang):
        errors.append("vorgang: Vorgangsnummer fehlt")
    return errors


def require_valid(data: dict[str, Any], spec: dict[str, Any]) -> None:
    errors = validate(data, spec)
    if errors:
        raise VnbportalError("Eingabedaten ungültig:\n  " + "\n  ".join(errors))
