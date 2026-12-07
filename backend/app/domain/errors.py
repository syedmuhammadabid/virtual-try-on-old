"""Structured ingestion failures. Messages are safe to return to a caller."""


class IngestionError(Exception):
    """A supplied file or path failed validation."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)
