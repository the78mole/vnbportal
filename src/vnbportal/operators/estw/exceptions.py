from vnbportal.exceptions import VnbportalError


class EstwClientError(VnbportalError):
    """Base exception for this library."""


class AuthenticationError(EstwClientError):
    """Login or token refresh failed."""


class ApiError(EstwClientError):
    """The portal backend returned an error response."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(f"API request failed with status {status_code}: {message}")
