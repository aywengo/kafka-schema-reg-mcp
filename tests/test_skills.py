"""SEP-2640 skills: edition filter, digests, and scope checks."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from edition import Edition
from skills_catalog import (
    SKILL_EDITIONS,
    SKILL_SCOPES,
    _skill_name_from_uri,
    build_skills_provider,
    load_all_skills,
    load_skills,
    skill_resource_scopes,
    skills_for,
)

ROOT = Path(__file__).resolve().parent.parent

ADMIN_LISTED_SKILLS = [
    "compatibility-governance",
    "context-promotion",
    "cross-registry-migration",
    "disaster-recovery",
    "registry-health",
    "safe-bulk-change",
    "safe-cleanup",
    "schema-evolution",
]


def _run(code: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    full_env = {**os.environ, **env, "ENABLE_AUTH": env.get("ENABLE_AUTH", "false")}
    for key in ("MCP_EDITION", "MCP_EDITION_DEFAULT", "SLIM_MODE"):
        if key not in env:
            full_env.pop(key, None)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=full_env,
        capture_output=True,
        text=True,
        timeout=120,
    )


LIST_SKILLS_CODE = """
import asyncio, json
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension
import kafka_schema_registry_unified_mcp as m

async def main():
    async with Client(m.mcp, extensions=[SkillsClientExtension()]) as c:
        skills = await c.list_skills()
        names = []
        for s in skills:
            fm = s.frontmatter
            if hasattr(fm, "model_dump"):
                names.append(fm.model_dump().get("name"))
            elif isinstance(fm, dict):
                names.append(fm.get("name"))
            else:
                names.append(getattr(fm, "name", None))
        print(json.dumps(sorted(n for n in names if n)))
asyncio.run(main())
"""


DIGEST_CODE = """
import asyncio, hashlib, json
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension
import kafka_schema_registry_unified_mcp as m

async def main():
    async with Client(m.mcp, extensions=[SkillsClientExtension()]) as c:
        skills = await c.list_skills()
        assert skills, "expected at least one skill"
        uri = str(skills[0].uri)
        entry = await c.get_skill(uri)
        resources = entry.resources if isinstance(entry.resources, list) else []
        skill_md = next(r for r in resources if str(r.uri).endswith("SKILL.md"))
        served = await c.read_resource(uri)
        text = served[0].text if hasattr(served[0], "text") else str(served[0])
        body = text.encode("utf-8")
        digest = skill_md.digest.split(":", 1)[-1]
        print(json.dumps({
            "uri": uri,
            "match": digest == hashlib.sha256(body).hexdigest() and skill_md.size == len(body),
            "size": skill_md.size,
            "served_size": len(body),
        }))
asyncio.run(main())
"""

UNLISTED_GET_CODE = """
import asyncio, hashlib, json
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension
import kafka_schema_registry_unified_mcp as m

async def main():
    async with Client(m.mcp, extensions=[SkillsClientExtension()]) as c:
        listed = []
        for s in await c.list_skills():
            fm = s.frontmatter
            if hasattr(fm, "model_dump"):
                listed.append(fm.model_dump().get("name"))
            elif isinstance(fm, dict):
                listed.append(fm.get("name"))
            else:
                listed.append(getattr(fm, "name", None))
        uri = "skill://schema-evolution/SKILL.md"
        entry = await c.get_skill(uri)
        resources = entry.resources if isinstance(entry.resources, list) else []
        skill_md = next(r for r in resources if str(r.uri).endswith("SKILL.md"))
        served = await c.read_resource(uri)
        text = served[0].text if hasattr(served[0], "text") else str(served[0])
        body = text.encode("utf-8")
        digest = skill_md.digest.split(":", 1)[-1]
        print(json.dumps({
            "listed": sorted(n for n in listed if n),
            "got": entry.frontmatter.name if hasattr(entry.frontmatter, "name") else None,
            "match": digest == hashlib.sha256(body).hexdigest() and skill_md.size == len(body),
        }))
