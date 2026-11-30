---
name: cross-registry-migration
description: Copy one subject's versions between two registries. Compare and export first, dry-run migrate_schema, and migrate only after the user confirms. The first migrate_schema call must set dry_run to true.
---

# Cross-registry migration

1. Call `compare_registries` and `find_missing_schemas` for the pair.
2. Call `export_subject` for the subject.
3. Call `migrate_schema` with `dry_run=true`. The tool default is `false` and would write.
4. Show the dry-run result.
5. Call again with `dry_run=false` only after an explicit yes.
6. This copies schema versions. It is not a substitute for `restore_bundle`.
