"""Wire adapters for v1 manifests. Times use nonnegative integer microseconds."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def micros(seconds: float) -> int:
    value = Decimal(str(seconds))
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid timestamp")
    return int((value * 1000000).to_integral_value(rounding=ROUND_HALF_UP))


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Interval(Contract):
    start_us: int = Field(ge=0)
    end_us: int = Field(gt=0)

    @model_validator(mode="after")
    def bounds(self) -> "Interval":
        if self.start_us >= self.end_us:
            raise ValueError("Empty interval")
        return self


class Sample(Contract):
    t_us: int = Field(ge=0)
    state: Literal["detected", "interpolated", "lost"]
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def coordinates(self) -> "Sample":
        if (self.x is None) != (self.y is None) or (self.x is None) != (
            self.state == "lost"
        ):
            raise ValueError("Invalid sample state")
        return self


def samples(points: list[list[float]], hz: int) -> list[Sample]:
    result: list[Sample] = []
    for t, x, y in points:
        stamp = micros(t)
        if result:
            gap = stamp - result[-1].t_us
            if gap <= 0:
                raise ValueError("Non-monotonic track")
            if gap > 1500000 / hz:
                result.append(
                    Sample(t_us=result[-1].t_us + round(1000000 / hz), state="lost")
                )
        result.append(Sample(t_us=stamp, state="detected", x=x, y=y))
    return result


def timeline_view(m: dict[str, Any], project_id: str, revision: int) -> dict[str, Any]:
    if m.get("schema_version", "1.0") != "1.0":
        raise ValueError("UNSUPPORTED_VERSION")
    layers: list[dict[str, Any]] = []

    def add(key: str, kind: str, z: int, start: float, end: float, ref: str) -> None:
        span = Interval(start_us=micros(start), end_us=micros(end))
        layers.append(
            {
                "id": key,
                "kind": kind,
                "z_index": z,
                "source_in_us": 0,
                kind + "_ref": ref,
                **span.model_dump(),
            }
        )

    add("source", "video", -2147483648, 0, m["duration"], m["sha256"])
    for layer in m["layers"]:
        c = layer["clip"]
        add("fx/" + layer["id"], "effect", c["z"], c["start"], c["end"], layer["id"])
    for i, s in enumerate(m["audio"].get("sounds", [])):
        add(
            f"audio/{i}",
            "audio",
            0,
            s["start"],
            min(m["duration"], s["start"] + s["duration"]),
            m["sound_hashes"][s["name"]],
        )
    return {
        "timeline_id": project_id,
        "project_id": project_id,
        "revision": revision,
        "layers": layers,
        "schema_version": "1.0",
    }
