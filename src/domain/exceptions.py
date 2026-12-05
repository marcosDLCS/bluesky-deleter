"""Domain exceptions for Bluesky Deleter (bdel)."""

from __future__ import annotations


class BdelError(Exception):
    """Base exception for all domain errors within Bluesky Deleter."""


class AuthError(BdelError):
    """Raised when Bluesky authentication, credentials, or session refresh fails."""


class ApiError(BdelError):
    """Raised when an AT Protocol XRPC request fails."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class RateLimitError(ApiError):
    """Raised when AT Protocol rate limits persist after retry attempts."""

    def __init__(
        self,
        message: str,
        retry_after: float | None = None,
        status_code: int | None = 429,
    ) -> None:
        super().__init__(message, status_code=status_code)
        self.retry_after = retry_after


class ValidationError(BdelError):
    """Raised when deletion criteria, timestamps, handles, or domain invariants are invalid."""
