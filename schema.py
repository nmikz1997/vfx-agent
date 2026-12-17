"""Legacy imports for the original MCP tools."""

from src.vfx_agent.domain import preset as _preset

Preset = _preset.Preset
resolve = _preset.resolve


def __getattr__(name):
    return getattr(_preset, name)
