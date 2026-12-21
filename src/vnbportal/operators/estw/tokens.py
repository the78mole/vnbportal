"""JWT-based token storage."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from vnbportal.operators.estw._jwt import decode_jwt_payload
from vnbportal.operators.estw.exceptions import AuthenticationError
from vnbportal.paths import cache_dir, write_private

DEFAULT_TOKEN_PATH = cache_dir("estw") / "tokens.json"

# Refresh a bit before actual expiry to avoid racing a request against expiry.
EXPIRY_LEEWAY_SECONDS = 60


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None = None
    id_token: str | None = None
    expires_at: float | None = None
    """Unix timestamp, decoded from the access token's `exp` claim."""

    @classmethod
    def from_access_token(
        cls, access_token: str, *, refresh_token: str | None = None, id_token: str | None = None
    ) -> TokenSet:
        expires_at: float | None = None
        try:
            expires_at = float(decode_jwt_payload(access_token)["exp"])
        except (ValueError, KeyError, TypeError):
            expires_at = None
        return cls(access_token=access_token, refresh_token=refresh_token, id_token=id_token, expires_at=expires_at)

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return time.time() >= (self.expires_at - EXPIRY_LEEWAY_SECONDS)


class TokenStore:
    """Reads/writes a `TokenSet` to a local JSON file with restrictive permissions."""

    def __init__(self, path: Path | str = DEFAULT_TOKEN_PATH) -> None:
        self.path = Path(path)

    def load(self) -> TokenSet | None:
        if not self.path.exists():
            return None
        try:
            return TokenSet(**json.loads(self.path.read_text()))
        except (ValueError, TypeError) as exc:
            raise AuthenticationError(
                f"Token-Cache {self.path} ist beschädigt - 'vnbportal estw login' erneut ausführen."
            ) from exc

    def save(self, tokens: TokenSet) -> None:
        write_private(self.path, json.dumps(asdict(tokens)))

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
