# MCP Tools Reference

This document describes the Kafka Schema Registry MCP Server **3.3.1** on **FastMCP 4.2+** and **MCP 2026-07-28**. The same process also serves `2025-11-25` clients. The tool surface is generated from `tool_catalog.py`; this reference is generated from the live MCP schemas.

## Editions

Set `MCP_EDITION=viewer|editor|admin`; the default is `viewer`. `SLIM_MODE=true` is a deprecated alias for `editor`. The generated per-edition tables are in [editions.md](editions.md).

| Edition | Tools | Access |
|---|---|---|
| `viewer` | 40 | Read-only browsing, export, comparison, compatibility, statistics |
| `editor` | 43 | Viewer plus schema registration and evolution |
| `admin` | 68 | Full surface: configuration, deletion, contexts, migration, bulk operations, workflows |

With the default `MCP_TOOL_PROFILE=full`, tools outside the active edition are not
registered, so clients do not list them and cannot call them. The edition tables
below describe that full-profile surface (viewer 40 / editor 43 / admin 68).

`MCP_TOOL_PROFILE=glama` is a deliberate override: it ignores `min_edition` and
registers a fixed 15-tool allowlist (including `register_schema`, config/mode
updates, and `delete_subject`) even when `MCP_EDITION=viewer`. Production
`:stable` / `:stable-editor` / `:stable-admin` tags keep `full`; only the Glama
image bakes in `glama`. Tool descriptions follow the TDQS pattern (purpose,
sibling boundaries, side effects, and Args examples).

## Tools by edition

### Viewer (40 tools)

| Tool | Scope | Kind | Description |
|---|---|---|---|
| `check_compatibility` | `read` | read-only | Check whether a schema document is compatible with the latest subject version and return is_compatible plus messages. |
| `check_compatibility_interactive` | `read` | read-only | Check schema compatibility and elicit resolution preferences when the check fails. |
| `compare_contexts_across_registries` | `read` | read-only | Compare one context in the source registry with one context in the target registry and return subject-level differences. |
| `compare_registries` | `read` | read-only | Compare two Schema Registry instances and return subject, context, and optional config differences. |
| `count_contexts` | `read` | read-only | Return the number of schema contexts in a registry. |
| `count_schema_versions` | `read` | read-only | Return how many versions exist for one subject. |
| `count_schemas` | `read` | read-only | Return the number of schemas in a context or across a registry. |
| `describe_workflow` | `read` | read-only | Return one workflow definition including its step graph and field prompts. Use list_workflows to discover ids before calling this. Read-only; does not start the workflow. |
| `export_context` | `read` | read-only | Export every subject in a context and return the export document. |
| `export_global` | `read` | read-only | Export all contexts and schemas from a registry and return the export document. |
| `export_global_interactive` | `read` | read-only | Export an entire registry after eliciting format and packaging preferences from the user. |
| `export_schema` | `read` | read-only | Export one schema version in a chosen format and return the export payload. |
| `export_subject` | `read` | read-only | Export all versions of one subject and return the export document. |
| `find_missing_schemas` | `read` | read-only | List subjects that exist in the source registry but not in the target registry. |
| `generate_resource_templates` | `read` | read-only | Build concrete MCP resource URIs from registry, context, and subject values. |
| `get_default_registry` | `read` | read-only | Return the current default registry name used when tool calls omit registry. |
| `get_global_config` | `read` | read-only | Return the global compatibility configuration for a registry or context. |
| `get_mcp_compliance_status` | `read` | read-only | Return MCP protocol compliance status, negotiated version, and configuration details. |
| `get_mode` | `read` | read-only | Return the current Schema Registry mode (READWRITE, READONLY, or IMPORT). |
| `get_oauth_scopes_info` | `read` | read-only | Return OAuth scope names and which tools each scope unlocks. |
| `get_registry_info` | `read` | read-only | Return connection and configuration details for one Schema Registry instance. |
| `get_registry_insights` | `read` | read-only | Report version spread, schema types, compatibility overrides, and dangling references for a registry. |
| `get_registry_statistics` | `read` | read-only | Return aggregate registry statistics such as subject and schema counts. |
| `get_schema` | `read` | read-only | Fetch one schema version for a subject and return the schema document plus metadata. |
| `get_schema_by_id` | `read` | read-only | Fetch a schema document by its globally unique schema id. |
| `get_schema_versions` | `read` | read-only | List all version numbers registered for a subject. |
| `get_subject_config` | `read` | read-only | Return compatibility configuration for one subject, including overrides of the global default. |
| `get_subject_mode` | `read` | read-only | Return the operational mode for one subject. |
| `get_subjects_by_schema_id` | `read` | read-only | List subjects and versions that reference a global schema id. |
| `guided_schema_evolution` | `read` | read-only | Plan a safe schema evolution: detect added, removed, and changed fields and return a step plan. Use check_compatibility for a single pass/fail check, or register_schema once the... |
| `list_available_resources` | `read` | read-only | List MCP resource URI patterns and how to use them for registry, schema, and subject reads. |
| `list_contexts` | `read` | read-only | List schema context names in a registry. |
| `list_registries` | `read` | read-only | List configured Schema Registry instances with names and connection metadata. |
| `list_subjects` | `read` | read-only | List subject names, optionally filtered by schema context, and return the subject list. |
| `list_workflows` | `read` | read-only | List multi-step workflow definitions with ids, names, and step counts. Use describe_workflow for one workflow's steps, or guided_* / migrate_* when a dedicated tool fits. Read-o... |
| `ping` | `read` | read-only | Respond with pong and server health fields so clients can verify the process is alive. |
| `suggest_resource_for_tool` | `read` | read-only | Suggest the MCP resource URI that replaces a removed or deprecated tool name. |
| `test_all_registries` | `read` | read-only | Test connectivity to every configured Schema Registry and return per-registry results. |
| `test_oauth_discovery_endpoints` | `read` | read-only | Validate OAuth discovery URLs (authorization server, protected resource, JWKS) for MCP client compatibility. |
| `test_registry_connection` | `read` | read-only | Test connectivity to one Schema Registry and return success or error details. |

