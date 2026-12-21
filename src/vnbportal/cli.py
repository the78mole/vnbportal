"""Kommandozeile `vnbportal`.

    vnbportal operators
    vnbportal config show
    vnbportal estw login
    vnbportal estw requests [-s]
    vnbportal estw show ESTW-1234 [-w]
    vnbportal estw tasks [ESTW-1234]
    vnbportal estw documents
    vnbportal estw schema e.8
    vnbportal estw submit e.8 ESTW-1234 -f e8.yaml [--capture DIR] [--senden]

`-j/--json` und `--config` stehen vor dem Kommando. `submit` ist standardmäßig ein Dry-Run;
echt abgeschickt wird nur mit `--senden` und nach Eingabe der Vorgangsnummer.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

from vnbportal import __version__
from vnbportal.capture import Capture
from vnbportal.config import Config
from vnbportal.exceptions import VnbportalError
from vnbportal.paths import cache_dir
from vnbportal.plugins import PROCESSES, Context, Operator, Result, available_operators, load_operator


def confirm_by_typing(question: str, expected: str) -> bool:
    """Bestätigung nur durch exaktes Eintippen von `expected` (z. B. der Vorgangsnummer)."""
    if not sys.stdin.isatty():
        return False
    answer = input(f"{question}\nZum Bestätigen '{expected}' eintippen: ").strip()
    return answer == expected


def _load_data(args: argparse.Namespace) -> dict[str, Any]:
    if args.data and args.file:
        raise VnbportalError("-d und -f schließen sich aus")
    if args.data:
        text, is_json = args.data, True
    elif args.file:
        path = Path(args.file)
        text, is_json = path.read_text(), path.suffix == ".json"
    else:
        raise VnbportalError("Eingabedaten fehlen (-d JSON oder -f Datei)")
    try:
        data = json.loads(text) if is_json else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise VnbportalError(f"Eingabedaten nicht lesbar: {exc}") from exc
    if not isinstance(data, dict):
        raise VnbportalError("Eingabedaten müssen ein Objekt (Schlüssel/Wert) sein")
    return data


def _emit(args: argparse.Namespace, result: Result) -> None:
    if args.json or result.text is None:
        print(json.dumps(result.data, indent=2, ensure_ascii=False))
    else:
        print(result.text)


def run_operator_command(args: argparse.Namespace, operator: Operator, config: Config) -> Result:
    ctx = Context(config=config.operator(operator.name), cache_dir=cache_dir(operator.name))
    command = args.op_command
    if command == "login":
        return operator.login(ctx)
    if command == "requests":
        return operator.requests(ctx, short=args.short)
    if command == "show":
        return operator.show(ctx, args.vorgang, workflow=args.workflow)
    if command == "tasks":
        return operator.tasks(ctx, args.vorgang)
    if command == "documents":
        return operator.documents(ctx)
    if command == "schema":
        _check_process(operator, args.process)
        return operator.schema(ctx, args.process)
    if command == "submit":
        _check_process(operator, args.process)
        data = _load_data(args)
        capture_dir = args.capture or config.capture_dir
        capture = (
            Capture(capture_dir, operator=operator.name, process=args.process, vorgang=args.vorgang)
            if capture_dir
            else None
        )
        return operator.submit(
            ctx, args.process, args.vorgang, data, dry_run=not args.senden, capture=capture, confirm=confirm_by_typing
        )
    raise VnbportalError(f"Unbekannter Befehl {command}")


def _check_process(operator: Operator, process: str) -> None:
    if process not in operator.processes:
        known = ", ".join(operator.processes) or "-"
        raise VnbportalError(f"{operator.name} kennt den Prozess {process!r} nicht (bekannt: {known})")


def _add_operator_parser(sub: argparse._SubParsersAction, name: str, help_text: str) -> None:
    p = sub.add_parser(name, help=help_text)
    p.set_defaults(operator=name)
    ops = p.add_subparsers(dest="op_command", required=True)
    ops.add_parser("login", help="Einloggen und Token cachen")
    q = ops.add_parser("requests", help="Eigene Vorgänge auflisten")
    q.add_argument("-s", "--short", action="store_true", help="Nur eine Zeile je Vorgang")
    q = ops.add_parser("show", help="Einen Vorgang anzeigen")
    q.add_argument("vorgang", help="Vorgangsnummer (z. B. ESTW-1234) oder interne ID")
    q.add_argument("-w", "--workflow", action="store_true", help="Workflow statt Stammdaten")
    q = ops.add_parser("tasks", help="Offene Aufgaben (alle Vorgänge oder einer)")
    q.add_argument("vorgang", nargs="?")
    ops.add_parser("documents", help="Eigene Dokumente auflisten")
    q = ops.add_parser("schema", help="Eingabe-Schema eines Prozesses ausgeben")
    q.add_argument("process", help=f"Prozess ({', '.join(PROCESSES)})")
    q = ops.add_parser("submit", help="Prozess einreichen (Standard: Dry-Run)")
    q.add_argument("process")
    q.add_argument("vorgang", nargs="?", help="Vorgangsnummer (bei Neuanmeldungen leer)")
    q.add_argument("-d", "--data", help="Eingabedaten als JSON-String")
    q.add_argument("-f", "--file", help="Eingabedaten als JSON- oder YAML-Datei")
    q.add_argument("--capture", metavar="DIR", help="Ablageordner (Platzhalter {date} {nb} {process} {vorgang})")
    q.add_argument("--senden", action="store_true", help="Wirklich absenden (sonst nur Dry-Run)")


def build_parser(operator_names: dict[str, str]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vnbportal", description="Client für Installateurportale von Netzbetreibern")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-j", "--json", action="store_true", help="JSON statt Text ausgeben")
    parser.add_argument("--config", help="Pfad zur Konfiguration (Standard ~/.config/vnbportal/config.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("operators", help="Installierte Netzbetreiber-Module auflisten")
    c = sub.add_parser("config", help="Konfiguration anzeigen")
    c.add_argument("action", choices=["show", "path"])
    for name, help_text in operator_names.items():
        _add_operator_parser(sub, name, help_text)
    return parser


def main(argv: list[str] | None = None) -> int:
    entry_points = available_operators()
    parser = build_parser({name: f"Netzbetreiber {name}" for name in entry_points})
    args = parser.parse_args(argv)
    try:
        if args.command == "operators":
            if not entry_points:
                print("Keine Netzbetreiber-Module installiert.")
            for name, ep in entry_points.items():
                print(f"{name}\t{ep.value}")
            return 0
        config = Config.load(args.config)
        if args.command == "config":
            if args.action == "path":
                print(config.path or "(keine Konfigurationsdatei)")
            else:
                ops = (config.data.get("operators") or {}).keys()
                shown = {
                    "path": str(config.path) if config.path else None,
                    "capture": config.data.get("capture") or {},
                    "vault": config.vault_settings,
                    "operators": {name: config.operator(name).describe() for name in ops},
                }
                print(yaml.safe_dump(shown, allow_unicode=True, sort_keys=False).rstrip())
            return 0
        operator = load_operator(entry_points[args.operator])
        _emit(args, run_operator_command(args, operator, config))
    except VnbportalError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
