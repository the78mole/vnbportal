import json
from datetime import UTC, datetime

import pytest

from vnbportal import cli
from vnbportal import plan as planning
from vnbportal.exceptions import VnbportalError
from vnbportal.operators.estw.operator import EstwOperator


@pytest.fixture
def plan():
    definitions = EstwOperator().vorhaben()
    return planning.build_plan(
        "estw",
        "pv-speicher",
        definitions["pv-speicher"],
        bausteine=planning.load_bausteine(),
        now=datetime(2026, 12, 21, 19, 0, tzinfo=UTC),
    )


def test_estw_vorhaben_are_consistent():
    definitions = EstwOperator().vorhaben()
    assert {"pv", "pv-speicher", "speicher", "wallbox", "waermepumpe"} <= set(definitions)
    steps = [s["prozess"] for s in definitions["pv-speicher"]["prozesse"]]
    assert steps.index("anmeldung") < steps.index("e.3") < steps.index("e.8")


def test_load_vorhaben_rejects_unknown_process():
    with pytest.raises(VnbportalError, match="fehlt im Modul"):
        planning.load_vorhaben("vnbportal.operators.estw", processes=("anmeldung",))


def test_build_plan_structure(plan):
    assert plan["_meta"]["vorhaben"] == "pv-speicher"
    assert plan["_meta"]["erstellt"] == "2026-12-21T19:00+00:00"
    ids = [i["id"] for i in plan["checkliste"]]
    assert len(ids) == len(set(ids))
    assert "zaehlerstand" in ids and "prozess:e.3" in ids
    phases = [i["phase"] for i in plan["checkliste"]]
    assert phases == sorted(phases, key=list(planning.PHASES).index)
    assert plan["daten"]["speicher"]["kopplung"] == "<Pflicht: Kopplung (Auswahl: AC | DC)>"
    assert plan["daten"]["zaehler"]["stand_bezug"] == "<Pflicht: Zählerstand Bezug (1.8.0) (Zahl in kWh)>"
    assert plan["daten"]["kunde"]["telefon"].startswith("<optional:")
    e8 = next(i for i in plan["checkliste"] if i["id"] == "prozess:e.8")
    assert e8["nach"] == ["prozess:e.2", "prozess:e.3"]


def test_check_progress(plan):
    result = planning.check_plan(plan)
    assert result["erledigt"] == 0 and result["gesamt"] == len(plan["checkliste"])
    assert "zaehler.nummer" in result["fehlende_pflichtangaben"]
    assert "kunde.telefon" not in result["fehlende_pflichtangaben"]

    plan["daten"]["zaehler"].update(nummer="1ABC0000000000", stand_bezug=1234, ablesedatum="2026-12-21")
    for item in plan["checkliste"]:
        if item["id"] in ("zaehlerstand", "prozess:anmeldung", "prozess:e.2"):
            item["erledigt"] = True
    plan["vorgang"] = "ESTW-1234"
    result = planning.check_plan(plan, phase="portal")
    assert result["vorgang"] == "ESTW-1234"
    assert "zaehler.nummer" not in result["fehlende_pflichtangaben"]
    assert {e["phase"] for e in result["offen"]} == {"portal"}
    e8 = next(e for e in result["offen"] if e["id"] == "prozess:e.8")
    assert e8["wartet_auf"] == ["e.3"]
    text = planning.render_check(planning.check_plan(plan))
    assert "3/" in text and "Vor Ort" in text and "wartet auf e.3" in text
    assert "Zählernummer" not in text


def test_check_rejects_foreign_files():
    with pytest.raises(VnbportalError, match="Keine vnbportal-Checkliste"):
        planning.check_plan({"a": 1})
    with pytest.raises(VnbportalError, match="Phase"):
        planning.check_plan({"_meta": {"format": 1}, "checkliste": []}, phase="mittag")


def test_cli_plan_list_write_and_check(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["plan"]) == 0
    assert "pv-speicher" in capsys.readouterr().out
    assert cli.main(["estw", "plan"]) == 0
    assert "waermepumpe" in capsys.readouterr().out
    assert cli.main(["-n", "estw", "-v"]) == 0
    assert "wallbox" in capsys.readouterr().out

    assert cli.main(["-n", "estw", "-v", "pv-speicher"]) == 0
    data = json.loads((tmp_path / "vnbportal.json").read_text())
    assert data["_meta"]["nb"] == "estw"
    assert cli.main(["estw", "plan", "pv"]) == 1  # nicht überschreiben
    assert "--force" in capsys.readouterr().err
    assert cli.main(["estw", "plan", "pv", "--force", "-o", "anderer.json"]) == 0

    assert cli.main(["check", "--phase", "vor-ort"]) == 0
    out = capsys.readouterr().out
    assert "Vor Ort" in out and "Portal" not in out
    assert cli.main(["-j", "check", "anderer.json"]) == 0
    assert json.loads(capsys.readouterr().out)["vorhaben"] == "pv"


def test_cli_plan_unknown(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["estw", "plan", "bkw"]) == cli.EXIT_NO_TEMPLATE
    assert "pv-speicher" in capsys.readouterr().err
    assert cli.main(["-n", "gibtsnicht", "-v", "pv"]) == cli.EXIT_NO_TEMPLATE
    assert "recording-prompt" in capsys.readouterr().err
    assert cli.main(["check"]) == 1
    (tmp_path / "kaputt.json").write_text("{")
    assert cli.main(["check", "kaputt.json"]) == 1
    assert "kein gültiges JSON" in capsys.readouterr().err
