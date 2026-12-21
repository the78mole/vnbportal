import json
from datetime import UTC, datetime

from vnbportal.capture import Capture, redact


def test_naming_and_counter(tmp_path):
    cap = Capture(
        str(tmp_path / "{vorgang}" / "{nb}"),
        operator="estw",
        process="e.8",
        vorgang="ESTW-1234",
        now=datetime(2026, 12, 21, 19, 5, tzinfo=UTC),
    )
    first = cap.write_bytes(b"png", "png")
    second = cap.write_json({"a": 1}, step="Zusammenfassung")
    assert first == tmp_path / "ESTW-1234" / "estw" / "2026-12-21_19-05_estw_e.8_01.png"
    assert second.name == "2026-12-21_19-05_estw_e.8_02_Zusammenfassung.json"
    assert cap.written == [first, second]


def test_redact():
    data = {
        "headers": {"authorization": "Bearer abc", "x-ivy-org-id": "1"},
        "upload_url": "https://s3/x?X-Amz-Signature=1",
        "nested": [{"url": "https://s3/y?X-Amz-Credential=2"}, "Bearer xyz", "harmlos"],
        "refresh_token": "r",
    }
    out = redact(data)
    assert out["headers"] == {"authorization": "***", "x-ivy-org-id": "1"}
    assert out["upload_url"] == "***"
    assert out["nested"] == [{"url": "***"}, "***", "harmlos"]
    assert out["refresh_token"] == "***"


def test_write_json_is_redacted(tmp_path):
    cap = Capture(tmp_path, operator="estw", process="e.8")
    path = cap.write_json({"password": "x", "ok": True})
    assert json.loads(path.read_text()) == {"password": "***", "ok": True}


def test_capture_rejects_unknown_placeholder_and_sanitizes(tmp_path):
    import pytest

    from vnbportal.exceptions import ConfigError

    with pytest.raises(ConfigError, match="Platzhalter"):
        Capture(str(tmp_path / "{kunde}"), operator="estw", process="e.8")
    cap = Capture(str(tmp_path / "{vorgang}"), operator="estw", process="e.8", vorgang="../..")
    assert cap.directory.parent == tmp_path


def test_redact_jwt_and_header_pairs():
    from vnbportal.capture import REDACTED, redact

    jwt = "eyJhbGciOiJ.eyJzdWIiOiIx.c2lnbmF0dXJl"
    out = redact({"headers": [["authorization", "xyz"], ["accept", "json"]], "note": f"token {jwt} drin"})
    assert out["headers"] == [["authorization", REDACTED], ["accept", "json"]]
    assert jwt not in out["note"]
