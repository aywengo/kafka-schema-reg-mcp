#!/usr/bin/env python3
"""
Schema Definitions for Kafka Schema Registry MCP Server

Comprehensive JSON Schema definitions for all 48 tools to support
structured tool output per MCP 2025-06-18 specification.

Categories:
- Base schemas (error/success responses, common fields)
- Schema operations (register, get, versions, compatibility)
- Registry management (info, connection, status)
- Configuration management (global/subject config)
- Mode management (registry/subject modes)
- Context operations (list, create, delete)
- Export operations (schema, subject, context, global)
- Migration operations (schema, context, status)
- Statistics operations (counts, registry stats)
- Batch operations (context clearing)
- Task management (status, progress, control)
- Elicitation management (requests, status)
"""

from typing import Any, Dict

# ===== BASE SCHEMAS =====

# Common metadata fields used across responses
METADATA_FIELDS = {
    "registry_mode": {
        "type": "string",
        "enum": ["single", "multi"],
        "description": "Operating mode of the registry system",
    },
    "mcp_protocol_version": {
        "type": "string",
        "pattern": r"^\d{4}-\d{2}-\d{2}$",
        "description": "MCP protocol version",
    },
    "timestamp": {
        "type": "string",
        "format": "date-time",
        "description": "Timestamp of the response",
    },
}

# Standard error response schema
ERROR_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "error": {
            "type": "string",
            "description": "Error message describing what went wrong",
        },
        "error_code": {"type": "string", "description": "Machine-readable error code"},
        "details": {"type": "object", "description": "Additional error details"},
        **METADATA_FIELDS,
    },
    "required": ["error"],
    "additionalProperties": True,
}

# Standard success response schema
SUCCESS_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "description": "Success message"},
        "data": {"type": "object", "description": "Additional response data"},
        **METADATA_FIELDS,
    },
    "required": ["message"],
    "additionalProperties": True,
}

# ===== SCHEMA OPERATION SCHEMAS =====

# Schema registration response
REGISTER_SCHEMA_SCHEMA = {
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "id": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Unique schema ID assigned by registry",
                },
                "subject": {"type": "string", "description": "Subject name for the schema"},
                "version": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Version number of the registered schema",
                },
                "registry": {
                    "type": "string",
                    "description": "Registry name (multi-registry mode)",
                },
                **METADATA_FIELDS,
            },
            "required": ["id"],
            "additionalProperties": True,
        },
        ERROR_RESPONSE_SCHEMA,  # Allow error responses
    ],
}

# Get schema response
GET_SCHEMA_SCHEMA = {
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "subject": {"type": "string", "description": "Subject name"},
                "version": {"type": "integer", "minimum": 1, "description": "Schema version"},
                "id": {"type": "integer", "minimum": 1, "description": "Unique schema ID"},
                "schema": {
                    "oneOf": [
                        {"type": "string", "description": "Schema as a JSON string"},
                        {"type": "object", "description": "Parsed object schema"},
                        {"type": "array", "description": "Parsed Avro union schema"},
                        {"type": "boolean", "description": "Boolean JSON Schema (true/false)"},
                    ],
                    "description": "Schema definition (string, object, union array, or boolean JSON Schema)",
                },
                "schemaType": {
                    "type": "string",
                    "enum": ["AVRO", "JSON", "PROTOBUF"],
                    "description": "Type of schema",
                },
                "references": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "subject": {"type": "string"},
                            "version": {"type": "integer", "minimum": 1},
                        },
                        "required": ["name", "subject", "version"],
                    },
                    "description": "Schema references to other schemas",
                },
                "registry": {
                    "type": "string",
                    "description": "Registry name (multi-registry mode)",
                },
                **METADATA_FIELDS,
            },
            "required": ["subject", "version", "id", "schema"],
            "additionalProperties": True,
        },
        ERROR_RESPONSE_SCHEMA,  # Allow error responses
    ],
}

# Schema versions list response
GET_SCHEMA_VERSIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {
            "type": "string",
            "description": "Subject name for which versions are listed",
        },
        "versions": {
            "type": "array",
            "items": {"type": "integer", "minimum": 1},
            "description": "List of available schema versions",
        },
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        "_links": {
            "type": "object",
            "description": "Navigation links to related resources",
            "additionalProperties": True,
        },
        **METADATA_FIELDS,
    },
    "required": ["subject", "versions"],
    "additionalProperties": True,
}

