import base64
import json
import stat
import time

from vnbportal.operators.estw.tokens import TokenSet, TokenStore


def _make_jwt(exp: float) -> str:
    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    header = b64(json.dumps({"alg": "RS256"}).encode())
    body = b64(json.dumps({"exp": exp}).encode())
    return f"{header}.{body}.sig"


def test_from_access_token_extracts_expiry():
    token = _make_jwt(exp=1_000_000_000)
    tokens = TokenSet.from_access_token(token, refresh_token="r", id_token="i")
    assert tokens.expires_at == 1_000_000_000
    assert tokens.refresh_token == "r"
    assert tokens.id_token == "i"


def test_from_access_token_tolerates_non_jwt():
    tokens = TokenSet.from_access_token("opaque-token")
    assert tokens.expires_at is None
    assert tokens.is_expired is False


def test_is_expired_true_past_deadline():
    tokens = TokenSet(access_token="x", expires_at=time.time() - 10)
    assert tokens.is_expired is True


def test_is_expired_false_well_before_deadline():
    tokens = TokenSet(access_token="x", expires_at=time.time() + 3600)
    assert tokens.is_expired is False


def test_is_expired_true_within_leeway_window():
    tokens = TokenSet(access_token="x", expires_at=time.time() + 30)
    assert tokens.is_expired is True


def test_token_store_roundtrip(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    tokens = TokenSet(access_token="a", refresh_token="r", id_token="i", expires_at=42.0)

    assert store.load() is None

    store.save(tokens)
    loaded = store.load()

    assert loaded == tokens


def test_token_store_sets_restrictive_permissions(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    store.save(TokenSet(access_token="a"))

    mode = stat.S_IMODE(store.path.stat().st_mode)
    assert mode == 0o600


def test_token_store_clear(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    store.save(TokenSet(access_token="a"))
    store.clear()
    assert store.load() is None
    store.clear()  # missing_ok - must not raise
