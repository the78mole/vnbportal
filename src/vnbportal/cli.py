"""Kommandozeile `vnbportal`.

    vnbportal operators
    vnbportal config show
    vnbportal estw login
    vnbportal estw requests [-s]
    vnbportal estw show ESTW-1234 [-w]
    vnbportal estw tasks [ESTW-1234]
    vnbportal estw documents
    vnbportal estw schema e.8
    vnbportal estw template e.8 [-o e8.json]
    vnbportal -n estw -p E.8 -t [-o e8.json]           # Kurzform für template
    vnbportal -n bayernwerk -p e.8 --recording-prompt  # Prompt für eine Aufnahme
    vnbportal estw submit e.8 ESTW-1234 -f e8.yaml [--capture DIR] [--senden]
    vnbportal plan                                     # Vorhaben aller Module
    vnbportal estw plan                                # Vorhaben von ESTW
    vnbportal estw plan pv-speicher [-o datei] [--force]  # Checkliste ./vnbportal.json
    vnbportal -n estw -v pv-speicher                   # Kurzform für plan
    vnbportal check [datei] [--phase vor-ort]          # offene Punkte und fehlende Angaben

`-j/--json` und `--config` stehen vor dem Kommando. Gibt es für Netzbetreiber oder Prozess
kein Template, gibt `template` einen Recording-Prompt aus (Exit-Code 3). `submit` ist standardmäßig ein Dry-Run;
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
from vnbportal import plan as planning
from vnbportal.capture import Capture
from vnbportal.config import Config
from vnbportal.exceptions import NotSupportedError, VnbportalError
from vnbportal.paths import cache_dir
from vnbportal.plugins import (
    PROCESSES,
    Context,
    Operator,
    Result,
    available_operators,
    load_operator,
    normalize_process,
)
from vnbportal.recording import recording_prompt

EXIT_NO_TEMPLATE = 3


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
    headed = args.headed or operator.login_mode == "interactive" and args.op_command == "login"
    ctx = Context(config=config.operator(operator.name), cache_dir=cache_dir(operator.name), headed=headed)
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
    if command == "template":
        return operator.template(ctx, args.process)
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
    q = ops.add_parser("template", help="JSON mit Platzhaltern für alle Felder eines Prozesses")
    q.add_argument("process")
    q.add_argument("-o", "--output", help="In Datei schreiben statt auf stdout")
    q.add_argument("--recording-prompt", action="store_true", help="Recording-Prompt statt Template ausgeben")
    q = ops.add_parser("plan", help="Checkliste für ein Vorhaben anlegen (ohne Vorhaben: Liste)")
    q.add_argument("vorhaben", nargs="?", help="z. B. pv-speicher; leer zeigt alle Vorhaben")
    q.add_argument("-o", "--output", help=f"Zieldatei (Standard ./{planning.DEFAULT_FILE})")
    q.add_argument("--force", action="store_true", help="Vorhandene Datei überschreiben")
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
    parser.add_argument("--headed", action="store_true", help="Browser-Module mit sichtbarem Fenster ausführen")
    parser.add_argument("--config", help="Pfad zur Konfiguration (Standard ~/.config/vnbportal/config.yaml)")
    short = parser.add_argument_group("Kurzform für Templates")
    short.add_argument("-n", "--nb", help="Netzbetreiber-Kürzel, z. B. estw")
    short.add_argument("-p", "--prozess", help="Prozess, z. B. E.8 (Groß-/Kleinschreibung egal)")
    short.add_argument("-t", "--template", action="store_true", help="Template (JSON mit Platzhaltern) ausgeben")
    short.add_argument("-o", "--output", help="Template in Datei schreiben")
    short.add_argument("--recording-prompt", action="store_true", help="Recording-Prompt ausgeben")
    short.add_argument(
        "-v", "--vorhaben", nargs="?", const="", help="Checkliste für ein Vorhaben anlegen (leer: Liste)"
    )
    short.add_argument("--force", action="store_true", help="Vorhandene Checkliste überschreiben")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("operators", help="Installierte Netzbetreiber-Module auflisten")
    sub.add_parser("plan", help="Vorhaben aller Module auflisten")
    c = sub.add_parser("check", help="Stand einer Vorhaben-Checkliste anzeigen")
    c.add_argument("file", nargs="?", default=planning.DEFAULT_FILE, help=f"Standard ./{planning.DEFAULT_FILE}")
    c.add_argument("--phase", choices=list(planning.PHASES), help="Nur eine Phase zeigen")
    c = sub.add_parser("config", help="Konfiguration anzeigen")
    c.add_argument("action", choices=["show", "path"])
    for name, help_text in operator_names.items():
        _add_operator_parser(sub, name, help_text)
    return parser


def template_or_prompt(
    nb: str, process: str, *, output: str | None, force_prompt: bool, config: Config, entry_points: dict
) -> int:
    """Template ausgeben; gibt es kein Modul/Template, den Recording-Prompt (Exit-Code 3)."""
    process = normalize_process(process)
    operator = load_operator(entry_points[nb]) if nb in entry_points else None
    login_mode = operator.login_mode if operator else None
    reason = ""
    if operator is None:
        reason = "kein Modul installiert"
    elif process not in operator.processes:
        reason = f"Prozess unbekannt, das Modul kennt: {', '.join(operator.processes) or '-'}"
    elif not force_prompt:
        ctx = Context(config=config.operator(nb), cache_dir=cache_dir(nb))
        try:
            result = operator.template(ctx, process)
        except NotSupportedError as exc:
            reason = str(exc)
        else:
            text = json.dumps(result.data, indent=2, ensure_ascii=False)
            if output:
                Path(output).write_text(text + "\n")
                print(f"Template geschrieben: {output}", file=sys.stderr)
            else:
                print(text)
            return 0
    print(recording_prompt(nb, process, reason=reason, capture=config.capture_dir, login_mode=login_mode))
    return 0 if force_prompt and not reason else EXIT_NO_TEMPLATE


def plan_command(
    nb: str, vorhaben: str | None, *, output: str | None, force: bool, as_json: bool, entry_points: dict
) -> int:
    """Vorhaben auflisten oder Checkliste schreiben. Unbekanntes Modul/Vorhaben: Exit-Code 3."""
    if nb not in entry_points:
        print(
            f"Für {nb} gibt es noch kein Modul. Recording-Prompt: vnbportal -n {nb} -p anmeldung --recording-prompt",
            file=sys.stderr,
        )
        return EXIT_NO_TEMPLATE
    operator = load_operator(entry_points[nb])
    definitions = operator.vorhaben()
    if not vorhaben:
        if as_json:
            print(json.dumps(definitions, indent=2, ensure_ascii=False))
        else:
            print(planning.render_vorhaben(nb, definitions))
        return 0
    if vorhaben not in definitions:
        print(f"{nb} kennt das Vorhaben {vorhaben!r} nicht. Bekannt:", file=sys.stderr)
        print(planning.render_vorhaben(nb, definitions), file=sys.stderr)
        return EXIT_NO_TEMPLATE
    result = planning.build_plan(nb, vorhaben, definitions[vorhaben], bausteine=planning.load_bausteine())
    path = Path(output or planning.DEFAULT_FILE)
    planning.write_plan(path, result, force=force)
    fields = sum(len(group) for group in result["daten"].values())
    print(f"Checkliste geschrieben: {path} ({len(result['checkliste'])} Punkte, {fields} Angaben)")
    return 0


def list_all_vorhaben(entry_points: dict, *, as_json: bool) -> int:
    collected: dict[str, Any] = {}
    for name, ep in entry_points.items():
        try:
            collected[name] = load_operator(ep).vorhaben()
        except NotSupportedError:
            continue
    if as_json:
        print(json.dumps(collected, indent=2, ensure_ascii=False))
    elif not collected:
        print("Kein installiertes Modul kennt Vorhaben.")
    else:
        print("\n".join(planning.render_vorhaben(name, defs) for name, defs in collected.items()))
    return 0


def main(argv: list[str] | None = None) -> int:
    entry_points = available_operators()
    parser = build_parser({name: f"Netzbetreiber {name}" for name in entry_points})
    args = parser.parse_args(argv)
    try:
        if args.command is None and args.nb and args.vorhaben is not None:
            return plan_command(
                args.nb,
                args.vorhaben,
                output=args.output,
                force=args.force,
                as_json=args.json,
                entry_points=entry_points,
            )
        if args.command is None:
            if not (args.nb and args.prozess and (args.template or args.recording_prompt)):
                parser.error("Kommando fehlt (oder Kurzform -n <nb> -p <prozess> -t bzw. -n <nb> -v <vorhaben>)")
            config = Config.load(args.config)
            return template_or_prompt(
                args.nb,
                args.prozess,
                output=args.output,
                force_prompt=args.recording_prompt,
                config=config,
                entry_points=entry_points,
            )
        if args.command == "operators":
            if not entry_points:
                print("Keine Netzbetreiber-Module installiert.")
            for name, ep in entry_points.items():
                operator = load_operator(ep)
                print(
                    f"{name}\tTransport: {operator.transport}\tLogin: {operator.login_mode}\t{', '.join(operator.processes)}\t{ep.value}"
                )
            return 0
        if args.command == "plan":
            return list_all_vorhaben(entry_points, as_json=args.json)
        if args.command == "check":
            result = planning.check_plan(planning.read_plan(Path(args.file)), phase=args.phase)
            _emit(args, Result(data=result, text=planning.render_check(result)))
            return 0
        if getattr(args, "op_command", None) == "plan":
            return plan_command(
                args.operator,
                args.vorhaben,
                output=args.output,
                force=args.force,
                as_json=args.json,
                entry_points=entry_points,
            )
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
        if getattr(args, "process", None):
            args.process = normalize_process(args.process)
        if args.op_command == "template":
            return template_or_prompt(
                args.operator,
                args.process,
                output=args.output,
                force_prompt=args.recording_prompt,
                config=config,
                entry_points=entry_points,
            )
        operator = load_operator(entry_points[args.operator])
        _emit(args, run_operator_command(args, operator, config))
    except VnbportalError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