# Compatibility check response
CHECK_COMPATIBILITY_SCHEMA = {
    "type": "object",
    "properties": {
        "is_compatible": {
            "type": "boolean",
            "description": "Whether the schema is compatible",
        },
        "compatibility_level": {
            "type": "string",
            "enum": [
                "BACKWARD",
                "FORWARD",
                "FULL",
                "NONE",
                "BACKWARD_TRANSITIVE",
                "FORWARD_TRANSITIVE",
                "FULL_TRANSITIVE",
            ],
            "description": "Compatibility level used for check",
        },
        "messages": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Detailed compatibility messages",
        },
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        **METADATA_FIELDS,
    },
    "required": ["is_compatible"],
    "additionalProperties": True,
}

# Subject list response
LIST_SUBJECTS_SCHEMA = {
    "type": "object",
    "properties": {
        "subjects": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of subject names",
        },
        "context": {
            "type": ["string", "null"],
            "description": "Schema context filter used",
        },
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        "_links": {
            "type": "object",
            "description": "Navigation links to related resources",
            "additionalProperties": True,
        },
        **METADATA_FIELDS,
    },
    "required": ["subjects"],
    "additionalProperties": True,
}

# ===== REGISTRY MANAGEMENT SCHEMAS =====

# Registry information schema
REGISTRY_INFO_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "Registry name"},
        "url": {"type": "string", "format": "uri", "description": "Registry URL"},
        "status": {
            "type": "string",
            "enum": ["connected", "disconnected", "error", "unknown"],
            "description": "Connection status",
        },
        "auth_type": {
            "type": "string",
            "enum": ["none", "basic", "oauth", "ssl"],
            "description": "Authentication type",
        },
        "viewonly": {
            "type": "boolean",
            "description": "Whether registry is in viewonly mode",
        },
        "version": {"type": "string", "description": "Schema Registry server version"},
        "capabilities": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Server capabilities",
        },
        **METADATA_FIELDS,
    },
    "required": ["name", "url"],
    "additionalProperties": True,
}

# Default registry lookup response
GET_DEFAULT_REGISTRY_SCHEMA = {
    "type": "object",
    "properties": {
        "default_registry": {
            "type": ["string", "null"],
            "description": "Name of the current default registry",
        },
        "info": {
            "type": ["object", "null"],
            "description": "Detailed information about the default registry (when available)",
            "additionalProperties": True,
        },
        "available_registries": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of configured registries (multi-registry mode)",
        },
        **METADATA_FIELDS,
    },
    "required": ["default_registry"],
    "additionalProperties": True,
}

# List registries response
LIST_REGISTRIES_SCHEMA = {
    "type": "object",
    "properties": {
        "registries": {
            "type": "array",
            "items": REGISTRY_INFO_SCHEMA,
            "description": "List of registry configurations",
        },
        "total_count": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of registries",
        },
        "default_registry": {
            "type": "string",
            "description": "Name of the default registry",
        },
        "message": {
            "type": "string",
            "description": "Helpful message when no registries are configured",
        },
        "help": {
            "type": "object",
            "properties": {
                "single_mode": {"type": "string"},
                "multi_mode": {"type": "string"},
            },
            "description": "Help information for configuring registries",
        },
        **METADATA_FIELDS,
    },
    "required": ["registries", "total_count"],
    "additionalProperties": True,
}

# Test connection response
TEST_CONNECTION_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["connected", "disconnected", "error"],
            "description": "Connection test result",
        },
        "response_time_ms": {
            "type": "number",
            "minimum": 0,
            "description": "Response time in milliseconds",
        },
        "server_version": {
            "type": "string",
            "description": "Schema Registry server version",
        },
        "error": {
            "type": "string",
            "description": "Error message if connection failed",
        },
        "metadata": {"type": "object", "description": "Additional server metadata"},
        **METADATA_FIELDS,
    },
    "required": ["status"],
    "additionalProperties": True,
}

# Test all registries response
TEST_ALL_REGISTRIES_SCHEMA = {
    "type": "object",
    "properties": {
        "registry_tests": {
            "type": "object",
            "patternProperties": {".*": TEST_CONNECTION_SCHEMA},
            "description": "Test results for each registry",
        },
        "total_registries": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of registries tested",
        },
        "connected": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of successful connections",
        },
        "failed": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of failed connections",
        },
        **METADATA_FIELDS,
    },
    "required": ["registry_tests", "total_registries", "connected", "failed"],
    "additionalProperties": True,
}

# ===== CONFIGURATION SCHEMAS =====

# Configuration response (global and subject)
CONFIG_SCHEMA = {
    "type": "object",
    "properties": {
        "compatibility": {
            "type": "string",
            "enum": [
                "BACKWARD",
                "FORWARD",
                "FULL",
                "NONE",
                "BACKWARD_TRANSITIVE",
                "FORWARD_TRANSITIVE",
                "FULL_TRANSITIVE",
            ],
            "description": "Compatibility level",
        },
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        **METADATA_FIELDS,
    },
    "required": ["compatibility"],
    "additionalProperties": True,
}

