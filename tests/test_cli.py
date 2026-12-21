from importlib.metadata import EntryPoint

import pytest

from vnbportal import cli, plugins
from vnbportal.plugins import Operator, Result


class DummyOperator(Operator):
    name = "dummy"
    title = "Testnetz"
    processes = ("e.8",)

    def __init__(self):
        self.calls = []

    def requests(self, ctx, *, short=False):
        self.calls.append(("requests", short))
        return Result(data={"n": 1}, text="ein Vorgang")

    def show(self, ctx, vorgang, *, workflow=False):
        self.calls.append(("show", vorgang, workflow))
        return Result(data={"vorgang": vorgang})

    def tasks(self, ctx, vorgang=None):
        self.calls.append(("tasks", vorgang))
        return Result(data=[], text="keine")

    def submit(self, ctx, process, vorgang, data, *, dry_run, capture, confirm):
        self.calls.append(("submit", process, vorgang, data, dry_run, capture))
        return Result(data={"dry_run": dry_run}, text="Dry-Run" if dry_run else "gesendet")


@pytest.fixture
def dummy(monkeypatch):
    op = DummyOperator()
    ep = EntryPoint(name="dummy", value="tests:DummyOperator", group=plugins.ENTRY_POINT_GROUP)
    monkeypatch.setattr(cli, "available_operators", lambda: {"dummy": ep})
    monkeypatch.setattr(cli, "load_operator", lambda _ep: op)
    return op


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "vnbportal" in capsys.readouterr().out


def test_operators_lists_builtin_estw(capsys):
    assert cli.main(["operators"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("estw\t") and "vnbportal.operators.estw:EstwOperator" in out


def test_operators_none(monkeypatch, capsys):
    monkeypatch.setattr(cli, "available_operators", dict)
    assert cli.main(["operators"]) == 0
    assert "Keine" in capsys.readouterr().out


def test_requests_text_and_json(dummy, capsys):
    assert cli.main(["dummy", "requests", "-s"]) == 0
    assert capsys.readouterr().out.strip() == "ein Vorgang"
    assert cli.main(["-j", "dummy", "requests"]) == 0
    assert '"n": 1' in capsys.readouterr().out
    assert dummy.calls == [("requests", True), ("requests", False)]


def test_show_without_text_prints_json(dummy, capsys):
    assert cli.main(["dummy", "show", "X-1", "-w"]) == 0
    assert '"vorgang": "X-1"' in capsys.readouterr().out
    assert dummy.calls[-1] == ("show", "X-1", True)


def test_unsupported_command_is_error(dummy, capsys):
    assert cli.main(["dummy", "documents"]) == 1
    assert "nicht unterstützt" in capsys.readouterr().err


def test_submit_is_dry_run_by_default(dummy, tmp_path, capsys):
    data = tmp_path / "e8.yaml"
    data.write_text("anlage:\n  kva: 4.6\n")
    assert cli.main(["dummy", "submit", "e.8", "X-1", "-f", str(data), "--capture", str(tmp_path / "{vorgang}")]) == 0
    _, process, vorgang, payload, dry_run, capture = dummy.calls[-1]
    assert (process, vorgang, payload, dry_run) == ("e.8", "X-1", {"anlage": {"kva": 4.6}}, True)
    assert capture.directory == tmp_path / "X-1"
    assert "Dry-Run" in capsys.readouterr().out


def test_submit_json_data_and_senden(dummy):
    assert cli.main(["dummy", "submit", "e.8", "X-1", "-d", '{"a": 1}', "--senden"]) == 0
    assert dummy.calls[-1][3:6] == ({"a": 1}, False, None)


@pytest.mark.parametrize(
    "extra, message",
    [
        ([], "fehlen"),
        (["-d", "[1]"], "Objekt"),
        (["-d", "{kaputt"], "nicht lesbar"),
        (["-d", "{}", "-f", "x.json"], "schließen"),
    ],
)
def test_submit_input_errors(dummy, capsys, extra, message):
    assert cli.main(["dummy", "submit", "e.8", "X-1", *extra]) == 1
    assert message in capsys.readouterr().err


def test_unknown_process(dummy, capsys):
    assert cli.main(["dummy", "schema", "e.3"]) == 1
    assert "kennt den Prozess" in capsys.readouterr().err


def test_config_show_masks_secrets(tmp_path, capsys):
    path = tmp_path / "c.yaml"
    path.write_text("operators:\n  estw:\n    username: a@example.org\n    password: geheim\n")
    path.chmod(0o600)
    assert cli.main(["--config", str(path), "config", "show"]) == 0
    out = capsys.readouterr().out
    assert "geheim" not in out
    assert "password: '***'" in out
    assert cli.main(["--config", str(path), "config", "path"]) == 0
    assert str(path) in capsys.readouterr().out


def test_confirm_requires_tty(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.confirm_by_typing("Senden?", "X-1") is False


def test_confirm_exact_match(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "X-1 ")
    assert cli.confirm_by_typing("Senden?", "X-1") is True
    monkeypatch.setattr("builtins.input", lambda _prompt: "x-1")
    assert cli.confirm_by_typing("Senden?", "X-1") is False


def test_load_operator_rejects_foreign_objects(monkeypatch):
    ep = EntryPoint(name="x", value="json:dumps", group=plugins.ENTRY_POINT_GROUP)
    with pytest.raises(TypeError):
        plugins.load_operator(ep)


def test_available_operators_sorted(monkeypatch):
    eps = [EntryPoint(name=n, value=f"m_{n}:operator", group=plugins.ENTRY_POINT_GROUP) for n in ("estw", "bayernwerk")]
    monkeypatch.setattr(plugins, "entry_points", lambda group: eps)
    assert list(plugins.available_operators()) == ["bayernwerk", "estw"]
