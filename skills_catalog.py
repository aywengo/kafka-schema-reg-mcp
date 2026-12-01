"""Agent Skills (SEP-2640) catalog for the Schema Registry MCP server.

Skills are static playbooks under ``skills/<name>/SKILL.md``. All skills load
into the process; ``MCP_EDITION`` chooses which appear in ``skills/list``.
``skills/get`` and ``resources/read`` can still fetch a skill omitted from the
listing (subject to ``skill_resource_scopes`` when auth is on).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from fastmcp import Skill
from fastmcp.server.auth import AuthContext
from fastmcp.skills.models import MCPSkill
from fastmcp.skills.provider import SkillCatalogProvider
from mcp.server.context import ServerRequestContext

from edition import Edition

SKILLS_ROOT = Path(__file__).resolve().parent / "skills"

# OAuth scope required to read each skill's files. Tokens carry expanded scopes
# (admin includes write and read; write includes read).
SKILL_SCOPES: dict[str, str] = {
    "registry-health": "read",
    "schema-evolution": "write",
    "compatibility-governance": "admin",
    "context-promotion": "admin",
    "cross-registry-migration": "admin",
    "disaster-recovery": "admin",
    "safe-bulk-change": "admin",
    "safe-cleanup": "admin",
}

# Lowest edition that lists the skill in ``skills/list``.
SKILL_EDITIONS: dict[str, Edition] = {
    "registry-health": Edition.VIEWER,
    "schema-evolution": Edition.EDITOR,
    "compatibility-governance": Edition.ADMIN,
    "context-promotion": Edition.ADMIN,
    "cross-registry-migration": Edition.ADMIN,
    "disaster-recovery": Edition.ADMIN,
    "safe-bulk-change": Edition.ADMIN,
    "safe-cleanup": Edition.ADMIN,
}


def skills_for(edition: Edition) -> list[str]:
    """Return skill folder names listed for ``edition``."""
    return sorted(name for name, minimum in SKILL_EDITIONS.items() if minimum <= edition)


def load_skills(edition: Edition) -> list[Skill]:
    """Load authored skills for ``edition`` from disk (list membership only)."""
    loaded: list[Skill] = []
    for name in skills_for(edition):
        path = SKILLS_ROOT / name
        if not (path / "SKILL.md").is_file():
            raise FileNotFoundError(f"Missing skill entry file: {path / 'SKILL.md'}")
        loaded.append(Skill.from_directory(path))
    return loaded


def load_all_skills() -> list[Skill]:
    """Load every authored skill from disk (for get/read of unlisted skills)."""
    return load_skills(Edition.ADMIN)


class EditionSkillCatalogProvider(SkillCatalogProvider):
    """Serve all skills; filter ``skills/list`` to the active edition."""

    def __init__(self, edition: Edition) -> None:
        super().__init__(load_all_skills())
        self._listed = frozenset(skills_for(edition))

    async def _list_skill_entries(self, context: ServerRequestContext[Any, Any]) -> Sequence[MCPSkill]:
        entries = await super()._list_skill_entries(context)
        return [entry for entry in entries if entry.frontmatter.name in self._listed]


def build_skills_provider(edition: Edition) -> SkillCatalogProvider:
    """Return a provider that lists by edition but loads all skills for get."""
    return EditionSkillCatalogProvider(edition)


def _skill_name_from_uri(uri: str) -> str | None:
    if not uri.startswith("skill://"):
        return None
    path = uri[len("skill://") :]
    if not path:
        return None
    return path.split("/", 1)[0]


def skill_resource_scopes(ctx: AuthContext) -> bool:
    """Allow non-skill components; require the skill's scope for ``skill://`` URIs.

    Tools and ordinary resources keep the checks attached at registration.
    Returning True here does not grant tool access.
    """
    uri = str(getattr(ctx.component, "uri", "") or "")
    skill_name = _skill_name_from_uri(uri)
    if skill_name is None:
        return True
    required = SKILL_SCOPES.get(skill_name)
    if required is None:
        return False
    if ctx.token is None:
        return False
    return required in set(ctx.token.scopes)