# ===== MODE MANAGEMENT SCHEMAS =====

# Mode response (global and subject)
MODE_SCHEMA = {
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["IMPORT", "READONLY", "READWRITE"],
                    "description": "Current mode",
                },
                "registry": {
                    "type": "string",
                    "description": "Registry name (multi-registry mode)",
                },
                **METADATA_FIELDS,
            },
            "required": ["mode"],
            "additionalProperties": True,
        },
        ERROR_RESPONSE_SCHEMA,  # Allow error responses
    ],
}

# ===== CONTEXT SCHEMAS =====

# Context list response
LIST_CONTEXTS_SCHEMA = {
    "type": "object",
    "properties": {
        "contexts": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of context names",
        },
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        "_links": {
            "type": "object",
            "description": "Navigation links to related resources",
            "additionalProperties": True,
        },
        **METADATA_FIELDS,
    },
    "required": ["contexts"],
    "additionalProperties": True,
}

# Registry comparison response
COMPARE_REGISTRIES_SCHEMA = {
    "type": "object",
    "properties": {
        "source_registry": {
            "type": "string",
            "description": "Source registry name compared",
        },
        "target_registry": {
            "type": "string",
            "description": "Target registry name compared",
        },
        "timestamp": {
            "type": "string",
            "format": "date-time",
            "description": "When the comparison was produced",
        },
        "differences": {
            "type": "object",
            "description": "Subject, context, and optional config differences between registries",
            "additionalProperties": True,
        },
        **METADATA_FIELDS,
    },
    "required": ["source_registry", "target_registry", "differences"],
    "additionalProperties": True,
}

# Context operation response (create/delete)
CONTEXT_OPERATION_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "description": "Operation result message"},
        "context": {"type": "string", "description": "Context name"},
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        **METADATA_FIELDS,
    },
    "required": ["message"],
    "additionalProperties": True,
}

# ===== EXPORT SCHEMAS =====

# Schema export response
EXPORT_SCHEMA_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string", "description": "Subject name"},
        "version": {"type": "integer", "minimum": 1, "description": "Schema version"},
        "format": {
            "type": "string",
            "enum": ["json", "avro_idl"],
            "description": "Export format (``avro_idl``; ``avro-idl`` is accepted as an alias)",
        },
        "content": {"type": "string", "description": "Exported schema content"},
        "metadata": {"type": "object", "description": "Schema metadata"},
        **METADATA_FIELDS,
    },
    "required": ["subject", "version", "format", "content"],
    "additionalProperties": True,
}

# Subject export response
EXPORT_SUBJECT_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string", "description": "Subject name"},
        "versions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "version": {"type": "integer", "minimum": 1},
                    "id": {"type": "integer", "minimum": 0},
                    "schema": {
                        "oneOf": [
                            {"type": "string", "description": "The schema definition as JSON string"},
                            {"type": "object", "description": "The schema definition as JSON object"},
                        ]
                    },
                    "schemaType": {"type": "string"},
                },
                "required": ["version", "id", "schema"],
            },
            "description": "All versions of the subject",
        },
        "config": {"type": "object", "description": "Subject configuration"},
        "export_metadata": {
            "type": "object",
            "properties": {
                "exported_at": {"type": "string", "format": "date-time"},
                "total_versions": {"type": "integer", "minimum": 0},
                "include_config": {"type": "boolean"},
            },
        },
        **METADATA_FIELDS,
    },
    "required": ["subject", "versions"],
    "additionalProperties": True,
}

# ===== MIGRATION SCHEMAS =====

# Migration response
MIGRATE_SCHEMA_SCHEMA = {
    "type": "object",
    "properties": {
        "migration_id": {
            "type": "string",
            "description": "Unique migration identifier",
        },
        "status": {
            "type": "string",
            "enum": ["pending", "running", "completed", "failed"],
            "description": "Migration status",
        },
        "source_registry": {"type": "string", "description": "Source registry name"},
        "target_registry": {"type": "string", "description": "Target registry name"},
        "subject": {"type": "string", "description": "Subject being migrated"},
        "dry_run": {"type": "boolean", "description": "Whether this was a dry run"},
        "results": {
            "type": "object",
            "properties": {
                "migrated_versions": {"type": "array", "items": {"type": "integer"}},
                "errors": {"type": "array", "items": {"type": "string"}},
                "warnings": {"type": "array", "items": {"type": "string"}},
            },
        },
        **METADATA_FIELDS,
    },
    "required": ["status", "source_registry", "target_registry"],
    "additionalProperties": True,
}

