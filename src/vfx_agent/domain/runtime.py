"""Local resource policy. Never serialize environment variables or private paths."""

import json
import os
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Code = Literal[
    "INVALID_ARGUMENT",
    "NOT_FOUND",
    "CONFLICT",
    "ARCHIVED",
    "ASSET_CHANGED",
    "DEPENDENCY_MISSING",
    "DB_UNAVAILABLE",
    "RESOURCE_LIMIT",
    "RENDER_FAILED",
    "UNSUPPORTED_VERSION",
]


class Error(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    message: str
    retryable: bool
    request_id: str
    details: dict[str, int]


class Fault(ValueError):
    def __init__(self, code: Code, **details: int) -> None:
        self.error = Error(
            code=code,
            message=code.replace("_", " ").lower(),
            retryable=code == "DB_UNAVAILABLE",
            request_id=uuid.uuid4().hex,
            details=details,
        )
        super().__init__(self.error.model_dump_json())


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    max_pixels: int = Field(default=9000000, ge=1024, le=36000000)
    max_bytes: int = Field(default=16 * 1024**3, ge=1024)
    timeout: int = Field(default=3600, ge=2, le=86400)
    max_seconds: int = Field(default=3600, ge=1, le=86400)
    min_free_mb: int = Field(default=128, ge=0)
    workers: Literal[1] = 1

    @classmethod
    def load(cls, **overrides: int) -> "Settings":
        values = {
            name: int(os.environ["VFX_" + name.upper()])
            for name in cls.model_fields
            if "VFX_" + name.upper() in os.environ
        }
        return cls.model_validate({**values, **overrides})

    def validate_source(self, size: int, area: int, duration: float) -> None:
        if (
            size > self.max_bytes
            or area > self.max_pixels
            or not 0 < duration <= self.max_seconds
        ):
            raise Fault("RESOURCE_LIMIT")


def event(job_id: str, status: str, elapsed: float) -> str:
    return json.dumps(
        {
            "job_id": str(uuid.UUID(job_id)),
            "status": status,
            "elapsed_ms": round(elapsed * 1000),
        }
    )
