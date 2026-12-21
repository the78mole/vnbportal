import stat

from vnbportal.operators.estw.tokens import TokenSet, TokenStore


def test_token_file_private_from_start(tmp_path):
    import os

    old = os.umask(0o022)
    try:
        store = TokenStore(tmp_path / "c" / "tokens.json")
        store.save(TokenSet(access_token="t"))
    finally:
        os.umask(old)
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.path.parent.stat().st_mode) == 0o700
    assert store.load().access_token == "t"


def test_corrupt_token_cache(tmp_path):
    import pytest

    from vnbportal.exceptions import VnbportalError

    path = tmp_path / "tokens.json"
    path.write_text("{kaputt")
    with pytest.raises(VnbportalError, match="beschädigt"):
        TokenStore(path).load()
