"""ESTW als `vnbportal`-Modul."""

from __future__ import annotations

import getpass
from typing import Any, ClassVar

from vnbportal.exceptions import VnbportalError
from vnbportal.operators.estw.auth import login as cognito_login
from vnbportal.operators.estw.auth import refresh as cognito_refresh
from vnbportal.operators.estw.client import EstwClient
from vnbportal.operators.estw.formatting import flatten_requests, format_result, render_requests
from vnbportal.operators.estw.tokens import TokenSet, TokenStore
from vnbportal.plugins import Context, Operator, Result

USERNAME_ALIASES = ("ESTW_EMAIL",)
PASSWORD_ALIASES = ("ESTW_PASSWORD",)

OPEN_STATUSES = ("ASSIGNED", "IN_PROGRESS")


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
    processes: ClassVar[tuple[str, ...]] = (
        "anmeldung",
        "netzanschluss",
        "e.2",
        "e.3",
        "zaehlermeldung",
        "fertigmeldung",
        "e.8",
    )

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
            raise VnbportalError("Nicht eingeloggt - zuerst 'vnbportal estw login' ausfuehren.")

        def relogin(expired: TokenSet) -> TokenSet:
            username = ctx.config.get("username", *USERNAME_ALIASES)
            password = ctx.config.get("password", *PASSWORD_ALIASES)
            if username and password:
                return cognito_login(username, password)
            if username:
                return cognito_refresh(expired, username=username)
            raise VnbportalError("Token abgelaufen - 'vnbportal estw login' erneut ausfuehren.")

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
