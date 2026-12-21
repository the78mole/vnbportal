import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Keine echte Konfiguration, kein echter Cache, keine echten Zugangsdaten in Tests."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    for name in (
        "VAULT_ADDR",
        "BAO_ADDR",
        "VAULT_TOKEN",
        "BAO_TOKEN",
        "VAULT_NAMESPACE",
        "BAO_NAMESPACE",
        "ESTW_EMAIL",
        "ESTW_PASSWORD",
        "VNBPORTAL_ESTW_USERNAME",
        "VNBPORTAL_ESTW_PASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)
