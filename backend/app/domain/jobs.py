"""Job records returned by the API and CLI. They contain filenames, not host paths."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["failed", "review_required", "succeeded"]
ReviewStatus = Literal["PASS", "FAIL", "REVIEW_REQUIRED"]


class JobError(BaseModel):
    """Safe failure description."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str


class HumanReview(BaseModel):
    """A person's decision. It is separate from machine checks."""

    model_config = ConfigDict(frozen=True)

    status: ReviewStatus
    note: str = ""


class JobRecord(BaseModel):
    """Durable job state."""

    model_config = ConfigDict(frozen=True)

    id: str
    status: JobStatus
    provider: str
    mannequin_id: str
    category: str | None
    product_name: str
    error: JobError | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    review: HumanReview | None = None


class JobView(BaseModel):
    """Public job payload."""

    model_config = ConfigDict(frozen=True)

    id: str
    status: JobStatus
    provider: str
    mannequin_id: str
    category: str | None
    product_name: str
    error: JobError | None = None
    review: HumanReview | None = None


class ArtifactLink(BaseModel):
    """Download descriptor. The URL is site-relative."""

    model_config = ConfigDict(frozen=True)

    role: str
    filename: str
    url: str
