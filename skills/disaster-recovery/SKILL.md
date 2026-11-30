---
name: disaster-recovery
description: Turn an RPO and RTO into a backup and restore plan. Export, dry-run restore_bundle, and set apply to true only after the user confirms.
---

# Disaster recovery

1. Call `guided_disaster_recovery` with `rpo`, `rto`, and `scenarios`.
   It returns `objectives`, `strategy`, `warnings`, and `runbook`. It does not
   call `restore_bundle`.
2. A real-time RPO recovers from a warm standby.
3. Take the backup with `export_global` or `export_context`.
4. Call `restore_bundle` with `apply` omitted or false. Show the dry run.
5. Set `apply=true` only after an explicit yes.
6. Leave `accept_new_ids` false unless IMPORT mode cannot be set.
