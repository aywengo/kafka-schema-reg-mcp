"""
Bulk Operations Wizard for Schema Registry Admin Tasks

This module provides an interactive wizard that uses elicitation to safely execute
operations across multiple schemas or contexts, making admin tasks more efficient
and less error-prone.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from fastmcp.dependencies import Progress

from elicitation import ElicitationField, ElicitationManager, ElicitationRequest, ElicitationType
from mrtr import as_bool, ask
from schema_registry_common import public_error_message

# from batch_operations import BatchOperations  # Not needed for now

logger = logging.getLogger(__name__)


async def _safe_progress_call(progress: Optional[Progress], method: str, *args, **kwargs) -> None:
    """Safely call Progress methods, handling None or validation errors gracefully."""
    if progress is None:
        return
    try:
        method_func = getattr(progress, method)
        if asyncio.iscoroutinefunction(method_func):
            await method_func(*args, **kwargs)
        else:
            method_func(*args, **kwargs)
    except Exception:
        # Progress validation failed (not injected) or other error - continue without progress reporting
        pass


class BulkOperationType(Enum):
    """Supported bulk operation types"""

    SCHEMA_UPDATE = "schema_update"
    MIGRATION = "migration"
    CLEANUP = "cleanup"
    CONFIGURATION = "configuration"


@dataclass
class BulkOperationConfig:
    """Configuration for a bulk operation"""

    operation_type: BulkOperationType
    dry_run: bool = True
    batch_size: int = 10
    delay_between_batches: float = 1.0
    create_backup: bool = True
    rollback_on_error: bool = True
    progress_callback: Optional[Callable] = None


@dataclass
class BulkOperationPreview:
    """Preview of changes that will be made"""

    affected_items: List[Dict[str, Any]]
    total_count: int
    changes_summary: Dict[str, Any]
    estimated_duration: float
    warnings: List[str] = field(default_factory=list)
    consumer_impact: Optional[Dict[str, Any]] = None


class BulkOperationsWizard:
    """
    Interactive wizard for bulk operations on Schema Registry
    """

    def __init__(
        self,
        registry_manager,
        elicitation_manager: ElicitationManager,
        batch_operations,
        progress: Optional["Progress"] = None,
    ):
        """
        Initialize the bulk operations wizard.

        Args:
            registry_manager: Registry manager instance
            elicitation_manager: Elicitation manager for interactive prompts
            batch_operations: Batch operations handler (optional)
            progress: FastMCP Progress dependency for progress reporting (optional, will be created if needed)
        """
        self.registry = registry_manager
        self.elicitation = elicitation_manager
        self.batch_ops = batch_operations
        self._progress = progress
        self._operation_handlers = self._register_handlers()

    def _register_handlers(self) -> Dict[BulkOperationType, Callable]:
        """Register operation handlers"""
        return {
            BulkOperationType.SCHEMA_UPDATE: self._handle_bulk_schema_update,
            BulkOperationType.MIGRATION: self._handle_bulk_migration,
            BulkOperationType.CLEANUP: self._handle_bulk_cleanup,
            BulkOperationType.CONFIGURATION: self._handle_bulk_configuration,
        }

    async def start_wizard(
        self,
        operation_type: Optional[BulkOperationType] = None,
        ctx: Any = None,
    ) -> Dict[str, Any]:
        """Start the wizard, using MRTR when a request context is available."""
        if ctx is not None:
            return await self._start_wizard_mrtr(ctx, operation_type)

        # Legacy path for direct unit tests without a request context.
        if not operation_type:
            operation_type = await self._elicit_operation_type()

        handler = self._operation_handlers.get(operation_type)
        if not handler:
            raise ValueError(f"Unknown operation type: {operation_type}")

        return await handler()  # type: ignore

    async def _start_wizard_mrtr(self, ctx: Any, operation_type: Optional[BulkOperationType]) -> Dict[str, Any]:
        """Gather wizard options in one round-trip and return an execution plan."""
        if operation_type is None:
            form = {
                "type": "object",
                "properties": {
                    "operation_type": {
                        "type": "string",
                        "title": "Operation",
                        "enum": [op.value for op in BulkOperationType],
                    },
                    "dry_run": {"type": "boolean", "title": "Dry run", "default": True},
                    "batch_size": {"type": "integer", "title": "Batch size", "default": 10},
                    "pattern": {"type": "string", "title": "Subject pattern (optional)"},
                },
                "required": ["operation_type"],
            }
            status, values = await ask(
                ctx,
                message="Choose the bulk operation and its safety options",
                schema=form,
                state="bulk_operations_wizard:v1",
            )
            if status == "suspend":
                return values
            if status == "declined":
                return {"status": "cancelled", "message": "Bulk operation cancelled"}

            selected = values.get("operation_type")
            operation_type = BulkOperationType(selected) if selected else None
            dry_run = as_bool(values.get("dry_run"), True)
            batch_size = int(values.get("batch_size") or 10)
            pattern = values.get("pattern") or None
        else:
            dry_run, batch_size, pattern = True, 10, None

        if operation_type is None:
            return {"status": "error", "message": "No operation type selected"}

        next_tool = {
            BulkOperationType.SCHEMA_UPDATE: "bulk_schema_update",
            BulkOperationType.MIGRATION: "bulk_schema_migration",
            BulkOperationType.CLEANUP: "bulk_schema_cleanup",
            BulkOperationType.CONFIGURATION: "bulk_configuration_update",
        }[operation_type]
        return {
            "status": "plan",
            "operation_type": operation_type.value,
            "dry_run": dry_run,
            "batch_size": batch_size,
            "pattern": pattern,
            "next": f"call {next_tool} with explicit parameters",
            "note": "The wizard collects options over MRTR; execution stays in the dedicated bulk tool.",
        }

    async def _elicit_operation_type(self) -> BulkOperationType:
        """Elicit operation type from user"""
        request = ElicitationRequest(
            id=f"bulk_op_type_{datetime.now().timestamp()}",
            type=ElicitationType.CHOICE,
            title="What type of bulk operation would you like to perform?",
            fields=[
                ElicitationField(
                    name="operation_type",
                    type="choice",
                    description="Select the type of bulk operation",
                    options=[op.value for op in BulkOperationType],
                    required=True,
                )
            ],
        )

        response = await self.elicitation.elicit(request)  # type: ignore
        return BulkOperationType(response["operation_type"])

    def _get_operation_description(self, op_type: BulkOperationType) -> str:
        """Get description for operation type"""
        descriptions = {
            BulkOperationType.SCHEMA_UPDATE: "Update compatibility settings, naming conventions, or metadata across multiple schemas",
            BulkOperationType.MIGRATION: "Move schemas between contexts or registries",
            BulkOperationType.CLEANUP: "Remove deprecated schemas, clean up test schemas, or purge old versions",
            BulkOperationType.CONFIGURATION: "Apply security policies, retention policies, or access controls",
        }
        return descriptions.get(op_type, "")

    async def _handle_bulk_schema_update(self) -> Dict[str, Any]:
        """Handle bulk schema update operations"""
        # Step 1: Select schemas
        schemas = await self._elicit_schema_selection("Select schemas to update", allow_patterns=True)

        # Step 2: Select update type
        update_type = await self._elicit_update_type()

        # Step 3: Get update parameters
        update_params = await self._elicit_update_parameters(update_type)

        # Step 4: Preview changes
        preview = await self._generate_preview(BulkOperationType.SCHEMA_UPDATE, schemas, update_params)

        # Step 5: Confirm operation
        if not await self._confirm_operation(preview):
            return {"status": "cancelled", "reason": "User cancelled operation"}

        # Step 6: Execute operation
        return await self._execute_bulk_operation(
            BulkOperationType.SCHEMA_UPDATE, schemas, update_params, preview, progress=self._progress
        )

    async def _handle_bulk_migration(self) -> Dict[str, Any]:
        """Handle bulk migration operations"""
        # Step 1: Select source and target
        source_target = await self._elicit_migration_source_target()  # type: ignore

        # Step 2: Select schemas to migrate
        schemas = await self._elicit_schema_selection(
            "Select schemas to migrate", context=source_target["source_context"]
        )

        # Step 3: Migration options
        migration_options = await self._elicit_migration_options()  # type: ignore

        # Step 4: Preview migration
        preview = await self._generate_preview(
            BulkOperationType.MIGRATION, schemas, {**source_target, **migration_options}
        )

        # Step 5: Confirm operation
        if not await self._confirm_operation(preview):
            return {"status": "cancelled", "reason": "User cancelled operation"}

        # Step 6: Execute migration
        return await self._execute_bulk_operation(
            BulkOperationType.MIGRATION,
            schemas,
            {**source_target, **migration_options},
            preview,
            progress=self._progress,
        )

    async def _handle_bulk_cleanup(self) -> Dict[str, Any]:
        """Handle bulk cleanup operations"""
        # Step 1: Select cleanup type
        cleanup_type = await self._elicit_cleanup_type()

        # Step 2: Select items to clean up
        items = await self._elicit_cleanup_items(cleanup_type)

        # Step 3: Cleanup options
        cleanup_options = await self._elicit_cleanup_options(cleanup_type)

        # Step 4: Preview cleanup
        preview = await self._generate_preview(
            BulkOperationType.CLEANUP, items, {"cleanup_type": cleanup_type, **cleanup_options}
        )

        # Step 5: Safety check for active consumers
        if preview.consumer_impact:
            action = await self._elicit_consumer_impact_action(preview.consumer_impact)
            if action == "cancel":
                return {"status": "cancelled", "reason": "Active consumers detected"}
            cleanup_options["consumer_action"] = action

        # Step 6: Confirm operation
        if not await self._confirm_operation(preview, extra_warnings=True):
            return {"status": "cancelled", "reason": "User cancelled operation"}

        # Step 7: Execute cleanup
        return await self._execute_bulk_operation(
            BulkOperationType.CLEANUP,
            items,
            {"cleanup_type": cleanup_type, **cleanup_options},
            preview,
            progress=self._progress,
        )

    async def _handle_bulk_configuration(self) -> Dict[str, Any]:
        """Handle bulk configuration operations"""
        # Step 1: Select configuration type
        config_type = await self._elicit_configuration_type()  # type: ignore

        # Step 2: Select target schemas/contexts
        targets = await self._elicit_configuration_targets(config_type)  # type: ignore

        # Step 3: Configuration parameters
        config_params = await self._elicit_configuration_parameters(config_type)  # type: ignore

        # Step 4: Preview configuration changes
        preview = await self._generate_preview(
            BulkOperationType.CONFIGURATION, targets, {"config_type": config_type, **config_params}
        )

        # Step 5: Confirm operation
        if not await self._confirm_operation(preview):
            return {"status": "cancelled", "reason": "User cancelled operation"}

        # Step 6: Execute configuration
        return await self._execute_bulk_operation(
            BulkOperationType.CONFIGURATION,
            targets,
            {"config_type": config_type, **config_params},
            preview,
            progress=self._progress,
        )

    async def _elicit_schema_selection(
        self, prompt: str, context: Optional[str] = None, allow_patterns: bool = False
    ) -> List[str]:
        """Elicit schema selection from user"""
        # Get available schemas
        schemas = await self.registry.list_subjects(context=context)

        options = [{"value": s, "label": s} for s in schemas]

        if allow_patterns:
            options.extend(
                [
                    {"value": "test-*", "label": "All test schemas (test-*)"},
                    {"value": "deprecated-*", "label": "All deprecated schemas (deprecated-*)"},
                    {"value": "old-*", "label": "All old schemas (old-*)"},
                    {"value": "*", "label": "All schemas"},
                ]
            )

        request = ElicitationRequest(
            id=f"schema_selection_{datetime.now().timestamp()}",
            type=ElicitationType.FORM,
            title=prompt,
            fields=[
                ElicitationField(
                    name="selected_schemas",
                    type="choice",
                    description="Select schemas (multiple selections allowed)",
                    options=[opt["value"] for opt in options],
                    required=True,
                )
            ],
            allow_multiple=True,
        )

        response = await self.elicitation.elicit(request)  # type: ignore
        selected = (
            response["selected_schemas"]
            if isinstance(response["selected_schemas"], list)
            else [response["selected_schemas"]]
        )

        # Expand patterns if needed
        if allow_patterns:
            expanded = []
            for selection in selected:
                if "*" in selection:
                    pattern = selection.replace("*", "")
                    if selection == "*":
                        expanded.extend(schemas)
                    else:
                        expanded.extend([s for s in schemas if s.startswith(pattern)])
                else:
                    expanded.append(selection)
            return list(set(expanded))

        return selected

    async def _generate_preview(
        self, operation_type: BulkOperationType, items: List[Any], params: Dict[str, Any]
    ) -> BulkOperationPreview:
        """Generate preview of bulk operation"""
        # This is a simplified preview generation
        # In a real implementation, this would analyze the actual changes

        preview = BulkOperationPreview(
            affected_items=[{"name": item, "type": "schema"} for item in items],
            total_count=len(items),
            changes_summary={
                "operation": operation_type.value,
                "parameters": params,
                "estimated_api_calls": len(items) * 2,  # Rough estimate
            },
            estimated_duration=len(items) * 0.5,  # 0.5 seconds per item estimate
        )

        # Check for warnings
        if len(items) > 100:
            preview.warnings.append(f"Large batch size ({len(items)} items) may take significant time")

        if operation_type == BulkOperationType.CLEANUP:
            preview.warnings.append("This operation is destructive and cannot be undone")

        # Check consumer impact for relevant operations
        if operation_type in [BulkOperationType.CLEANUP, BulkOperationType.MIGRATION]:
            # In a real implementation, this would check actual consumer groups
            preview.consumer_impact = {
                "active_consumers": 3,
                "consumer_groups": ["group1", "group2", "group3"],
                "last_offset_commit": "5 minutes ago",
            }

        return preview

    async def _confirm_operation(self, preview: BulkOperationPreview, extra_warnings: bool = False) -> bool:
        """Confirm operation with user"""
        # Build confirmation message
        message_parts = [
            f"This operation will affect {preview.total_count} items.",
            f"Estimated duration: {preview.estimated_duration:.1f} seconds.",
        ]

        if preview.warnings:
            message_parts.append("\nWarnings:")
            for warning in preview.warnings:
                message_parts.append(f"  - {warning}")

        if preview.consumer_impact:
            message_parts.append(f"\nActive consumers detected: {preview.consumer_impact['active_consumers']}")

        message = "\n".join(message_parts)

        # Show preview details
        preview_request = ElicitationRequest(
            id=f"preview_{datetime.now().timestamp()}",
            type=ElicitationType.CONFIRMATION,
            title=message + "\n\nWould you like to see a detailed preview?",
            fields=[
                ElicitationField(
                    name="show_preview",
                    type="confirmation",
                    description="Show detailed preview",
                    default=True,
                    required=True,
                )
            ],
        )

        show_preview = await self.elicitation.elicit(preview_request)  # type: ignore

        if show_preview["show_preview"]:
            # Show detailed preview
            await self._show_detailed_preview(preview)

        # Final confirmation
        confirm_request = ElicitationRequest(
            id=f"confirm_operation_{datetime.now().timestamp()}",
            type=ElicitationType.CONFIRMATION,
            title="Do you want to proceed with this operation?",
            fields=[
                ElicitationField(
                    name="proceed",
                    type="confirmation",
                    description="Proceed with the operation",
                    default=False,
                    required=True,
                )
            ],
        )

        response = await self.elicitation.elicit(confirm_request)  # type: ignore
        return bool(response["proceed"])

    async def _show_detailed_preview(self, preview: BulkOperationPreview) -> None:
        """Show detailed preview to user"""
        # In a real implementation, this would format and display
        # the preview data in a user-friendly way
        details = {
            "affected_items": preview.affected_items[:10],  # Show first 10
            "total_shown": min(10, len(preview.affected_items)),
            "total_items": preview.total_count,
            "changes": preview.changes_summary,
        }

        await self.elicitation.show_info("Detailed Preview", json.dumps(details, indent=2))  # type: ignore

    async def _execute_bulk_operation(
        self,
        operation_type: BulkOperationType,
        items: List[Any],
        params: Dict[str, Any],
        preview: BulkOperationPreview,
        progress: Optional[Progress] = None,
    ) -> Dict[str, Any]:
        """Execute the bulk operation"""
        # Use provided progress or fallback to instance progress
        active_progress = progress if progress is not None else self._progress

        # Initialize results list before try block for exception handling
        results: List[Dict[str, Any]] = []
        total_items = len(items)

        try:
            # Initialize progress tracking
            await _safe_progress_call(active_progress, "set_total", total_items)
            await _safe_progress_call(active_progress, "set_message", f"Starting bulk {operation_type.value} operation")

            # Create backup if required
            if params.get("create_backup", True):
                await _safe_progress_call(active_progress, "set_message", "Creating backup...")
                await self._create_backup(items, operation_type)

            # Execute operation in batches
            batch_size = params.get("batch_size", 10)
            total_batches = (total_items + batch_size - 1) // batch_size

            for batch_num, i in enumerate(range(0, total_items, batch_size), 1):
                batch = items[i : i + batch_size]

                # Update progress message and increment progress
                await _safe_progress_call(
                    active_progress,
                    "set_message",
                    f"Processing batch {batch_num}/{total_batches} ({len(batch)} items)",
                )
                # Increment progress once per item in batch (increment() takes no arguments)
                for _ in range(len(batch)):
                    await _safe_progress_call(active_progress, "increment")

                # Process batch
                batch_result = await self._process_batch(operation_type, batch, params)
                results.append(batch_result)

                # Delay between batches
                if i + batch_size < total_items:
                    await asyncio.sleep(params.get("delay_between_batches", 1.0))

            # Complete operation
            await _safe_progress_call(active_progress, "set_message", "Operation completed successfully")

            return {"status": "success", "processed": total_items, "results": results}

        except Exception as e:
            logger.error(f"Bulk operation failed: {e}")

            # Handle rollback if required
            if params.get("rollback_on_error", True):
                await _safe_progress_call(active_progress, "set_message", "Rolling back operation...")
                await self._rollback_operation(operation_type, items, params)

            await _safe_progress_call(active_progress, "set_message", f"Operation failed: {public_error_message(e)}")

            return {"status": "failed", "error": public_error_message(e), "processed": len(results)}

    async def _create_backup(self, items: List[Any], operation_type: BulkOperationType) -> str:
        """Create backup before bulk operation"""
        # In a real implementation, this would create actual backups
        backup_id = f"backup_{operation_type.value}_{datetime.now().timestamp()}"
        logger.info(f"Created backup: {backup_id} for {len(items)} items")
        return backup_id

    async def _process_batch(
        self, operation_type: BulkOperationType, batch: List[Any], params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Process a single batch of items"""
        # This would be implemented based on the specific operation type
        # For now, return a mock result
        return {"batch_size": len(batch), "success": len(batch), "failed": 0, "errors": []}

    async def _rollback_operation(
        self, operation_type: BulkOperationType, items: List[Any], params: Dict[str, Any]
    ) -> None:
        """Rollback a failed operation"""
        logger.info(f"Rolling back {operation_type.value} operation for {len(items)} items")
        # Implementation would depend on operation type and backup strategy

    # Additional elicitation methods would be implemented here...
    async def _elicit_update_type(self) -> str:
        """Elicit the type of update to perform"""
        request = ElicitationRequest(
            id=f"update_type_{datetime.now().timestamp()}",
            type=ElicitationType.CHOICE,
            title="What would you like to update?",
            fields=[
                ElicitationField(
                    name="update_type",
                    type="choice",
                    description="Select the type of update",
                    options=["compatibility", "naming", "metadata"],
                    required=True,
                )
            ],
        )
        response = await self.elicitation.elicit(request)  # type: ignore
        return str(response["update_type"])

    async def _elicit_update_parameters(self, update_type: str) -> Dict[str, Any]:
        """Elicit parameters for the update"""
        # This would be expanded based on update type
        return {"update_type": update_type}

    async def _elicit_consumer_impact_action(self, impact: Dict[str, Any]) -> str:
        """Elicit action for consumer impact"""
        request = ElicitationRequest(
            id=f"consumer_action_{datetime.now().timestamp()}",
            type=ElicitationType.CHOICE,
            title=f"Active consumers detected ({impact['active_consumers']} consumers). How should we proceed?",
            fields=[
                ElicitationField(
                    name="consumer_action",
                    type="choice",
                    description="Select action for active consumers",
                    options=["wait", "force", "skip", "cancel"],
                    required=True,
                )
            ],
        )
        response = await self.elicitation.elicit(request)  # type: ignore
        return str(response["consumer_action"])

    async def _elicit_cleanup_type(self) -> str:
        """Elicit cleanup type from user"""
        request = ElicitationRequest(
            id=f"cleanup_type_{datetime.now().timestamp()}",
            type=ElicitationType.CHOICE,
            title="What type of cleanup would you like to perform?",
            fields=[
                ElicitationField(
                    name="cleanup_type",
                    type="choice",
                    description="Select the type of cleanup operation",
                    options=["test", "deprecated", "old_versions", "pattern"],
                    required=True,
                )
            ],
        )

        response = await self.elicitation.elicit(request)  # type: ignore
        return str(response["cleanup_type"])

    async def _elicit_cleanup_items(self, cleanup_type: str) -> List[str]:
        """Elicit items to clean up based on cleanup type"""
        if cleanup_type == "pattern":
            # For pattern cleanup, elicit the pattern first
            pattern_request = ElicitationRequest(
                id=f"cleanup_pattern_{datetime.now().timestamp()}",
                type=ElicitationType.TEXT,
                title="Enter the pattern to match schemas for cleanup (e.g., 'test-*', 'deprecated-*'):",
                fields=[
                    ElicitationField(
                        name="pattern",
                        type="text",
                        description="Pattern to match schemas for cleanup",
                        placeholder="test-*",
                        required=True,
                    )
                ],
            )
            pattern_response = await self.elicitation.elicit(pattern_request)  # type: ignore
            pattern = pattern_response["pattern"]

            # Get schemas matching the pattern
            all_schemas = await self.registry.list_subjects()
            pattern_without_asterisk = pattern.replace("*", "")
            matching_schemas = [s for s in all_schemas if pattern_without_asterisk in s]

            if not matching_schemas:
                # If no matches, let user select manually
                return await self._elicit_schema_selection(
                    f"No schemas found matching pattern '{pattern}'. Please select schemas manually:",
                    allow_patterns=True,
                )

            return matching_schemas

        elif cleanup_type == "test":
            # Get all test schemas
            all_schemas = await self.registry.list_subjects()
            test_schemas = [s for s in all_schemas if "test" in s.lower()]

            if not test_schemas:
                return []

            # Let user confirm which test schemas to clean up
            return await self._elicit_schema_selection("Select test schemas to clean up:", allow_patterns=True)

        elif cleanup_type == "deprecated":
            # Get all schemas and let user select deprecated ones
            return await self._elicit_schema_selection("Select deprecated schemas to clean up:", allow_patterns=True)

        elif cleanup_type == "old_versions":
            # For old versions, we need to select schemas first
            return await self._elicit_schema_selection(
                "Select schemas to clean up old versions from:", allow_patterns=True
            )

        else:
            # Fallback to manual selection
            return await self._elicit_schema_selection("Select schemas to clean up:", allow_patterns=True)

    async def _elicit_cleanup_options(self, cleanup_type: str) -> Dict[str, Any]:
        """Elicit cleanup options based on cleanup type"""
        options = {}

        if cleanup_type == "old_versions":
            # For old versions cleanup, ask how many versions to keep
            keep_versions_request = ElicitationRequest(
                id=f"keep_versions_{datetime.now().timestamp()}",
                type=ElicitationType.TEXT,
                title="How many recent versions should be kept for each schema?",
                fields=[
                    ElicitationField(
                        name="keep_versions",
                        type="text",
                        description="Number of recent versions to keep",
                        placeholder="3",
                        required=True,
                    )
                ],
            )
            keep_response = await self.elicitation.elicit(keep_versions_request)  # type: ignore
            options["keep_versions"] = int(keep_response["keep_versions"])

        # Ask about consumer checking
        consumer_check_request = ElicitationRequest(
            id=f"check_consumers_{datetime.now().timestamp()}",
            type=ElicitationType.CONFIRMATION,
            title="Should we check for active consumers before cleanup? (Recommended for safety)",
            fields=[
                ElicitationField(
                    name="check_consumers",
                    type="confirmation",
                    description="Check for active consumers before cleanup",
                    default=True,
                    required=True,
                )
            ],
        )
        consumer_response = await self.elicitation.elicit(consumer_check_request)  # type: ignore
        options["check_consumers"] = consumer_response["check_consumers"]

        # Ask about force option (only if consumer checking is enabled)
        if options["check_consumers"]:
            force_request = ElicitationRequest(
                id=f"force_cleanup_{datetime.now().timestamp()}",
                type=ElicitationType.CONFIRMATION,
                title="Force cleanup even if active consumers are found? (Dangerous - may break applications)",
                fields=[
                    ElicitationField(
                        name="force",
                        type="confirmation",
                        description="Force cleanup even with active consumers",
                        default=False,
                        required=True,
                    )
                ],
            )
            force_response = await self.elicitation.elicit(force_request)  # type: ignore
            options["force"] = force_response["force"]
        else:
            options["force"] = False

        return options

    async def _elicit_migration_source_target(self) -> Dict[str, Any]:
        """Elicit source and target registry/context information for migration"""
        request = ElicitationRequest(
            id=f"migration_source_target_{datetime.now().timestamp()}",
            type=ElicitationType.FORM,
            title="Configure Migration Source and Target",
            description="Specify the source and target registries and contexts for the migration",
            fields=[
                ElicitationField(
                    name="source_registry",
                    type="text",
                    description="Source registry name or URL",
                    required=True,
                ),
                ElicitationField(
                    name="source_context",
                    type="text",
                    description="Source context name (leave empty for default)",
                    required=False,
                    default=".",
                ),
                ElicitationField(
                    name="target_registry",
                    type="text",
                    description="Target registry name or URL",
                    required=True,
                ),
                ElicitationField(
                    name="target_context",
                    type="text",
                    description="Target context name (leave empty for default)",
                    required=False,
                    default=".",
                ),
            ],
        )

        return await self.elicitation.elicit(request)  # type: ignore

    async def _elicit_migration_options(self) -> Dict[str, Any]:
        """Elicit migration options and settings"""
        request = ElicitationRequest(
            id=f"migration_options_{datetime.now().timestamp()}",
            type=ElicitationType.FORM,
            title="Configure Migration Options",
            description="Set migration behavior and safety options",
            fields=[
                ElicitationField(
                    name="dry_run",
                    type="boolean",
                    description="Perform a dry run without making actual changes",
                    required=True,
                    default=True,
                ),
                ElicitationField(
                    name="preserve_ids",
                    type="boolean",
                    description="Preserve schema IDs during migration",
                    required=True,
                    default=True,
                ),
                ElicitationField(
                    name="migrate_all_versions",
                    type="boolean",
                    description="Migrate all versions of each schema",
                    required=True,
                    default=False,
                ),
                ElicitationField(
                    name="create_backup",
                    type="boolean",
                    description="Create backup before migration",
                    required=True,
                    default=True,
                ),
                ElicitationField(
                    name="rollback_on_error",
                    type="boolean",
                    description="Automatically rollback on error",
                    required=True,
                    default=True,
                ),
                ElicitationField(
                    name="batch_size",
                    type="number",
                    description="Number of schemas to migrate in each batch",
                    required=True,
                    default=10,
                ),
                ElicitationField(
                    name="delay_between_batches",
                    type="number",
                    description="Delay in seconds between batches",
                    required=True,
                    default=1.0,
                ),
            ],
        )

        return await self.elicitation.elicit(request)  # type: ignore


# Export the wizard class
__all__ = ["BulkOperationsWizard", "BulkOperationType", "BulkOperationConfig"]
