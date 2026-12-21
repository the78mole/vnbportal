import base64
import json

import pytest

from vnbportal.operators.estw._jwt import decode_jwt_payload


def _make_jwt(payload: dict) -> str:
    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    header = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    body = b64(json.dumps(payload).encode())
    return f"{header}.{body}.signature"


def test_decode_jwt_payload_roundtrip():
    token = _make_jwt({"exp": 123, "iss": "https://example.com"})
    assert decode_jwt_payload(token) == {"exp": 123, "iss": "https://example.com"}


def test_decode_jwt_payload_handles_missing_padding():
    # payload chosen so its base64 length isn't a multiple of 4
    token = _make_jwt({"a": 1})
    assert decode_jwt_payload(token)["a"] == 1


def test_decode_jwt_payload_rejects_non_jwt():
    with pytest.raises(ValueError):
        decode_jwt_payload("not-a-jwt")