# ===== STATISTICS SCHEMAS =====

# Count response
COUNT_SCHEMA = {
    "type": "object",
    "properties": {
        "count": {"type": "integer", "minimum": 0, "description": "Count result"},
        "scope": {
            "type": "string",
            "description": "What was counted (contexts, schemas, versions)",
        },
        "context": {
            "type": "string",
            "description": "Context name if scoped to context",
        },
        "registry": {"type": "string", "description": "Registry name"},
        **METADATA_FIELDS,
    },
    "required": ["count", "scope"],
    "additionalProperties": True,
}

# Registry statistics response
REGISTRY_STATISTICS_SCHEMA = {
    "type": "object",
    "properties": {
        "registry": {"type": "string", "description": "Registry name"},
        "total_contexts": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of contexts",
        },
        "total_schemas": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of schemas (subjects) counted",
        },
        "total_versions": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of schema versions counted",
        },
        "average_versions_per_schema": {
            "type": "number",
            "minimum": 0,
            "description": "Mean versions per schema in the counted scope",
        },
        "contexts": {
            "type": ["array", "null"],
            "items": {
                "type": "object",
                "properties": {
                    "context": {"type": "string", "description": "Context name"},
                    "schemas": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Schema (subject) count in the context",
                    },
                    "versions": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Version count in the context",
                    },
                    "error": {
                        "type": "string",
                        "description": "Per-context collection error, if any",
                    },
                },
                "required": ["context"],
                "additionalProperties": True,
            },
            "description": "Per-context statistics, or null when details were omitted",
        },
        "counted_at": {
            "type": "string",
            "format": "date-time",
            "description": "When statistics were generated",
        },
        **METADATA_FIELDS,
    },
    "required": ["total_contexts", "total_schemas", "total_versions"],
    "additionalProperties": True,
}

_INSIGHT_SUBJECT_REF = {
    "type": "object",
    "properties": {"context": {"type": "string"}, "subject": {"type": "string"}},
    "required": ["context", "subject"],
}

# Registry insights response
REGISTRY_INSIGHTS_SCHEMA = {
    "type": "object",
    "properties": {
        "registry": {"type": "string", "description": "Registry name"},
        "scope": {"type": "string", "description": "'all' or the single context analysed"},
        "contexts_analyzed": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Context names included in this report",
        },
        "total_subjects": {
            "type": "integer",
            "minimum": 0,
            "description": "Total subjects analysed in scope",
        },
        "version_distribution": {
            "type": "object",
            "description": "Version-count buckets and top subjects by sprawl",
            "properties": {
                "buckets": {
                    "type": "object",
                    "properties": {name: {"type": "integer", "minimum": 0} for name in ("1", "2-5", "6-20", "21+")},
                    "required": ["1", "2-5", "6-20", "21+"],
                },
                "top_subjects": {"type": "array", "items": _INSIGHT_SUBJECT_REF},
            },
            "required": ["buckets", "top_subjects"],
        },
        "schema_types": {
            "type": "object",
            "additionalProperties": {"type": "integer", "minimum": 0},
            "description": "Counts of subjects by schema type such as AVRO or JSON",
        },
        "compatibility": {
            "type": "object",
            "description": "Global, context, and subject compatibility summary",
            "properties": {
                "global_level": {"type": ["string", "null"]},
                "context_levels": {"type": "object"},
                "by_effective_level": {"type": "object", "additionalProperties": {"type": "integer"}},
                "overrides": {"type": "array", "items": _INSIGHT_SUBJECT_REF},
            },
            "required": ["global_level", "by_effective_level", "overrides"],
        },
        "references": {
            "type": "object",
            "description": "Most-referenced, dangling, and unverified schema references",
            "properties": {
                "most_referenced": {"type": "array", "items": _INSIGHT_SUBJECT_REF},
                "dangling": {"type": "array", "items": _INSIGHT_SUBJECT_REF},
                "unverified": {"type": "array", "items": _INSIGHT_SUBJECT_REF},
            },
            "required": ["most_referenced", "dangling"],
        },
        "findings": {
            "type": "array",
            "description": "Actionable findings such as VERSION_SPRAWL or COMPATIBILITY_NONE",
            "items": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "enum": ["COMPATIBILITY_NONE", "VERSION_SPRAWL", "DANGLING_REFERENCE", "EMPTY_CONTEXT"],
                    },
                    "severity": {"type": "string", "enum": ["info", "warning", "error"]},
                    "context": {"type": "string"},
                    "subject": {"type": ["string", "null"]},
                    "message": {"type": "string"},
                },
                "required": ["code", "severity", "context", "subject", "message"],
            },
        },
        "errors": {
            "type": "array",
            "items": {"type": "object"},
            "description": "Non-fatal collection errors encountered while building the report",
        },
        "limitations": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Known limitations of this point-in-time snapshot",
        },
        "generated_at": {
            "type": "string",
            "format": "date-time",
            "description": "UTC timestamp when the report was generated",
        },
        **METADATA_FIELDS,
    },
    "required": [
        "registry",
        "total_subjects",
        "version_distribution",
        "schema_types",
        "compatibility",
        "references",
        "findings",
        "limitations",
    ],
    "additionalProperties": True,
}

