"""Kommandozeile `vnbportal` (Gerüst)."""

from __future__ import annotations

import argparse
import sys

from vnbportal import __version__
from vnbportal.plugins import available_operators


def cmd_operators(args: argparse.Namespace) -> int:
    operators = available_operators()
    if not operators:
        print("Keine Netzbetreiber-Module installiert.")
        return 0
    for name, ep in operators.items():
        print(f"{name}\t{ep.value}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vnbportal", description="Client für Installateurportale von Netzbetreibern")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("operators", help="Installierte Netzbetreiber-Module auflisten").set_defaults(func=cmd_operators)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
