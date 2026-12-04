#!/usr/bin/env python3
"""
Kafka Schema Registry Unified MCP Server - Modular Version with Elicitation Support and SLIM MODE

A comprehensive Message Control Protocol (MCP) server that automatically detects
and supports both single and multi-registry modes based on environment variables.

🚀 NEW: SLIM_MODE - Reduce exposed tools for lower LLM overhead
    When SLIM_MODE=true, only essential read-only tools are exposed.
    This reduces the number of tools from 70+ to ~20 essential ones.

🎯 NEW: ELICITATION CAPABILITY - Interactive workflow support per MCP 2025-06-18 specification.
    Tools can now interactively request missing information from users for guided workflows.

🚫 JSON-RPC BATCHING DISABLED: Per MCP 2025-06-18 specification compliance.
    Application-level batch operations (clear_context_batch, etc.) remain available
    and use individual requests with parallel processing for performance.

✅ MCP-PROTOCOL-VERSION HEADER VALIDATION: All HTTP requests after initialization
    must include the MCP-Protocol-Version header per MCP 2025-06-18 specification.

This modular version splits functionality across specialized modules:
- migration_tools: Schema and context migration
- comparison_tools: Registry and context comparison
- export_tools: Schema export functionality
- batch_operations: Application-level batch cleanup operations
- bulk_operations_wizard: Interactive admin task automation (NEW)
- statistics_tools: Counting and statistics
- core_registry_tools: Basic CRUD operations
- elicitation: Interactive workflow support (NEW)
- interactive_tools: Elicitation-enabled tool variants (NEW)
- elicitation_mcp_integration: Real MCP protocol integration (NEW)

Features:
- Automatic mode detection
- SLIM_MODE for reduced tool exposure
- 70+ MCP Tools (all original tools + elicitation-enabled variants) - reduced to ~20 in SLIM_MODE
- Interactive Schema Registration with guided field definition
- Interactive Migration with preference elicitation
- Interactive Compatibility Resolution
- Interactive Context Creation with metadata collection
- Interactive Export with format preference selection
- Cross-Registry Comparison and Migration
- Schema Export/Import with multiple formats
- Async Task Queue for long-running operations
- VIEWONLY Mode protection (with READONLY backward compatibility)
- OAuth scopes support
- MCP 2025-06-18 specification compliance (JSON-RPC batching disabled)
- MCP-Protocol-Version header validation
- Structured tool output for all tools (100% complete)
- Elicitation capability for interactive workflows
- MCP ping/pong protocol support
"""

# Standard library imports
import base64
import functools
import json
import logging
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, Optional, Union
from urllib.parse import urlsplit

# Third-party imports
from dotenv import load_dotenv
from fastmcp import FastMCP
from fastmcp.dependencies import Progress
from fastmcp.exceptions import INVALID_PARAMS, MCPError
from fastmcp.server.context import Context
from fastmcp_tasks import TasksExtension
from mcp.types.version import KNOWN_PROTOCOL_VERSIONS

from _version import __version__

# Local imports
from batch_operations import (
    clear_context_batch_tool,
    clear_multiple_contexts_batch_tool,
)
from bulk_operations_mcp_integration import (
    create_bulk_operations_tools,
    handle_bulk_operations_tool,
)
from bulk_operations_wizard import BulkOperationsWizard
from cache_hints import install_read_resource_hints
from comparison_tools import (
    compare_contexts_across_registries_tool,
    compare_registries_tool,
    find_missing_schemas_tool,
)
from core_registry_tools import list_subjects_tool  # Still needed for resource handlers
from core_registry_tools import (
    add_subject_alias_tool,
    check_compatibility_tool,
    create_context_tool,
    delete_context_tool,
    delete_subject_alias_tool,
    delete_subject_tool,
    get_global_config_tool,
    get_mode_tool,
    get_schema_by_id_tool,
    get_schema_tool,
    get_schema_versions_tool,
    get_subject_config_tool,
    get_subject_mode_tool,
    get_subjects_by_schema_id_tool,
    list_contexts_tool,
    register_schema_tool,
    update_global_config_tool,
    update_mode_tool,
    update_subject_config_tool,
    update_subject_mode_tool,
)
from edition import Edition, edition_name, resolve_edition
from edition_gate import EditionGate
from elicitation import (
    elicitation_manager,
    is_elicitation_supported,
)
from elicitation_mcp_integration import (
    register_elicitation_handlers,
    update_elicitation_implementation,
)
from export_tools import (
    export_context_tool,
    export_global_tool,
    export_schema_tool,
    export_subject_tool,
)
from fleet import (
    ClientGroupFleet,
    FrontRouter,
    InProcessFleet,
    build_client_group,
    load_fleet_config,
)
from interactive_tools import check_compatibility_interactive as check_compatibility_interactive_impl
from interactive_tools import create_context_interactive as create_context_interactive_impl
from interactive_tools import export_global_interactive as export_global_interactive_impl
from interactive_tools import migrate_context_interactive as migrate_context_interactive_impl
from interactive_tools import migrate_schema_interactive as migrate_schema_interactive_impl
from interactive_tools import register_schema_interactive as register_schema_interactive_impl
from migration_tools import (
    migrate_context_tool,
    migrate_schema_tool,
)
from oauth_provider import (
    ENABLE_AUTH,
    get_fastmcp_config,
    get_oauth_scopes_info,
)
from protocol_version import current_protocol_version
from registry_insights import get_registry_insights_tool
from registry_management_tools import list_registries_tool  # Still needed for resource handlers
from registry_management_tools import (
    get_registry_info_tool,
    test_all_registries_tool,
    test_registry_connection_tool,
)
from restore import RegistryFleet, restore
from schema_registry_common import (
    SINGLE_REGISTRY_PASSWORD,
    SINGLE_REGISTRY_URL,
    SINGLE_REGISTRY_USER,
    SINGLE_VIEWONLY,
    LegacyRegistryManager,
    MultiRegistryManager,
)
from schema_registry_common import check_viewonly_mode as _check_viewonly_mode
from schema_registry_common import public_error_message, redact_url_userinfo
from schema_validation import (
    create_error_response,
    create_success_response,
    structured_output,
)
from skills_catalog import build_skills_provider, skill_resource_scopes
from statistics_tools import (
    count_contexts_tool,
    count_schema_versions_tool,
    count_schemas_task_queue_tool,
    count_schemas_tool,
    get_registry_statistics_task_queue_tool,
)
from tool_catalog import TOOL_CATALOG, tools_for
from tool_profile import resolve_tool_profile
from tracing import ToolCallSpans
from tracing import configure as configure_tracing
from workflow_mcp_integration import (
    handle_workflow_elicitation_response,
    register_workflow_tools,
)

# Load environment variables first
load_dotenv()

# SLIM_MODE is a deprecated selection alias handled by edition.resolve_edition().
# Runtime tool visibility is decided by EditionGate, not by this flag.
SLIM_MODE = False

# Deprecations scheduled for removal or rename in 3.0.0.
DEPRECATED_TOOL_NAMES = (
    "submit_elicitation_response",
    "list_elicitation_requests",
    "get_elicitation_request",
    "get_elicitation_status",
    "cancel_elicitation_request",
    "set_default_registry",
    "workflow_status",
    "get_workflow_status",
    "list_available_workflows",
    "abort_workflow",
)
DEPRECATED_TOOL_RENAMES = {
    "get_mcp_compliance_status_tool": "get_mcp_compliance_status",
    "get_oauth_scopes_info_tool": "get_oauth_scopes_info",
}


def log_deprecation_notices() -> None:
    """Log the 3.0.0 deprecations once at server startup."""
    if SLIM_MODE:
        logger.warning(
            "DEPRECATED: SLIM_MODE is deprecated and will be removed in 4.0.0. "
            "In 3.0.0 it becomes an alias for MCP_EDITION=editor."
        )
    if os.getenv("READONLY") is not None or any(os.getenv(f"READONLY_{i}") is not None for i in range(1, 10)):
        logger.warning(
            "DEPRECATED: READONLY / READONLY_{n} are deprecated and will be removed in 3.0.0. "
            "Use VIEWONLY / VIEWONLY_{n} instead."
        )
    logger.warning(
        "DEPRECATED: these tools will be removed in 3.0.0: %s",
        ", ".join(DEPRECATED_TOOL_NAMES),
    )
    logger.warning(
        "DEPRECATED: these tools will be renamed in 3.0.0: %s",
        ", ".join(f"{old} -> {new}" for old, new in DEPRECATED_TOOL_RENAMES.items()),
    )


# Store original urllib opener
_original_opener = urllib.request.build_opener()


class LocalSchemaHandler(urllib.request.BaseHandler):
    """Custom handler to serve JSON Schema meta-schemas locally."""

    def http_open(self, req):
        return self.handle_schema_request(req)

    def https_open(self, req):
        return self.handle_schema_request(req)

    def handle_schema_request(self, req):
        url = req.get_full_url()

        # Check if this is a request to json-schema.org
        if "json-schema.org" in url and "draft-07" in url:
            # Return a minimal valid schema response
            schema_content = json.dumps(
                {
                    "$schema": "http://json-schema.org/draft-07/schema#",
                    "$id": "http://json-schema.org/draft-07/schema#",
                    "title": "Core schema meta-schema",
                    "type": "object",
                    "additionalProperties": True,
                    "properties": {},
                    "definitions": {},
                }
            ).encode("utf-8")

            # Create a mock response
            import urllib.response

            response = urllib.response.addinfourl(
                BytesIO(schema_content), headers={"Content-Type": "application/json"}, url=url, code=200
            )
            return response

        # For non-schema URLs, use the original opener
        return _original_opener.open(req)


# Install the custom handler
custom_opener = urllib.request.build_opener(LocalSchemaHandler)
urllib.request.install_opener(custom_opener)

# Also patch requests library if available
try:
    import requests
    from requests.adapters import HTTPAdapter
    from requests.models import Response

    class LocalSchemaAdapter(HTTPAdapter):
        """Custom adapter to serve JSON Schema meta-schemas locally."""

        def send(self, request, **kwargs):
            url = request.url

            # Check if this is a request to json-schema.org for draft-07 schema
            if "json-schema.org" in url and "draft-07" in url:
                # Create a mock response
                response = Response()
                response.status_code = 200
                response.headers["Content-Type"] = "application/json"
                response._content = json.dumps(
                    {
                        "$schema": "http://json-schema.org/draft-07/schema#",
                        "$id": "http://json-schema.org/draft-07/schema#",
                        "title": "Core schema meta-schema",
                        "type": "object",
                        "additionalProperties": True,
                        "properties": {},
                        "definitions": {},
                    }
                ).encode("utf-8")
                response.url = url
                return response

            # For non-schema URLs, use normal behavior
            return super().send(request, **kwargs)

    # Create a global session with the custom adapter
    session = requests.Session()
    session.mount("http://json-schema.org", LocalSchemaAdapter())
    session.mount("https://json-schema.org", LocalSchemaAdapter())

    # Monkey-patch the requests.get function to use our session
    original_get = requests.get
    original_post = requests.post

    def patched_get(url, **kwargs):
        if "json-schema.org" in url:
            return session.get(url, **kwargs)
        return original_get(url, **kwargs)

    def patched_post(url, **kwargs):
        if "json-schema.org" in url:
            return session.post(url, **kwargs)
        return original_post(url, **kwargs)

    requests.get = patched_get  # type: ignore
    requests.post = patched_post  # type: ignore

except ImportError:
    pass  # requests not available

# Role is chosen once. A front never constructs a registry manager.
# Shard clients stay disconnected until a call clones one.
FLEET_CONFIG = load_fleet_config()
_FLEET_CLIENTS = build_client_group(FLEET_CONFIG) if FLEET_CONFIG.role == "front" else None
active_fleet: Any = None

# Initialize FastMCP with OAuth configuration and MCP 2025-06-18 compliance
mcp_config = get_fastmcp_config("Kafka Schema Registry Unified MCP Server")
EDITION_RESOLUTION = resolve_edition()
EDITION = EDITION_RESOLUTION.edition
TOOL_PROFILE_RESOLUTION = resolve_tool_profile()
TOOL_PROFILE = TOOL_PROFILE_RESOLUTION.profile
# SEP-2640 skills: edition-filtered static playbooks under skills/.
mcp_config["providers"] = [build_skills_provider(EDITION)]
mcp: FastMCP = EditionGate(
    FastMCP(**mcp_config),
    EDITION,
    auth_enabled=ENABLE_AUTH,
    tool_profile=TOOL_PROFILE,
)

# SEP-2663 tasks extension. FastMCP 4 refuses to serve a task=True tool without it.
TASKS_BACKEND = os.getenv("TASKS_BACKEND", "memory").strip().lower()
TASKS_BACKEND_URL = os.getenv("TASKS_BACKEND_URL")


def _safe_backend_url(url: str) -> str:
    """Return a log-safe Redis URL without credentials."""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        return f"{parsed.scheme}://{host}{port}{parsed.path}"
    except ValueError:
        return "<invalid-url>"


if TASKS_BACKEND == "redis":
    if not TASKS_BACKEND_URL:
        raise RuntimeError("TASKS_BACKEND=redis requires TASKS_BACKEND_URL (for example redis://valkey:6379/0)")
    mcp.add_extension(TasksExtension(url=TASKS_BACKEND_URL))
    logging.getLogger(__name__).info("📋 Task storage: redis (%s)", _safe_backend_url(TASKS_BACKEND_URL))
elif TASKS_BACKEND == "memory":
    mcp.add_extension(TasksExtension())
    logging.getLogger(__name__).info("📋 Task storage: in-memory (single process only)")
else:
    raise RuntimeError(f"Unsupported TASKS_BACKEND={TASKS_BACKEND!r}; use 'memory' or 'redis'")

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


# Auto-detection of registry mode
def detect_registry_mode() -> str:
    """Auto-detect whether to use single or multi-registry mode."""
    # Check for legacy single-registry env vars
    has_legacy = any(
        [
            os.getenv("SCHEMA_REGISTRY_URL"),
            os.getenv("SCHEMA_REGISTRY_USER"),
            os.getenv("SCHEMA_REGISTRY_PASSWORD"),
        ]
    )

    # Check for numbered multi-registry env vars
    has_numbered = any(
        [
            os.getenv("SCHEMA_REGISTRY_URL_1"),
            os.getenv("SCHEMA_REGISTRY_USER_1"),
            os.getenv("SCHEMA_REGISTRY_PASSWORD_1"),
        ]
    )

    # Check for REGISTRIES_CONFIG
    has_config = os.getenv("REGISTRIES_CONFIG", "").strip() != ""

    if has_numbered or has_config:
        return "multi"
    elif has_legacy:
        return "single"
    else:
        # Default to multi-registry mode if no env vars detected
        return "multi"


# Detect mode and initialize appropriate manager
REGISTRY_MODE = "multi" if FLEET_CONFIG.role == "front" else detect_registry_mode()
logger.info(f"🔍 Auto-detected registry mode: {REGISTRY_MODE}")


