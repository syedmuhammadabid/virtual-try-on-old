"""Structured provider failures. Messages omit credentials and response bodies."""


class ProviderError(Exception):
    """A provider could not produce a try-on image."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(message)
