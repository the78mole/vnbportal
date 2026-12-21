"""Netzbetreiber-Module werden über Python-Entry-Points gefunden.

Ein Paket meldet ein Modul in seiner `pyproject.toml` an:

    [project.entry-points."vnbportal.operators"]
    estw = "vnbportal_estw:operator"
"""

from __future__ import annotations

from importlib.metadata import EntryPoint, entry_points

ENTRY_POINT_GROUP = "vnbportal.operators"


def available_operators() -> dict[str, EntryPoint]:
    """Alle installierten Netzbetreiber-Module, nach Kürzel sortiert (nicht geladen)."""
    return {ep.name: ep for ep in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda ep: ep.name)}
