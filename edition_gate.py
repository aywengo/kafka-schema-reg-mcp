"""Registration gate that applies the active edition and tool profile."""

from __future__ import annotations

from typing import Any

from fastmcp.server.auth import require_scopes

from edition import Edition
from schema_definitions import get_tool_schema
from tool_catalog import GLAMA_TOOL_ALLOWLIST, PROMPT_CATALOG, catalog_name, spec_for
from tool_profile import ToolProfile


def publishable_output_schema(tool_name: str) -> dict[str, Any] | None:
    """Return an MCP-ready object output schema, or None when it would not help.

    Skips bare ``additionalProperties`` objects and ``oneOf`` roots that lack a
    described success object. Prefer the success arm of a success/error
    ``oneOf`` when that arm has described properties.
    """
    schema = get_tool_schema(tool_name)
    if not isinstance(schema, dict):
        return None

    candidate = schema
    if "oneOf" in schema:
        success = None
        for arm in schema["oneOf"]:
            if not isinstance(arm, dict) or arm.get("type") != "object":
                continue
            props = arm.get("properties")
            if isinstance(props, dict) and props and _properties_described(props):
                success = arm
                break
        if success is None:
            return None
        candidate = success

    if candidate.get("type") != "object":
        return None

    props = candidate.get("properties")
    if not isinstance(props, dict) or not props:
        return None
    if not _properties_described(props):
        return None
    return candidate


def _properties_described(properties: dict[str, Any]) -> bool:
    for value in properties.values():
        if not isinstance(value, dict):
            return False
        if not value.get("description"):
            return False
    return True


class EditionGate:
    """Proxy a FastMCP instance, registering only active-edition components."""

    def __init__(
        self,
        server: Any,
        edition: Edition,
        *,
        auth_enabled: bool = False,
        tool_profile: ToolProfile = ToolProfile.FULL,
    ):
        self._server = server
        self.edition = edition
        self.auth_enabled = auth_enabled
        self.tool_profile = tool_profile

    def _should_register(self, public_name: str, min_edition: Edition) -> bool:
        if self.tool_profile == ToolProfile.GLAMA:
            return public_name in GLAMA_TOOL_ALLOWLIST
        return min_edition <= self.edition

    def tool(self, *args: Any, **kwargs: Any):
        def decorator(fn):
            spec = spec_for(fn.__name__)
            if spec is None:
                return fn
            public_name = catalog_name(fn.__name__)
            if not self._should_register(public_name, spec.min_edition):
                return fn
            options = dict(kwargs)
            if public_name != fn.__name__:
                options["name"] = public_name
            if spec.task and "task" not in options:
                options["task"] = True
            if self.auth_enabled and spec.scope and "auth" not in options:
                options["auth"] = require_scopes(spec.scope)
            if spec.annotations is not None and "annotations" not in options:
                options["annotations"] = spec.annotations
            if "output_schema" not in options:
                output_schema = publishable_output_schema(public_name)
                if output_schema is not None:
                    options["output_schema"] = output_schema
            return self._server.tool(*args, **options)(fn)

        return decorator

    def prompt(self, *args: Any, **kwargs: Any):
        name = kwargs.get("name")
        spec = PROMPT_CATALOG.get(name)
        if spec is None or spec.min_edition > self.edition:
            return lambda fn: fn
        return self._server.prompt(*args, **kwargs)

    def resource(self, *args: Any, **kwargs: Any):
        options = dict(kwargs)
        options.setdefault("mime_type", "application/json")
        if self.auth_enabled and "auth" not in options:
            options["auth"] = require_scopes("read")
        return self._server.resource(*args, **options)

    def add_extension(self, *args: Any, **kwargs: Any):
        return self._server.add_extension(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._server, name)