### Editor-only (3 tools)

| Tool | Scope | Kind | Description |
|---|---|---|---|
| `add_subject_alias` | `write` | write | Create a subject alias that points at an existing subject and return the alias mapping. |
| `register_schema` | `write` | write | Register a new schema version under a subject and return the assigned id and version. |
| `register_schema_interactive` | `write` | write | Register a schema and elicit missing field definitions from the user when the document is incomplete. |

### Admin-only (25 tools)

| Tool | Scope | Kind | Description |
|---|---|---|---|
| `bulk_configuration_update` | `admin` | write | Update configuration across many schemas or contexts and return the batch result. |
| `bulk_operations_wizard` | `admin` | read-only | Start the interactive Bulk Operations Wizard and return a guided plan for admin bulk tasks. |
| `bulk_schema_cleanup` | `admin` | destructive | Clean up many schemas (test, deprecated, or old versions) with consumer safety checks. |
| `bulk_schema_migration` | `admin` | destructive | Migrate many schemas between contexts or registries by pattern and return the batch result. |
| `bulk_schema_update` | `admin` | write | Update many schemas matching a pattern (compatibility, naming, or metadata) and return the batch result. |
| `clear_context_batch` | `admin` | destructive | Delete all subjects in one context via batch operations and optionally delete the context. |
| `clear_multiple_contexts_batch` | `admin` | destructive | Delete subjects across multiple contexts via batch operations and optionally delete the contexts. |
| `create_context` | `write` | write | Create a schema context and return the created context name. |
| `create_context_interactive` | `write` | write | Create a schema context and elicit optional metadata when values are missing. |
| `delete_context` | `admin` | destructive | Delete a schema context and return the deletion result. |
| `delete_subject` | `admin` | destructive | Delete a subject and its versions, returning the deleted version numbers. |
| `delete_subject_alias` | `admin` | destructive | Delete a subject alias and return whether the alias was removed. |
| `guided_context_reorganization` | `admin` | read-only | Plan moving schemas between contexts and return ordered reorganization steps. Use migrate_context to execute. Read-only planner; may elicit missing context names and does not mo... |
| `guided_disaster_recovery` | `admin` | read-only | Plan disaster-recovery setup from RPO, RTO, and failure scenarios and return a runbook-oriented plan. Use export_global for backups and restore_bundle for recovery execution. Re... |
| `guided_schema_migration` | `admin` | read-only | Plan a schema migration between registries and return ordered steps. Use migrate_schema or migrate_context to execute. Read-only planner; may elicit missing endpoints and does n... |
| `migrate_context` | `admin` | destructive | Migrate an entire context between registries using the Docker-based migration path and return guidance or results. |
| `migrate_context_interactive` | `admin` | destructive | Migrate a context after eliciting missing migration preferences from the user. |
| `migrate_schema` | `admin` | destructive | Migrate one subject's schemas from a source registry to a target registry and return the migration result. |
| `restore_bundle` | `admin` | destructive | Apply an export document to a target registry and return the restore result. |
| `migrate_schema_interactive` | `admin` | destructive | Migrate one subject after eliciting missing migration preferences from the user. |
| `preview_bulk_operation` | `admin` | read-only | Preview the subject-level changes a bulk operation would make without executing it. |
| `update_global_config` | `write` | write | Set the global compatibility level for a registry or context and return the updated config. |
| `update_mode` | `write` | write | Set the Schema Registry mode and return the mode now in effect. |
| `update_subject_config` | `write` | write | Set the compatibility level for one subject and return the updated subject config. |
| `update_subject_mode` | `write` | write | Set the operational mode for one subject and return the updated mode. |

