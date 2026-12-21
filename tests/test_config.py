import json
import os

import httpx
import pytest
import respx

from vnbportal import vault
from vnbportal.config import Config, default_config_path
from vnbportal.exceptions import ConfigError


def write(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, mode)
    return path


def test_missing_config_is_empty():
    config = Config.load()
    assert config.path is None
    assert config.operator("estw").get("username") is None


def test_default_path_follows_xdg(tmp_path):
    assert default_config_path() == tmp_path / "config" / "vnbportal" / "config.yaml"
    write(tmp_path / "config" / "vnbportal" / "config.json", "{}")
    assert default_config_path().name == "config.json"


def test_yaml_values_and_env_override(tmp_path, monkeypatch):
    path = write(tmp_path / "c.yaml", "operators:\n  estw:\n    username: a@example.org\n    password: geheim\n")
    config = Config.load(path)
    op = config.operator("estw")
    assert op.get("username", "ESTW_EMAIL") == "a@example.org"
    monkeypatch.setenv("ESTW_EMAIL", "alias@example.org")
    assert op.get("username", "ESTW_EMAIL") == "alias@example.org"
    monkeypatch.setenv("VNBPORTAL_ESTW_USERNAME", "env@example.org")
    assert op.get("username", "ESTW_EMAIL") == "env@example.org"
    assert op.describe()["password"] == "***"


def test_json_config(tmp_path):
    path = write(tmp_path / "c.json", json.dumps({"capture": {"dir": "/tmp/x"}}))
    assert Config.load(path).capture_dir == "/tmp/x"


def test_world_readable_with_plaintext_password_refused(tmp_path):
    path = write(tmp_path / "c.yaml", "operators:\n  estw:\n    password: geheim\n", mode=0o644)
    with pytest.raises(ConfigError, match="chmod 600"):
        Config.load(path)


def test_world_readable_with_vault_reference_only_warns(tmp_path, capsys):
    path = write(tmp_path / "c.yaml", "operators:\n  estw:\n    password: vault:secret/estw#password\n", mode=0o644)
    config = Config.load(path)
    assert "Warnung" in capsys.readouterr().err
    assert config.operator("estw").describe()["password"] == "vault:secret/estw#password"


def test_invalid_yaml(tmp_path):
    with pytest.raises(ConfigError):
        Config.load(write(tmp_path / "c.yaml", "a: [unclosed"))


def test_root_must_be_mapping(tmp_path):
    with pytest.raises(ConfigError):
        Config.load(write(tmp_path / "c.yaml", "- a\n- b\n"))


def test_parse_reference():
    assert vault.parse_reference("vault:secret/netz/estw#password") == ("secret", "netz/estw", "password")
    for bad in ("vault:secret#x", "vault:secret/estw", "vault:/x#y"):
        with pytest.raises(ConfigError):
            vault.parse_reference(bad)


@respx.mock
def test_vault_reference_resolved(tmp_path, monkeypatch):
    route = respx.get("https://vault.example.org/v1/secret/data/netz/estw").mock(
        return_value=httpx.Response(200, json={"data": {"data": {"password": "s3cr3t"}}})
    )
    monkeypatch.setenv("BAO_TOKEN", "t")
    path = write(
        tmp_path / "c.yaml",
        "vault:\n  addr: https://vault.example.org\n  namespace: ns\n"
        "operators:\n  estw:\n    password: vault:secret/netz/estw#password\n",
    )
    assert Config.load(path).operator("estw").get("password") == "s3cr3t"
    request = route.calls.last.request
    assert request.headers["X-Vault-Token"] == "t"
    assert request.headers["X-Vault-Namespace"] == "ns"


def test_vault_needs_token_and_addr(monkeypatch):
    with pytest.raises(ConfigError, match="Adresse"):
        vault.read_secret("vault:secret/a#b")
    monkeypatch.setenv("VAULT_ADDR", "https://vault.example.org")
    with pytest.raises(ConfigError, match="Token"):
        vault.read_secret("vault:secret/a#b")


@respx.mock
def test_vault_errors_do_not_leak_body(monkeypatch):
    monkeypatch.setenv("VAULT_ADDR", "https://vault.example.org")
    monkeypatch.setenv("VAULT_TOKEN", "t")
    respx.get("https://vault.example.org/v1/secret/data/a").mock(return_value=httpx.Response(403, text="policy xyz"))
    with pytest.raises(ConfigError) as exc:
        vault.read_secret("vault:secret/a#b")
    assert "policy" not in str(exc.value)
    respx.get("https://vault.example.org/v1/secret/data/c").mock(
        return_value=httpx.Response(200, json={"data": {"data": {}}})
    )
    with pytest.raises(ConfigError, match="Feld"):
        vault.read_secret("vault:secret/c#b")
