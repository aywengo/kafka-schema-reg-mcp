---
name: safe-bulk-change
description: Change many schemas safely. Preview with preview_bulk_operation or a dry_run bulk tool, show the plan, and write only after the user confirms. Never set dry_run to false on the first call.
---

# Safe bulk change

1. Prefer `bulk_operations_wizard` when the user has not chosen an operation
   type yet.
2. Call `preview_bulk_operation` (or the matching bulk tool with
   `dry_run=true`) and stop. Show the preview.
3. Choose one write path after an explicit yes:
   - `bulk_schema_update` with `dry_run=false`
   - `bulk_schema_migration` with `dry_run=false`
   - `bulk_configuration_update` with `dry_run=false`
4. Keep `dry_run=true` on every first call. Bulk tools default to `true`; do
   not flip them early.
5. Do not use `bulk_schema_cleanup` with `force=true` unless the user asked to
   skip consumer checks.
6. For one subject or one context delete, use the `safe-cleanup` skill instead.