## Tool parameters

### Viewer tools

#### `check_compatibility`

Check whether a schema document is compatible with the latest subject version and return is_compatible plus messages.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `schema_definition` | `object` | yes |  |
| `schema_type` | `string` | no | `AVRO` |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `check_compatibility_interactive`

Check schema compatibility and elicit resolution preferences when the check fails.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `schema_definition` | `object` | yes |  |
| `schema_type` | `string` | no | `AVRO` |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `compare_contexts_across_registries`

Compare one context in the source registry with one context in the target registry and return subject-level differences.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `source_context` | `string` | yes |  |
| `target_context` | `string` | no |  |

#### `compare_registries`

Compare two Schema Registry instances and return subject, context, and optional config differences.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `include_contexts` | `boolean` | no | `true` |
| `include_configs` | `boolean` | no | `true` |

#### `count_contexts`

Return the number of schema contexts in a registry.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |

#### `count_schema_versions`

Return how many versions exist for one subject.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `count_schemas`

Return the number of schemas in a context or across a registry.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `describe_workflow`

Return one workflow definition including its step graph and field prompts. Use list_workflows to discover ids before calling this. Read-only; does not start the workflow.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `workflow_id` | `string` | yes |  |

#### `export_context`

Export every subject in a context and return the export document.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | yes |  |
| `registry` | `string` | no |  |
| `include_metadata` | `boolean` | no | `true` |
| `include_config` | `boolean` | no | `true` |
| `include_versions` | `string` | no | `all` |

#### `export_global`

Export all contexts and schemas from a registry and return the export document.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |
| `include_metadata` | `boolean` | no | `true` |
| `include_config` | `boolean` | no | `true` |
| `include_versions` | `string` | no | `all` |

#### `export_global_interactive`

Export an entire registry after eliciting format and packaging preferences from the user.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |
| `include_metadata` | `boolean` | no |  |
| `include_config` | `boolean` | no |  |
| `include_versions` | `string` | no |  |
| `format` | `string` | no |  |
| `compression` | `string` | no |  |
| `output_format` | `string` | no |  |
| `schemas_per_file` | `string` | no |  |

#### `export_schema`

Export one schema version in a chosen format and return the export payload.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `version` | `string` | no | `latest` |
| `context` | `string` | no |  |
| `format` | `string` | no | `json` |
| `registry` | `string` | no |  |

#### `export_subject`

Export all versions of one subject and return the export document.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `include_metadata` | `boolean` | no | `true` |
| `include_config` | `boolean` | no | `true` |
| `include_versions` | `string` | no | `all` |
| `registry` | `string` | no |  |

#### `find_missing_schemas`

List subjects that exist in the source registry but not in the target registry.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `context` | `string` | no |  |

#### `generate_resource_templates`