class SecureHeaderDict(dict):
    """Dictionary-like class that generates fresh headers with credentials on each access."""

    def __init__(self, content_type: str = "application/vnd.schemaregistry.v1+json"):
        super().__init__()
        self.content_type = content_type
        self._update_headers()

    def _update_headers(self):
        """Update headers with fresh credentials."""
        self.clear()
        self["Content-Type"] = self.content_type
        # Get credentials from environment
        user = os.getenv("SCHEMA_REGISTRY_USER", "")
        password = os.getenv("SCHEMA_REGISTRY_PASSWORD", "")
        if user and password:
            credentials = base64.b64encode(f"{user}:{password}".encode()).decode()
            self["Authorization"] = f"Basic {credentials}"

    def __getitem__(self, key):
        self._update_headers()  # Refresh on each access
        return super().__getitem__(key)

    def get(self, key, default=None):
        self._update_headers()  # Refresh on each access
        return super().get(key, default)

    def items(self):
        self._update_headers()  # Refresh on each access
        return super().items()

    def keys(self):
        self._update_headers()  # Refresh on each access
        return super().keys()

    def values(self):
        self._update_headers()  # Refresh on each access
        return super().values()


if FLEET_CONFIG.role == "front":
    logger.info(
        "Front fleet: %s registries on %s shards",
        len(FLEET_CONFIG.directory),
        len(FLEET_CONFIG.shards),
    )
    registry_manager: Union[LegacyRegistryManager, MultiRegistryManager, None] = None
    SCHEMA_REGISTRY_URL = ""
    SCHEMA_REGISTRY_USER = ""
    SCHEMA_REGISTRY_PASSWORD = ""
    VIEWONLY = False
    auth = None
    headers = SecureHeaderDict("application/vnd.schemaregistry.v1+json")
    standard_headers = SecureHeaderDict("application/json")
elif REGISTRY_MODE == "single":
    logger.info("📡 Initializing Single Registry Manager")
    registry_manager = LegacyRegistryManager("")

    # Legacy compatibility globals
    SCHEMA_REGISTRY_URL = SINGLE_REGISTRY_URL
    SCHEMA_REGISTRY_USER = SINGLE_REGISTRY_USER
    SCHEMA_REGISTRY_PASSWORD = SINGLE_REGISTRY_PASSWORD
    VIEWONLY = SINGLE_VIEWONLY

    # Set up authentication if configured
    auth = None
    headers = SecureHeaderDict("application/vnd.schemaregistry.v1+json")
    standard_headers = SecureHeaderDict("application/json")

    if SCHEMA_REGISTRY_USER and SCHEMA_REGISTRY_PASSWORD:
        from requests.auth import HTTPBasicAuth

        auth = HTTPBasicAuth(SCHEMA_REGISTRY_USER, SCHEMA_REGISTRY_PASSWORD)
else:
    logger.info("🌐 Initializing Multi-Registry Manager")
    registry_manager = MultiRegistryManager()

    # Multi-registry globals
    SCHEMA_REGISTRY_URL = ""
    SCHEMA_REGISTRY_USER = ""
    SCHEMA_REGISTRY_PASSWORD = ""
    VIEWONLY = False
    auth = None
    headers = SecureHeaderDict("application/vnd.schemaregistry.v1+json")
    standard_headers = SecureHeaderDict("application/json")

# Initialize elicitation MCP integration
try:
    # Register elicitation handlers with the MCP instance
    elicitation_handlers_registered = register_elicitation_handlers(mcp)
    if elicitation_handlers_registered:
        logger.info("✅ Elicitation handlers registered with MCP server")

        # Update the elicitation implementation to use real MCP protocol
        update_elicitation_implementation()
        logger.info("✅ Enhanced elicitation implementation activated")
    else:
        logger.warning("⚠️ Failed to register elicitation handlers, using fallback implementation")
except Exception as e:
    logger.error(f"❌ Error initializing elicitation MCP integration: {public_error_message(e)}")
    logger.info("📝 Falling back to mock elicitation implementation")

# Initialize multi-step elicitation workflow system
try:
    # Register workflow tools with the MCP server and get the manager instance
    workflow_tools = register_workflow_tools(mcp, elicitation_manager)

    # Use the same manager instance globally to ensure workflows are shared
    multi_step_manager: Any = workflow_tools.multi_step_manager

    logger.info("✅ Multi-step elicitation workflows registered with MCP server")
    logger.info(f"✅ {len(multi_step_manager.workflows)} workflows available")
except Exception as e:
    logger.error(f"❌ Error initializing multi-step elicitation workflows: {public_error_message(e)}")
    logger.info("📝 Multi-step workflows not available")
    multi_step_manager = None

# ===== MCP PROTOCOL SUPPORT =====


@mcp.tool()
def ping():
    """
    Respond with ``pong`` and server health fields so clients can verify the process is alive.

    Use this for MCP health checks. Prefer registry tools such as ``test_registry_connection``
    when you need Schema Registry connectivity rather than process liveness. Read-only and
    idempotent; does not call Schema Registry.
    """
    return {
        "response": "pong",
        "server_name": "Kafka Schema Registry Unified MCP Server",
        "server_version": __version__,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "protocol_version": current_protocol_version(),
        "registry_mode": REGISTRY_MODE,
        "edition": edition_name(EDITION),
        "edition_source": EDITION_RESOLUTION.source,
        "status": "healthy",
        "ping_supported": True,
        "message": "MCP server is alive and responding",
    }


# ===== UNIFIED REGISTRY MANAGEMENT TOOLS =====


# ===== COMPARISON TOOLS (Hidden in SLIM_MODE) =====


@mcp.tool()
async def compare_registries(
    source_registry: str,
    target_registry: str,
    include_contexts: bool = True,
    include_configs: bool = True,
    *,
    context: Context,
):
    """
    Compare two Schema Registry instances and return subject, context, and optional config
    differences.

    Use this for a whole-registry diff. Use ``compare_contexts_across_registries`` when both
    sides are a single named context, or ``find_missing_schemas`` when you only need subjects
    present in the source and absent from the target. Read-only; does not mutate either registry.

    Args:
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        include_contexts: When true, include context-level differences. Default true.
        include_configs: When true, include compatibility and mode differences. Default false.
    """
    return await compare_registries_tool(
        source_registry,
        target_registry,
        registry_manager,
        REGISTRY_MODE,
        include_contexts,
        include_configs,
        context,
    )


@mcp.tool()
async def compare_contexts_across_registries(
    source_registry: str,
    target_registry: str,
    source_context: str,
    target_context: Optional[str] = None,
    *,
    context: Context,
):
    """
    Compare one context in the source registry with one context in the target registry and
    return subject-level differences.

    Use this when both sides are named contexts. Use ``compare_registries`` for a full
    registry-to-registry diff. Read-only; does not mutate either registry.

    Args:
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        source_context: Source context name, for example ``staging``.
        target_context: Target context name, for example ``production``. Defaults to
            ``source_context`` when omitted.
    """
    return await compare_contexts_across_registries_tool(
        source_registry,
        target_registry,
        source_context,
        registry_manager,
        REGISTRY_MODE,
        target_context,
        context,
    )


@mcp.tool()
async def find_missing_schemas(source_registry: str, target_registry: str, context: Optional[str] = None):
    """
    List subjects that exist in the source registry but not in the target registry.

    Use this for a quick gap check before migration. Use ``compare_registries`` when you also
    need version or config differences. Read-only; does not copy or register schemas.

    Args:
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        context: Optional context filter, for example ``staging``. Omit to search all contexts.
    """
    return await find_missing_schemas_tool(source_registry, target_registry, registry_manager, REGISTRY_MODE, context)


# ===== RESOURCE DISCOVERY TOOLS =====


@mcp.tool()
def list_available_resources():
    """
    List MCP resource URI patterns and how to use them for registry, schema, and subject reads.

    Use this to discover resource URIs. Use ``generate_resource_templates`` when you already
    know registry, context, and subject values and want concrete URIs. Read-only; does not call
    Schema Registry.
    """
    resources = {
        "registry_resources": {
            "registry://names": {
                "description": "List all configured registry names",
                "replaces_tool": "list_registries",
                "example": "registry://names",
                "data_type": "registry_names_list",
            },
            "registry://info": {
                "description": "Get global registry information",
                "replaces_tool": "get_registry_info (global)",
                "example": "registry://info",
                "data_type": "registry_info",
            },
            "registry://status": {
                "description": "Get status of all registries",
                "replaces_tool": "test_all_registries",
                "example": "registry://status",
                "data_type": "connection_status",
            },
            "registry://mode": {
                "description": "Get global registry mode information",
                "replaces_tool": "get_mode (global)",
                "example": "registry://mode",
                "data_type": "mode_info",
            },
            "registry://{name}/subjects": {
                "description": "List subjects for a specific registry",
                "replaces_tool": "list_subjects",
                "example": "registry://production/subjects",
                "data_type": "subjects_list",
            },
            "registry://{name}/contexts": {
                "description": "List contexts for a specific registry",
                "replaces_tool": "list_contexts",
                "example": "registry://production/contexts",
                "data_type": "contexts_list",
            },
            "registry://{name}/config": {
                "description": "Get global config for a specific registry",
                "replaces_tool": "get_global_config",
                "example": "registry://production/config",
                "data_type": "config_info",
            },
        },
        "schema_resources": {
            "schema://{name}/{context}/{subject}": {
                "description": "Get schema content for a specific subject",
                "replaces_tool": "get_schema",
                "example": "schema://production/users/user-events",
                "data_type": "schema_content",
            },
            "schema://{name}/{subject}": {
                "description": "Get schema content (default context)",
                "replaces_tool": "get_schema",
                "example": "schema://production/user-events",
                "data_type": "schema_content",
            },
            "schema://{name}/ids/{schema_id}": {
                "description": "Get a schema by its globally unique id (immutable; long cache hint)",
                "replaces_tool": "get_schema_by_id",
                "example": "schema://production/ids/42",
                "data_type": "schema_content",
            },
            "schema://{name}/{context}/{subject}/versions": {
                "description": "Get schema versions for a specific subject",
                "replaces_tool": "get_schema_versions",
                "example": "schema://production/users/user-events/versions",
                "data_type": "versions_list",
            },
        },
        "subject_resources": {
            "subject://{name}/{context}/{subject}/config": {
                "description": "Get subject configuration",
                "replaces_tool": "get_subject_config",
                "example": "subject://production/users/user-events/config",
                "data_type": "subject_config",
            },
            "subject://{name}/{context}/{subject}/mode": {
                "description": "Get subject mode",
                "replaces_tool": "get_subject_mode",
                "example": "subject://production/users/user-events/mode",
                "data_type": "subject_mode",
            },
        },
        "usage_notes": {
            "registry_name_mapping": {
                "single_registry": "Use 'default' as registry name",
                "multi_registry": "Use configured registry names from environment",
            },
            "migration_benefits": [
                "Better performance through caching",
                "Reduced token usage in LLM interactions",
                "Real-time data updates",
                "More predictable response format",
            ],
            "response_format": {"tools": "result.content[0].text", "resources": "result.contents[0].text"},
        },
    }

    return {
        "available_resources": resources,
        "total_resources": sum(
            len(category)
            for category in [
                resources["registry_resources"],
                resources["schema_resources"],
                resources["subject_resources"],
            ]
        ),
        "registry_mode": REGISTRY_MODE,
        "edition": edition_name(EDITION),
        "mcp_protocol_version": current_protocol_version(),
    }


@mcp.tool()
def suggest_resource_for_tool(tool_name: str):
    """
    Suggest the MCP resource URI that replaces a removed or deprecated tool name.

    Use this when a client still names an old tool. Use ``list_available_resources`` to browse
    all patterns. Read-only; does not call Schema Registry.

    Args:
        tool_name: Former tool name, for example ``get_schema`` or ``list_subjects``.
    """
    tool_to_resource_mapping = {
        "list_subjects": {
            "resource": "registry://{name}/subjects",
            "example": "registry://production/subjects",
            "migration_code": """# OLD (removed)
result = await client.call_tool("list_subjects", {"context": "production"})

# NEW (use resource)
result = await client.read_resource("registry://production/subjects")
data = json.loads(result.contents[0].text)""",
        },
        "list_registries": {
            "resource": "registry://names",
            "example": "registry://names",
            "migration_code": """# OLD (removed)
result = await client.call_tool("list_registries", {})

# NEW (use resource)
result = await client.read_resource("registry://names")
data = json.loads(result.contents[0].text)""",
        },
        "list_contexts": {
            "resource": "registry://{name}/contexts",
            "example": "registry://production/contexts",
            "migration_code": """# OLD (removed)
result = await client.call_tool("list_contexts", {})

# NEW (use resource)
result = await client.read_resource("registry://production/contexts")
data = json.loads(result.contents[0].text)""",
        },
        "get_schema": {
            "resource": "schema://{name}/{context}/{subject}",
            "example": "schema://production/users/user-events",
            "migration_code": """# OLD (removed)
result = await client.call_tool("get_schema", {
    "subject": "user-events",
    "context": "users"
})

# NEW (use resource)
result = await client.read_resource("schema://production/users/user-events")
data = json.loads(result.contents[0].text)""",
        },
        "get_schema_versions": {
            "resource": "schema://{name}/{context}/{subject}/versions",
            "example": "schema://production/users/user-events/versions",
            "migration_code": """# OLD (removed)
result = await client.call_tool("get_schema_versions", {
    "subject": "user-events",
    "context": "users"
})

# NEW (use resource)
result = await client.read_resource("schema://production/users/user-events/versions")
data = json.loads(result.contents[0].text)""",
        },
        "get_global_config": {
            "resource": "registry://{name}/config",
            "example": "registry://production/config",
            "migration_code": """# OLD (removed)
result = await client.call_tool("get_global_config", {})

# NEW (use resource)
result = await client.read_resource("registry://production/config")
data = json.loads(result.contents[0].text)""",
        },
        "get_subject_config": {
            "resource": "subject://{name}/{context}/{subject}/config",
            "example": "subject://production/users/user-events/config",
            "migration_code": """# OLD (removed)
result = await client.call_tool("get_subject_config", {
    "subject": "user-events",
    "context": "users"
})

# NEW (use resource)
result = await client.read_resource("subject://production/users/user-events/config")
data = json.loads(result.contents[0].text)""",
        },
        "get_mode": {
            "resource": "registry://mode",
            "example": "registry://mode",
            "migration_code": """# OLD (removed)
result = await client.call_tool("get_mode", {})

# NEW (use resource)
result = await client.read_resource("registry://mode")
data = json.loads(result.contents[0].text)""",
        },
        "get_subject_mode": {
            "resource": "subject://{name}/{context}/{subject}/mode",
            "example": "subject://production/users/user-events/mode",
            "migration_code": """# OLD (removed)
result = await client.call_tool("get_subject_mode", {
    "subject": "user-events",
    "context": "users"
})

# NEW (use resource)
result = await client.read_resource("subject://production/users/user-events/mode")
data = json.loads(result.contents[0].text)""",
        },
    }

    if tool_name in tool_to_resource_mapping:
        suggestion = tool_to_resource_mapping[tool_name]
        return {
            "tool_name": tool_name,
            "status": "migrated_to_resource",
            "suggested_resource": suggestion["resource"],
            "example_uri": suggestion["example"],
            "migration_code": suggestion["migration_code"],
            "benefits": [
                "Better performance through caching",
                "Reduced token usage",
                "Real-time data updates",
                "More predictable response format",
            ],
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }
    else:
        return {
            "tool_name": tool_name,
            "status": "tool_still_available",
            "message": f"Tool '{tool_name}' is still available as an MCP tool",
            "suggestion": "Use list_available_resources() to see all available resources",
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }


