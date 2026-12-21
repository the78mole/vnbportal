"""Vorhaben-Checklisten: `vnbportal <nb> plan <vorhaben>` und `vnbportal check`.

Ein Vorhaben (z. B. `pv-speicher`) fasst zusammen, was bei einem Netzbetreiber für eine Anlage
zu tun ist: Checklistenpunkte (vorbereiten, vor Ort, Unterlagen, Portal, Abschluss) und die
Angaben, die dafür gebraucht werden. `plan` schreibt daraus eine JSON-Datei mit Platzhaltern in
den aktuellen Ordner, `check` zeigt, was darin noch offen ist.

Die Bausteine (Datengruppen und Punkte) sind netzbetreiber-neutral (`vorhaben/bausteine.yaml`).
Ein Modul legt in einer eigenen YAML-Datei fest, welche Vorhaben es kennt, welche Bausteine dazu
gehören und welche Portal-Prozesse in welcher Reihenfolge nötig sind.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from vnbportal.exceptions import VnbportalError
from vnbportal.plugins import PROCESSES

FORMAT = 1
DEFAULT_FILE = "vnbportal.json"
PHASES: dict[str, str] = {
    "vorbereiten": "Vorbereiten",
    "vor-ort": "Vor Ort",
    "unterlagen": "Unterlagen",
    "portal": "Portal",
    "abschluss": "Abschluss",
}
PLACEHOLDER = re.compile(r"^<(Pflicht|bedingt Pflicht|optional): .*>$", re.DOTALL)
TYPES = {"text": "Text", "zahl": "Zahl", "datum": "Datum JJJJ-MM-TT", "ja/nein": "true/false"}


def is_placeholder(value: Any) -> bool:
    return isinstance(value, str) and bool(PLACEHOLDER.match(value))


def _yaml_resource(package: str, name: str) -> dict[str, Any]:
    text = (resources.files(package) / name).read_text(encoding="utf-8")
    return yaml.safe_load(text) or {}


def load_bausteine() -> dict[str, Any]:
    return _yaml_resource("vnbportal.vorhaben", "bausteine.yaml")


def load_vorhaben(package: str, name: str = "vorhaben.yaml", *, processes: tuple[str, ...] = ()) -> dict[str, Any]:
    """Vorhaben eines Moduls laden und gegen die Bausteine prüfen (Tippfehler fallen sofort auf)."""
    definitions = _yaml_resource(package, name)
    bausteine = load_bausteine()
    for key, definition in definitions.items():
        for group in definition.get("daten") or []:
            if group not in bausteine["daten"]:
                raise VnbportalError(f"{package}/{name}: Vorhaben {key}: unbekannte Datengruppe {group!r}")
        for punkt in definition.get("punkte") or []:
            if punkt not in bausteine["punkte"]:
                raise VnbportalError(f"{package}/{name}: Vorhaben {key}: unbekannter Punkt {punkt!r}")
        for step in definition.get("prozesse") or []:
            if processes and step["prozess"] not in processes:
                raise VnbportalError(f"{package}/{name}: Vorhaben {key}: Prozess {step['prozess']!r} fehlt im Modul")
    return definitions


def placeholder(field: dict[str, Any]) -> str:
    if field.get("auswahl"):
        what = "Auswahl: " + " | ".join(str(c) for c in field["auswahl"])
    else:
        what = TYPES.get(field.get("typ", "text"), field.get("typ", "Text"))
        if field.get("einheit"):
            what += f" in {field['einheit']}"
    prefix = "Pflicht" if field.get("pflicht") else "optional"
    return f"<{prefix}: {field['label']} ({what})>"


def build_plan(
    nb: str, key: str, definition: dict[str, Any], *, bausteine: dict[str, Any], now: datetime | None = None
) -> dict[str, Any]:
    """Checkliste mit Platzhaltern für ein Vorhaben erzeugen (Inhalt der Datei `vnbportal.json`)."""
    now = now or datetime.now().astimezone()
    groups = definition.get("daten") or []

    punkt_ids: list[str] = []
    for group in groups:
        punkt_ids += bausteine["daten"][group].get("punkte") or []
    punkt_ids += definition.get("punkte") or []
    punkt_ids = list(dict.fromkeys(punkt_ids))

    known = {f"{g}.{f}" for g in groups for f in bausteine["daten"][g]["felder"]}
    items: list[dict[str, Any]] = []
    for punkt_id in punkt_ids:
        punkt = bausteine["punkte"][punkt_id]
        item: dict[str, Any] = {"id": punkt_id, "phase": punkt["phase"], "text": punkt["text"]}
        refs = [ref for ref in punkt.get("daten") or [] if ref in known]
        if refs:
            item["daten"] = refs
        item["erledigt"] = False
        items.append(item)
    for step in definition.get("prozesse") or []:
        process = step["prozess"]
        item = {
            "id": f"prozess:{process}",
            "phase": "portal",
            "text": f"{PROCESSES.get(process, process)} einreichen",
            "prozess": process,
        }
        if step.get("nach"):
            item["nach"] = [f"prozess:{p}" for p in step["nach"]]
        if step.get("wann"):
            item["wann"] = step["wann"]
        if step.get("optional"):
            item["optional"] = True
        item["erledigt"] = False
        items.append(item)
    order = list(PHASES)
    items.sort(key=lambda i: order.index(i["phase"]))

    daten = {
        group: {name: placeholder(field) for name, field in bausteine["daten"][group]["felder"].items()}
        for group in groups
    }
    return {
        "_meta": {
            "format": FORMAT,
            "nb": nb,
            "vorhaben": key,
            "titel": definition.get("titel", key),
            "erstellt": now.isoformat(timespec="minutes"),
            "hinweis": (
                "Platzhalter <…> ersetzen, erledigte Punkte auf true setzen, 'vnbportal check' zeigt den Stand. "
                "Optionale Angaben dürfen entfernt werden. Enthält Kundendaten: nur in der Projektakte ablegen."
            ),
        },
        "vorgang": "<optional: Vorgangsnummer, sobald vergeben>",
        "hinweise": definition.get("hinweise") or [],
        "checkliste": items,
        "daten": daten,
    }


def _value(plan: dict[str, Any], ref: str) -> Any:
    group, _, name = ref.partition(".")
    return ((plan.get("daten") or {}).get(group) or {}).get(name)


def _label(value: Any, ref: str) -> str:
    if is_placeholder(value):
        return value[1:-1].split(": ", 1)[1].rsplit(" (", 1)[0]
    return ref


def check_plan(plan: dict[str, Any], *, phase: str | None = None) -> dict[str, Any]:
    """Stand einer Checkliste: offene Punkte (mit fehlenden Angaben) und fehlende Pflichtangaben."""
    meta = plan.get("_meta") or {}
    if meta.get("format") != FORMAT or not isinstance(plan.get("checkliste"), list):
        raise VnbportalError("Keine vnbportal-Checkliste (erwartet _meta.format = 1 und eine checkliste)")
    if phase and phase not in PHASES:
        raise VnbportalError(f"Unbekannte Phase {phase!r} (bekannt: {', '.join(PHASES)})")
    items = plan["checkliste"]
    done = {i["id"] for i in items if i.get("erledigt") is True}
    open_items = []
    for item in items:
        if item.get("erledigt") is True or (phase and item.get("phase") != phase):
            continue
        entry = {k: item[k] for k in ("id", "phase", "text", "wann", "optional") if k in item}
        missing = [
            ref for ref in item.get("daten") or [] if _value(plan, ref) is None or is_placeholder(_value(plan, ref))
        ]
        if missing:
            entry["fehlt"] = [_label(_value(plan, ref), ref) for ref in missing]
        waiting = [dep for dep in item.get("nach") or [] if dep not in done]
        if waiting:
            entry["wartet_auf"] = [dep.removeprefix("prozess:") for dep in waiting]
        open_items.append(entry)
    missing_data = [
        f"{group}.{name}"
        for group, fields in (plan.get("daten") or {}).items()
        if isinstance(fields, dict)
        for name, value in fields.items()
        if isinstance(value, str) and value.startswith("<Pflicht:") and is_placeholder(value)
    ]
    vorgang = plan.get("vorgang")
    return {
        "nb": meta.get("nb"),
        "vorhaben": meta.get("vorhaben"),
        "titel": meta.get("titel"),
        "vorgang": None if is_placeholder(vorgang) else vorgang,
        "erledigt": len(done),
        "gesamt": len(items),
        "offen": open_items,
        "fehlende_pflichtangaben": missing_data,
    }


def render_check(result: dict[str, Any]) -> str:
    vorgang = f", Vorgang {result['vorgang']}" if result["vorgang"] else ""
    missing = len(result["fehlende_pflichtangaben"])
    head = f"{result['titel']} bei {result['nb']}{vorgang}: {result['erledigt']}/{result['gesamt']} erledigt"
    lines = [f"{head}, {missing} Pflichtangaben fehlen"]
    for phase, title in PHASES.items():
        entries = [e for e in result["offen"] if e["phase"] == phase]
        if not entries:
            continue
        lines.append(f"\n{title}")
        for entry in entries:
            extra = []
            if entry.get("optional"):
                extra.append("falls nötig")
            if entry.get("wartet_auf"):
                extra.append("wartet auf " + ", ".join(entry["wartet_auf"]))
            if entry.get("fehlt"):
                extra.append("fehlt: " + ", ".join(entry["fehlt"]))
            suffix = f"  ({'; '.join(extra)})" if extra else ""
            lines.append(f"  [ ] {entry['text']}{suffix}")
    if not result["offen"]:
        lines.append("Alles erledigt.")
    return "\n".join(lines)


def render_vorhaben(nb: str, definitions: dict[str, Any]) -> str:
    lines = []
    for key, definition in definitions.items():
        steps = " → ".join(
            f"({s['prozess']})" if s.get("optional") else s["prozess"] for s in definition.get("prozesse") or []
        )
        lines.append(f"{nb}\t{key}\t{definition.get('titel', key)}\t{steps}")
    return "\n".join(lines)


def read_plan(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise VnbportalError(
            f"{path} gibt es nicht. Zuerst 'vnbportal <nb> plan <vorhaben>' im Kundenordner ausführen."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VnbportalError(f"{path} ist kein gültiges JSON (Zeile {exc.lineno}: {exc.msg})") from exc
    if not isinstance(data, dict):
        raise VnbportalError(f"{path}: erwartet ein JSON-Objekt")
    return data


def write_plan(path: Path, plan: dict[str, Any], *, force: bool = False) -> None:
    if path.exists() and not force:
        raise VnbportalError(f"{path} gibt es schon (enthält evtl. Fortschritt). Mit --force überschreiben.")
    path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