Build concrete MCP resource URIs from registry, context, and subject values.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry_name` | `string` | no |  |
| `context` | `string` | no |  |
| `subject` | `string` | no |  |

#### `get_default_registry`

Return the current default registry name used when tool calls omit registry.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `get_global_config`

Return the global compatibility configuration for a registry or context.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `get_mcp_compliance_status`

Return MCP protocol compliance status, negotiated version, and configuration details.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `get_mode`

Return the current Schema Registry mode (READWRITE, READONLY, or IMPORT).

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `get_oauth_scopes_info`

Return OAuth scope names and which tools each scope unlocks.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `get_registry_info`

Return connection and configuration details for one Schema Registry instance.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |

#### `get_registry_insights`

Report version spread, schema types, compatibility overrides, and dangling references for a registry.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |
| `context` | `string` | no | all contexts |
| `top_n` | `integer` | no | `10` |
| `version_sprawl_threshold` | `integer` | no | `20` |

A point-in-time snapshot of registry state. The result has `version_distribution`
(buckets `1`, `2-5`, `6-20`, `21+` and the top subjects), `schema_types`,
`compatibility` (global and per-context levels, effective level counts, subject
overrides), `references` (most-referenced subjects, references to subjects that do
not exist, and `unverified` references into a context that was out of scope or
failed to list), `findings` (`COMPATIBILITY_NONE`, `VERSION_SPRAWL`,
`DANGLING_REFERENCE`, `EMPTY_CONTEXT`), `errors`, and `limitations`. A failed
listing or configuration read is reported under `errors`: a subject whose config read
fails (other than 404, "no override") counts as `UNKNOWN`, and a context that fails to
list produces no absence-based findings.
Usage, consumer and historical data are not available from the registry API; use
`/metrics` and the Grafana dashboard for trends.

#### `get_registry_statistics`

Return aggregate registry statistics such as subject and schema counts.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |
| `include_context_details` | `boolean` | no | `true` |

#### `get_schema`

Fetch one schema version for a subject and return the schema document plus metadata.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `version` | `string` | no | `latest` |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `get_schema_by_id`

Fetch a schema document by its globally unique schema id.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `schema_id` | `integer` | yes |  |
| `registry` | `string` | no |  |

#### `get_schema_versions`

List all version numbers registered for a subject.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `get_subject_config`

Return compatibility configuration for one subject, including overrides of the global default.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `get_subject_mode`

Return the operational mode for one subject.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `get_subjects_by_schema_id`

List subjects and versions that reference a global schema id.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `schema_id` | `integer` | yes |  |
| `registry` | `string` | no |  |

#### `guided_schema_evolution`

Plan a safe schema evolution: detect added, removed, and changed fields and return a step plan. Use check_compatibility for a single pass/fail check, or register_schema once the...

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | no |  |
| `current_schema` | `string` | no |  |
| `proposed_schema` | `string` | no |  |
| `strategy` | `string` | no |  |

#### `list_available_resources`

List MCP resource URI patterns and how to use them for registry, schema, and subject reads.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `list_contexts`

List schema context names in a registry.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |

#### `list_registries`

List configured Schema Registry instances with names and connection metadata.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `list_subjects`

List subject names, optionally filtered by schema context, and return the subject list.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `list_workflows`

List multi-step workflow definitions with ids, names, and step counts. Use describe_workflow for one workflow's steps, or guided_* / migrate_* when a dedicated tool fits. Read-o...

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `ping`

Respond with pong and server health fields so clients can verify the process is alive.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `suggest_resource_for_tool`

Suggest the MCP resource URI that replaces a removed or deprecated tool name.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `tool_name` | `string` | yes |  |

#### `test_all_registries`

Test connectivity to every configured Schema Registry and return per-registry results.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

No parameters.

#### `test_oauth_discovery_endpoints`

Validate OAuth discovery URLs (authorization server, protected resource, JWKS) for MCP client compatibility.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `server_url` | `string` | no | `http://localhost:8000` |

#### `test_registry_connection`

Test connectivity to one Schema Registry and return success or error details.

- Edition: `viewer`
- Scope: `read`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |

### Editor-only tools

#### `add_subject_alias`

Create a subject alias that points at an existing subject and return the alias mapping.

