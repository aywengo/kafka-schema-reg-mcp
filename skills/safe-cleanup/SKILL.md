---
name: safe-cleanup
description: Preview a subject or context deletion, show the dry run, and delete only after the user confirms. Keep delete_context_after false until they also ask to remove the context.
---

# Safe cleanup

1. For a reorganization, call `guided_context_reorganization` first (it does not write).
2. For a bulk change, call `preview_bulk_operation` and stop until the user confirms.
3. For one subject, call `delete_subject` only after an explicit yes, with
   `permanent=false` unless they asked for a hard delete.
4. For a context, call `clear_context_batch` with `dry_run=true` and
   `delete_context_after=false`, show the result, then repeat with `dry_run=false`
   only after an explicit yes.
