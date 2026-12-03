"""Tool-list profile resolution for MCP registration.

A profile decides which catalog tools appear in ``tools/list``. Editions still
gate the full catalog; the Glama profile publishes a fixed allowlist so the
directory score sees a small, coherent surface without shrinking viewer,
editor, or admin for operators.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum


class ToolProfile(str, Enum):
    FULL = "full"
    GLAMA = "glama"


_NAMES = {
    "full": ToolProfile.FULL,
    "glama": ToolProfile.GLAMA,
}


@dataclass(frozen=True)
class ToolProfileResolution:
    profile: ToolProfile
    source: str


def resolve_tool_profile() -> ToolProfileResolution:
    """Resolve ``MCP_TOOL_PROFILE``; unset means the full edition catalog."""
    raw = os.getenv("MCP_TOOL_PROFILE")
    if raw is None or raw.strip() == "":
        return ToolProfileResolution(ToolProfile.FULL, "default")

    key = raw.strip().lower()
    try:
        return ToolProfileResolution(_NAMES[key], "MCP_TOOL_PROFILE")
    except KeyError:
        valid = ", ".join(_NAMES)
        raise RuntimeError(f"MCP_TOOL_PROFILE={raw!r} is not a valid profile; choose one of: {valid}") from None