# ===== TASK MANAGEMENT SCHEMAS =====

# Task status response
TASK_STATUS_SCHEMA = {
    "type": "object",
    "properties": {
        "task_id": {"type": "string", "description": "Unique task identifier"},
        "status": {
            "type": "string",
            "enum": ["pending", "running", "completed", "failed", "cancelled"],
            "description": "Current task status",
        },
        "progress": {
            "type": "number",
            "minimum": 0,
            "maximum": 100,
            "description": "Task progress percentage",
        },
        "started_at": {
            "type": ["string", "null"],
            "format": "date-time",
            "description": "Task start timestamp",
        },
        "completed_at": {
            "type": ["string", "null"],
            "format": "date-time",
            "description": "Task completion timestamp",
        },
        "error": {
            "type": ["string", "null"],
            "description": "Error message if task failed",
        },
        "result": {"type": ["object", "null"], "description": "Task result data"},
        "metadata": {
            "type": ["object", "null"],
            "description": "Additional task metadata",
        },
    },
    "required": ["task_id", "status", "progress"],
    "additionalProperties": True,
}

# Task list response
TASK_LIST_SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array",
            "items": TASK_STATUS_SCHEMA,
            "description": "List of tasks",
        },
        "total_tasks": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of tasks",
        },
        "active_tasks": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of active tasks",
        },
        "filter": {"type": "string", "description": "Filter applied to task list"},
    },
    "required": ["tasks", "total_tasks", "active_tasks"],
    "additionalProperties": True,
}

# ===== BATCH OPERATION SCHEMAS =====

# Batch operation response (generic; not used by context cleanup tools)
BATCH_OPERATION_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {"type": "string", "description": "Type of batch operation"},
        "dry_run": {"type": "boolean", "description": "Whether this was a dry run"},
        "total_items": {
            "type": "integer",
            "minimum": 0,
            "description": "Total items processed",
        },
        "successful": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of successful operations",
        },
        "failed": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of failed operations",
        },
        "errors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Error messages from failed operations",
        },
        "details": {"type": "object", "description": "Detailed operation results"},
        **METADATA_FIELDS,
    },
    "required": ["operation", "dry_run", "total_items", "successful", "failed"],
    "additionalProperties": True,
}

# clear_context_batch response (matches batch_operations.clear_context_batch_tool)
CLEAR_CONTEXT_BATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "subjects_found": {
            "type": "integer",
            "minimum": 0,
            "description": "Subjects found in the context",
        },
        "subjects_deleted": {
            "type": "integer",
            "minimum": 0,
            "description": "Subjects deleted (0 for dry runs)",
        },
        "context_deleted": {
            "type": "boolean",
            "description": "Whether the context itself was or would be deleted",
        },
        "dry_run": {"type": "boolean", "description": "Whether this was a dry run"},
        "duration_seconds": {
            "type": "number",
            "minimum": 0,
            "description": "Wall-clock duration in seconds",
        },
        "success_rate": {
            "type": "number",
            "minimum": 0,
            "description": "Percent of subject deletions that succeeded",
        },
        "performance": {
            "type": "number",
            "minimum": 0,
            "description": "Subjects processed per second",
        },
        "message": {"type": "string", "description": "Human-readable result summary"},
        "registry": {"type": "string", "description": "Registry name operated on"},
        "batching_method": {
            "type": "string",
            "description": "How deletions were issued (e.g. application_level)",
        },
        "compliance_note": {
            "type": "string",
            "description": "Protocol compliance note for the batching method",
        },
        "errors": {
            "type": ["array", "null"],
            "items": {"type": "string"},
            "description": "Per-subject error messages, or null when none",
        },
        "error": {
            "type": "string",
            "description": "Top-level error when the batch could not run",
        },
        **METADATA_FIELDS,
    },
    "required": [
        "subjects_found",
        "subjects_deleted",
        "context_deleted",
        "dry_run",
        "message",
    ],
    "additionalProperties": True,
}