- Edition: `editor`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `alias` | `string` | yes |  |
| `existing_subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `register_schema`

Register a new schema version under a subject and return the assigned id and version.

- Edition: `editor`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `schema_definition` | `object` | yes |  |
| `schema_type` | `string` | no | `AVRO` |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `register_schema_interactive`

Register a schema and elicit missing field definitions from the user when the document is incomplete.

- Edition: `editor`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `schema_definition` | `object` | no |  |
| `schema_type` | `string` | no | `AVRO` |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

### Admin-only tools

#### `bulk_configuration_update`

Update configuration across many schemas or contexts and return the batch result.

- Edition: `admin`
- Scope: `admin`
- Kind: write
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `config_type` | `string` | no | `security` |
| `target_type` | `string` | no | `schemas` |
| `pattern` | `string` | no |  |
| `settings` | `object` | no |  |
| `dry_run` | `boolean` | no | `true` |

#### `bulk_operations_wizard`

Start the interactive Bulk Operations Wizard and return a guided plan for admin bulk tasks.

- Edition: `admin`
- Scope: `admin`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `operation_type` | `string` | no |  |
| `dry_run` | `boolean` | no | `true` |

#### `bulk_schema_cleanup`

Clean up many schemas (test, deprecated, or old versions) with consumer safety checks.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `cleanup_type` | `string` | no | `test` |
| `pattern` | `string` | no |  |
| `keep_versions` | `integer` | no | `3` |
| `check_consumers` | `boolean` | no | `true` |
| `force` | `boolean` | no | `false` |

#### `bulk_schema_migration`

Migrate many schemas between contexts or registries by pattern and return the batch result.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_context` | `string` | no |  |
| `target_context` | `string` | no |  |
| `source_registry` | `string` | no |  |
| `target_registry` | `string` | no |  |
| `schema_pattern` | `string` | no |  |
| `preserve_ids` | `boolean` | no | `true` |
| `dry_run` | `boolean` | no | `true` |

#### `bulk_schema_update`

Update many schemas matching a pattern (compatibility, naming, or metadata) and return the batch result.

- Edition: `admin`
- Scope: `admin`
- Kind: write
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `pattern` | `string` | no |  |
| `update_type` | `string` | no | `compatibility` |
| `dry_run` | `boolean` | no | `true` |
| `batch_size` | `integer` | no | `10` |

#### `clear_context_batch`

Delete all subjects in one context via batch operations and optionally delete the context.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | yes |  |
| `registry` | `string` | no |  |
| `delete_context_after` | `boolean` | no | `true` |
| `dry_run` | `boolean` | no | `true` |

#### `clear_multiple_contexts_batch`

Delete subjects across multiple contexts via batch operations and optionally delete the contexts.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `contexts` | `array` | yes |  |
| `registry` | `string` | no |  |
| `delete_contexts_after` | `boolean` | no | `true` |
| `dry_run` | `boolean` | no | `true` |

#### `create_context`

Create a schema context and return the created context name.

- Edition: `admin`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | yes |  |
| `registry` | `string` | no |  |

#### `create_context_interactive`

Create a schema context and elicit optional metadata when values are missing.

- Edition: `admin`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | yes |  |
| `registry` | `string` | no |  |
| `description` | `string` | no |  |
| `owner` | `string` | no |  |
| `environment` | `string` | no |  |
| `tags` | `array` | no |  |

#### `delete_context`

Delete a schema context and return the deletion result.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `context` | `string` | yes |  |
| `registry` | `string` | no |  |

#### `delete_subject`

Delete a subject and its versions, returning the deleted version numbers.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |
| `permanent` | `boolean` | no | `false` |

#### `delete_subject_alias`

Delete a subject alias and return whether the alias was removed.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `alias` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `guided_context_reorganization`

Plan moving schemas between contexts and return ordered reorganization steps. Use migrate_context to execute. Read-only planner; may elicit missing context names and does not mo...

- Edition: `admin`
- Scope: `admin`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |
| `source_context` | `string` | no |  |
| `target_context` | `string` | no |  |
| `dry_run` | `boolean` | no |  |

#### `guided_disaster_recovery`

Plan disaster-recovery setup from RPO, RTO, and failure scenarios and return a runbook-oriented plan. Use export_global for backups and restore_bundle for recovery execution. Re...

- Edition: `admin`
- Scope: `admin`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `registry` | `string` | no |  |
| `backup_target` | `string` | no |  |
| `schedule` | `string` | no | follows `rpo`, else `daily` |
| `verify_restore` | `boolean` | no | `true` |
| `rpo` | `string` | no | `real-time`, `under-1-hour`, `under-24-hours`, `weekly` |
| `rto` | `string` | no | `under-5-minutes`, `under-1-hour`, `under-4-hours`, `under-24-hours` |
| `scenarios` | `array` of `string` | no | any of `datacenter-failure`, `region-outage`, `corruption`, `accidental-deletion` |
| `include_runbook` | `boolean` | no | `true` |