@mcp.tool()
def generate_resource_templates(
    registry_name: Optional[str] = None, context: Optional[str] = None, subject: Optional[str] = None
):
    """
    Build concrete MCP resource URIs from registry, context, and subject values.

    Use this after ``list_available_resources`` when you need filled-in URIs. Read-only; does
    not call Schema Registry.

    Args:
        registry_name: Registry name, for example ``development``. Default ``default``.
        context: Schema context name, for example ``production``. Default ``default``.
        subject: Subject name, for example ``user-value``. Default ``example-subject``.
    """

    # Use default registry name if not provided
    if not registry_name:
        registry_name = "default" if REGISTRY_MODE == "single" else "production"

    # Use example context if not provided
    if not context:
        context = "production"

    # Use example subject if not provided
    if not subject:
        subject = "user-events"

    templates = {
        "registry_resources": {
            "list_all_registries": "registry://names",
            "get_registry_info": "registry://info",
            "test_all_registries": "registry://status",
            "get_global_mode": "registry://mode",
            "list_subjects": f"registry://{registry_name}/subjects",
            "list_contexts": f"registry://{registry_name}/contexts",
            "get_global_config": f"registry://{registry_name}/config",
        },
        "schema_resources": {
            "get_schema_with_context": f"schema://{registry_name}/{context}/{subject}",
            "get_schema_default_context": f"schema://{registry_name}/{subject}",
            "get_schema_versions": f"schema://{registry_name}/{context}/{subject}/versions",
        },
        "subject_resources": {
            "get_subject_config": f"subject://{registry_name}/{context}/{subject}/config",
            "get_subject_mode": f"subject://{registry_name}/{context}/{subject}/mode",
        },
        "usage_examples": {
            "python_async": f"""# Example: List subjects
result = await client.read_resource("registry://{registry_name}/subjects")
data = json.loads(result.contents[0].text)
subjects = data.get("subjects", [])

# Example: Get schema
result = await client.read_resource("schema://{registry_name}/{context}/{subject}")
data = json.loads(result.contents[0].text)
schema = data.get("schema", {{}})""",
            "error_handling": f"""# Example with error handling
try:
    result = await client.read_resource("registry://{registry_name}/subjects")
    if result.contents and len(result.contents) > 0:
        data = json.loads(result.contents[0].text)
        subjects = data.get("subjects", [])
        print(f"Found {{{{len(subjects)}}}} subjects")
    else:
        print("No data returned from resource")
except Exception as e:
    print(f"Error accessing resource: {{{{e}}}}")""",
        },
        "configuration": {
            "registry_name": registry_name,
            "context": context,
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
        },
    }

    return {
        "templates": templates,
        "registry_mode": REGISTRY_MODE,
        "mcp_protocol_version": current_protocol_version(),
        "note": "Replace {registry_name}, {context}, and {subject} with your actual values",
    }


# ===== BACKWARD COMPATIBILITY WRAPPER TOOLS =====
# These tools exist to maintain compatibility with clients that expect them
# They internally use resources for better performance


@mcp.tool()
def list_registries():
    """
    List configured Schema Registry instances with names and connection metadata.

    Use this first in multi-registry setups to learn valid ``registry`` values. Use
    ``get_registry_info`` for one registry's details, or ``test_registry_connection`` /
    ``test_all_registries`` to check connectivity. Read-only.
    """
    # Use the internal tool function
    return list_registries_tool(registry_manager, REGISTRY_MODE)


