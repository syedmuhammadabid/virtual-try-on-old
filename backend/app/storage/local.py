"""Local artifact store. Keys are relative. Writes cannot leave the storage root."""

import hashlib
import os
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.domain.errors import IngestionError

_JOB_ID = re.compile(r"^[a-f0-9]{32}$")
_SEGMENT = re.compile(r"^[A-Za-z0-9._-]+$")


class ArtifactRef(BaseModel):
    """A stored file, addressed by a storage-relative key."""

    model_config = ConfigDict(frozen=True)

    key: str
    sha256: str
    byte_length: int
    role: str


class LocalArtifactStore:
    """Write each original payload once under a job directory."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def write_once(self, job_id: str, role: str, filename: str, content: bytes) -> ArtifactRef:
        destination = self._destination(job_id, role, filename)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise IngestionError("already_stored", "This original file was already stored.") from exc
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        key = destination.relative_to(self.root).as_posix()
        return ArtifactRef(
            key=key,
            sha256=hashlib.sha256(content).hexdigest(),
            byte_length=len(content),
            role=role,
        )

    def read(self, key: str) -> bytes:
        path = self._key_path(key)
        return path.read_bytes()

    def _destination(self, job_id: str, role: str, filename: str) -> Path:
        if _JOB_ID.fullmatch(job_id) is None:
            raise IngestionError("invalid_job", "The job id is not valid.")
        if _SEGMENT.fullmatch(role) is None or _SEGMENT.fullmatch(filename) is None:
            raise IngestionError("path_traversal", "The artifact name is not safe.")
        candidate = (self.root / "jobs" / job_id / role / filename).resolve()
        if not candidate.is_relative_to(self.root):
            raise IngestionError("path_traversal", "The artifact path escapes storage.")
        return candidate

    def _key_path(self, key: str) -> Path:
        if key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise IngestionError("path_traversal", "The artifact key escapes storage.")
        candidate = (self.root / key).resolve()
        if not candidate.is_relative_to(self.root):
            raise IngestionError("path_traversal", "The artifact key escapes storage.")
        return candidate