When `backup_target` is missing, the tool asks for it together with RPO, RTO and one
primary scenario. The plan keeps the 3.1 keys and adds `objectives`, `strategy`
(`backup_cadence`, `recovery`, `standby_required`), `warnings`, and `runbook` (Markdown,
or `null` when `include_runbook` is false). `rpo=real-time` and `rto=under-5-minutes`
both recover from a warm standby and set `standby_required`, because restoring a
scheduled export cannot meet them; for a real-time RPO the export restore is listed
only as a fallback. Standby drift is checked while the primary is healthy, so
failover does not depend on reaching it. Restore verification applies the backup to an
isolated scratch registry and compares every context's export with the backup
document (subjects, versions, ids, bodies, references), since a dry run does not
contact the registry and `compare_registries` compares versions only in the default
context. An explicit
`schedule` slower than the RPO allows is reported in `warnings`. The tool names
`restore_bundle` and does not call it.

#### `guided_schema_migration`

Plan a schema migration between registries and return ordered steps. Use migrate_schema or migrate_context to execute. Read-only planner; may elicit missing endpoints and does n...

- Edition: `admin`
- Scope: `admin`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_registry` | `string` | no |  |
| `target_registry` | `string` | no |  |
| `subject` | `string` | no |  |
| `dry_run` | `boolean` | no |  |

#### `migrate_context`

Migrate an entire context between registries using the Docker-based migration path and return guidance or results.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `context` | `string` | no |  |
| `target_context` | `string` | no |  |
| `preserve_ids` | `boolean` | no | `true` |
| `dry_run` | `boolean` | no | `true` |
| `migrate_all_versions` | `boolean` | no | `true` |

#### `migrate_context_interactive`

Migrate a context after eliciting missing migration preferences from the user.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `context` | `string` | no |  |
| `target_context` | `string` | no |  |
| `preserve_ids` | `boolean` | no |  |
| `dry_run` | `boolean` | no |  |
| `migrate_all_versions` | `boolean` | no |  |

#### `migrate_schema`

Migrate one subject's schemas from a source registry to a target registry and return the migration result.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `dry_run` | `boolean` | no | `false` |
| `preserve_ids` | `boolean` | no | `true` |
| `source_context` | `string` | no | `.` |
| `target_context` | `string` | no | `.` |
| `versions` | `array` | no |  |
| `migrate_all_versions` | `boolean` | no | `false` |

#### `restore_bundle`

Apply an `export_global`, `export_context`, or `export_subject` document to one registry. Dry-run unless `apply` is true. Preserves schema ids. `migrate_schema` remains the live-to-live copy between two registries.

Restore opens IMPORT on the whole registry with `force=true`, so a registry that already has schemas can keep ids. `accept_new_ids` is only the retry when that mode change still fails. A `context` filter limits which versions are written. It does not narrow the IMPORT window to `PUT /contexts/{ctx}/mode`. The version post creates a context; restore does not call `POST /contexts/{name}`.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task:  Yes.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `bundle` | `object` | yes | Export document. A string or a bare schema is rejected. |
| `target` | `string` | yes | Registry to write. |
| `apply` | `boolean` | no | `false` |
| `accept_new_ids` | `boolean` | no | `false`. Retry after IMPORT mode cannot be set. |
| `context` | `string` | no | Limit the document to one context. |
| `subject` | `string` | no | Limit the document to one subject. Requires `context`. |

#### `migrate_schema_interactive`

Migrate one subject after eliciting missing migration preferences from the user.

- Edition: `admin`
- Scope: `admin`
- Kind: destructive
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `source_registry` | `string` | yes |  |
| `target_registry` | `string` | yes |  |
| `source_context` | `string` | no | `.` |
| `target_context` | `string` | no | `.` |
| `versions` | `array` | no |  |
| `migrate_all_versions` | `boolean` | no |  |
| `preserve_ids` | `boolean` | no |  |
| `dry_run` | `boolean` | no |  |

#### `preview_bulk_operation`

Preview the subject-level changes a bulk operation would make without executing it.

- Edition: `admin`
- Scope: `admin`
- Kind: read-only
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `operation_type` | `string` | yes |  |
| `items` | `array` | yes |  |
| `parameters` | `object` | no |  |

#### `update_global_config`

Set the global compatibility level for a registry or context and return the updated config.

- Edition: `admin`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `compatibility` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `update_mode`

Set the Schema Registry mode and return the mode now in effect.

- Edition: `admin`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `mode` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `update_subject_config`

Set the compatibility level for one subject and return the updated subject config.

- Edition: `admin`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `compatibility` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

#### `update_subject_mode`

Set the operational mode for one subject and return the updated mode.

- Edition: `admin`
- Scope: `write`
- Kind: write
- Background task: No.

| Parameter | Type | Required | Default / values |
|---|---|---|---|
| `subject` | `string` | yes |  |
| `mode` | `string` | yes |  |
| `context` | `string` | no |  |
| `registry` | `string` | no |  |

## Resources

The server exposes 4 concrete resources and 18 resource templates. Resources are available in every edition.

### Concrete resources

| URI | Name | Description |
|---|---|---|
| `registry://names` | `registry_names_resource` | Get list of all configured registry names. |
| `registry://info` | `registry_info_resource` | Get detailed server configuration and capabilities. |
| `registry://status` | `registry_status_resource` | Get connection status for all registries. |
| `registry://mode` | `registry_mode_resource` | Get operational mode for all registries. |

