---
name: compatibility-governance
description: Inspect and change registry compatibility or mode. Read config and mode first, show the current values, and call update tools only after the user confirms. Do not leave compatibility at NONE unless they ask.
---

# Compatibility governance

1. Call `get_global_config` and `get_mode` for the registry (and context if
   given). For one subject, also call `get_subject_config` and
   `get_subject_mode`.
2. Report the current compatibility and mode. If compatibility is `NONE`, say
   so clearly.
3. Optionally call `get_registry_insights` when the user is reacting to findings
   such as `COMPATIBILITY_NONE`.
4. Propose the new compatibility or mode. Do not write yet.
5. After an explicit yes, call exactly one of:
   - `update_global_config`
   - `update_subject_config`
   - `update_mode`
   - `update_subject_mode`
6. Do not set compatibility to `NONE` unless the user asked for that.
7. Do not register, delete, migrate, or restore schemas in this skill.
