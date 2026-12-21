import pytest

from vnbportal.config import OperatorConfig
from vnbportal.exceptions import VnbportalError
from vnbportal.operators.estw import operator as estw_operator
from vnbportal.operators.estw.operator import EstwOperator, open_tasks, render_tasks
from vnbportal.operators.estw.tokens import TokenSet, TokenStore
from vnbportal.plugins import Context

# Aufbau wie `workflows/linearized`, Werte erfunden.
WORKFLOWS = [
    {
        "id": "wf1",
        "flow": [
            {
                "type": "SECTION",
                "status": "COMPLETED",
                "steps": [
                    {
                        "id": "t-done",
                        "type": "STEP",
                        "status": "COMPLETED",
                        "installer": {"enabled": True, "label": "E2"},
                        "journey": {"journeyId": "j-e2"},
                    }
                ],
            }
        ],
    },
    {
        "id": "wf2",
        "wfExecId": "exec2",
        "flow": [
            {
                "id": "t-e8",
                "type": "STEP",
                "status": "ASSIGNED",
                "name": "INSTALLATEUR: Inbetriebnahmeprotokoll",
                "installer": {"enabled": True, "label": "Bitte E8 einreichen"},
                "journey": {"journeyId": "j-e8", "name": "E8 Journey"},
            },
            {
                "id": "t-intern",
                "type": "STEP",
                "status": "ASSIGNED",
                "name": "Excel-Liste",
                "installer": None,
            },
            {
                "id": "t-termin",
                "type": "STEP",
                "status": "IN_PROGRESS",
                "name": "Terminvereinbarung durch Elektriker",
                "installer": {"enabled": True},
            },
        ],
    },
]


def test_open_tasks():
    tasks = open_tasks(WORKFLOWS)
    assert [t["task_id"] for t in tasks] == ["t-e8", "t-termin"]
    assert tasks[0] == {
        "task_id": "t-e8",
        "execution_id": "exec2",
        "status": "ASSIGNED",
        "name": "INSTALLATEUR: Inbetriebnahmeprotokoll",
        "label": "Bitte E8 einreichen",
        "journey_id": "j-e8",
        "journey_name": "E8 Journey",
    }
    assert tasks[1]["label"] == "Terminvereinbarung durch Elektriker"
    assert open_tasks(WORKFLOWS[1])[0]["task_id"] == "t-e8"


def test_render_tasks():
    text = render_tasks("ESTW-1234", open_tasks(WORKFLOWS))
    assert "ESTW-1234: 2 offene Aufgabe(n)" in text
    assert "t-e8 | ASSIGNED | Journey | Bitte E8 einreichen" in text
    assert "ohne Journey" in text
    assert render_tasks("ESTW-1", []) == "ESTW-1: keine offenen Aufgaben"


class FakeClient:
    own_contact_id = "me"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def list_requests(self):
        return {"groups": [{"results": [{"_id": "o1", "opportunity_number": "ESTW-1234"}, {"_id": "o2"}]}]}

    def list_request_workflows(self, ids):
        return {"results": []}

    def resolve_request_id(self, vorgang):
        return "o1"

    def get_request(self, oid):
        return {"_id": oid}

    def get_request_workflow(self, oid):
        return WORKFLOWS if oid == "o1" else []

    def list_documents(self):
        return {"results": []}


@pytest.fixture
def ctx(tmp_path):
    return Context(config=OperatorConfig(name="estw"), cache_dir=tmp_path, interactive=False)


@pytest.fixture
def op(monkeypatch):
    operator = EstwOperator()
    monkeypatch.setattr(operator, "_client", lambda ctx: FakeClient())
    return operator


def test_read_commands(op, ctx):
    assert "ESTW-1234" in op.requests(ctx, short=True).text
    assert op.show(ctx, "ESTW-1234").data == {"_id": "o1"}
    assert op.show(ctx, "ESTW-1234", workflow=True).data == WORKFLOWS
    assert op.documents(ctx).data == {"results": []}


def test_tasks_all_and_single(op, ctx):
    result = op.tasks(ctx)
    assert list(result.data) == ["ESTW-1234", "o2"]
    assert "ESTW-1234: 2 offene" in result.text
    assert "o2" not in result.text
    assert "t-e8" in op.tasks(ctx, "ESTW-1234").text


def _all_skipped(process):
    return {step["name"]: None for step in estw_operator.bundled_spec(process)["steps"]}


def test_submit_not_implemented_yet(ctx):
    data = _all_skipped("e.8")
    with pytest.raises(VnbportalError, match="noch nicht"):
        EstwOperator().submit(ctx, "e.8", "ESTW-1234", data, dry_run=False, capture=None, confirm=lambda q, e: False)


def test_submit_rejects_conflicting_vorgang(ctx):
    data = {**_all_skipped("e.8"), "vorgang": "ESTW-1234"}
    with pytest.raises(VnbportalError, match="widersprüchlich"):
        EstwOperator().submit(ctx, "e.8", "ESTW-1235", data, dry_run=True, capture=None, confirm=None)
    assert (
        EstwOperator().submit(ctx, "e.8", "ESTW-1234", data, dry_run=True, capture=None, confirm=None).data["gueltig"]
    )


def test_login_without_credentials_noninteractive(ctx):
    with pytest.raises(VnbportalError, match="Zugangsdaten"):
        EstwOperator().login(ctx)


def test_login_uses_alias_env_and_caches_tokens(ctx, monkeypatch):
    monkeypatch.setenv("ESTW_EMAIL", "a@example.org")
    monkeypatch.setenv("ESTW_PASSWORD", "pw")
    seen = {}

    def fake_login(user, password):
        seen["user"] = user
        return TokenSet(access_token="tok")

    monkeypatch.setattr(estw_operator, "cognito_login", fake_login)
    assert EstwOperator().login(ctx).text == "Login erfolgreich."
    assert seen["user"] == "a@example.org"
    assert TokenStore(ctx.cache_dir / "tokens.json").load().access_token == "tok"


def test_client_requires_login(ctx):
    with pytest.raises(VnbportalError, match="Nicht eingeloggt"):
        EstwOperator()._client(ctx)


def test_client_relogin_paths(ctx, monkeypatch):
    TokenStore(ctx.cache_dir / "tokens.json").save(TokenSet(access_token="old"))
    client = EstwOperator()._client(ctx)
    relogin = client._on_token_expired
    with pytest.raises(VnbportalError, match="erneut"):
        relogin(TokenSet(access_token="old"))
    monkeypatch.setenv("ESTW_EMAIL", "a@example.org")
    monkeypatch.setattr(estw_operator, "cognito_refresh", lambda t, username: TokenSet(access_token="refreshed"))
    assert relogin(TokenSet(access_token="old")).access_token == "refreshed"
    monkeypatch.setenv("ESTW_PASSWORD", "pw")
    monkeypatch.setattr(estw_operator, "cognito_login", lambda u, p: TokenSet(access_token="new"))
    assert relogin(TokenSet(access_token="old")).access_token == "new"
    client.close()
