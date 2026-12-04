"""Unit tests for published MCP output schemas and export normalization."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import jsonschema

from edition_gate import publishable_output_schema
from export_tools import export_schema_tool
from schema_definitions import ERROR_RESPONSE_SCHEMA
from schema_registry_common import export_schema, schema_export_content
from schema_validation import create_error_response


class _FakeClient:
    config: Any

    def __init__(self, schema: Any | None = None) -> None:
        self.config = type("Cfg", (), {"public_url": lambda self: "http://registry.test"})()
        self._schema = schema if schema is not None else json_schema()

    def get_schema(self, subject: str, version: str, context: str | None = None) -> dict[str, Any]:
        return {
            "subject": subject,
            "version": 3 if version == "latest" else int(version),
            "id": 1001,
            "schema": self._schema,
            "schemaType": "AVRO",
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


def test_connection_schema_uses_anyof_for_mixed_status_error() -> None:
    schema = publishable_output_schema("test_registry_connection")
    assert schema is not None
    assert schema.get("type") == "object"
    assert "anyOf" in schema

    jsonschema.validate(
        create_error_response("Registry 'x' not found", error_code="REGISTRY_NOT_FOUND", registry_mode="multi"),
        schema,
    )
    jsonschema.validate(
        {
            "status": "error",
            "registry": "dev",
            "error": "HTTP 503",
            "registry_mode": "multi",
            "mcp_protocol_version": "2025-06-18",
            "timestamp": "2026-12-04T00:00:00",
        },
        schema,
    )


def test_registry_statistics_schema_matches_async_helper_shape() -> None:
    schema = publishable_output_schema("get_registry_statistics")
    assert schema is not None

    with_details = {
        "registry": "default",
        "total_contexts": 1,
        "total_schemas": 2,
        "total_versions": 3,
        "average_versions_per_schema": 1.5,
        "contexts": [{"context": ".", "schemas": 2, "versions": 3}],
        "counted_at": "2026-12-04T00:00:00",
        "registry_mode": "single",
        "mcp_protocol_version": "2025-06-18",
        "timestamp": "2026-12-04T00:00:00",
    }
    without_details = {
        **with_details,
        "contexts": None,
    }
    jsonschema.validate(with_details, schema)
    jsonschema.validate(without_details, schema)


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


def test_schema_export_content_serializes_unions_and_primitives_as_json() -> None:
    assert json.loads(schema_export_content(["null", "string"])) == ["null", "string"]
    assert json.loads(schema_export_content("string")) == "string"
    assert json.loads(schema_export_content("null")) == "null"
    assert json.loads(schema_export_content(None)) == "null"
    assert json.loads(schema_export_content({"type": "int"})) == {"type": "int"}
    assert schema_export_content('syntax = "proto3";', schema_type="PROTOBUF") == 'syntax = "proto3";'


def test_export_schema_json_content_for_list_and_primitive_schemas() -> None:
    union_result = export_schema(_FakeClient(schema=["null", "string"]), "union-value", format="json")
    assert json.loads(union_result["content"]) == ["null", "string"]

    primitive_result = export_schema(_FakeClient(schema="string"), "prim-value", format="json")
    assert json.loads(primitive_result["content"]) == "string"

    # Registry stores Avro null as the JSON text ``null``; keep the type name.
    null_result = export_schema(_FakeClient(schema="null"), "null-value", format="json")
    assert null_result["schema"] == "null"
    assert json.loads(null_result["content"]) == "null"


def test_get_schema_published_schema_allows_array_and_boolean() -> None:
    schema = publishable_output_schema("get_schema")
    assert schema is not None
    base = {
        "subject": "s",
        "version": 1,
        "id": 1,
        "registry_mode": "single",
        "mcp_protocol_version": "2025-06-18",
        "timestamp": "2026-12-04T00:00:00",
    }
    jsonschema.validate({**base, "schema": ["null", "string"]}, schema)
    jsonschema.validate({**base, "schema": True}, schema)

    by_id = publishable_output_schema("get_schema_by_id")
    assert by_id is not None
    jsonschema.validate(
        {
            "id": 1,
            "schema": ["null", "int"],
            "registry_mode": "single",
            "mcp_protocol_version": "2025-06-18",
            "timestamp": "2026-12-04T00:00:00",
        },
        by_id,
    )


def test_cleanup_batch_schemas_match_handler_shapes() -> None:
    clear_one = publishable_output_schema("clear_context_batch")
    assert clear_one is not None
    jsonschema.validate(
        {
            "subjects_found": 3,
            "subjects_deleted": 0,
            "context_deleted": True,
            "dry_run": True,
            "duration_seconds": 0.01,
            "success_rate": 100.0,
            "performance": 0.0,
            "message": "DRY RUN: Would delete 3 subjects",
            "registry": "default",
            "batching_method": "application_level",
            "registry_mode": "single",
            "mcp_protocol_version": "2025-06-18",
            "timestamp": "2026-12-04T00:00:00",
        },
        clear_one,
    )

    clear_many = publishable_output_schema("clear_multiple_contexts_batch")
    assert clear_many is not None
    jsonschema.validate(
        {
            "contexts_processed": 2,
            "total_subjects_found": 5,
            "total_subjects_deleted": 5,
            "contexts_deleted": 2,
            "dry_run": False,
            "duration_seconds": 1.2,
            "success_rate": 100.0,
            "performance": 4.1,
            "message": "Cleared 2 contexts",
            "errors": None,
            "batching_method": "application_level",
            "registry_mode": "single",
            "mcp_protocol_version": "2025-06-18",
            "timestamp": "2026-12-04T00:00:00",
        },
        clear_many,
    )


def test_export_schema_tool_returns_error_without_success_fields() -> None:
    manager = MagicMock()
    client = MagicMock()
    client.config = type("Cfg", (), {"name": "default"})()
    client.get_schema.return_value = {"error": "Subject 'missing' not found"}
    manager.get_registry.return_value = client

    result = export_schema_tool(
        "missing",
        manager,
        "multi",
        version="latest",
        format="json",
        registry="default",
    )
    assert "error" in result
    assert "subject" not in result
    assert "content" not in result
    assert "format" not in result

    schema = publishable_output_schema("export_schema")
    assert schema is not None
    matching = 0
    for arm in schema.get("oneOf") or schema.get("anyOf") or []:
        try:
            jsonschema.validate(result, arm)
            matching += 1
        except jsonschema.ValidationError:
            pass
    assert matching == 1
    jsonschema.validate(result, schema)
