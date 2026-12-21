"""Minimal, dependency-free JWT payload decoding (no signature verification).

We never validate these tokens locally - they are bearer tokens issued by
the portal's IAM and simply forwarded to its API. We only need the payload
to read `exp`.
"""

from __future__ import annotations

import base64
import json
from typing import Any


def decode_jwt_payload(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Not a JWT (expected header.payload.signature)")
    payload_b64 = parts[1]
    padding = "=" * (-len(payload_b64) % 4)
    payload_bytes = base64.urlsafe_b64decode(payload_b64 + padding)
    return json.loads(payload_bytes)
