"""Errors the user is meant to see.

Services raise these with a short, friendly message. `main.py` turns them into a
plain-text response with the right status code. Anything that is not an AppError is
treated as a bug: it is logged in full and the user only sees a generic message.
"""


class AppError(Exception):
    status_code = 400

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class BadWorkspaceError(AppError):
    status_code = 400


class RateLimitError(AppError):
    status_code = 429


class UnsupportedFileError(AppError):
    status_code = 415


class UnreadableFileError(AppError):
    status_code = 400


class FileTooLargeError(AppError):
    status_code = 413


class NotFoundError(AppError):
    status_code = 404


class LLMUnavailableError(AppError):
    """Groq is missing a key, down or over its limit. Not the user's fault."""

    status_code = 503
