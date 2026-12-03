"""Unit tests for published MCP output schemas and export normalization."""

from __future__ import annotations

from typing import Any

import jsonschema

from edition_gate import publishable_output_schema
from schema_definitions import ERROR_RESPONSE_SCHEMA
from schema_registry_common import export_schema
from schema_validation import create_error_response


class _FakeClient:
    config: Any

    def __init__(self) -> None:
        self.config = type("Cfg", (), {"public_url": lambda self: "http://registry.test"})()

    def get_schema(self, subject: str, version: str, context: str | None = None) -> dict[str, Any]:
        return {
            "subject": subject,
            "version": 3 if version == "latest" else int(version),
            "id": 1001,
            "schema": json_schema(),
        }


def json_schema() -> dict[str, Any]:
    return {
        "type": "record",
        "name": "User",
        "fields": [{"name": "id", "type": "int"}],
    }


def test_publishable_schema_keeps_error_alternative_for_oneof_tools() -> None:
    schema = publishable_output_schema("register_schema")
    assert schema is not None
    assert schema.get("type") == "object"
    assert "oneOf" in schema
    assert any("error" in (arm.get("properties") or {}) for arm in schema["oneOf"])

    error = create_error_response(
        "Operation not allowed: VIEWONLY",
        error_code="VIEWONLY_VIOLATION",
        registry_mode="single",
    )
    jsonschema.validate(error, schema)


def test_publishable_schema_wraps_plain_success_with_error_arm() -> None:
    schema = publishable_output_schema("compare_registries")
    assert schema is not None
    assert schema.get("type") == "object"
    assert schema.get("oneOf")
    assert schema["oneOf"][-1] == ERROR_RESPONSE_SCHEMA

    success = {
        "source_registry": "dev",
        "target_registry": "prod",
        "differences": {"subjects": {"only_in_source": []}},
        "registry_mode": "multi",
        "mcp_protocol_version": "2025-06-18",
        "timestamp": "2026-12-03T00:00:00",
    }
    jsonschema.validate(success, schema)
    jsonschema.validate(
        create_error_response("boom", error_code="COMPARE_FAILED", registry_mode="multi"),
        schema,
    )


def test_export_schema_avro_idl_returns_object_contract() -> None:
    result = export_schema(_FakeClient(), "user-value", version="latest", format="avro_idl")
    assert isinstance(result, dict)
    assert result["format"] == "avro_idl"
    assert result["subject"] == "user-value"
    assert result["version"] == 3
    assert "record User" in result["content"] or "User" in result["content"]
    schema = publishable_output_schema("export_schema")
    assert schema is not None
    jsonschema.validate(
        {
            **result,
            "registry_mode": "single",
            "mcp_protocol_version": "2025-06-18",
            "timestamp": "2026-12-03T00:00:00",
        },
        schema,
    )


def test_export_schema_accepts_avro_idl_alias() -> None:
    result = export_schema(_FakeClient(), "user-value", format="avro-idl")
    assert result["format"] == "avro_idl"
    assert "content" in result
