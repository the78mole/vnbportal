"""ESTW als `vnbportal`-Modul."""

from __future__ import annotations

import getpass
import json
from datetime import UTC, datetime
from importlib import resources
from typing import Any, ClassVar

from vnbportal.capture import Capture
from vnbportal.exceptions import NotSupportedError, VnbportalError
from vnbportal.operators.estw.auth import login as cognito_login
from vnbportal.operators.estw.auth import refresh as cognito_refresh
from vnbportal.operators.estw.client import EstwClient
from vnbportal.operators.estw.formatting import flatten_requests, format_result, render_requests
from vnbportal.operators.estw.journeys.fields import build_template, extract_spec, require_valid
from vnbportal.operators.estw.tokens import TokenSet, TokenStore
from vnbportal.plan import load_vorhaben
from vnbportal.plugins import Confirm, Context, Operator, Result

USERNAME_ALIASES = ("ESTW_EMAIL",)
PASSWORD_ALIASES = ("ESTW_PASSWORD",)

OPEN_STATUSES = ("ASSIGNED", "IN_PROGRESS")

JOURNEYS: dict[str, str] = {
    "anmeldung": "c12ddf80-af32-11f0-8266-2305e8c26a79",
    "netzanschluss": "89e16100-af32-11f0-8c65-ad6e96050d95",
    "e.2": "8a4aaa20-af32-11f0-85e8-b36b10aa3dc4",
    "e.3": "8a3a5670-af32-11f0-b9d4-0f8028f45c3f",
    "zaehlermeldung": "c299a480-af32-11f0-b625-7d042aff62ed",
    "fertigmeldung": "bde54430-af32-11f0-8266-2305e8c26a79",
    "e.8": "8a45a110-af32-11f0-b064-0d60f38f56ba",
}
"""Prozess → epilot-Journey-ID (Stand 12/2026, aus den Workflows der Vorgänge)."""


def bundled_spec(process: str) -> dict[str, Any] | None:
    path = resources.files("vnbportal.operators.estw.journeys") / "specs" / f"{process}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def open_tasks(workflow_data: Any) -> list[dict[str, Any]]:
    """Offene Installateur-Aufgaben aus `workflows/linearized` (ein Workflow oder eine Liste).

    Eine Aufgabe zählt, wenn sie ein Schritt mit Status ASSIGNED/IN_PROGRESS ist und eine
    Installateur-Ansicht hat (`installer.enabled`). Mit `journey` wird sie im Portal über
    „Aufgabe erledigen“ als Journey eingereicht; ohne `journey` ist sie nur lesbar.
    """
    workflows = workflow_data if isinstance(workflow_data, list) else [workflow_data]
    found: list[dict[str, Any]] = []

    def walk(steps: list[dict[str, Any]], execution_id: str | None) -> None:
        for step in steps:
            if step.get("steps"):
                walk(step["steps"], execution_id)
            if step.get("type", "STEP") != "STEP" or step.get("status") not in OPEN_STATUSES:
                continue
            installer = step.get("installer") or {}
            if not installer.get("enabled"):
                continue
            journey = step.get("journey") or {}
            found.append(
                {
                    "task_id": step.get("id"),
                    "execution_id": execution_id,
                    "status": step.get("status"),
                    "name": step.get("name"),
                    "label": installer.get("label") or step.get("name"),
                    "journey_id": journey.get("journeyId"),
                    "journey_name": journey.get("name"),
                }
            )

    for workflow in workflows:
        if isinstance(workflow, dict):
            walk(workflow.get("flow") or [], workflow.get("wfExecId") or workflow.get("id"))
    return found


def render_tasks(vorgang: str, tasks: list[dict[str, Any]]) -> str:
    if not tasks:
        return f"{vorgang}: keine offenen Aufgaben"
    lines = [f"{vorgang}: {len(tasks)} offene Aufgabe(n)"]
    for task in tasks:
        kind = "Journey" if task["journey_id"] else "ohne Journey"
        lines.append(f"  {task['task_id']} | {task['status']} | {kind} | {task['label']}")
    return "\n".join(lines)