# clear_multiple_contexts_batch response
CLEAR_MULTIPLE_CONTEXTS_BATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "contexts_processed": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of contexts processed",
        },
        "total_subjects_found": {
            "type": "integer",
            "minimum": 0,
            "description": "Subjects found across all contexts",
        },
        "total_subjects_deleted": {
            "type": "integer",
            "minimum": 0,
            "description": "Subjects deleted across all contexts",
        },
        "contexts_deleted": {
            "type": "integer",
            "minimum": 0,
            "description": "Contexts deleted after clearing",
        },
        "dry_run": {"type": "boolean", "description": "Whether this was a dry run"},
        "duration_seconds": {
            "type": "number",
            "minimum": 0,
            "description": "Wall-clock duration in seconds",
        },
        "success_rate": {
            "type": "number",
            "minimum": 0,
            "description": "Overall success rate percent",
        },
        "performance": {
            "type": "number",
            "minimum": 0,
            "description": "Subjects processed per second",
        },
        "message": {"type": "string", "description": "Human-readable result summary"},
        "batching_method": {
            "type": "string",
            "description": "How deletions were issued (e.g. application_level)",
        },
        "compliance_note": {
            "type": "string",
            "description": "Protocol compliance note for the batching method",
        },
        "errors": {
            "type": ["array", "null"],
            "items": {"type": "string"},
            "description": "Collected error messages, or null when none",
        },
        "error": {
            "type": "string",
            "description": "Top-level error when the batch could not run",
        },
        **METADATA_FIELDS,
    },
    "required": [
        "contexts_processed",
        "total_subjects_found",
        "total_subjects_deleted",
        "contexts_deleted",
        "dry_run",
        "message",
    ],
    "additionalProperties": True,
}

# ===== ELICITATION MANAGEMENT SCHEMAS =====

# Elicitation request list response
ELICITATION_REQUESTS_SCHEMA = {
    "type": "object",
    "properties": {
        "pending_requests": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Request ID"},
                    "title": {"type": "string", "description": "Request title"},
                    "type": {"type": "string", "description": "Request type"},
                    "priority": {"type": "string", "description": "Request priority"},
                    "created_at": {"type": "string", "format": "date-time"},
                    "expires_at": {"type": ["string", "null"], "format": "date-time"},
                    "expired": {"type": "boolean"},
                },
                "required": ["id", "title", "type", "priority", "created_at", "expired"],
            },
        },
        "total_pending": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of pending requests",
        },
        "elicitation_supported": {
            "type": "boolean",
            "description": "Whether elicitation is supported",
        },
        **METADATA_FIELDS,
    },
    "required": ["pending_requests", "total_pending", "elicitation_supported"],
    "additionalProperties": True,
}

# Elicitation status response
ELICITATION_STATUS_SCHEMA = {
    "type": "object",
    "properties": {
        "elicitation_supported": {
            "type": "boolean",
            "description": "Whether elicitation is supported",
        },
        "total_pending_requests": {
            "type": "integer",
            "minimum": 0,
            "description": "Total number of pending requests",
        },
        "request_details": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Request ID"},
                    "title": {"type": "string", "description": "Request title"},
                    "type": {"type": "string", "description": "Request type"},
                    "priority": {"type": "string", "description": "Request priority"},
                    "created_at": {"type": "string", "format": "date-time"},
                    "expires_at": {"type": ["string", "null"], "format": "date-time"},
                    "expired": {"type": "boolean"},
                },
                "required": ["id", "title", "type", "priority", "created_at", "expired"],
            },
        },
        **METADATA_FIELDS,
    },
    "required": ["elicitation_supported", "total_pending_requests", "request_details"],
    "additionalProperties": True,
}

# Schema by ID response
GET_SCHEMA_BY_ID_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "integer", "minimum": 1, "description": "Unique schema ID"},
        "schema": {
            "oneOf": [
                {"type": "string", "description": "Schema as a JSON string"},
                {"type": "object", "description": "Parsed object schema"},
                {"type": "array", "description": "Parsed Avro union schema"},
                {"type": "boolean", "description": "Boolean JSON Schema (true/false)"},
            ],
            "description": "Schema definition (string, object, union array, or boolean JSON Schema)",
        },
        "schemaType": {
            "type": "string",
            "enum": ["AVRO", "JSON", "PROTOBUF"],
            "description": "Type of schema",
        },
        "references": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "subject": {"type": "string"},
                    "version": {"type": "integer", "minimum": 1},
                },
                "required": ["name", "subject", "version"],
            },
            "description": "Schema references to other schemas",
        },
        "registry": {
            "type": "string",
            "description": "Registry name (multi-registry mode)",
        },
        "_links": {
            "type": "object",
            "description": "Navigation links to related resources",
            "additionalProperties": True,
        },
        **METADATA_FIELDS,
    },
    "required": ["id", "schema"],
    "additionalProperties": True,
}

