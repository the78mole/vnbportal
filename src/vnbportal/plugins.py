"""Plugin-Schnittstelle für Netzbetreiber-Module.

Ein Modul ist eine Unterklasse von `Operator`, angemeldet als Entry-Point:

    [project.entry-points."vnbportal.operators"]
    estw = "vnbportal.operators.estw:EstwOperator"

Der Kern (CLI, Konfiguration, Ablage, Bestätigung) ist für alle Module gleich; ein Modul
implementiert nur die Befehle, die sein Portal kann. Nicht implementierte Befehle melden
`NotSupportedError`.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any, ClassVar

from vnbportal.capture import Capture
from vnbportal.config import OperatorConfig
from vnbportal.exceptions import NotSupportedError

ENTRY_POINT_GROUP = "vnbportal.operators"

PROCESSES: dict[str, str] = {
    "anmeldung": "Anmeldung einer Erzeugungs-/Verbrauchsanlage",
    "netzanschluss": "Gleichzeitig benötigte Leistung am Netzanschluss",
    "e.1": "E.1 Antragstellung",
    "e.2": "E.2 Datenblatt Erzeugungsanlage",
    "e.3": "E.3 Datenblatt Speicher",
    "e.4": "E.4 Einheitenzertifikate",
    "e.5": "E.5 Inbetriebsetzungsprotokoll Übergabestation",
    "e.8": "E.8 Inbetriebsetzungsprotokoll Erzeugungsanlage/Speicher",
    "zaehlermeldung": "Zählermeldung",
    "fertigmeldung": "Fertigmeldung (z. B. steuerbare Verbrauchseinrichtung)",
}
"""Gemeinsames Prozessvokabular (Kürzel → Beschreibung). Module geben an, welche sie können."""


@dataclass
class Result:
    data: Any
    text: str | None = None


Confirm = Callable[[str, str], bool]
"""`confirm(frage, erwartete_eingabe)` – True nur, wenn die Eingabe exakt passt."""


@dataclass
class Context:
    config: OperatorConfig
    cache_dir: Path
    interactive: bool = True
    headed: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


class Operator:
    name: ClassVar[str] = ""
    title: ClassVar[str] = ""
    processes: ClassVar[tuple[str, ...]] = ()
    transport: ClassVar[str] = "http"
    """`http`: direkte HTTP-Requests. `browser`: Playwright (Extra `vnbportal[browser]`),
    headless oder mit `--headed` sichtbar."""
    login_mode: ClassVar[str] = "http"
    """`http`: Login ohne Browser (API, Formular-POST). `interactive`: Der Mensch meldet sich
    grafisch im Browser an (Bot-Schutz, Captcha, 2FA); das Modul übernimmt danach die Sitzung."""

    def login(self, ctx: Context) -> Result:
        raise NotSupportedError(f"{self.name}: login nicht unterstützt")

    def requests(self, ctx: Context, *, short: bool = False) -> Result:
        raise NotSupportedError(f"{self.name}: requests nicht unterstützt")

    def show(self, ctx: Context, vorgang: str, *, workflow: bool = False) -> Result:
        raise NotSupportedError(f"{self.name}: show nicht unterstützt")

    def tasks(self, ctx: Context, vorgang: str | None = None) -> Result:
        raise NotSupportedError(f"{self.name}: tasks nicht unterstützt")

    def documents(self, ctx: Context) -> Result:
        raise NotSupportedError(f"{self.name}: documents nicht unterstützt")

    def schema(self, ctx: Context, process: str) -> Result:
        raise NotSupportedError(f"{self.name}: Eingabe-Schema für {process} noch nicht vorhanden")

    def template(self, ctx: Context, process: str) -> Result:
        """JSON mit Platzhaltern für alle Felder des Prozesses (Eingabe für `submit -f`)."""
        raise NotSupportedError(f"{self.name}: kein Template für {process}")

    def vorhaben(self) -> dict[str, Any]:
        """Vorhaben für `plan` (Kürzel → Definition), meist per `vnbportal.plan.load_vorhaben` aus YAML."""
        raise NotSupportedError(f"{self.name}: noch keine Vorhaben-Checklisten")

    def submit(
        self,
        ctx: Context,
        process: str,
        vorgang: str | None,
        data: dict[str, Any],
        *,
        dry_run: bool,
        capture: Capture | None,
        confirm: Confirm,
    ) -> Result:
        raise NotSupportedError(f"{self.name}: Absenden von {process} noch nicht implementiert")


def normalize_process(process: str) -> str:
    """`E.8`, `e8`, `E8` → `e.8`; sonst klein geschrieben."""
    value = process.strip().lower()
    match = re.fullmatch(r"e\.?(\d)", value)
    return f"e.{match.group(1)}" if match else value


def available_operators() -> dict[str, EntryPoint]:
    """Alle installierten Netzbetreiber-Module, nach Kürzel sortiert (nicht geladen)."""
    return {ep.name: ep for ep in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda ep: ep.name)}


def load_operator(ep: EntryPoint) -> Operator:
    obj = ep.load()
    operator = obj() if isinstance(obj, type) else obj
    if not isinstance(operator, Operator):
        raise TypeError(f"Entry-Point {ep.name} liefert kein vnbportal.plugins.Operator")
    return operator