class EstwOperator(Operator):
    name: ClassVar[str] = "estw"
    title: ClassVar[str] = "ESTW – Erlanger Stadtwerke (Installateurportal, epilot)"
    processes: ClassVar[tuple[str, ...]] = tuple(JOURNEYS)

    # --- Zugang ---------------------------------------------------------------------
    def _store(self, ctx: Context) -> TokenStore:
        return TokenStore(ctx.cache_dir / "tokens.json")

    def _credentials(self, ctx: Context) -> tuple[str, str]:
        username = ctx.config.get("username", *USERNAME_ALIASES)
        password = ctx.config.get("password", *PASSWORD_ALIASES)
        if not username and ctx.interactive:
            username = input("E-Mail: ")
        if not password and ctx.interactive:
            password = getpass.getpass("Passwort: ")
        if not (username and password):
            raise VnbportalError("Zugangsdaten für estw fehlen (Konfiguration operators.estw oder Umgebung)")
        return username, password

    def _client(self, ctx: Context) -> EstwClient:
        store = self._store(ctx)
        tokens = store.load()
        if tokens is None:
            raise VnbportalError("Nicht eingeloggt - zuerst 'vnbportal estw login' ausführen.")

        def relogin(expired: TokenSet) -> TokenSet:
            username = ctx.config.get("username", *USERNAME_ALIASES)
            password = ctx.config.get("password", *PASSWORD_ALIASES)
            if username and password:
                return cognito_login(username, password)
            if username:
                return cognito_refresh(expired, username=username)
            raise VnbportalError("Token abgelaufen - 'vnbportal estw login' erneut ausführen.")

        return EstwClient(tokens, on_token_expired=relogin, token_store=store)

    def login(self, ctx: Context) -> Result:
        username, password = self._credentials(ctx)
        self._store(ctx).save(cognito_login(username, password))
        return Result(data={"login": "ok"}, text="Login erfolgreich.")

    # --- Lesen ----------------------------------------------------------------------
    def requests(self, ctx: Context, *, short: bool = False) -> Result:
        with self._client(ctx) as client:
            data = client.list_requests()
            ids = [item["_id"] for group in data.get("groups", []) for item in group.get("results", [])]
            workflows = client.list_request_workflows(ids) if ids else None
            own_contact_id = client.own_contact_id
        items = flatten_requests(data, workflows=workflows, own_contact_id=own_contact_id)
        return Result(data=data, text=render_requests(items, short=short))

    def show(self, ctx: Context, vorgang: str, *, workflow: bool = False) -> Result:
        with self._client(ctx) as client:
            opportunity_id = client.resolve_request_id(vorgang)
            data = client.get_request_workflow(opportunity_id) if workflow else client.get_request(opportunity_id)
        return Result(data=data, text=format_result(data))

    def tasks(self, ctx: Context, vorgang: str | None = None) -> Result:
        with self._client(ctx) as client:
            if vorgang:
                numbers = {client.resolve_request_id(vorgang): vorgang}
            else:
                listing = client.list_requests()
                numbers = {
                    item["_id"]: item.get("opportunity_number", item["_id"])
                    for group in listing.get("groups", [])
                    for item in group.get("results", [])
                }
            result = {numbers[oid]: open_tasks(client.get_request_workflow(oid)) for oid in numbers}
        text = "\n".join(render_tasks(number, tasks) for number, tasks in result.items() if tasks or vorgang)
        return Result(data=result, text=text or "Keine offenen Aufgaben.")

    def documents(self, ctx: Context) -> Result:
        with self._client(ctx) as client:
            data = client.list_documents()
        return Result(data=data, text=format_result(data))

    # --- Vorhaben ----------------------------------------------------------------------
    def vorhaben(self) -> dict[str, Any]:
        return load_vorhaben("vnbportal.operators.estw", processes=self.processes)

    # --- Templates und Prüfung ---------------------------------------------------------------
    def load_spec(self, ctx: Context, process: str) -> tuple[dict[str, Any], str]:
        """Feldbeschreibung des Prozesses: live aus der Journey-Konfiguration, wenn eingeloggt,
        sonst die zuletzt live geholte (Cache) oder die gebündelte Fassung."""
        journey_id = JOURNEYS.get(process)
        if journey_id is None:
            raise NotSupportedError(f"estw: Prozess {process} unbekannt")
        cache = ctx.cache_dir / "journeys" / f"{process}.json"
        live_error = None
        if self._store(ctx).load() is not None:
            try:
                with self._client(ctx) as client:
                    spec = extract_spec(client.get_journey_config(journey_id))
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(spec, ensure_ascii=False))
                return spec, "live aus der epilot-Journey-Konfiguration"
            except VnbportalError as exc:
                live_error = exc
        note = f" (live nicht möglich: {live_error})" if live_error else ""
        if cache.exists():
            stamp = datetime.fromtimestamp(cache.stat().st_mtime, tz=UTC).astimezone().strftime("%Y-%m-%d %H:%M")
            return json.loads(cache.read_text()), f"Cache vom {stamp}{note}"
        spec = bundled_spec(process)
        if spec is not None:
            return spec, f"gebündeltes Schema{note}"
        raise NotSupportedError(
            f"estw: Für {process} gibt es kein gebündeltes Schema. Erst 'vnbportal estw login', "
            f"dann wird es live aus der Journey-Konfiguration erzeugt{note}."
        )

    def template(self, ctx: Context, process: str) -> Result:
        spec, source = self.load_spec(ctx, process)
        data = build_template(spec, operator=self.name, process=process, source=source, example_vorgang="ESTW-1234")
        return Result(data=data)

    def schema(self, ctx: Context, process: str) -> Result:
        spec, source = self.load_spec(ctx, process)
        return Result(data={"quelle": source, **spec})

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
        spec, source = self.load_spec(ctx, process)
        current = str(data.get("vorgang") or "")
        if vorgang and (not current or current.startswith("<")):
            data = {**data, "vorgang": vorgang}
        elif vorgang and current != vorgang:
            raise VnbportalError(
                f"Vorgangsnummer widersprüchlich: Kommandozeile {vorgang}, Eingabedatei {current}. Bitte eine korrigieren."
            )
        require_valid(data, spec)
        if capture is not None:
            capture.write_json({"prozess": process, "quelle": source, "eingabe": data}, step="eingabe")
        if not dry_run:
            raise NotSupportedError("estw: Absenden ist noch nicht implementiert, nur die Prüfung (Dry-Run)")
        filled = sum(len(v) for k, v in data.items() if isinstance(v, dict) and k != "_meta")
        text = (
            f"Dry-Run {self.name} {process} {data['vorgang']}: Eingaben gültig ({filled} Felder, Schema: {source}). "
            "Nichts gesendet."
        )
        return Result(data={"dry_run": True, "gueltig": True, "felder": filled}, text=text)
