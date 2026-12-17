"""Versioned data-only presets. All render parameters are validated after patching."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Unit = Annotated[float, Field(ge=0, le=1)]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Offset = Annotated[float, Field(ge=-1, le=1)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


class Anchor(Model):
    offset_x: Offset = 0
    offset_y: Offset = 0
    type: Literal["fixed", "hand", "face", "forehead", "object"] = "fixed"
    x: Unit = 0.5
    y: Unit = 0.5
    landmark: Literal["palm", "index"] = "palm"
    side: Literal["right", "left", "any"] = "any"


class Fire(Model):
    color: Color = "#FF5500"
    turbulence: Unit = 0.6
    intensity: float = Field(default=1, gt=0, le=3)


class Smoke(Model):
    color: Color = "#95929C"
    density: Unit = 0.6
    wind: list[Offset] = Field(
        default_factory=lambda: [0.15, -0.8], min_length=2, max_length=2
    )


class Bolt(Model):
    color: Color = "#6699FF"
    branches: int = Field(default=5, ge=0, le=16)
    frequency: float = Field(default=9, gt=0, le=30)
    thickness: float = Field(default=0.024, gt=0, le=0.15)


class Sparks(Model):
    color: Color = "#FFAA34"
    count: int = Field(default=60, ge=1, le=500)
    gravity: float = Field(default=1, ge=-10, le=10)
    velocity: float = Field(default=1, gt=0, le=5)


class Glow(Model):
    color: Color = "#FF7700"
    intensity: float = Field(default=0.6, gt=0, le=3)


class Layer(Model):
    id: Key
    opacity: Unit = 1
    scale: float = Field(default=1, gt=0, le=3)
    offset_x: Offset = 0
    offset_y: Offset = 0
    delay: float = Field(default=0, ge=0)
    blend_mode: Literal["add", "normal", "screen"] = "add"
    animation: list[list[Unit]] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def curve(self):
        prev = -1
        for pair in self.animation:
            if len(pair) != 2 or pair[0] <= prev:
                raise ValueError("Use increasing [fraction,opacity] pairs")
            prev = pair[0]
        return self


class FlameLayer(Layer):
    type: Literal["fire"]
    params: Fire = Field(default_factory=Fire)


class SmokeLayer(Layer):
    type: Literal["smoke"]
    blend_mode: Literal["add", "normal", "screen"] = "normal"
    params: Smoke = Field(default_factory=Smoke)


class LightningLayer(Layer):
    type: Literal["lightning"]
    params: Bolt = Field(default_factory=Bolt)


class SparkLayer(Layer):
    type: Literal["sparks"]
    params: Sparks = Field(default_factory=Sparks)


class GlowLayer(Layer):
    type: Literal["glow"]
    params: Glow = Field(default_factory=Glow)


Component = Annotated[
    FlameLayer | SmokeLayer | LightningLayer | SparkLayer | GlowLayer,
    Field(discriminator="type"),
]


class Preset(Model):
    schema_version: Literal["1.0"]
    name: Key
    duration: float = Field(gt=0, le=3600)
    size: float = Field(default=0.3, ge=0.02, le=1)
    seed: int = Field(default=42, ge=0, le=2147483647)
    anchor: Anchor = Field(default_factory=Anchor)
    components: list[Component] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def check_layers(self):
        if len({c.id for c in self.components}) != len(self.components):
            raise ValueError("Duplicate component id")
        if any(c.delay >= self.duration for c in self.components):
            raise ValueError("Delay must be shorter than duration")
        return self


def resolve(config, overrides=None):
    data = Preset.model_validate(config).model_dump()
    layers = {c["id"]: c for c in data["components"]}
    for path, value in (overrides or {}).items():
        parts = path.split(".")
        if len(parts) == 1 and path in ("duration", "size", "seed"):
            data[path] = value
        elif len(parts) == 2 and parts[0] == "anchor":
            data["anchor"][parts[1]] = value
        elif len(parts) == 3 and parts[0] == "components" and parts[1] in layers:
            layer = layers[parts[1]]
            key = parts[2]
            if key in ("type", "id", "params"):
                raise ValueError("Cannot replace layer identity")
            dest = layer if key in layer else layer["params"]
            dest[key] = value
        else:
            raise ValueError("Invalid override: " + path)
    return Preset.model_validate(data)
