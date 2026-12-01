---
name: context-promotion
description: Promote one context between registries. Compare and export first, dry-run migrate_context, and migrate only after the user confirms. Prefer migrate_context with dry_run true before any write.
---

# Context promotion

1. Call `compare_contexts_across_registries` and `find_missing_schemas` for the
   source and target pair (and contexts).
2. Call `export_context` for the source context.
3. Call `migrate_context` with `dry_run=true` (the tool default is already
   `true`; keep it true on the first call).
4. Show the dry-run result.
5. Call again with `dry_run=false` only after an explicit yes.
6. Use `migrate_context_interactive` only when migration preferences are
   incomplete.
7. For a single subject, use the `cross-registry-migration` skill instead.
8. This is not a substitute for `restore_bundle`.
