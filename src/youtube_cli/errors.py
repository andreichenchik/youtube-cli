"""Domain and transport errors for youtube-cli."""

from __future__ import annotations


class YouTubeCLIError(Exception):
    """Base error for youtube-cli."""


class ValidationError(YouTubeCLIError):
    """Raised when user input fails validation."""


class NotFoundError(YouTubeCLIError):
    """Raised when a requested resource cannot be found."""


class AmbiguousReferenceError(YouTubeCLIError):
    """Raised when a non-unique user reference is provided."""


class APIRequestError(YouTubeCLIError):
    """Raised when YouTube API request returns non-success status."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(f"{status_code}: {message}")
