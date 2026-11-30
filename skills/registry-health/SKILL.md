---
name: registry-health
description: Read a registry snapshot and stop. Use for compatibility NONE, version sprawl, dangling references, or an empty context. Do not register, delete, migrate, or restore.
---

# Registry health

1. Call `get_registry_insights` (background task; wait for the result).
2. Report `findings` (`COMPATIBILITY_NONE`, `VERSION_SPRAWL`, `DANGLING_REFERENCE`,
   `EMPTY_CONTEXT`) and any `errors`.
3. Usage, consumer, and history data are not in the registry API. Do not invent them.
4. Call `check_compatibility` only for a schema the user already supplied.
5. Do not call a write, admin, migrate, delete, or restore tool.
