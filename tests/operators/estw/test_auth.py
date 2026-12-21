import pytest

from vnbportal.operators.estw import auth
from vnbportal.operators.estw.exceptions import AuthenticationError


class FakeCognito:
    """Stand-in for pycognito.Cognito - no real AWS/network calls."""

    def __init__(self, user_pool_id, client_id, *, username=None, user_pool_region=None, **kwargs):
        self.user_pool_id = user_pool_id
        self.client_id = client_id
        self.username = username
        self.id_token = "fake-id-token"
        self.access_token = "fake-access-token"
        self.refresh_token = "fake-refresh-token"
        self._authenticate_error = None
        self._renew_error = None

    def authenticate(self, password):
        self.password_used = password
        if self._authenticate_error:
            raise self._authenticate_error

    def renew_access_token(self):
        if self._renew_error:
            raise self._renew_error
        self.id_token = "renewed-id-token"
        self.access_token = "renewed-access-token"


def test_login_returns_token_set_from_id_token(monkeypatch):
    monkeypatch.setattr("pycognito.Cognito", FakeCognito)

    tokens = auth.login("user@example.com", "secret")

    assert tokens.access_token == "fake-id-token"
    assert tokens.id_token == "fake-id-token"
    assert tokens.refresh_token == "fake-refresh-token"


def test_login_wraps_authentication_failure(monkeypatch):
    def raising_authenticate(self, password):
        raise ValueError("NotAuthorizedException: Incorrect username or password.")

    monkeypatch.setattr(FakeCognito, "authenticate", raising_authenticate)
    monkeypatch.setattr("pycognito.Cognito", FakeCognito)

    with pytest.raises(AuthenticationError):
        auth.login("user@example.com", "wrong-password")


def test_login_wraps_mfa_challenge(monkeypatch):
    from pycognito.exceptions import SMSMFAChallengeException

    def raising_authenticate(self, password):
        raise SMSMFAChallengeException("MFA required", {})

    monkeypatch.setattr(FakeCognito, "authenticate", raising_authenticate)
    monkeypatch.setattr("pycognito.Cognito", FakeCognito)

    with pytest.raises(AuthenticationError, match="MFA"):
        auth.login("user@example.com", "secret")


def test_refresh_returns_new_token_set(monkeypatch):
    monkeypatch.setattr("pycognito.Cognito", FakeCognito)
    from vnbportal.operators.estw.tokens import TokenSet

    old = TokenSet(access_token="old-id-token", refresh_token="fake-refresh-token")
    new = auth.refresh(old, username="user@example.com")

    assert new.access_token == "renewed-id-token"


def test_refresh_without_refresh_token_raises():
    from vnbportal.operators.estw.tokens import TokenSet

    with pytest.raises(AuthenticationError):
        auth.refresh(TokenSet(access_token="x"), username="user@example.com")


def test_refresh_wraps_failure(monkeypatch):
    def raising_renew(self):
        raise ValueError("boom")

    monkeypatch.setattr(FakeCognito, "renew_access_token", raising_renew)
    monkeypatch.setattr("pycognito.Cognito", FakeCognito)
    from vnbportal.operators.estw.tokens import TokenSet

    old = TokenSet(access_token="old-id-token", refresh_token="fake-refresh-token")
    with pytest.raises(AuthenticationError):
        auth.refresh(old, username="user@example.com")
