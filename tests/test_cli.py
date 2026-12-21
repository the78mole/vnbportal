from importlib.metadata import EntryPoint

import pytest

from vnbportal import cli, plugins


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "vnbportal" in capsys.readouterr().out


def test_operators_none(monkeypatch, capsys):
    monkeypatch.setattr(cli, "available_operators", dict)
    assert cli.main(["operators"]) == 0
    assert "Keine" in capsys.readouterr().out


def test_operators_listed(monkeypatch, capsys):
    ep = EntryPoint(name="estw", value="vnbportal_estw:operator", group=plugins.ENTRY_POINT_GROUP)
    monkeypatch.setattr(cli, "available_operators", lambda: {"estw": ep})
    assert cli.main(["operators"]) == 0
    assert "estw\tvnbportal_estw:operator" in capsys.readouterr().out


def test_available_operators_sorted(monkeypatch):
    eps = [EntryPoint(name=n, value=f"m_{n}:operator", group=plugins.ENTRY_POINT_GROUP) for n in ("estw", "bayernwerk")]
    monkeypatch.setattr(plugins, "entry_points", lambda group: eps)
    assert list(plugins.available_operators()) == ["bayernwerk", "estw"]