# Subjects by schema ID response
GET_SUBJECTS_BY_SCHEMA_ID_SCHEMA = {
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "schema_id": {"type": "integer", "minimum": 1, "description": "The schema ID"},
                "subject_versions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "subject": {"type": "string", "description": "Subject name"},
                            "version": {"type": "integer", "minimum": 1, "description": "Schema version"},
                        },
                        "required": ["subject", "version"],
                    },
                    "description": "List of subject-version pairs using this schema ID",
                },
                "registry": {
                    "type": "string",
                    "description": "Registry name (multi-registry mode)",
                },
                "_links": {
                    "type": "object",
                    "description": "Navigation links to related resources",
                    "additionalProperties": True,
                },
                **METADATA_FIELDS,
            },
            "required": ["schema_id", "subject_versions"],
            "additionalProperties": True,
        },
        ERROR_RESPONSE_SCHEMA,  # Allow error responses
    ],
}

# ===== SCHEMA REGISTRY =====

# Master registry mapping tool names to their output schemas
TOOL_OUTPUT_SCHEMAS = {
    # Schema Operations
    "register_schema": REGISTER_SCHEMA_SCHEMA,
    "get_schema": GET_SCHEMA_SCHEMA,
    "get_schema_versions": GET_SCHEMA_VERSIONS_SCHEMA,
    "get_schema_by_id": GET_SCHEMA_BY_ID_SCHEMA,
    "get_subjects_by_schema_id": GET_SUBJECTS_BY_SCHEMA_ID_SCHEMA,
    "check_compatibility": CHECK_COMPATIBILITY_SCHEMA,
    "list_subjects": LIST_SUBJECTS_SCHEMA,
    "compare_registries": COMPARE_REGISTRIES_SCHEMA,
    # Registry Management
    "list_registries": LIST_REGISTRIES_SCHEMA,
    "get_registry_info": REGISTRY_INFO_SCHEMA,
    "test_registry_connection": TEST_CONNECTION_SCHEMA,
    "test_all_registries": TEST_ALL_REGISTRIES_SCHEMA,
    # Configuration Management
    "get_global_config": CONFIG_SCHEMA,
    "update_global_config": CONFIG_SCHEMA,
    "get_subject_config": CONFIG_SCHEMA,
    "update_subject_config": CONFIG_SCHEMA,
    "delete_subject_alias": {
        "oneOf": [
            {
                "type": "object",
                "properties": {
                    "alias": {"type": "string", "description": "Alias subject name"},
                    "deleted": {"type": "boolean", "description": "Whether alias was deleted"},
                    "registry": {"type": "string", "description": "Registry name (multi-registry mode)"},
                    **METADATA_FIELDS,
                },
                "required": ["alias", "deleted"],
                "additionalProperties": True,
            },
            ERROR_RESPONSE_SCHEMA,
        ],
    },
    "add_subject_alias": {
        "oneOf": [
            {
                "type": "object",
                "properties": {
                    "alias": {"type": "string", "description": "New alias subject name"},
                    "target": {"type": "string", "description": "Existing subject target"},
                    "registry": {"type": "string", "description": "Registry name (multi-registry mode)"},
                    **METADATA_FIELDS,
                },
                "required": ["alias", "target"],
                "additionalProperties": True,
            },
            ERROR_RESPONSE_SCHEMA,
        ],
    },
    # Mode Management
    "get_mode": MODE_SCHEMA,
    "update_mode": MODE_SCHEMA,
    "get_subject_mode": MODE_SCHEMA,
    "update_subject_mode": MODE_SCHEMA,
    # Context Operations
    "list_contexts": LIST_CONTEXTS_SCHEMA,
    "create_context": CONTEXT_OPERATION_SCHEMA,
    "delete_context": CONTEXT_OPERATION_SCHEMA,
    "delete_subject": {
        "oneOf": [
            {
                "type": "object",
                "properties": {
                    "subject": {
                        "type": "string",
                        "description": "Subject whose versions were deleted",
                    },
                    "deleted_versions": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Version numbers removed by the delete",
                    },
                    "permanent": {
                        "type": "boolean",
                        "description": "True when the subject was permanently deleted",
                    },
                    "context": {
                        "type": ["string", "null"],
                        "description": "Schema context that held the subject, if any",
                    },
                    **METADATA_FIELDS,
                },
                "required": ["subject", "deleted_versions"],
            },
            ERROR_RESPONSE_SCHEMA,  # Allow error responses
        ],
    },  # Returns object with deleted versions or error
    # Export Operations
    "export_schema": EXPORT_SCHEMA_SCHEMA,
    "export_subject": EXPORT_SUBJECT_SCHEMA,
    "export_context": {
        "type": "object",
        "additionalProperties": True,
    },  # Complex export structure
    "export_global": {
        "type": "object",
        "additionalProperties": True,
    },  # Complex export structure
    # Migration Operations
    "migrate_schema": MIGRATE_SCHEMA_SCHEMA,
    "migrate_context": MIGRATE_SCHEMA_SCHEMA,  # Similar structure
    "confirm_migration_without_ids": MIGRATE_SCHEMA_SCHEMA,  # Similar structure to migrate_schema
    "list_migrations": {
        "type": "array",
        "items": TASK_STATUS_SCHEMA,
        "description": "List of migration tasks",
    },
    "get_migration_status": MIGRATE_SCHEMA_SCHEMA,
    # Statistics Operations
    "count_contexts": COUNT_SCHEMA,
    "count_schemas": COUNT_SCHEMA,
    "count_schema_versions": COUNT_SCHEMA,
    "get_registry_statistics": REGISTRY_STATISTICS_SCHEMA,
    "get_registry_insights": REGISTRY_INSIGHTS_SCHEMA,
    # Batch Operations
    "clear_context_batch": CLEAR_CONTEXT_BATCH_SCHEMA,
    "clear_multiple_contexts_batch": CLEAR_MULTIPLE_CONTEXTS_BATCH_SCHEMA,
    # Task Management
    "get_task_status": {
        "oneOf": [
            TASK_STATUS_SCHEMA,  # Normal task status response
            ERROR_RESPONSE_SCHEMA,  # Error response when task not found
        ],
    },
    "get_task_progress": {
        "oneOf": [
            TASK_STATUS_SCHEMA,  # Normal task progress response
            ERROR_RESPONSE_SCHEMA,  # Error response when task not found
        ],
    },
    "list_active_tasks": TASK_LIST_SCHEMA,
    "cancel_task": SUCCESS_RESPONSE_SCHEMA,
    "list_statistics_tasks": TASK_LIST_SCHEMA,
    "get_statistics_task_progress": TASK_STATUS_SCHEMA,
    # Elicitation Management
    "list_elicitation_requests": ELICITATION_REQUESTS_SCHEMA,
    "get_elicitation_request": {"type": "object", "additionalProperties": True},  # Complex structure
    "cancel_elicitation_request": SUCCESS_RESPONSE_SCHEMA,
    "get_elicitation_status": ELICITATION_STATUS_SCHEMA,
    "submit_elicitation_response": SUCCESS_RESPONSE_SCHEMA,
    # Utility Tools
    "set_default_registry": SUCCESS_RESPONSE_SCHEMA,
    "get_default_registry": {
        "oneOf": [
            GET_DEFAULT_REGISTRY_SCHEMA,
            ERROR_RESPONSE_SCHEMA,
        ]
    },
    "check_viewonly_mode": {
        "type": "object",
        "properties": {"viewonly": {"type": "boolean"}},
    },
    "get_oauth_scopes_info_tool": {"type": "object", "additionalProperties": True},
    # get_operation_info_tool removed in v2.2.0+ - FastMCP tool definitions expose task capability
    "get_mcp_compliance_status_tool": {"type": "object", "additionalProperties": True},
}


def get_tool_schema(tool_name: str) -> Dict[str, Any]:
    """
    Get the output schema for a specific tool.

    Args:
        tool_name: Name of the tool

    Returns:
        JSON Schema definition for the tool's output
    """
    schema = TOOL_OUTPUT_SCHEMAS.get(tool_name, {"type": "object", "additionalProperties": True})
    return schema if isinstance(schema, dict) else {"type": "object", "additionalProperties": True}


def get_all_schemas() -> Dict[str, Any]:
    """
    Get all tool output schemas.

    Returns:
        Dictionary mapping tool names to their schemas
    """
    return TOOL_OUTPUT_SCHEMAS.copy()


# Export commonly used schemas
__all__ = [
    "TOOL_OUTPUT_SCHEMAS",
    "ERROR_RESPONSE_SCHEMA",
    "SUCCESS_RESPONSE_SCHEMA",
    "get_tool_schema",
    "get_all_schemas",
]