### Resource templates

| URI template | Name | Description |
|---|---|---|
| `registry://info/{name}` | `registry_info_specific_resource` | Get detailed information about a specific registry. |
| `registry://status/{name}` | `registry_status_specific_resource` | Get connection status for a specific registry. |
| `registry://mode/{name}` | `registry_mode_specific_resource` | Get operational mode for a specific registry. |
| `registry://{name}/subjects` | `registry_subjects_resource` | Get all subjects for a specific registry, optionally filtered by context. |
| `registry://{name}/contexts/{context}/subjects` | `registry_context_subjects_resource` | Get all subjects in a named context for a specific registry. |
| `registry://{name}/contexts` | `registry_contexts_resource` | Get all contexts for a specific registry. |
| `registry://{name}/config` | `registry_config_resource` | Get global configuration for a specific registry, optionally filtered by context. |
| `schema://{name}/{context}/{subject}` | `schema_content_resource` | Get schema content for a specific subject in a specific context and registry. |
| `schema://{name}/{subject}` | `schema_content_default_context_resource` | Get schema content for a specific subject in the default context of a registry. |
| `schema://{name}/ids/{schema_id}` | `schema_by_id_resource` | Get a schema by its globally unique id. The body is immutable. |
| `schema://{name}/{context}/{subject}/versions` | `schema_versions_resource` | Get all versions of a schema for a specific subject in a specific context and registry. |
| `schema://{name}/{subject}/versions` | `schema_versions_default_context_resource` | Get all versions of a schema for a specific subject in the default context of a registry. |
| `subject://{name}/{context}/{subject}/config` | `subject_config_resource` | Get configuration settings for a specific subject with explicit context. |
| `subject://{name}/{subject}/config` | `subject_config_default_context_resource` | Get configuration settings for a specific subject in the default context. |
| `subject://{name}/{context}/{subject}/mode` | `subject_mode_resource` | Get the mode for a specific subject with explicit context. |
| `subject://{name}/{subject}/mode` | `subject_mode_default_context_resource` | Get the mode for a specific subject in the default context. |
| `registry://{name}/migrations` | `migrations_collection_resource` | List persisted migration records (none are persisted by this server). |
| `registry://{name}/tasks` | `tasks_collection_resource` | Describe how background tasks are exposed. |

## Prompts

The server exposes 10 prompts.

| Prompt | Description |
|---|---|
| `schema-getting-started` | Getting started with Schema Registry operations |
| `schema-registration` | Guide for registering new schemas |
| `context-management` | Guide for managing schema contexts |
| `schema-export` | Guide for exporting schemas and documentation |
| `multi-registry` | Guide for multi-registry operations |
| `schema-compatibility` | Guide for schema compatibility and evolution |
| `troubleshooting` | Troubleshooting guide for common issues |
| `advanced-workflows` | Guide for complex Schema Registry workflows |
| `schema-evolution` | Guide for safe schema evolution with the Schema Evolution Assistant |
| `quick-reference` | Get a quick reference card of most common commands. |

## Related documentation

- [Editions and per-edition tool tables](editions.md)
- [v3.0 migration guide](v3-migration-guide.md)
- [REST API reference](api-reference.md)
