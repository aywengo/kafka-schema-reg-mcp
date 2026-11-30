"""Agent Skills (SEP-2640) catalog for the Schema Registry MCP server.

Skills are static playbooks under ``skills/<name>/SKILL.md``. The active
``MCP_EDITION`` chooses which folders are loaded. When auth is on,
``skill_resource_scopes`` gates ``skill://`` reads so a token without the
matching scope does not see the playbook in ``skills/list`` or
``resources/read``.
"""

from __future__ import annotations

from pathlib import Path

from fastmcp import Skill
from fastmcp.server.auth import AuthContext
from fastmcp.skills.provider import SkillCatalogProvider

from edition import Edition

SKILLS_ROOT = Path(__file__).resolve().parent / "skills"

# OAuth scope required to read each skill's files. Tokens carry expanded scopes
# (admin includes write and read; write includes read).
SKILL_SCOPES: dict[str, str] = {
    "registry-health": "read",
    "schema-evolution": "write",
    "cross-registry-migration": "admin",
    "disaster-recovery": "admin",
    "safe-cleanup": "admin",
}

# Lowest edition that registers the skill.
SKILL_EDITIONS: dict[str, Edition] = {
    "registry-health": Edition.VIEWER,
    "schema-evolution": Edition.EDITOR,
    "cross-registry-migration": Edition.ADMIN,
    "disaster-recovery": Edition.ADMIN,
    "safe-cleanup": Edition.ADMIN,
}


def skills_for(edition: Edition) -> list[str]:
    """Return skill folder names registered for ``edition``."""
    return sorted(name for name, minimum in SKILL_EDITIONS.items() if minimum <= edition)


def load_skills(edition: Edition) -> list[Skill]:
    """Load authored skills for the active edition from disk."""
    loaded: list[Skill] = []
    for name in skills_for(edition):
        path = SKILLS_ROOT / name
        if not (path / "SKILL.md").is_file():
            raise FileNotFoundError(f"Missing skill entry file: {path / 'SKILL.md'}")
        loaded.append(Skill.from_directory(path))
    return loaded


def build_skills_provider(edition: Edition) -> SkillCatalogProvider:
    """Return a FastMCP provider that serves the edition's skills."""
    return SkillCatalogProvider(load_skills(edition))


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