@mcp.tool()
def get_registry_info(registry: Optional[str] = None):
    """
    Return connection and configuration details for one Schema Registry instance.

    Use this after ``list_registries`` when you need URL, auth type, and viewonly flags for a
    single name. Use ``test_registry_connection`` to verify liveness. Read-only.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_registry_info_tool(registry_manager, REGISTRY_MODE, registry)


@mcp.tool()
def test_registry_connection(registry: Optional[str] = None):
    """
    Test connectivity to one Schema Registry and return success or error details.

    Use this for a single registry. Use ``test_all_registries`` to probe every configured
    instance. Read-only and idempotent.

    Args:
        registry: Registry name from ``list_registries``, for example ``production``.
            Omit to use the default registry.
    """
    return test_registry_connection_tool(registry_manager, REGISTRY_MODE, registry)


@mcp.tool()
def test_all_registries():
    """
    Test connectivity to every configured Schema Registry and return per-registry results.

    Use this for a fleet health check. Use ``test_registry_connection`` when you only care
    about one name. Read-only and idempotent.
    """
    return test_all_registries_tool(registry_manager, REGISTRY_MODE)


@mcp.tool()
def list_subjects(context: Optional[str] = None, registry: Optional[str] = None):
    """
    List subject names, optionally filtered by schema context, and return the subject list.

    Use this to discover subjects before ``get_schema`` or ``export_subject``. Use
    ``list_contexts`` when you need context names first. Read-only.

    Args:
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return list_subjects_tool(
        registry_manager,
        REGISTRY_MODE,
        context=context,
        registry=registry,
        auth=auth,
        headers=headers,
        schema_registry_url=SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_schema(
    subject: str,
    version: str = "latest",
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Fetch one schema version for a subject and return the schema document plus metadata.

    Use this when you know the subject and optional version. Use ``get_schema_by_id`` when you
    only have a global schema id, or ``get_schema_versions`` to list version numbers first.
    Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        version: Version number or ``latest``. Default ``latest``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_schema_tool(
        subject,
        registry_manager,
        REGISTRY_MODE,
        version,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_schema_versions(
    subject: str,
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    List all version numbers registered for a subject.

    Use this before ``get_schema`` when you need a specific historical version. Use
    ``count_schema_versions`` when you only need the count. Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_schema_versions_tool(
        subject,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_schema_by_id(
    schema_id: int,
    registry: Optional[str] = None,
):
    """
    Fetch a schema document by its globally unique schema id.

    Use this when you have a schema id from a message header or prior registration. Use
    ``get_schema`` when you know the subject name instead, or ``get_subjects_by_schema_id`` to
    see which subjects reference the id. Read-only.

    Args:
        schema_id: Global schema id, for example ``100001``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_schema_by_id_tool(
        schema_id,
        registry_manager,
        REGISTRY_MODE,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_subjects_by_schema_id(
    schema_id: int,
    registry: Optional[str] = None,
):
    """
    List subjects and versions that reference a global schema id.

    Use this after ``get_schema_by_id`` when you need the subject mapping. Read-only.

    Args:
        schema_id: Global schema id, for example ``100001``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_subjects_by_schema_id_tool(
        schema_id,
        registry_manager,
        REGISTRY_MODE,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_global_config(context: Optional[str] = None, registry: Optional[str] = None):
    """
    Return the global compatibility configuration for a registry or context.

    Use this to inspect defaults before ``update_global_config`` or ``check_compatibility``.
    Use ``get_subject_config`` for a per-subject override. Read-only.

    Args:
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_global_config_tool(
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_mode(context: Optional[str] = None, registry: Optional[str] = None):
    """
    Return the current Schema Registry mode (``READWRITE``, ``READONLY``, or ``IMPORT``).

    Use this before ``update_mode``. Use ``get_subject_mode`` for a per-subject mode override.
    Read-only.

    Args:
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_mode_tool(
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def list_contexts(registry: Optional[str] = None):
    """
    List schema context names in a registry.

    Use this to discover contexts before ``list_subjects`` or exports. Use ``count_contexts``
    when you only need the count. Read-only.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return list_contexts_tool(
        registry_manager,
        REGISTRY_MODE,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_subject_config(
    subject: str,
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Return compatibility configuration for one subject, including overrides of the global
    default.

    Use this before ``update_subject_config`` or when diagnosing compatibility failures. Use
    ``get_global_config`` for the registry-wide default. Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_subject_config_tool(
        subject,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def get_subject_mode(
    subject: str,
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Return the operational mode for one subject.

    Use this before ``update_subject_mode``. Use ``get_mode`` for the registry-wide mode.
    Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return get_subject_mode_tool(
        subject,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


# Note: check_viewonly_mode is kept in the non-SLIM_MODE section below


# ===== SCHEMA MANAGEMENT TOOLS =====


# Basic register schema is kept even in SLIM_MODE for essential operations
@mcp.tool()
def register_schema(
    subject: str,
    schema_definition: dict,
    schema_type: str = "AVRO",
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Register a new schema version under a subject and return the assigned id and version.

    Use this when the schema document is complete. Use ``register_schema_interactive`` when
    fields are missing and the client can answer follow-up questions, or ``check_compatibility``
    first to validate without registering. Writes a new version; blocked in viewonly mode.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        schema_definition: Schema document object, for example
            ``{"type": "record", "name": "User", "fields": [{"name": "id", "type": "int"}]}``.
        schema_type: Schema type ``AVRO``, ``JSON``, or ``PROTOBUF``. Default ``AVRO``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return register_schema_tool(
        subject,
        schema_definition,
        registry_manager,
        REGISTRY_MODE,
        schema_type,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


# Interactive schema registration (Hidden in SLIM_MODE)


@mcp.tool()
async def register_schema_interactive(
    subject: str,
    schema_definition: Optional[dict] = None,
    schema_type: str = "AVRO",
    context: Optional[str] = None,
    registry: Optional[str] = None,
    ctx: Context = None,
):
    """
    Register a schema and elicit missing field definitions from the user when the document is
    incomplete.

    Use this only when the caller can answer interactive prompts. Use ``register_schema`` when
    the full ``schema_definition`` is already known. Writes a new version after elicitation;
    blocked in viewonly mode.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        schema_definition: Partial or full schema document object. Missing fields are elicited.
        schema_type: Schema type ``AVRO``, ``JSON``, or ``PROTOBUF``. Default ``AVRO``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        ctx: MCP request context used for elicitation. Provided by the server.
    """
    return await register_schema_interactive_impl(
        subject=subject,
        schema_definition=schema_definition,
        schema_type=schema_type,
        context=context,
        registry=registry,
        register_schema_tool=register_schema_tool,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        auth=auth,
        headers=headers,
        schema_registry_url=SCHEMA_REGISTRY_URL,
        multi_step_manager=multi_step_manager,
        ctx=ctx,
    )


@mcp.tool()
def check_compatibility(
    subject: str,
    schema_definition: dict,
    schema_type: str = "AVRO",
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Check whether a schema document is compatible with the latest subject version and return
    ``is_compatible`` plus messages.

    Use this before ``register_schema``. Use ``check_compatibility_interactive`` only when the
    caller can answer follow-up questions about how to resolve a conflict. Read-only; does not
    register anything.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        schema_definition: Proposed schema document object to validate.
        schema_type: Schema type ``AVRO``, ``JSON``, or ``PROTOBUF``. Default ``AVRO``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return check_compatibility_tool(
        subject,
        schema_definition,
        registry_manager,
        REGISTRY_MODE,
        schema_type,
        context,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


# Interactive compatibility checking (Hidden in SLIM_MODE)


@mcp.tool()
async def check_compatibility_interactive(
    subject: str,
    schema_definition: dict,
    schema_type: str = "AVRO",
    context: Optional[str] = None,
    registry: Optional[str] = None,
    ctx: Context = None,
):
    """
    Check schema compatibility and elicit resolution preferences when the check fails.

    Use this only when the caller can answer interactive prompts. Use ``check_compatibility``
    for a non-interactive pass/fail result. Read-only regarding registration; may prompt the
    user.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        schema_definition: Proposed schema document object to validate.
        schema_type: Schema type ``AVRO``, ``JSON``, or ``PROTOBUF``. Default ``AVRO``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        ctx: MCP request context used for elicitation. Provided by the server.
    """
    return await check_compatibility_interactive_impl(
        subject=subject,
        schema_definition=schema_definition,
        schema_type=schema_type,
        context=context,
        registry=registry,
        check_compatibility_tool=check_compatibility_tool,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        auth=auth,
        headers=headers,
        schema_registry_url=SCHEMA_REGISTRY_URL,
        ctx=ctx,
    )


# ===== CONFIGURATION TOOLS =====


# Update configuration tools (Hidden in SLIM_MODE)


@mcp.tool()
def update_global_config(compatibility: str, context: Optional[str] = None, registry: Optional[str] = None):
    """
    Set the global compatibility level for a registry or context and return the updated config.

    Use this to change registry-wide defaults. Use ``update_subject_config`` for one subject.
    Mutates configuration; admin edition and not viewonly.

    Args:
        compatibility: Compatibility level, for example ``BACKWARD``, ``FORWARD``, ``FULL``,
            or ``NONE``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return update_global_config_tool(
        compatibility,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        standard_headers,
        SCHEMA_REGISTRY_URL,
    )


# Update subject config (Hidden in SLIM_MODE)


@mcp.tool()
def update_subject_config(
    subject: str, compatibility: str, context: Optional[str] = None, registry: Optional[str] = None
):
    """
    Set the compatibility level for one subject and return the updated subject config.

    Use this for a per-subject override. Use ``update_global_config`` for the registry default.
    Mutates configuration; admin edition and not viewonly.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        compatibility: Compatibility level, for example ``BACKWARD`` or ``FULL``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return update_subject_config_tool(
        subject,
        compatibility,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        standard_headers,
        SCHEMA_REGISTRY_URL,
    )


# Add subject alias tool (Hidden in SLIM_MODE)


@mcp.tool()
def add_subject_alias(
    alias: str,
    existing_subject: str,
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Create a subject alias that points at an existing subject and return the alias mapping.

    Use this to add an alternate subject name. Use ``delete_subject_alias`` to remove one.
    Writes registry metadata; blocked in viewonly mode.

    Args:
        alias: New alias subject name, for example ``user-value-alias``.
        existing_subject: Existing subject the alias should resolve to, for example
            ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return add_subject_alias_tool(
        alias,
        existing_subject,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        standard_headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
def delete_subject_alias(
    alias: str,
    context: Optional[str] = None,
    registry: Optional[str] = None,
):
    """
    Delete a subject alias and return whether the alias was removed.

    Use this to remove an alias created with ``add_subject_alias``. Destructive; does not
    delete the target subject itself.

    Args:
        alias: Alias subject name to remove, for example ``user-value-alias``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return delete_subject_alias_tool(
        alias,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        standard_headers,
        SCHEMA_REGISTRY_URL,
    )


# ===== MODE TOOLS =====


# Update mode tools (Hidden in SLIM_MODE)


@mcp.tool()
def update_mode(mode: str, context: Optional[str] = None, registry: Optional[str] = None):
    """
    Set the Schema Registry mode and return the mode now in effect.

    Use this for registry-wide ``READWRITE``, ``READONLY``, or ``IMPORT``. Use
    ``update_subject_mode`` for a per-subject override, or ``get_mode`` to inspect first.
    Mutates registry mode; admin edition.

    Args:
        mode: Registry mode ``READWRITE``, ``READONLY``, or ``IMPORT``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return update_mode_tool(
        mode,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        standard_headers,
        SCHEMA_REGISTRY_URL,
    )


# Update subject mode (Hidden in SLIM_MODE)


@mcp.tool()
def update_subject_mode(subject: str, mode: str, context: Optional[str] = None, registry: Optional[str] = None):
    """
    Set the operational mode for one subject and return the updated mode.

    Use this for a per-subject override. Use ``update_mode`` for the registry-wide mode.
    Mutates subject mode; admin edition.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        mode: Subject mode ``READWRITE``, ``READONLY``, or ``IMPORT``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return update_subject_mode_tool(
        subject,
        mode,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        auth,
        standard_headers,
        SCHEMA_REGISTRY_URL,
    )


# ===== CONTEXT TOOLS =====


# Create context is kept even in SLIM_MODE for essential operations
@mcp.tool()
def create_context(context: str, registry: Optional[str] = None):
    """
    Create a schema context and return the created context name.

    Use this when the context name is known. Use ``create_context_interactive`` when metadata
    such as owner or environment should be elicited. Writes a new context; admin edition.

    Args:
        context: New context name, for example ``staging``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return create_context_tool(
        context,
        registry_manager,
        REGISTRY_MODE,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


# Interactive context creation (Hidden in SLIM_MODE)


@mcp.tool()
async def create_context_interactive(
    context: str,
    registry: Optional[str] = None,
    description: Optional[str] = None,
    owner: Optional[str] = None,
    environment: Optional[str] = None,
    tags: Optional[list] = None,
    ctx: Context = None,
):
    """
    Create a schema context and elicit optional metadata when values are missing.

    Use this only when the caller can answer interactive prompts. Use ``create_context`` when
    only the context name is required. Writes a new context; admin edition.

    Args:
        context: New context name, for example ``staging``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        description: Optional human-readable description, for example ``QA isolation``.
        owner: Optional owner identifier, for example ``payments-team``.
        environment: Optional environment label, for example ``staging``.
        tags: Optional tag list, for example ``["pci", "shared"]``.
        ctx: MCP request context used for elicitation. Provided by the server.
    """
    return await create_context_interactive_impl(
        context=context,
        registry=registry,
        description=description,
        owner=owner,
        environment=environment,
        tags=tags,
        create_context_tool=create_context_tool,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        auth=auth,
        headers=headers,
        schema_registry_url=SCHEMA_REGISTRY_URL,
        ctx=ctx,
    )


# Delete operations (Hidden in SLIM_MODE)


@mcp.tool()
def delete_context(context: str, registry: Optional[str] = None):
    """
    Delete a schema context and return the deletion result.

    Use this after subjects in the context are cleared. Prefer ``clear_context_batch`` when
    subjects must be removed first. Destructive; admin edition.

    Args:
        context: Context name to delete, for example ``staging``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return delete_context_tool(
        context,
        registry_manager,
        REGISTRY_MODE,
        registry,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


@mcp.tool()
async def delete_subject(
    subject: str, context: Optional[str] = None, registry: Optional[str] = None, permanent: bool = False
):
    """
    Delete a subject and its versions, returning the deleted version numbers.

    Use this to remove a subject permanently or soft-delete versions. Prefer exports or
    migration tools before destructive cleanup. Destructive; admin edition and not viewonly.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        permanent: When true, permanently delete; otherwise soft-delete. Default false.
    """
    return await delete_subject_tool(
        subject,
        registry_manager,
        REGISTRY_MODE,
        context,
        registry,
        permanent,
        auth,
        headers,
        SCHEMA_REGISTRY_URL,
    )


# ===== EXPORT TOOLS =====


# Essential export tools (Available in SLIM_MODE)
@mcp.tool()
def export_schema(
    subject: str,
    version: str = "latest",
    context: Optional[str] = None,
    format: str = "json",
    registry: Optional[str] = None,
):
    """
    Export one schema version in a chosen format and return the export payload.

    Use this for a single subject version. Use ``export_subject`` for all versions of a
    subject, or ``export_context`` / ``export_global`` for larger scopes. Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        version: Version number or ``latest``. Default ``latest``.
        context: Schema context name, for example ``production``. Omit for the default context.
        format: Export format, for example ``json`` or ``avro_idl``. Default ``json``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return export_schema_tool(subject, registry_manager, REGISTRY_MODE, version, context, format, registry)


@mcp.tool()
def export_subject(
    subject: str,
    context: Optional[str] = None,
    include_metadata: bool = True,
    include_config: bool = True,
    include_versions: str = "all",
    registry: Optional[str] = None,
):
    """
    Export all versions of one subject and return the export document.

    Use this for one subject. Use ``export_schema`` for a single version, or ``export_context``
    for every subject in a context. Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        include_metadata: Include metadata in the export. Default true.
        include_config: Include subject config in the export. Default true.
        include_versions: Which versions to include, for example ``all`` or ``latest``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return export_subject_tool(
        subject,
        registry_manager,
        REGISTRY_MODE,
        context,
        include_metadata,
        include_config,
        include_versions,
        registry,
    )


# Advanced export tools (Hidden in SLIM_MODE)


@mcp.tool()
async def export_context(
    context: str,
    registry: Optional[str] = None,
    include_metadata: bool = True,
    include_config: bool = True,
    include_versions: str = "all",
    *,
    mcp_context: Context,
):
    """
    Export every subject in a context and return the export document.

    Use this for one context. Use ``export_global`` for the whole registry, or
    ``export_subject`` for a single subject. Read-only.

    Args:
        context: Schema context name, for example ``production``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        include_metadata: Include metadata in the export. Default true.
        include_config: Include config in the export. Default true.
        include_versions: Which versions to include, for example ``all`` or ``latest``.
    """
    return await export_context_tool(
        context,
        registry_manager,
        REGISTRY_MODE,
        registry,
        include_metadata,
        include_config,
        include_versions,
        mcp_context,
    )


@mcp.tool()
async def export_global(
    registry: Optional[str] = None,
    include_metadata: bool = True,
    include_config: bool = True,
    include_versions: str = "all",
    *,
    mcp_context: Context,
):
    """
    Export all contexts and schemas from a registry and return the export document.

    Use this for a full registry backup. Use ``export_global_interactive`` when export
    preferences should be elicited, or ``export_context`` for one context. Read-only.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        include_metadata: Include metadata in the export. Default true.
        include_config: Include config in the export. Default true.
        include_versions: Which versions to include, for example ``all`` or ``latest``.
    """
    return await export_global_tool(
        registry_manager,
        REGISTRY_MODE,
        registry,
        include_metadata,
        include_config,
        include_versions,
        mcp_context,
    )


@mcp.tool()
async def export_global_interactive(
    registry: Optional[str] = None,
    include_metadata: Optional[bool] = None,
    include_config: Optional[bool] = None,
    include_versions: Optional[str] = None,
    format: Optional[str] = None,
    compression: Optional[str] = None,
    # Backward compatibility parameters
    output_format: Optional[str] = None,
    schemas_per_file: Optional[str] = None,
    ctx: Context = None,
):
    """
    Export an entire registry after eliciting format and packaging preferences from the user.

    Use this only when the caller can answer interactive prompts. Use ``export_global`` when
    preferences are already known. Read-only regarding registry data; may prompt the user.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        include_metadata: Include metadata in the export. Default true.
        include_config: Include config in the export. Default true.
        include_versions: Which versions to include, for example ``all`` or ``latest``.
        format: Preferred export format, for example ``json``.
        compression: Compression preference, for example ``none`` or ``gzip``.
        output_format: Output packaging preference, for example ``single_file``.
        schemas_per_file: Optional batch size when splitting files, for example ``100``.
        ctx: MCP request context used for elicitation. Provided by the server.
    """
    # Handle backward compatibility parameters
    if output_format is not None and format is None:
        format = output_format

    # schemas_per_file is not currently used but accepted for compatibility
    if schemas_per_file is not None:
        logger.warning(f"schemas_per_file parameter is not currently supported, ignoring value: {schemas_per_file}")

    return await export_global_interactive_impl(
        registry=registry,
        include_metadata=include_metadata,
        include_config=include_config,
        include_versions=include_versions,
        format=format,
        compression=compression,
        export_global_tool=export_global_tool,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        ctx=ctx,
    )


# ===== MIGRATION TOOLS (Hidden in SLIM_MODE) =====


@mcp.tool(task=True)
async def migrate_schema(
    subject: str,
    source_registry: str,
    target_registry: str,
    dry_run: bool = False,
    preserve_ids: bool = True,
    source_context: str = ".",
    target_context: str = ".",
    versions: Optional[list] = None,
    migrate_all_versions: bool = False,
    progress: Progress = Progress(),
):
    """
    Migrate one subject's schemas from a source registry to a target registry and return the
    migration result.

    Use this for a single subject with known options. Use ``migrate_schema_interactive`` when
    preferences should be elicited, or ``migrate_context`` for an entire context. May write to
    the target registry; supports ``dry_run``.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        dry_run: When true, report actions without writing. Default false — omit only
            when you intend to write; pass ``true`` explicitly for a preview.
        preserve_ids: Attempt to preserve schema ids. Default true.
        source_context: Source context name, for example ``staging``.
        target_context: Target context name, for example ``production``.
        versions: Optional explicit version list, for example ``[1, 2]``.
        migrate_all_versions: When true, migrate every version. Default false.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    return await migrate_schema_tool(
        subject=subject,
        source_registry=source_registry,
        target_registry=target_registry,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        dry_run=dry_run,
        preserve_ids=preserve_ids,
        source_context=source_context,
        target_context=target_context,
        versions=versions,
        migrate_all_versions=migrate_all_versions,
        progress=progress,
    )


@mcp.tool(task=True)
async def restore_bundle(
    bundle: Any,
    target: str,
    apply: bool = False,
    accept_new_ids: bool = False,
    context: Optional[str] = None,
    subject: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Apply an export document to a target registry and return the restore result.

    Use this to load a previously exported bundle. Prefer ``dry``-style review with
    ``apply=false`` before writing. May create or update schemas on the target; destructive
    when applying.

    Args:
        bundle: Export document object previously produced by an export tool.
        target: Target registry name, for example ``production``.
        apply: When true, write changes; when false, preview only. Default false.
        accept_new_ids: Allow the target to assign new schema ids. Default false.
        context: Optional context override, for example ``production``.
        subject: Optional single-subject filter, for example ``user-value``.
    """
    report = await restore(
        bundle,
        target,
        RegistryFleet(registry_manager),
        apply=apply,
        accept_new_ids=accept_new_ids,
        context=context,
        subject=subject,
    )
    return report.as_dict()


@mcp.tool(task=True)
async def migrate_context(
    source_registry: str,
    target_registry: str,
    context: Optional[str] = None,
    target_context: Optional[str] = None,
    preserve_ids: bool = True,
    dry_run: bool = True,
    migrate_all_versions: bool = True,
    progress: Progress = Progress(),
):
    """
    Migrate an entire context between registries using the Docker-based migration path and
    return guidance or results.

    Use this for whole-context moves. Use ``migrate_schema`` for one subject, or
    ``migrate_context_interactive`` when options should be elicited. May write to the target.

    Args:
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        context: Source context name, for example ``staging``.
        target_context: Target context name, for example ``production``.
        preserve_ids: Attempt to preserve schema ids. Default true.
        dry_run: When true, report actions without writing. Default true.
        migrate_all_versions: When true, migrate every version. Default true.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    return await migrate_context_tool(
        source_registry,
        target_registry,
        registry_manager,
        REGISTRY_MODE,
        context,
        target_context,
        preserve_ids,
        dry_run,
        migrate_all_versions,
        progress=progress,
    )


@mcp.tool()
async def migrate_schema_interactive(
    subject: str,
    source_registry: str,
    target_registry: str,
    source_context: str = ".",
    target_context: str = ".",
    versions: Optional[list] = None,
    migrate_all_versions: Optional[bool] = None,
    preserve_ids: Optional[bool] = None,
    dry_run: Optional[bool] = None,
    ctx: Context = None,
):
    """
    Migrate one subject after eliciting missing migration preferences from the user.

    Use this only when the caller can answer interactive prompts. Use ``migrate_schema`` when
    all options are already known. May write to the target after elicitation.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        source_context: Source context name, for example ``staging``.
        target_context: Target context name, for example ``production``.
        versions: Optional explicit version list, for example ``[1, 2]``.
        migrate_all_versions: When true, migrate every version.
        preserve_ids: Attempt to preserve schema ids.
        dry_run: When true, report actions without writing.
        ctx: MCP request context used for elicitation. Provided by the server.
    """
    return await migrate_schema_interactive_impl(
        subject=subject,
        source_registry=source_registry,
        target_registry=target_registry,
        source_context=source_context,
        target_context=target_context,
        versions=versions,
        migrate_all_versions=migrate_all_versions,
        preserve_ids=preserve_ids,
        dry_run=dry_run,
        migrate_schema_tool=migrate_schema_tool,
        get_schema_tool=get_schema_tool,
        export_schema_tool=export_schema_tool,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        ctx=ctx,
    )


@mcp.tool()
async def migrate_context_interactive(
    source_registry: str,
    target_registry: str,
    context: Optional[str] = None,
    target_context: Optional[str] = None,
    preserve_ids: Optional[bool] = None,
    dry_run: Optional[bool] = None,
    migrate_all_versions: Optional[bool] = None,
    ctx: Context = None,
):
    """
    Migrate a context after eliciting missing migration preferences from the user.

    Use this only when the caller can answer interactive prompts. Use ``migrate_context`` when
    options are already known. May write to the target after elicitation.

    Args:
        source_registry: Source registry name, for example ``development``.
        target_registry: Target registry name, for example ``production``.
        context: Source context name, for example ``staging``.
        target_context: Target context name, for example ``production``.
        preserve_ids: Attempt to preserve schema ids.
        dry_run: When true, report actions without writing.
        migrate_all_versions: When true, migrate every version.
        ctx: MCP request context used for elicitation. Provided by the server.
    """
    return await migrate_context_interactive_impl(
        source_registry=source_registry,
        target_registry=target_registry,
        context=context,
        target_context=target_context,
        preserve_ids=preserve_ids,
        dry_run=dry_run,
        migrate_all_versions=migrate_all_versions,
        migrate_context_tool=migrate_context_tool,
        registry_manager=registry_manager,
        registry_mode=REGISTRY_MODE,
        ctx=ctx,
    )


# ===== APPLICATION-LEVEL BATCH OPERATIONS (Hidden in SLIM_MODE) =====


@mcp.tool(task=True)
async def clear_context_batch(
    context: str,
    registry: Optional[str] = None,
    delete_context_after: bool = True,
    dry_run: bool = True,
    progress: Progress = Progress(),
):
    """
    Delete all subjects in one context via batch operations and optionally delete the context.

    Use this for destructive cleanup of a single context. Use
    ``clear_multiple_contexts_batch`` for several contexts, and prefer ``dry_run=true`` first.
    Destructive; admin edition.

    Args:
        context: Context name to clear, for example ``staging``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        delete_context_after: When true, delete the empty context afterward. Default false.
        dry_run: When true, report actions without deleting. Default true.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    return await clear_context_batch_tool(
        context,
        registry_manager,
        REGISTRY_MODE,
        registry,
        delete_context_after,
        dry_run,
        progress=progress,
    )


@mcp.tool(task=True)
async def clear_multiple_contexts_batch(
    contexts: list,
    registry: Optional[str] = None,
    delete_contexts_after: bool = True,
    dry_run: bool = True,
    progress: Progress = Progress(),
):
    """
    Delete subjects across multiple contexts via batch operations and optionally delete the
    contexts.

    Use this for multi-context cleanup. Use ``clear_context_batch`` for one context, and
    prefer ``dry_run=true`` first. Destructive; admin edition.

    Args:
        contexts: Context names to clear, for example ``["tmp", "scratch"]``.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        delete_contexts_after: When true, delete empty contexts afterward. Default false.
        dry_run: When true, report actions without deleting. Default true.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    return await clear_multiple_contexts_batch_tool(
        contexts,
        registry_manager,
        REGISTRY_MODE,
        registry,
        delete_contexts_after,
        dry_run,
        progress=progress,
    )


# ===== BULK OPERATIONS WIZARD (Hidden in SLIM_MODE) =====

# Initialize bulk operations wizard
try:
    # Create wizard instance (using None for batch_operations for now)
    # Note: task_manager removed - wizard now uses FastMCP Progress directly
    bulk_wizard = BulkOperationsWizard(registry_manager, elicitation_manager, None)  # batch_operations placeholder

    # Register bulk operations tools
    bulk_tools = create_bulk_operations_tools(bulk_wizard)

    # Add tools to MCP server
    @mcp.tool()
    async def bulk_operations_wizard(
        operation_type: Optional[str] = None,
        dry_run: bool = True,
        ctx: Context = None,
    ):
        """
        Start the interactive Bulk Operations Wizard and return a guided plan for admin bulk
        tasks.

        Use this when the operation type is unknown and the caller can answer prompts. Use
        ``bulk_schema_update``, ``bulk_schema_cleanup``, ``bulk_schema_migration``, or
        ``bulk_configuration_update`` when the operation is already chosen. Read-only planner
        until a bulk write tool runs.

        Args:
            operation_type: Optional operation kind, for example ``update``, ``cleanup``,
                ``migration``, or ``configuration``.
            dry_run: When true, prefer preview-only defaults. Default true.
            ctx: MCP request context used for elicitation. Provided by the server.
        """
        from bulk_operations_wizard import BulkOperationType

        op_type = None
        if operation_type:
            op_type = BulkOperationType(operation_type)

        return await bulk_wizard.start_wizard(op_type, ctx=ctx)

    @mcp.tool()
    async def preview_bulk_operation(
        operation_type: str,
        items: list,
        parameters: Optional[dict] = None,
    ):
        """
        Preview the subject-level changes a bulk operation would make without executing it.

        Use this before ``bulk_schema_update``, ``bulk_schema_cleanup``, or related bulk writes.
        Read-only; does not mutate the registry.

        Args:
            operation_type: Bulk operation kind, for example ``update`` or ``cleanup``.
            items: Subject or context identifiers the operation would touch.
            parameters: Optional operation parameters object, for example
                ``{"keep_versions": 3}``.
        """
        return await handle_bulk_operations_tool(
            bulk_wizard,
            "preview_bulk_operation",
            {"operation_type": operation_type, "items": items, "parameters": parameters or {}},
        )

    @mcp.tool()
    async def bulk_schema_update(
        pattern: Optional[str] = None,
        update_type: str = "compatibility",
        dry_run: bool = True,
        batch_size: int = 10,
    ):
        """
        Update many schemas matching a pattern (compatibility, naming, or metadata) and return
        the batch result.

        Use this for patterned updates. Use ``preview_bulk_operation`` first, or
        ``bulk_operations_wizard`` when the update type is unclear. Prefer ``dry_run=true`` before
        writing. May mutate many subjects; admin edition.

        Args:
            pattern: Subject name pattern, for example ``test-*`` or ``deprecated-*``.
            update_type: Update kind, for example ``compatibility``. Default ``compatibility``.
            dry_run: When true, report actions without writing. Default true.
            batch_size: Subjects per batch, for example ``10``. Default 10.
        """
        return await handle_bulk_operations_tool(
            bulk_wizard,
            "bulk_schema_update",
            {"pattern": pattern, "update_type": update_type, "dry_run": dry_run, "batch_size": batch_size},
        )

    @mcp.tool()
    async def bulk_schema_cleanup(
        cleanup_type: str = "test",
        pattern: Optional[str] = None,
        keep_versions: int = 3,
        check_consumers: bool = True,
        force: bool = False,
    ):
        """
        Clean up many schemas (test, deprecated, or old versions) with consumer safety checks.

        Use this for patterned deletion or version pruning. Use ``preview_bulk_operation`` first,
        and prefer ``force=false`` with ``check_consumers=true``. Destructive; admin edition.

        Args:
            cleanup_type: Cleanup kind, for example ``test``, ``deprecated``, or ``versions``.
                Default ``test``.
            pattern: Optional subject pattern, for example ``test-*``.
            keep_versions: Recent versions to retain when pruning, for example ``3``. Default 3.
            check_consumers: When true, detect active consumers before cleanup. Default true.
            force: When true, proceed even if consumers are detected. Default false.
        """
        return await handle_bulk_operations_tool(
            bulk_wizard,
            "bulk_schema_cleanup",
            {
                "cleanup_type": cleanup_type,
                "pattern": pattern,
                "keep_versions": keep_versions,
                "check_consumers": check_consumers,
                "force": force,
            },
        )

    @mcp.tool()
    async def bulk_schema_migration(
        source_context: Optional[str] = None,
        target_context: Optional[str] = None,
        source_registry: Optional[str] = None,
        target_registry: Optional[str] = None,
        schema_pattern: Optional[str] = None,
        preserve_ids: bool = True,
        dry_run: bool = True,
    ):
        """
        Migrate many schemas between contexts or registries by pattern and return the batch
        result.

        Use this for patterned multi-subject moves. Use ``migrate_schema`` for one subject, or
        ``migrate_context`` for a whole context. Prefer ``dry_run=true`` first. May write to the
        target; admin edition.

        Args:
            source_context: Source context name, for example ``staging``.
            target_context: Target context name, for example ``production``.
            source_registry: Source registry name, for example ``development``.
            target_registry: Target registry name, for example ``production``.
            schema_pattern: Optional subject pattern, for example ``user-*``.
            preserve_ids: Attempt to preserve schema ids. Default true.
            dry_run: When true, report actions without writing. Default true.
        """
        return await handle_bulk_operations_tool(
            bulk_wizard,
            "bulk_schema_migration",
            {
                "source_context": source_context,
                "target_context": target_context,
                "source_registry": source_registry,
                "target_registry": target_registry,
                "schema_pattern": schema_pattern,
                "preserve_ids": preserve_ids,
                "dry_run": dry_run,
            },
        )

    @mcp.tool()
    async def bulk_configuration_update(
        config_type: str = "security",
        target_type: str = "schemas",
        pattern: Optional[str] = None,
        settings: Optional[dict] = None,
        dry_run: bool = True,
    ):
        """
        Update configuration across many schemas or contexts and return the batch result.

        Use this for patterned config changes. Use ``update_global_config`` or
        ``update_subject_config`` for a single target, and prefer ``dry_run=true`` first. May
        mutate configuration; admin edition.

        Args:
            config_type: Configuration category, for example ``security`` or ``retention``.
                Default ``security``.
            target_type: Target kind, for example ``schemas`` or ``contexts``. Default ``schemas``.
            pattern: Optional name pattern, for example ``payments-*``.
            settings: Settings object to apply, for example ``{"compatibility": "BACKWARD"}``.
            dry_run: When true, report actions without writing. Default true.
        """
        return await handle_bulk_operations_tool(
            bulk_wizard,
            "bulk_configuration_update",
            {
                "config_type": config_type,
                "target_type": target_type,
                "pattern": pattern,
                "settings": settings,
                "dry_run": dry_run,
            },
        )

    logger.info("✅ Bulk Operations Wizard registered with MCP server")

except Exception as e:
    logger.error(f"❌ Error initializing Bulk Operations Wizard: {public_error_message(e)}")
    logger.info("📝 Bulk Operations Wizard not available")


# ===== STATISTICS TOOLS =====

# Basic count tools are kept in SLIM_MODE


@mcp.tool()
def count_contexts(registry: Optional[str] = None):
    """
    Return the number of schema contexts in a registry.

    Use this for a quick count. Use ``list_contexts`` to get the names, or
    ``get_registry_insights`` for a broader diagnostic. Read-only.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return count_contexts_tool(registry_manager, REGISTRY_MODE, registry)


@mcp.tool(task=True)
async def count_schemas(context: Optional[str] = None, registry: Optional[str] = None, progress: Progress = Progress()):
    """
    Return the number of schemas in a context or across a registry.

    Use this for a quick count. Use ``list_subjects`` for names, or ``get_registry_statistics``
    / ``get_registry_insights`` for richer metrics. Read-only; may run as a long task.

    Args:
        context: Schema context name, for example ``production``. Omit to count the whole
            registry.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    # Use background task version for better performance when counting across multiple contexts
    if not SLIM_MODE and context is None:
        # Multiple contexts - use optimized async version with background tasks
        return await count_schemas_task_queue_tool(
            registry_manager, REGISTRY_MODE, context, registry, progress=progress
        )
    else:
        # Single context or SLIM_MODE - use direct version
        return count_schemas_tool(registry_manager, REGISTRY_MODE, context, registry)


@mcp.tool()
def count_schema_versions(subject: str, context: Optional[str] = None, registry: Optional[str] = None):
    """
    Return how many versions exist for one subject.

    Use this for a quick count. Use ``get_schema_versions`` to list the version numbers.
    Read-only.

    Args:
        subject: Schema Registry subject name, for example ``user-value``.
        context: Schema context name, for example ``production``. Omit for the default context.
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
    """
    return count_schema_versions_tool(subject, registry_manager, REGISTRY_MODE, context, registry)


# Heavy statistics tool (Hidden in SLIM_MODE)


@mcp.tool(task=True)
async def get_registry_statistics(
    registry: Optional[str] = None, include_context_details: bool = True, progress: Progress = Progress()
):
    """
    Return aggregate registry statistics such as subject and schema counts.

    Use this for high-level totals. Use ``get_registry_insights`` for version sprawl,
    compatibility overrides, and dangling references, or the ``count_*`` tools for a single
    number. Read-only; may run as a long task.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        include_context_details: When true, include per-context breakdowns. Default false.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    # Always use background task version for better performance due to complexity
    return await get_registry_statistics_task_queue_tool(
        registry_manager, REGISTRY_MODE, registry, include_context_details, progress=progress
    )


@mcp.tool(task=True)
async def get_registry_insights(
    registry: Optional[str] = None,
    context: Optional[str] = None,
    top_n: int = 10,
    version_sprawl_threshold: int = 20,
    progress: Progress = Progress(),
):
    """
    Report version spread, schema types, compatibility overrides, and dangling references for
    a registry.

    Use this for diagnostics. Use ``get_registry_statistics`` for simple totals, or
    ``count_schemas`` / ``count_contexts`` for a single number. Point-in-time snapshot;
    usage and consumer history are not included. Read-only; may run as a long task.

    Args:
        registry: Registry name from ``list_registries``, for example ``development``.
            Omit to use the default registry.
        context: Optional context filter, for example ``production``.
        top_n: How many top subjects to include in sprawl samples, for example ``10``.
        version_sprawl_threshold: Version count that flags sprawl, for example ``20``.
        progress: MCP progress reporter. Provided by the server for long-running tasks.
    """
    return await get_registry_insights_tool(
        registry_manager,
        REGISTRY_MODE,
        registry=registry,
        context=context,
        top_n=top_n,
        version_sprawl_threshold=version_sprawl_threshold,
        progress=progress,
    )


# ===== ELICITATION MANAGEMENT TOOLS (Hidden in SLIM_MODE) =====


@mcp.tool()
def list_elicitation_requests():
    """
    List pending elicitation requests waiting for user input.

    Use this while an interactive tool is paused. Use ``get_elicitation_request`` for one
    request's details. Read-only regarding Schema Registry; inspects local elicitation state.
    """
    try:
        requests = elicitation_manager.list_pending_requests()
        return {
            "pending_requests": [req.to_dict() for req in requests],
            "total_pending": len(requests),
            "elicitation_supported": is_elicitation_supported(),
            "mcp_protocol_version": current_protocol_version(),
        }
    except Exception as e:
        return create_error_response(
            f"Failed to list elicitation requests: {public_error_message(e)}",
            error_code="ELICITATION_LIST_FAILED",
            registry_mode=REGISTRY_MODE,
        )


@mcp.tool()
def get_elicitation_request(request_id: str):
    """
    Return details for one pending elicitation request.

    Use this after ``list_elicitation_requests``. Use ``submit_elicitation_response`` to
    answer, or ``cancel_elicitation_request`` to drop it.

    Args:
        request_id: Elicitation request id, for example ``elicit-123``.
    """
    try:
        request = elicitation_manager.get_request(request_id)
        if not request:
            return create_error_response(
                f"Elicitation request '{request_id}' not found",
                error_code="ELICITATION_REQUEST_NOT_FOUND",
                registry_mode=REGISTRY_MODE,
            )

        response = elicitation_manager.get_response(request_id)

        return {
            "request": request.to_dict(),
            "response": response.to_dict() if response else None,
            "status": ("completed" if response else ("expired" if request.is_expired() else "pending")),
            "mcp_protocol_version": current_protocol_version(),
        }
    except Exception as e:
        return create_error_response(
            f"Failed to get elicitation request: {public_error_message(e)}",
            error_code="ELICITATION_GET_FAILED",
            registry_mode=REGISTRY_MODE,
        )


@mcp.tool()
@structured_output("cancel_elicitation_request", fallback_on_error=True)
def cancel_elicitation_request(request_id: str):
    """
    Cancel one pending elicitation request and return the cancellation result.

    Use this to abort an interactive prompt. Use ``submit_elicitation_response`` when the user
    answered instead.

    Args:
        request_id: Elicitation request id, for example ``elicit-123``.
    """
    try:
        cancelled = elicitation_manager.cancel_request(request_id)
        if cancelled:
            return create_success_response(
                f"Elicitation request '{request_id}' cancelled successfully",
                data={"request_id": request_id, "cancelled": True},
                registry_mode=REGISTRY_MODE,
            )
        else:
            return create_error_response(
                f"Elicitation request '{request_id}' not found or already completed",
                error_code="ELICITATION_REQUEST_NOT_FOUND",
                registry_mode=REGISTRY_MODE,
            )
    except Exception as e:
        return create_error_response(
            f"Failed to cancel elicitation request: {public_error_message(e)}",
            error_code="ELICITATION_CANCEL_FAILED",
            registry_mode=REGISTRY_MODE,
        )


@mcp.tool()
@structured_output("get_elicitation_status", fallback_on_error=True)
def get_elicitation_status():
    """
    Return whether the elicitation subsystem is active and how many requests are pending.

    Use this for a quick status check. Use ``list_elicitation_requests`` for the request list.
    """
    try:
        pending_requests = elicitation_manager.list_pending_requests()
        return {
            "elicitation_supported": is_elicitation_supported(),
            "total_pending_requests": len(pending_requests),
            "request_details": [
                {
                    "id": req.id,
                    "title": req.title,
                    "type": req.type.value,
                    "priority": req.priority.value,
                    "created_at": req.created_at.isoformat(),
                    "expires_at": (req.expires_at.isoformat() if req.expires_at else None),
                    "expired": req.is_expired(),
                }
                for req in pending_requests
            ],
            "mcp_protocol_version": current_protocol_version(),
            "registry_mode": REGISTRY_MODE,
        }
    except Exception as e:
        return create_error_response(
            f"Failed to get elicitation status: {public_error_message(e)}",
            error_code="ELICITATION_STATUS_FAILED",
            registry_mode=REGISTRY_MODE,
        )


# ===== MULTI-STEP WORKFLOW TOOLS (Hidden in SLIM_MODE) =====


@mcp.tool()
async def submit_elicitation_response(
    request_id: str,
    response_data: dict,
    complete: bool = True,
):
    """
    Submit a user's answer to a pending elicitation request and optionally mark it complete.

    Use this after ``get_elicitation_request``. Use ``cancel_elicitation_request`` to abort
    instead.

    Args:
        request_id: Elicitation request id, for example ``elicit-123``.
        response_data: Response payload object matching the elicited fields.
        complete: When true, mark the request finished. Default true.
    """
    from elicitation import ElicitationResponse

    try:
        # Create response object
        response = ElicitationResponse(request_id=request_id, values=response_data, complete=complete)

        # Check if multi-step manager is available and handle workflow responses
        if "multi_step_manager" in globals() and multi_step_manager:
            workflow_result = await handle_workflow_elicitation_response(
                elicitation_manager, multi_step_manager, response
            )

            if workflow_result:
                if workflow_result.get("workflow_completed"):
                    # Workflow completed - return execution plan
                    execution_plan = workflow_result.get("execution_plan", {})
                    return {
                        "status": "workflow_completed",
                        "message": "Workflow completed successfully",
                        "execution_plan": execution_plan,
                        "next_action": "Execute the generated plan using appropriate tools",
                        "mcp_protocol_version": current_protocol_version(),
                    }
                elif workflow_result.get("workflow_continuing"):
                    # More steps needed
                    return {
                        "status": "workflow_continuing",
                        "message": f"Proceeding to: {workflow_result.get('next_step')}",
                        "request_id": workflow_result.get("request_id"),
                        "mcp_protocol_version": current_protocol_version(),
                    }
                else:
                    # Error in workflow
                    return create_error_response(
                        workflow_result.get("error", "Unknown workflow error"),
                        error_code="WORKFLOW_ERROR",
                        registry_mode=REGISTRY_MODE,
                    )

        # Original elicitation handling (non-workflow)
        success = await elicitation_manager.submit_response(response)

        if success:
            result = elicitation_manager.get_response(request_id)
            if result:
                return {
                    "status": "success",
                    "message": "Response submitted successfully",
                    "values": result.values,
                    "mcp_protocol_version": current_protocol_version(),
                }

        return create_error_response(
            "Failed to submit response", error_code="ELICITATION_RESPONSE_FAILED", registry_mode=REGISTRY_MODE
        )

    except Exception as e:
        logger.error(f"Error submitting elicitation response: {e}")
        return create_error_response(str(e), error_code="ELICITATION_RESPONSE_ERROR", registry_mode=REGISTRY_MODE)


@mcp.tool()
def list_available_workflows():
    """
    List multi-step workflow definitions available for guided Schema Registry operations.

    Use this to discover workflow ids before ``get_workflow_status`` or guided_* starters.
    Read-only; does not start a workflow.
    """
    try:
        if "multi_step_manager" not in globals() or not multi_step_manager:
            return create_error_response(
                "Multi-step workflows are not available",
                error_code="WORKFLOWS_NOT_AVAILABLE",
                registry_mode=REGISTRY_MODE,
            )

        from workflow_definitions import get_all_workflows

        workflows = get_all_workflows()
        workflow_list = []

        for workflow in workflows:
            workflow_list.append(
                {
                    "id": workflow.id,
                    "name": workflow.name,
                    "description": workflow.description,
                    "steps": len(workflow.steps),
                    "difficulty": workflow.metadata.get("difficulty", "intermediate"),
                    "estimated_duration": workflow.metadata.get("estimated_duration", "5-10 minutes"),
                    "requires_admin": workflow.metadata.get("requires_admin", False),
                }
            )

        return {
            "workflows": workflow_list,
            "total": len(workflow_list),
            "message": "Use 'start_workflow' tool to begin any workflow",
            "mcp_protocol_version": current_protocol_version(),
        }

    except Exception as e:
        logger.error(f"Error listing available workflows: {e}")
        return create_error_response(str(e), error_code="WORKFLOWS_LIST_ERROR", registry_mode=REGISTRY_MODE)


@mcp.tool()
def get_workflow_status(workflow_id: Optional[str] = None):
    """
    Return status for active multi-step workflows, optionally filtered by workflow id.

    Use this after starting a guided workflow. Use ``list_available_workflows`` to see
    definitions.

    Args:
        workflow_id: Optional workflow id, for example ``schema-evolution``.
    """
    try:
        if "multi_step_manager" not in globals() or not multi_step_manager:
            return create_error_response(
                "Multi-step workflows are not available",
                error_code="WORKFLOWS_NOT_AVAILABLE",
                registry_mode=REGISTRY_MODE,
            )

        active_workflows = multi_step_manager.get_active_workflows()

        if workflow_id:
            # Return status for specific workflow
            workflow_info = next((wf for wf in active_workflows if wf.get("instance_id") == workflow_id), None)
            if workflow_info:
                return {
                    "workflow_id": workflow_id,
                    "status": workflow_info,
                    "mcp_protocol_version": current_protocol_version(),
                }
            else:
                return create_error_response(
                    f"Workflow '{workflow_id}' not found or not active",
                    error_code="WORKFLOW_NOT_FOUND",
                    registry_mode=REGISTRY_MODE,
                )

        # Return all active workflows
        return {
            "active_workflows": active_workflows,
            "total_active": len(active_workflows),
            "mcp_protocol_version": current_protocol_version(),
        }

    except Exception as e:
        logger.error(f"Error getting workflow status: {e}")
        return create_error_response(str(e), error_code="WORKFLOW_STATUS_ERROR", registry_mode=REGISTRY_MODE)

    # Guided workflow tools are now registered in workflow_mcp_integration.py
    # to avoid duplicate registrations


# ===== TASK MANAGEMENT TOOLS REMOVED =====
# These tools have been removed as FastMCP handles task status via Docket.
# Use FastMCP's built-in task tracking instead.


# ===== MCP COMPLIANCE AND UTILITY TOOLS =====


@structured_output("get_mcp_compliance_status_tool", fallback_on_error=True)
def _internal_get_mcp_compliance_status():
    """Internal function to get MCP compliance status with structured output validation.

    This function can be called directly for testing purposes.
    """
    try:
        # FastMCP 4 / MCP SDK 2 negotiate the protocol per connection.
        config_details = {
            "edition": edition_name(EDITION),
            "edition_source": EDITION_RESOLUTION.source,
            "protocol_version": current_protocol_version(),
            "supported_versions": list(KNOWN_PROTOCOL_VERSIONS),
            "protocol_negotiation": "sdk-managed",
            "jsonrpc_batching_disabled": True,
            "compliance_status": "COMPLIANT",
            "last_verified": datetime.now(timezone.utc).isoformat(),
            "server_info": {
                "name": "Kafka Schema Registry Unified MCP Server",
                "version": __version__,
                "architecture": "modular",
                "registry_mode": REGISTRY_MODE,
                "edition": edition_name(EDITION),
                "structured_output_implementation": "100% Complete - All tools",
                "elicitation_capability": ("Enabled - MRTR (InputRequiredResult / ctx.elicit)"),
                "ping_support": "Enabled - MCP ping/pong protocol",
            },
            "protocol_negotiation_details": {
                "managed_by": "FastMCP 4 / MCP SDK 2",
                "supported_versions": list(KNOWN_PROTOCOL_VERSIONS),
                "server_discover": True,
                "legacy_initialize": True,
            },
            "batching_configuration": {
                "jsonrpc_batching": "DISABLED",
                "application_level_batching": (
                    "ENABLED - clear_context_batch, clear_multiple_contexts_batch"
                    if not SLIM_MODE
                    else "DISABLED in SLIM_MODE"
                ),
                "performance_strategy": "Individual requests with parallel processing",
                "fastmcp_config": {
                    "allow_batch_requests": False,
                    "batch_support": False,
                    "jsonrpc_batching_disabled": True,
                },
            },
            "structured_output": {
                "implementation_status": "100% Complete",
                "total_tools": len(tools_for(EDITION)),
                "tools_with_structured_output": "All tools",
                "completion_percentage": 100.0,
                "mcp_protocol_version": current_protocol_version(),
                "validation_framework": "JSON Schema with fallback support",
                "features": [
                    "Type-safe responses for all tools",
                    "Runtime validation with graceful fallback",
                    "Standardized error codes and structures",
                    "Comprehensive metadata in all responses",
                    "Zero breaking changes - backward compatible",
                ],
            },
            "elicitation_capability": {
                "implementation_status": "Complete - MRTR",
                "interactive_tools": [
                    "register_schema_interactive",
                    "migrate_schema_interactive",
                    "migrate_context_interactive",
                    "check_compatibility_interactive",
                    "create_context_interactive",
                    "export_global_interactive",
                ],
                "elicitation_types": ["text", "choice", "confirmation", "form", "multi_field"],
                "features": [
                    "InputRequiredResult on modern connections",
                    "ctx.elicit() on legacy connections",
                    "Signed request state for resumption",
                    "Multi-round conversation support",
                    "Graceful decline and cancellation",
                ],
                "management_tools": [],
            },
            "ping_support": {
                "implementation_status": "Complete - MCP ping/pong protocol",
                "ping_tool": "ping",
                "response_format": "pong",
                "features": [
                    "Standard MCP ping/pong protocol support",
                    "Server health verification",
                    "MCP proxy compatibility",
                    "Detailed server status in ping response",
                    "Protocol version information",
                    "Timestamp for monitoring",
                    "SLIM_MODE status included",
                ],
            },
            "migration_info": {
                "breaking_change": True,
                "migration_required": "Clients using JSON-RPC batching must be updated",
                "header_requirement": "All MCP requests must include MCP-Protocol-Version header",
                "alternative_solutions": [
                    (
                        "Use application-level batch operations (clear_context_batch, etc.)"
                        if not SLIM_MODE
                        else "Use SLIM_MODE=true to reduce tool overhead"
                    ),
                    "Implement client-side request queuing",
                    "Use parallel individual requests for performance",
                    "Ensure all MCP clients send MCP-Protocol-Version header",
                    (
                        "Use interactive tools for guided workflows"
                        if not SLIM_MODE
                        else "Enable full mode for interactive tools"
                    ),
                    "Use ping tool for server health checking",
                ],
                "performance_impact": "Minimal - parallel processing maintains efficiency",
            },
            "supported_operations": {
                "individual_requests": "All MCP tools support individual requests",
                "application_batch_operations": (
                    [
                        "clear_context_batch",
                        "clear_multiple_contexts_batch",
                    ]
                    if not SLIM_MODE
                    else []
                ),
                "async_task_queue": (
                    "Long-running operations use task queue pattern" if not SLIM_MODE else "Limited in SLIM_MODE"
                ),
                "structured_output": "All tools have validated structured responses",
                "interactive_workflows": (
                    "Elicitation-enabled tools for guided user experiences"
                    if not SLIM_MODE
                    else "Disabled in SLIM_MODE"
                ),
                "ping_support": "Standard MCP ping/pong protocol for health checking",
            },
            "compliance_verification": {
                "fastmcp_version": "4.1+",
                "mcp_specification": "2026-07-28",
                "validation_date": datetime.now(timezone.utc).isoformat(),
                "compliance_notes": [
                    "Protocol version negotiated per connection by FastMCP 4 / MCP SDK 2",
                    "Legacy initialize handshake and modern server/discover are both served",
                    "JSON-RPC batching explicitly disabled in FastMCP configuration",
                    (
                        "Application-level batching uses individual requests"
                        if not SLIM_MODE
                        else "Batch operations disabled in SLIM_MODE"
                    ),
                    "All operations maintain backward compatibility except JSON-RPC batching",
                    (
                        "Performance optimized through parallel processing and task queuing"
                        if not SLIM_MODE
                        else "Simplified operations in SLIM_MODE"
                    ),
                    "Structured tool output implemented for all tools (100% complete)",
                    "Type-safe responses with JSON Schema validation",
                    "Graceful fallback on validation failures",
                    (
                        "Elicitation capability implemented per MCP 2026-07-28 specification"
                        if not SLIM_MODE
                        else "Elicitation disabled in SLIM_MODE"
                    ),
                    (
                        "Interactive workflow support with fallback mechanisms"
                        if not SLIM_MODE
                        else "Workflows disabled in SLIM_MODE"
                    ),
                    (
                        "Real MCP protocol integration for elicitation with fallback to mock"
                        if not SLIM_MODE
                        else "N/A in SLIM_MODE"
                    ),
                    "MCP ping/pong protocol implemented for server health checking",
                    f"SLIM_MODE: {'ENABLED - Reduced tool exposure (~9 tools)' if SLIM_MODE else 'DISABLED - Full feature set (70+ tools)'}",
                ],
            },
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return config_details

    except Exception as e:
        return create_error_response(
            f"Failed to get compliance status: {public_error_message(e)}",
            error_code="COMPLIANCE_STATUS_FAILED",
            registry_mode=REGISTRY_MODE,
        )


def get_mcp_compliance_status():
    """Get MCP 2026-07-28 specification compliance status and configuration details.

    Returns information about JSON-RPC batching status, protocol version, header validation, and migration guidance.
    """
    return _internal_get_mcp_compliance_status()


@mcp.tool()
def get_mcp_compliance_status_tool():
    """
    Return MCP protocol compliance status, negotiated version, and configuration details.

    Use this when debugging client compatibility. Prefer domain tools such as
    ``list_registries`` for Schema Registry work. Read-only; does not call Schema Registry.
    """
    return _internal_get_mcp_compliance_status()


# Default registry management tools (Hidden in SLIM_MODE for multi-registry)
if not SLIM_MODE or REGISTRY_MODE == "single":

    @structured_output("set_default_registry", fallback_on_error=True)
    def set_default_registry_tool(registry_name: str):
        """Set the default registry with structured output validation."""
        try:
            if REGISTRY_MODE == "single":
                return create_error_response(
                    "Default registry setting not available in single-registry mode",
                    details={
                        "current_registry": (
                            registry_manager.get_default_registry()
                            if hasattr(registry_manager, "get_default_registry")
                            else "default"
                        )
                    },
                    error_code="SINGLE_REGISTRY_MODE_LIMITATION",
                    registry_mode="single",
                )

            if registry_manager.set_default_registry(registry_name):
                return create_success_response(
                    f"Default registry set to '{registry_name}'",
                    data={
                        "default_registry": registry_name,
                        "previous_default": (
                            registry_manager.get_previous_default()
                            if hasattr(registry_manager, "get_previous_default")
                            else None
                        ),
                    },
                    registry_mode="multi",
                )
            else:
                return create_error_response(
                    f"Registry '{registry_name}' not found",
                    error_code="REGISTRY_NOT_FOUND",
                    registry_mode="multi",
                )
        except Exception as e:
            return create_error_response(
                str(e),
                error_code="SET_DEFAULT_REGISTRY_FAILED",
                registry_mode=REGISTRY_MODE,
            )

    @mcp.tool()
    def set_default_registry(registry_name: str):
        """
        Set the default registry name used when tool calls omit ``registry``.

        Use this in multi-registry mode to change the implicit target. Use ``get_default_registry``
        to inspect the current default.

        Args:
            registry_name: Registry name from ``list_registries``, for example ``production``.
        """
        return set_default_registry_tool(registry_name)


@structured_output("get_default_registry", fallback_on_error=True)
def get_default_registry_tool():
    """Get the current default registry with structured output validation."""
    try:
        if REGISTRY_MODE == "single":
            default = (
                registry_manager.get_default_registry()
                if hasattr(registry_manager, "get_default_registry")
                else "default"
            )
            return {
                "default_registry": default,
                "registry_mode": "single",
                "info": (registry_manager.get_registry_info(default) if default else None),
                "mcp_protocol_version": current_protocol_version(),
            }
        else:
            default = registry_manager.get_default_registry()
            if default:
                return {
                    "default_registry": default,
                    "registry_mode": "multi",
                    "info": registry_manager.get_registry_info(default),
                    "available_registries": registry_manager.list_registries(),
                    "mcp_protocol_version": current_protocol_version(),
                }
            else:
                return create_error_response(
                    "No default registry configured",
                    error_code="NO_DEFAULT_REGISTRY",
                    registry_mode="multi",
                )
    except Exception as e:
        return create_error_response(
            str(e),
            error_code="GET_DEFAULT_REGISTRY_FAILED",
            registry_mode=REGISTRY_MODE,
        )


@mcp.tool()
def get_default_registry():
    """
    Return the current default registry name used when tool calls omit ``registry``.

    Use this before multi-registry operations. Use ``list_registries`` to see all configured
    names. Read-only.
    """
    return get_default_registry_tool()


@structured_output("check_viewonly_mode", fallback_on_error=True)
def check_viewonly_mode_tool(registry: Optional[str] = None):
    """Check if a registry is in viewonly mode with structured output validation."""
    try:
        result = _check_viewonly_mode(registry_manager, registry)

        # If the original function returns an error dict, pass it through
        if isinstance(result, dict) and "error" in result:
            # Add structured output metadata to error response
            result["registry_mode"] = REGISTRY_MODE
            result["mcp_protocol_version"] = current_protocol_version()
            return result

        # If it returns a boolean or other simple result, structure it
        if isinstance(result, bool):
            return {
                "viewonly": result,
                "registry": registry or "default",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            }

        # If it's already a dict (successful response), add metadata
        if isinstance(result, dict):
            result["registry_mode"] = REGISTRY_MODE
            result["mcp_protocol_version"] = current_protocol_version()
            return result

        # Default case
        return {
            "viewonly": False,
            "registry": registry or "default",
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

    except Exception as e:
        return create_error_response(str(e), error_code="VIEWONLY_MODE_CHECK_FAILED", registry_mode=REGISTRY_MODE)


# OAuth info tools (Hidden in SLIM_MODE)


@structured_output("get_oauth_scopes_info_tool", fallback_on_error=True)
def get_oauth_scopes_info_tool_wrapper():
    """Get information about OAuth scopes and permissions with structured output validation."""
    try:
        result = get_oauth_scopes_info()

        # Ensure the result is structured properly
        if isinstance(result, dict):
            # Add structured output metadata
            result["registry_mode"] = REGISTRY_MODE
            result["mcp_protocol_version"] = current_protocol_version()
            return result
        else:
            # If result is not a dict, structure it
            return {
                "oauth_scopes": result,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            }

    except Exception as e:
        return create_error_response(str(e), error_code="OAUTH_SCOPES_INFO_FAILED", registry_mode=REGISTRY_MODE)


@mcp.tool()
def get_oauth_scopes_info_tool():
    """
    Return OAuth scope names and which tools each scope unlocks.

    Use this when configuring authenticated clients. Prefer ``test_oauth_discovery_endpoints``
    to validate discovery URLs. Read-only; does not call Schema Registry.
    """
    return get_oauth_scopes_info_tool_wrapper()


@mcp.tool()
def test_oauth_discovery_endpoints(server_url: str = "http://localhost:8000"):
    """
    Validate OAuth discovery URLs (authorization server, protected resource, JWKS) for MCP
    client compatibility.

    Use this when enabling auth. Use ``get_oauth_scopes_info`` for scope documentation.
    Read-only against the MCP server's discovery endpoints.

    Args:
        server_url: Base URL of the MCP server, for example ``https://mcp.example.com``.
    """
    import json

    import requests

    results: Dict[str, Any] = {
        "test_time": datetime.now(timezone.utc).isoformat(),
        "server_url": redact_url_userinfo(server_url),
        "oauth_enabled": os.getenv("ENABLE_AUTH", "false").lower() == "true",
        "mcp_protocol_version": current_protocol_version(),
        "endpoints": {},
    }

    # Discovery endpoints to test
    endpoints = {
        "oauth_authorization_server": "/.well-known/oauth-authorization-server",
        "oauth_protected_resource": "/.well-known/oauth-protected-resource",
        "jwks": "/.well-known/jwks.json",
    }

    for endpoint_name, endpoint_path in endpoints.items():
        endpoint_url = f"{server_url.rstrip('/')}{endpoint_path}"

        try:
            response = requests.get(endpoint_url, timeout=10)

            endpoint_result = {
                "url": redact_url_userinfo(endpoint_url),
                "status_code": response.status_code,
                "success": response.status_code in [200, 404],  # 404 is OK if OAuth disabled
                "headers": {
                    key: value
                    for key, value in response.headers.items()
                    if key.lower() not in {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}
                },
                "response_time_ms": response.elapsed.total_seconds() * 1000,
            }

            # Check for MCP-Protocol-Version header in response
            if "MCP-Protocol-Version" in response.headers:
                endpoint_result["mcp_protocol_version_header"] = response.headers["MCP-Protocol-Version"]
            else:
                endpoint_result["mcp_protocol_version_header"] = "Missing"

            # Try to parse JSON response
            try:
                response_data = response.json()
                endpoint_result["data"] = response_data

                # Validate expected fields based on endpoint
                if endpoint_name == "oauth_authorization_server" and response.status_code == 200:
                    required_fields = [
                        "issuer",
                        "scopes_supported",
                        "mcp_server_version",
                    ]
                    missing_fields = [f for f in required_fields if f not in response_data]
                    if missing_fields:
                        endpoint_result["warnings"] = f"Missing recommended fields: {missing_fields}"

                    # Check MCP-specific extensions
                    if "mcp_endpoints" not in response_data:
                        warnings = endpoint_result.get("warnings", "")
                        if isinstance(warnings, str):
                            endpoint_result["warnings"] = warnings + " Missing MCP endpoints"
                        else:
                            endpoint_result["warnings"] = "Missing MCP endpoints"

                elif endpoint_name == "oauth_protected_resource" and response.status_code == 200:
                    required_fields = [
                        "resource",
                        "authorization_servers",
                        "scopes_supported",
                    ]
                    missing_fields = [f for f in required_fields if f not in response_data]
                    if missing_fields:
                        endpoint_result["warnings"] = f"Missing required fields: {missing_fields}"

                    # Check MCP-specific fields
                    if "mcp_server_info" not in response_data:
                        warnings = endpoint_result.get("warnings", "")
                        if isinstance(warnings, str):
                            endpoint_result["warnings"] = warnings + " Missing MCP server info"
                        else:
                            endpoint_result["warnings"] = "Missing MCP server info"

                elif endpoint_name == "jwks" and response.status_code == 200:
                    if "keys" not in response_data:
                        endpoint_result["warnings"] = "Missing 'keys' field in JWKS response"

            except json.JSONDecodeError:
                endpoint_result["data"] = response.text[:500]  # First 500 chars if not JSON
                endpoint_result["warnings"] = "Response is not valid JSON"

            # Additional validations
            if response.status_code == 404 and not results["oauth_enabled"]:
                endpoint_result["note"] = "404 expected when OAuth is disabled"
            elif response.status_code == 200 and not results["oauth_enabled"]:
                endpoint_result["warnings"] = "Endpoint returns 200 but OAuth appears disabled"
            elif response.status_code != 200 and results["oauth_enabled"]:
                endpoint_result["warnings"] = f"Expected 200 status when OAuth enabled, got {response.status_code}"

        except requests.exceptions.RequestException as e:
            endpoint_result = {
                "url": redact_url_userinfo(endpoint_url),
                "success": False,
                "error": public_error_message(e),
                "note": "Could not connect to endpoint",
            }

        results["endpoints"][endpoint_name] = endpoint_result

    # Overall assessment
    successful_endpoints = sum(1 for ep in results["endpoints"].values() if ep.get("success", False))
    total_endpoints = len(endpoints)

    results["summary"] = {
        "successful_endpoints": successful_endpoints,
        "total_endpoints": total_endpoints,
        "success_rate": f"{(successful_endpoints/total_endpoints)*100:.1f}%",
        "oauth_discovery_ready": successful_endpoints == total_endpoints and results["oauth_enabled"],
        "mcp_header_validation": "Enabled",
        "recommendations": [],
    }

    # Add recommendations
    if not results["oauth_enabled"]:
        results["summary"]["recommendations"].append(
            "Enable OAuth with ENABLE_AUTH=true to test full discovery functionality"
        )

    for endpoint_name, endpoint_result in results["endpoints"].items():
        if endpoint_result.get("warnings"):
            results["summary"]["recommendations"].append(f"{endpoint_name}: {endpoint_result['warnings']}")

    if results["oauth_enabled"] and successful_endpoints == total_endpoints:
        results["summary"]["recommendations"].append(
            "✅ All OAuth discovery endpoints working correctly - MCP clients should have no issues"
        )

    # Check MCP-Protocol-Version header presence
    headers_present = sum(
        1 for ep in results["endpoints"].values() if ep.get("mcp_protocol_version_header") == current_protocol_version()
    )
    if headers_present == total_endpoints:
        results["summary"]["recommendations"].append(
            f"✅ MCP-Protocol-Version header correctly added to all responses ({current_protocol_version()})"
        )
    else:
        results["summary"]["recommendations"].append("⚠️ MCP-Protocol-Version header missing from some responses")

    return results


# Note: get_operation_info_tool removed in v2.2.0+
# FastMCP tool definitions (with task=True) automatically expose background task capability
# Clients can see task support directly in tool metadata via MCP protocol


# ===== RESOURCES =====


# Global registry resources
def resource_not_found(fn):
    """Raise JSON-RPC -32602 when a resource payload reports a missing object."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        payload = fn(*args, **kwargs)
        if isinstance(payload, str):
            try:
                data = json.loads(payload)
            except ValueError:
                return payload
            code = str(data.get("error_code", ""))
            if "NOT_FOUND" in code:
                raise MCPError(
                    code=INVALID_PARAMS,
                    message=data.get("error") or f"Resource not found ({code})",
                )
        return payload

    return wrapper


@mcp.resource("registry://names")
@resource_not_found
def registry_names_resource():
    """Get list of all configured registry names."""
    import json

    try:
        # Get all registry names
        registry_names = registry_manager.list_registries()

        result = {
            "registry_names": registry_names,
            "total_registries": len(registry_names),
            "registry_mode": REGISTRY_MODE,
            "resource_info": {
                "resource_uri": "registry://names",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
                "replaces_tool": "list_registries",
                "migration_hint": "This resource replaces the list_registries tool for better performance",
                "related_resources": [
                    "registry://info - Get detailed registry information",
                    "registry://status - Test registry connections",
                    "registry://{name}/subjects - List subjects for specific registry",
                ],
            },
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get registry names: {public_error_message(e)}",
            "resource_info": {
                "resource_uri": "registry://names",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://info")
@resource_not_found
def registry_info_resource():
    """Get detailed server configuration and capabilities."""
    import json

    try:
        # Get info for all registries
        all_registries = {}
        for name in registry_manager.list_registries():
            try:
                registry_info = get_registry_info_tool(registry_manager, REGISTRY_MODE, name)
                all_registries[name] = registry_info
            except Exception as e:
                all_registries[name] = {"error": public_error_message(e)}

        result = {
            "registries": all_registries,
            "server_info": {
                "name": "Kafka Schema Registry Unified MCP Server",
                "version": __version__,
                "registry_mode": REGISTRY_MODE,
                "edition": edition_name(EDITION),
                "mcp_protocol_version": current_protocol_version(),
            },
            "resource_info": {
                "resource_uri": "registry://info",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get registry info: {public_error_message(e)}",
            "resource_info": {
                "resource_uri": "registry://info",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://info/{name}")
@resource_not_found
def registry_info_specific_resource(name: str):
    """Get detailed information about a specific registry."""
    import json

    try:
        # Use the existing get_registry_info_tool implementation
        result = get_registry_info_tool(registry_manager, REGISTRY_MODE, name)

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"registry://info/{name}",
            "registry_name": name,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get info for registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"registry://info/{name}",
                "registry_name": name,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://status")
@resource_not_found
def registry_status_resource():
    """Get connection status for all registries."""
    import json

    try:
        # Test all registries
        result = test_all_registries_tool(registry_manager, REGISTRY_MODE)

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": "registry://status",
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get registry status: {public_error_message(e)}",
            "resource_info": {
                "resource_uri": "registry://status",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://status/{name}")
@resource_not_found
def registry_status_specific_resource(name: str):
    """Get connection status for a specific registry."""
    import json

    try:
        # Use the existing test_registry_connection_tool implementation
        result = test_registry_connection_tool(registry_manager, REGISTRY_MODE, name)

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"registry://status/{name}",
            "registry_name": name,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get status for registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"registry://status/{name}",
                "registry_name": name,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://mode")
@resource_not_found
def registry_mode_resource():
    """Get operational mode for all registries."""
    import json

    try:
        # Get mode for all registries
        all_modes = {}
        for name in registry_manager.list_registries():
            try:
                mode_info = get_mode_tool(
                    registry_manager,
                    REGISTRY_MODE,
                    context=None,
                    registry=name if REGISTRY_MODE == "multi" else None,
                    auth=auth,
                    standard_headers=standard_headers,
                    schema_registry_url=SCHEMA_REGISTRY_URL,
                )
                all_modes[name] = mode_info
            except Exception as e:
                all_modes[name] = {"error": public_error_message(e)}

        result = {
            "registries": all_modes,
            "resource_info": {
                "resource_uri": "registry://mode",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get registry modes: {public_error_message(e)}",
            "resource_info": {
                "resource_uri": "registry://mode",
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://mode/{name}")
@resource_not_found
def registry_mode_specific_resource(name: str):
    """Get operational mode for a specific registry."""
    import json

    try:
        # Use the existing get_mode_tool implementation
        result = get_mode_tool(
            registry_manager,
            REGISTRY_MODE,
            context=None,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            standard_headers=standard_headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"registry://mode/{name}",
            "registry_name": name,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get mode for registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"registry://mode/{name}",
                "registry_name": name,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


# Registry-specific resources for read-only operations
@mcp.resource("registry://{name}/subjects")
@resource_not_found
def registry_subjects_resource(name: str, context: Optional[str] = None):
    """Get all subjects for a specific registry, optionally filtered by context."""
    import json

    try:
        # Use the existing list_subjects_tool implementation
        result = list_subjects_tool(
            registry_manager,
            REGISTRY_MODE,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"registry://{name}/subjects",
            "registry_name": name,
            "context": context,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get subjects for registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"registry://{name}/subjects",
                "registry_name": name,
                "context": context,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://{name}/contexts/{context}/subjects")
@resource_not_found
def registry_context_subjects_resource(name: str, context: str):
    """Get all subjects in a named context for a specific registry."""
    import json

    try:
        result = list_subjects_tool(
            registry_manager,
            REGISTRY_MODE,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )
        result["resource_info"] = {
            "resource_uri": f"registry://{name}/contexts/{context}/subjects",
            "registry_name": name,
            "context": context,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps(
            {
                "error": f"Failed to get subjects for registry '{name}' context '{context}': {public_error_message(e)}",
                "resource_info": {
                    "resource_uri": f"registry://{name}/contexts/{context}/subjects",
                    "registry_name": name,
                    "context": context,
                    "registry_mode": REGISTRY_MODE,
                    "mcp_protocol_version": current_protocol_version(),
                },
            },
            indent=2,
        )


@mcp.resource("registry://{name}/contexts")
@resource_not_found
def registry_contexts_resource(name: str):
    """Get all contexts for a specific registry."""
    import json

    try:
        # Use the existing list_contexts_tool implementation
        result = list_contexts_tool(
            registry_manager,
            REGISTRY_MODE,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"registry://{name}/contexts",
            "registry_name": name,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get contexts for registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"registry://{name}/contexts",
                "registry_name": name,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://{name}/config")
@resource_not_found
def registry_config_resource(name: str, context: Optional[str] = None):
    """Get global configuration for a specific registry, optionally filtered by context."""
    import json

    try:
        # Use the existing get_global_config_tool implementation
        result = get_global_config_tool(
            registry_manager,
            REGISTRY_MODE,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            standard_headers=standard_headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"registry://{name}/config",
            "registry_name": name,
            "context": context,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get config for registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"registry://{name}/config",
                "registry_name": name,
                "context": context,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


# Template order matters: FastMCP returns the first registered template that
# matches a URI, so the templates with literal segments (`/ids/`, `/versions`)
# are registered before `schema://{name}/{context}/{subject}`, which would
# otherwise capture them.
@mcp.resource("schema://{name}/{subject}/versions")
@resource_not_found
def schema_versions_default_context_resource(name: str, subject: str):
    """Get all versions of a schema for a specific subject in the default context of a registry."""
    import json

    try:
        # Use the existing get_schema_versions_tool implementation with default context
        result = get_schema_versions_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            context=None,  # Use default context
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"schema://{name}/{subject}/versions",
            "registry_name": name,
            "context": "default",
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": (
                f"Failed to get schema versions for '{subject}' from registry "
                f"'{name}' (default context): {public_error_message(e)}"
            ),
            "resource_info": {
                "resource_uri": f"schema://{name}/{subject}/versions",
                "registry_name": name,
                "context": "default",
                "subject": subject,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("schema://{name}/ids/{schema_id}")
@resource_not_found
def schema_by_id_resource(name: str, schema_id: int):
    """Get a schema by its globally unique id. The body is immutable, so the read carries a long cache hint."""
    import json

    resource_uri = f"schema://{name}/ids/{schema_id}"
    try:
        result = get_schema_by_id_tool(
            int(schema_id),
            registry_manager,
            REGISTRY_MODE,
            name if REGISTRY_MODE == "multi" else None,
            auth,
            headers,
            SCHEMA_REGISTRY_URL,
        )
        result["resource_info"] = {
            "resource_uri": resource_uri,
            "registry_name": name,
            "schema_id": int(schema_id),
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }
        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get schema id {schema_id} from registry '{name}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": resource_uri,
                "registry_name": name,
                "schema_id": schema_id,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


# Schema-specific resources for direct schema content access
@mcp.resource("schema://{name}/{context}/{subject}")
@resource_not_found
def schema_content_resource(name: str, context: str, subject: str, version: str = "latest"):
    """Get schema content for a specific subject in a specific context and registry."""
    import json

    try:
        # Use the existing get_schema_tool implementation
        result = get_schema_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            version=version,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"schema://{name}/{context}/{subject}",
            "registry_name": name,
            "context": context,
            "subject": subject,
            "version": version,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get schema '{subject}' from registry '{name}' context '{context}': {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"schema://{name}/{context}/{subject}",
                "registry_name": name,
                "context": context,
                "subject": subject,
                "version": version,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("schema://{name}/{subject}")
@resource_not_found
def schema_content_default_context_resource(name: str, subject: str, version: str = "latest"):
    """Get schema content for a specific subject in the default context of a registry."""
    import json

    try:
        # Use the existing get_schema_tool implementation with default context
        result = get_schema_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            version=version,
            context=None,  # Use default context
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"schema://{name}/{subject}",
            "registry_name": name,
            "context": "default",
            "subject": subject,
            "version": version,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": f"Failed to get schema '{subject}' from registry '{name}' (default context): {public_error_message(e)}",
            "resource_info": {
                "resource_uri": f"schema://{name}/{subject}",
                "registry_name": name,
                "context": "default",
                "subject": subject,
                "version": version,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("schema://{name}/{context}/{subject}/versions")
@resource_not_found
def schema_versions_resource(name: str, context: str, subject: str):
    """Get all versions of a schema for a specific subject in a specific context and registry."""
    import json

    try:
        # Use the existing get_schema_versions_tool implementation
        result = get_schema_versions_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            headers=headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"schema://{name}/{context}/{subject}/versions",
            "registry_name": name,
            "context": context,
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": (
                f"Failed to get schema versions for '{subject}' from registry "
                f"'{name}' context '{context}': {public_error_message(e)}"
            ),
            "resource_info": {
                "resource_uri": f"schema://{name}/{context}/{subject}/versions",
                "registry_name": name,
                "context": context,
                "subject": subject,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


# ===== SUBJECT RESOURCES =====


@mcp.resource("subject://{name}/{context}/{subject}/config")
@resource_not_found
def subject_config_resource(name: str, context: str, subject: str):
    """Get configuration settings for a specific subject with explicit context."""
    import json

    try:
        # Use the existing get_subject_config_tool implementation
        result = get_subject_config_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            standard_headers=standard_headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"subject://{name}/{context}/{subject}/config",
            "registry_name": name,
            "context": context,
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": (
                f"Failed to get config for subject '{subject}' in context '{context}' "
                f"from registry '{name}': {public_error_message(e)}"
            ),
            "resource_info": {
                "resource_uri": f"subject://{name}/{context}/{subject}/config",
                "registry_name": name,
                "context": context,
                "subject": subject,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("subject://{name}/{subject}/config")
@resource_not_found
def subject_config_default_context_resource(name: str, subject: str):
    """Get configuration settings for a specific subject in the default context."""
    import json

    try:
        # Use the existing get_subject_config_tool implementation with default context
        result = get_subject_config_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            context=None,  # Use default context
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            standard_headers=standard_headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"subject://{name}/{subject}/config",
            "registry_name": name,
            "context": "default",
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": (
                f"Failed to get config for subject '{subject}' from registry "
                f"'{name}' (default context): {public_error_message(e)}"
            ),
            "resource_info": {
                "resource_uri": f"subject://{name}/{subject}/config",
                "registry_name": name,
                "context": "default",
                "subject": subject,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("subject://{name}/{context}/{subject}/mode")
@resource_not_found
def subject_mode_resource(name: str, context: str, subject: str):
    """Get the mode for a specific subject with explicit context."""
    import json

    try:
        # Use the existing get_subject_mode_tool implementation
        result = get_subject_mode_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            context=context,
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            standard_headers=standard_headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"subject://{name}/{context}/{subject}/mode",
            "registry_name": name,
            "context": context,
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": (
                f"Failed to get mode for subject '{subject}' in context '{context}' "
                f"from registry '{name}': {public_error_message(e)}"
            ),
            "resource_info": {
                "resource_uri": f"subject://{name}/{context}/{subject}/mode",
                "registry_name": name,
                "context": context,
                "subject": subject,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("subject://{name}/{subject}/mode")
@resource_not_found
def subject_mode_default_context_resource(name: str, subject: str):
    """Get the mode for a specific subject in the default context."""
    import json

    try:
        # Use the existing get_subject_mode_tool implementation with default context
        result = get_subject_mode_tool(
            subject=subject,
            registry_manager=registry_manager,
            registry_mode=REGISTRY_MODE,
            context=None,  # Use default context
            registry=name if REGISTRY_MODE == "multi" else None,
            auth=auth,
            standard_headers=standard_headers,
            schema_registry_url=SCHEMA_REGISTRY_URL,
        )

        # Add resource metadata
        result["resource_info"] = {
            "resource_uri": f"subject://{name}/{subject}/mode",
            "registry_name": name,
            "context": "default",
            "subject": subject,
            "registry_mode": REGISTRY_MODE,
            "mcp_protocol_version": current_protocol_version(),
        }

        return json.dumps(result, indent=2)
    except Exception as e:
        error_response = {
            "error": (
                f"Failed to get mode for subject '{subject}' from registry "
                f"'{name}' (default context): {public_error_message(e)}"
            ),
            "resource_info": {
                "resource_uri": f"subject://{name}/{subject}/mode",
                "registry_name": name,
                "context": "default",
                "subject": subject,
                "registry_mode": REGISTRY_MODE,
                "mcp_protocol_version": current_protocol_version(),
            },
        }
        return json.dumps(error_response, indent=2)


@mcp.resource("registry://{name}/migrations")
def migrations_collection_resource(name: str):
    """List persisted migration records (none are persisted by this server)."""
    return json.dumps(
        {
            "registry": name,
            "migrations": [],
            "note": "Migration execution is stateless; use migrate_schema/migrate_context responses for results.",
        },
        indent=2,
    )


@mcp.resource("registry://{name}/tasks")
def tasks_collection_resource(name: str):
    """Describe how background tasks are exposed."""
    return json.dumps(
        {
            "registry": name,
            "tasks": [],
            "note": "Long-running tools use MCP tasks; poll tasks/get with the task id returned by the tool.",
        },
        indent=2,
    )


# ===== COMPLETIONS =====
@mcp.completion
async def complete_arguments(ref, argument, context):
    """Complete registry names for tool, prompt and resource arguments."""
    if getattr(argument, "name", None) in {"registry", "name", "source_registry", "target_registry", "target"}:
        if FLEET_CONFIG.role == "front":
            return active_fleet.names()
        try:
            return registry_manager.list_registries()
        except Exception:
            return []
    return []


# ===== PROMPTS =====
# Register the markdown guides as real MCP prompts (previously only importable helpers).
from mcp_prompts import PROMPT_REGISTRY as _PROMPT_REGISTRY

for _prompt_name, _prompt_fn in _PROMPT_REGISTRY.items():
    _description = (_prompt_fn.__doc__ or _prompt_name).strip().splitlines()[0]
    mcp.prompt(name=_prompt_name, description=_description)(_prompt_fn)

# Registration is complete; expose the real FastMCP server to clients.
if isinstance(mcp, EditionGate):
    mcp = mcp._server

# SEP-2549 per-resource cache hints (v3.1 M4). The constructor's cache_ttl stays
# the hint for the list methods; resources/read is stamped per URI.
install_read_resource_hints(mcp)


async def _run_registered_tool(tool: str, arguments: dict) -> Any:
    """In-process fleet runner. Production tools do not call this."""
    return await mcp.call_tool(tool, dict(arguments))


if FLEET_CONFIG.role == "front":
    active_fleet = ClientGroupFleet(FLEET_CONFIG.directory, _FLEET_CLIENTS or {})
else:
    active_fleet = InProcessFleet(list(registry_manager.list_registries()), _run_registered_tool)

# First registered middleware is the outermost. ToolCallSpans must wrap
# FrontRouter so a front that returns without call_next still attributes the span.
mcp.add_middleware(ToolCallSpans())
if FLEET_CONFIG.role == "front":
    mcp.add_middleware(FrontRouter(active_fleet))
# Skill resources use AuthMiddleware so skills/list drops playbooks the caller
# cannot read. Tools keep require_scopes from EditionGate. STDIO skips this.
if ENABLE_AUTH:
    from fastmcp.server.middleware import AuthMiddleware

    mcp.add_middleware(AuthMiddleware(auth=skill_resource_scopes))


# ===== SERVER ENTRY POINT =====

if __name__ == "__main__":
    # Print startup banner to stderr to avoid interfering with MCP JSON protocol on stdout
    import sys

    log_deprecation_notices()

    # Calculate tool count based on SLIM_MODE
    if SLIM_MODE:
        tool_count = "~28 (SLIM_MODE)"
        features_status = "Essential tools only"
    else:
        tool_count = "75+"
        features_status = "Full feature set + Bulk Operations Wizard"

    registry_count = len(active_fleet.names())
    print(
        f"""
🚀 Kafka Schema Registry Unified MCP Server Starting (Modular + Elicitation + Ping)
🏷️  Version: {__version__}
📡 Mode: {REGISTRY_MODE.upper()}
🚦 SLIM_MODE: {"ENABLED" if SLIM_MODE else "DISABLED"} - {features_status}
🔧 Registries: {registry_count}
🛡️  OAuth: {"Enabled" if ENABLE_AUTH else "Disabled"}
🚫 JSON-RPC Batching: DISABLED
🔌 MCP Protocol: FastMCP 4 / MCP SDK 2 (negotiated per connection; {current_protocol_version()})
💼 Application Batching: {"DISABLED (SLIM_MODE)" if SLIM_MODE else "ENABLED (clear_context_batch, etc.)"}
📦 Architecture: Modular (12 specialized modules)
🔧 Tools: {tool_count}
💬 Prompts: 6 comprehensive guides available
🎯 Structured Tool Output: 100% Complete (All tools)
🎭 Elicitation Capability: {"DISABLED (SLIM_MODE)" if SLIM_MODE else "ENABLED (Interactive Workflows)"}
🏓 MCP Ping/Pong: ENABLED (Server Health Checking)
🔗 Real MCP Elicitation Protocol: {"DISABLED (SLIM_MODE)" if SLIM_MODE else "INTEGRATED (with fallback)"}
    """,
        file=sys.stderr,
    )

    # Log startup information
    logger.info(f"Starting Unified MCP Server in {REGISTRY_MODE} mode (modular architecture with elicitation and ping)")
    logger.info(f"SLIM_MODE: {'ENABLED' if SLIM_MODE else 'DISABLED'} - {features_status}")
    logger.info(f"Detected {len(active_fleet.names())} registry configurations")
    logger.info(f"🔌 MCP protocol negotiation managed by FastMCP 4 / MCP SDK 2 ({current_protocol_version()})")
    logger.info("🚫 JSON-RPC batching DISABLED")
    if not SLIM_MODE:
        logger.info("💼 Application-level batch operations ENABLED with individual requests")
    else:
        logger.info("💼 Application-level batch operations DISABLED in SLIM_MODE")
    logger.info("🎯 Structured tool output: 100% Complete - All tools have JSON Schema validation")
    logger.info(
        (
            f"🎭 Elicitation capability: "
            f"{'DISABLED (SLIM_MODE)' if SLIM_MODE else 'ENABLED' if is_elicitation_supported() else 'DISABLED'} - "
            f"{'Interactive workflows via MRTR'}"
        )
    )
    logger.info("🏓 MCP ping/pong protocol: ENABLED - Server health checking for MCP proxies")
    if not SLIM_MODE:
        logger.info("🔗 Real MCP elicitation protocol integrated with intelligent fallback to mock")
        logger.info(
            (
                "Available prompts: schema-getting-started, schema-registration, "
                "context-management, schema-export, multi-registry, "
                "schema-compatibility, troubleshooting, advanced-workflows"
            )
        )
    else:
        logger.info("🔗 Elicitation and workflow features disabled in SLIM_MODE")
        logger.info("💡 To enable full features, set SLIM_MODE=false")

    # OTLP/HTTP when OTEL_EXPORTER_OTLP_ENDPOINT is set. remote-mcp-server
    # imports this module, then calls configure_tracing() on its own entry.
    configure_tracing()
    mcp.run()
