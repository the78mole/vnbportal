import json
from importlib.metadata import EntryPoint

import pytest

from vnbportal import cli, plugins
from vnbportal.browser import INSTALL_HINT, interactive_login, open_session
from vnbportal.exceptions import VnbportalError
from vnbportal.plugins import Operator, normalize_process
from vnbportal.recording import recording_prompt


@pytest.mark.parametrize(
    "raw, expected", [("E.8", "e.8"), ("e8", "e.8"), ("E3", "e.3"), ("Zaehlermeldung", "zaehlermeldung")]
)
def test_normalize_process(raw, expected):
    assert normalize_process(raw) == expected


def test_short_form_estw_template(capsys):
    assert cli.main(["-n", "estw", "-p", "E.8", "-t"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["_meta"]["nb"] == "estw" and data["_meta"]["prozess"] == "e.8"


def test_subcommand_template_to_file(tmp_path, capsys):
    out = tmp_path / "e8.json"
    assert cli.main(["estw", "template", "E8", "-o", str(out)]) == 0
    assert json.loads(out.read_text())["_meta"]["prozess"] == "e.8"
    assert "Template geschrieben" in capsys.readouterr().err


def test_template_roundtrip_into_submit(tmp_path, capsys):
    out = tmp_path / "fm.json"
    assert cli.main(["-n", "estw", "-p", "fertigmeldung", "-t", "-o", str(out)]) == 0
    assert cli.main(["estw", "submit", "fertigmeldung", "ESTW-1234", "-f", str(out)]) == 1
    assert "Pflichtfeld noch nicht ausgefüllt" in capsys.readouterr().err


def test_unknown_operator_prints_recording_prompt(capsys):
    assert cli.main(["-n", "bayernwerk", "-p", "E.8", "-t"]) == cli.EXIT_NO_TEMPLATE
    out = capsys.readouterr().out
    assert "Aufnahme für vnbportal: Netzbetreiber `bayernwerk`, Prozess `e.8`" in out
    assert "kein Modul installiert" in out
    assert "Claude in Chrome" in out and "Niemals absenden" in out


def test_unknown_process_prints_recording_prompt(capsys):
    assert cli.main(["-n", "estw", "-p", "e.5", "-t"]) == cli.EXIT_NO_TEMPLATE
    assert "das Modul kennt" in capsys.readouterr().out


def test_missing_template_prints_recording_prompt(capsys):
    assert cli.main(["estw", "template", "e.2"]) == cli.EXIT_NO_TEMPLATE
    out = capsys.readouterr().out
    assert "Prozess `e.2`" in out and "Login per HTTP ohne Browser" in out


def test_forced_recording_prompt(capsys):
    assert cli.main(["-n", "estw", "-p", "e.8", "--recording-prompt"]) == 0
    assert "Aufnahme für vnbportal" in capsys.readouterr().out


def test_short_form_requires_all_parts(capsys):
    with pytest.raises(SystemExit):
        cli.main(["-n", "estw"])


def test_operators_shows_transport_and_login(capsys):
    assert cli.main(["operators"]) == 0
    assert "Transport: http\tLogin: http" in capsys.readouterr().out


def test_recording_prompt_interactive_mode():
    text = recording_prompt("bayernwerk", "e.8", login_mode="interactive", capture="/ablage")
    assert "grafische Anmeldung" in text and "/ablage" in text


def test_headed_for_interactive_login(monkeypatch):
    seen = {}

    class Interactive(Operator):
        name = "inter"
        login_mode = "interactive"

        def login(self, ctx):
            seen["headed"] = ctx.headed
            return plugins.Result(data={}, text="ok")

    ep = EntryPoint(name="inter", value="x:y", group=plugins.ENTRY_POINT_GROUP)
    monkeypatch.setattr(cli, "available_operators", lambda: {"inter": ep})
    monkeypatch.setattr(cli, "load_operator", lambda _ep: Interactive())
    assert cli.main(["inter", "login"]) == 0
    assert seen["headed"] is True


def test_browser_without_playwright(monkeypatch, tmp_path):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("playwright"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(VnbportalError, match="Playwright fehlt"):
        interactive_login("https://example.org", tmp_path / "s.json", is_logged_in=lambda p: True)
    (tmp_path / "s.json").write_text("{}")
    with pytest.raises(VnbportalError, match="Playwright fehlt"):
        open_session(tmp_path / "s.json")
    assert "vnbportal[browser]" in INSTALL_HINT


def test_open_session_requires_file(tmp_path):
    with pytest.raises(VnbportalError, match="Keine gespeicherte Sitzung"):
        open_session(tmp_path / "fehlt.json")
