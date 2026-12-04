"""Registration gate that applies the active edition and tool profile."""

from __future__ import annotations

from typing import Any

from fastmcp.server.auth import require_scopes

from edition import Edition
from schema_definitions import ERROR_RESPONSE_SCHEMA, get_tool_schema
from tool_catalog import GLAMA_TOOL_ALLOWLIST, PROMPT_CATALOG, catalog_name, spec_for
from tool_profile import ToolProfile


def publishable_output_schema(tool_name: str) -> dict[str, Any] | None:
    """Return an MCP-ready output schema that accepts success and error objects.

    Bare ``additionalProperties`` objects are skipped. Success/error ``oneOf``
    schemas keep every described object arm. Plain success objects are wrapped
    with ``ERROR_RESPONSE_SCHEMA`` so VIEWONLY and registry failures remain
    valid for schema-validating clients.
    """
    schema = get_tool_schema(tool_name)
    if not isinstance(schema, dict):
        return None

    if "oneOf" in schema:
        arms = [arm for arm in schema["oneOf"] if _is_publishable_object(arm)]
        if not arms:
            return None
        if not any(_is_required_error_schema(arm) for arm in arms):
            arms.append(ERROR_RESPONSE_SCHEMA)
        if len(arms) == 1:
            return arms[0]
        # FastMCP requires a root object type; keep success/error alternatives under it.
        combiner = "anyOf" if any(_is_mixed_status_error_schema(arm) for arm in arms) else "oneOf"
        return {"type": "object", combiner: arms}

    if not _is_publishable_object(schema):
        return None
    if _is_required_error_schema(schema):
        return schema
    combiner = "anyOf" if _is_mixed_status_error_schema(schema) else "oneOf"
    return {"type": "object", combiner: [schema, ERROR_RESPONSE_SCHEMA]}


def _is_publishable_object(schema: dict[str, Any]) -> bool:
    if schema.get("type") != "object":
        return False
    props = schema.get("properties")
    if not isinstance(props, dict) or not props:
        return False
    return _properties_described(props)


def _is_required_error_schema(schema: dict[str, Any]) -> bool:
    """True when ``error`` is a required property (pure error responses)."""
    props = schema.get("properties")
    required = schema.get("required") or []
    return isinstance(props, dict) and "error" in props and "error" in required


def _is_mixed_status_error_schema(schema: dict[str, Any]) -> bool:
    """True when ``error`` is optional beside other success fields (e.g. connection tests)."""
    props = schema.get("properties")
    required = schema.get("required") or []
    return isinstance(props, dict) and "error" in props and "error" not in required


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
