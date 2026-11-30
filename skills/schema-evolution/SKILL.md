---
name: schema-evolution
description: Evolve one subject. Read the current schema, check compatibility, take the planner's strategy, and call register_schema only after the user confirms the new version.
---

# Schema evolution

1. Call `get_schema` for the subject.
2. Call `check_compatibility` with the proposed body.
3. Call `guided_schema_evolution` for a plan. It does not register.
4. Show the compatibility result and the plan.
5. Call `register_schema` only after an explicit yes from the user.
6. If the check is incompatible, stop and say so.
7. Use `register_schema_interactive` only when the schema body is incomplete.