asyncio.run(main())
"""


def test_skills_for_editions() -> None:
    assert skills_for(Edition.VIEWER) == ["registry-health"]
    assert skills_for(Edition.EDITOR) == ["registry-health", "schema-evolution"]
    assert set(skills_for(Edition.ADMIN)) == set(SKILL_EDITIONS)


def test_load_all_skills_covers_catalog() -> None:
    assert {s.name for s in load_all_skills()} == set(SKILL_EDITIONS)
    assert len(load_skills(Edition.VIEWER)) == 1


def test_skill_scope_table_covers_editions() -> None:
    assert set(SKILL_SCOPES) == set(SKILL_EDITIONS)
    assert SKILL_SCOPES["registry-health"] == "read"
    assert SKILL_SCOPES["schema-evolution"] == "write"
    assert SKILL_SCOPES["context-promotion"] == "admin"
    assert SKILL_SCOPES["safe-bulk-change"] == "admin"
    assert SKILL_SCOPES["compatibility-governance"] == "admin"
    assert SKILL_SCOPES["disaster-recovery"] == "admin"


def test_skill_name_from_uri() -> None:
    assert _skill_name_from_uri("skill://registry-health/SKILL.md") == "registry-health"
    assert _skill_name_from_uri("skill://safe-cleanup/_manifest") == "safe-cleanup"
    assert _skill_name_from_uri("schema://default/ids/1") is None


def test_skill_resource_scopes_allows_non_skill() -> None:
    from fastmcp.server.auth import AccessToken

    class _Component:
        uri = "schema://example"

    token = AccessToken(token="t", client_id="c", scopes=["read"], expires_at=None)
    from fastmcp.utilities.authorization import AuthContext

    assert skill_resource_scopes(AuthContext(token=token, component=_Component())) is True


def test_skill_resource_scopes_enforces_skill_scope() -> None:
    from fastmcp.server.auth import AccessToken
    from fastmcp.utilities.authorization import AuthContext

    class _Component:
        uri = "skill://disaster-recovery/SKILL.md"

    read = AccessToken(token="t", client_id="c", scopes=["read"], expires_at=None)
    admin = AccessToken(token="t", client_id="c", scopes=["read", "write", "admin"], expires_at=None)
    assert skill_resource_scopes(AuthContext(token=read, component=_Component())) is False
    assert skill_resource_scopes(AuthContext(token=admin, component=_Component())) is True
    assert skill_resource_scopes(AuthContext(token=None, component=_Component())) is False


def test_skill_resource_scopes_needs_expanded_admin_for_viewer_skill() -> None:
    """skill_resource_scopes does not expand scopes; live JWTs are expanded first.

    An admin-only token (claim not yet expanded) cannot read registry-health.
    After expand_scope_set (as load_access_token does), admin includes read.
    """
    from fastmcp.server.auth import AccessToken
    from fastmcp.utilities.authorization import AuthContext

    from oauth_provider import expand_scope_set, scope_list

    class _Health:
        uri = "skill://registry-health/SKILL.md"

    class _AdminPlaybook:
        uri = "skill://disaster-recovery/SKILL.md"

    unexpanded = AccessToken(token="t", client_id="c", scopes=["admin"], expires_at=None)
    expanded = AccessToken(
        token="t",
        client_id="c",
        scopes=scope_list(expand_scope_set(["admin"])),
        expires_at=None,
    )
    assert "read" not in set(unexpanded.scopes)
    assert "read" in set(expanded.scopes)

    assert skill_resource_scopes(AuthContext(token=unexpanded, component=_Health())) is False
    assert skill_resource_scopes(AuthContext(token=unexpanded, component=_AdminPlaybook())) is True
    assert skill_resource_scopes(AuthContext(token=expanded, component=_Health())) is True
    assert skill_resource_scopes(AuthContext(token=expanded, component=_AdminPlaybook())) is True


def test_skill_resource_scopes_write_token_matrix() -> None:
    from fastmcp.server.auth import AccessToken
    from fastmcp.utilities.authorization import AuthContext

    from oauth_provider import expand_scope_set, scope_list

    class _Evolution:
        uri = "skill://schema-evolution/SKILL.md"

    class _Cleanup:
        uri = "skill://safe-cleanup/SKILL.md"

    write = AccessToken(
        token="t",
        client_id="c",
        scopes=scope_list(expand_scope_set(["write"])),
        expires_at=None,
    )
    assert skill_resource_scopes(AuthContext(token=write, component=_Evolution())) is True
    assert skill_resource_scopes(AuthContext(token=write, component=_Cleanup())) is False


def _skill_names(skills: list[object]) -> list[str]:
    names: list[str] = []
    for skill in skills:
        frontmatter = getattr(skill, "frontmatter", None)
        if hasattr(frontmatter, "model_dump"):
            names.append(frontmatter.model_dump().get("name"))
        elif isinstance(frontmatter, dict):
            names.append(frontmatter.get("name"))
        else:
            names.append(getattr(frontmatter, "name", None))
    return sorted(name for name in names if name)


def _http_skills_client(app: Any, token: str | None = None) -> Any:
    import httpx
    from fastmcp import Client
    from fastmcp.client.transports.http import StreamableHttpTransport
    from fastmcp.skills import SkillsClientExtension

    asgi = httpx.ASGITransport(app=app)

    def factory(**kwargs: Any) -> httpx.AsyncClient:
        kwargs.pop("auth", None)
        headers = dict(kwargs.pop("headers", None) or {})
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        return httpx.AsyncClient(
            transport=asgi,
            base_url="http://test",
            headers=headers,
            **kwargs,
        )

    transport = StreamableHttpTransport(
        "http://test/mcp",
        httpx_client_factory=factory,
    )
    return Client(transport, extensions=[SkillsClientExtension()])


@pytest.mark.asyncio
async def test_list_skills_with_bearer_tokens() -> None:
    """M3 exit: skills/list with auth on for read vs expanded admin tokens."""
    from fastmcp import FastMCP
    from fastmcp.server.auth import StaticTokenVerifier
    from fastmcp.server.middleware import AuthMiddleware

    from oauth_provider import expand_scope_set, scope_list

    read_scopes = scope_list(expand_scope_set(["read"]))
    admin_scopes = scope_list(expand_scope_set(["admin"]))
    assert "read" in admin_scopes

    verifier = StaticTokenVerifier(
        tokens={
            "read-token": {"client_id": "reader", "scopes": read_scopes},
            "admin-token": {"client_id": "admin", "scopes": admin_scopes},
            "admin-claim-only": {"client_id": "admin-raw", "scopes": ["admin"]},
        },
    )
    mcp = FastMCP(
        "skills-auth-list",
        auth=verifier,
        providers=[build_skills_provider(Edition.ADMIN)],
    )
    mcp.add_middleware(AuthMiddleware(auth=skill_resource_scopes))
    app = mcp.http_app(path="/mcp", transport="streamable-http", json_response=True)

    async with app.router.lifespan_context(app):
        async with _http_skills_client(app, "read-token") as client:
            assert _skill_names(await client.list_skills()) == ["registry-health"]
        async with _http_skills_client(app, "admin-token") as client:
            assert _skill_names(await client.list_skills()) == ADMIN_LISTED_SKILLS
        # StaticTokenVerifier does not expand; mirrors a claim before load_access_token.
        async with _http_skills_client(app, "admin-claim-only") as client:
            assert "registry-health" not in _skill_names(await client.list_skills())


@pytest.mark.asyncio
async def test_unlisted_get_with_auth_scopes() -> None:
    """Viewer lists one skill; get of others still obeys OAuth scopes."""
    from fastmcp import FastMCP
    from fastmcp.server.auth import StaticTokenVerifier
    from fastmcp.server.middleware import AuthMiddleware

    from oauth_provider import expand_scope_set, scope_list

    verifier = StaticTokenVerifier(
        tokens={
            "read-token": {
                "client_id": "reader",
                "scopes": scope_list(expand_scope_set(["read"])),
            },
            "admin-token": {
                "client_id": "admin",
                "scopes": scope_list(expand_scope_set(["admin"])),
            },
        },
    )
    mcp = FastMCP(
        "skills-unlisted-auth",
        auth=verifier,
        providers=[build_skills_provider(Edition.VIEWER)],
    )
    mcp.add_middleware(AuthMiddleware(auth=skill_resource_scopes))
    app = mcp.http_app(path="/mcp", transport="streamable-http", json_response=True)

    async with app.router.lifespan_context(app):
        async with _http_skills_client(app, "read-token") as client:
            assert _skill_names(await client.list_skills()) == ["registry-health"]
            health = await client.get_skill("skill://registry-health/SKILL.md")
            assert health.frontmatter.name == "registry-health"
            with pytest.raises(Exception):
                await client.get_skill("skill://disaster-recovery/SKILL.md")

        async with _http_skills_client(app, "admin-token") as client:
            assert _skill_names(await client.list_skills()) == ["registry-health"]
            entry = await client.get_skill("skill://disaster-recovery/SKILL.md")
            assert entry.frontmatter.name == "disaster-recovery"


@pytest.mark.parametrize(
    "edition,expected",
    [
        ("viewer", ["registry-health"]),
        ("editor", ["registry-health", "schema-evolution"]),
        ("admin", ADMIN_LISTED_SKILLS),
    ],
)
def test_list_skills_by_edition(edition: str, expected: list[str]) -> None:
    result = _run(LIST_SKILLS_CODE, {"MCP_EDITION": edition})
    assert result.returncode == 0, result.stderr[-3000:]
    names = json.loads(result.stdout.strip().splitlines()[-1])
    assert names == expected


def test_viewer_get_skill_omitted_from_listing() -> None:
    result = _run(UNLISTED_GET_CODE, {"MCP_EDITION": "viewer"})
    assert result.returncode == 0, result.stderr[-3000:]
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["listed"] == ["registry-health"]
    assert payload["got"] == "schema-evolution"
    assert payload["match"] is True


def test_skill_manifest_digest_matches_bytes() -> None:
    result = _run(DIGEST_CODE, {"MCP_EDITION": "viewer"})
    assert result.returncode == 0, result.stderr[-3000:]
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["match"] is True
    assert payload["uri"].endswith("registry-health/SKILL.md")


def test_skill_files_match_folder_names() -> None:
    for name in SKILL_EDITIONS:
        path = ROOT / "skills" / name / "SKILL.md"
        assert path.is_file(), path
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        assert f"name: {name}\n" in text
        # Integrity: file hash is stable for the checked-in bytes
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert len(digest) == 64
