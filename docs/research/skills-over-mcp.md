# Skills over MCP (SEP-2640) — investigation

> Date: 2026-11-29. Investigation note.
> Companion: [v3.3 roadmap](../v3.3-roadmap.md).
> Tracker: [#229](https://github.com/aywengo/kafka-schema-reg-mcp/issues/229)
> ([M1](https://github.com/aywengo/kafka-schema-reg-mcp/issues/230) ·
> [M2](https://github.com/aywengo/kafka-schema-reg-mcp/issues/231) ·
> [M3](https://github.com/aywengo/kafka-schema-reg-mcp/issues/232) ·
> [M4](https://github.com/aywengo/kafka-schema-reg-mcp/issues/233)).
>
> **Implementation update (PR #235 / #236):** `requires-python>=3.11`, FastMCP
> 4.2.6, and the playbooks are on `main` (eight after #239). Unlisted
> `skills/get` uses `EditionSkillCatalogProvider` (load all; list by edition).
> Sections below keep investigation-time evidence unless marked.

## Verdict

| | |
|---|---|
| Feasible | **Yes.** The server already negotiates `2026-07-28`. Skills are an additive FastMCP provider. |
| Effort | **M.** Provider + five static skills are small. Cost is FastMCP 4.1.3 → 4.2.6, `requires-python` 3.10 → 3.11, and edition/auth scoping. |
| Risk | **Medium.** Skills do not rewrite tools. FastMCP 4.2.0–4.2.6 changes auth, tasks, and modern-connection capabilities. |

**Recommended approach:** use FastMCP `SkillsDirectoryProvider` / `SkillCatalogProvider` on 4.2.6. Do not vendor unreleased `mcp.server.skills.Skills`. Do not use the deprecated 4.1 skills API.

## 1. Current state of our server

### Versions

| Pin / lock | Value | Evidence |
|---|---|---|
| `pyproject.toml` (at investigation) | `fastmcp[tasks]>=4.1,<5`, `fastmcp-tasks>=4.1,<5`, `mcp>=2.2,<3`, `requires-python>=3.10` | Pre-#235 snapshot |
| `pyproject.toml` (after PR #235) | `fastmcp[tasks]>=4.2.6,<4.3`, `fastmcp-tasks>=4.2.6,<4.3`, `requires-python>=3.11` | [`pyproject.toml`](../../pyproject.toml) |
| `uv.lock` (at investigation) | `fastmcp` / `fastmcp-slim` / `fastmcp-tasks` **4.1.3** (2026-10-20), `mcp` **2.3.0** (2026-10-02) | Pre-#235 |
| `uv.lock` (after PR #235) | `fastmcp` **4.2.6**, `pydocket` **0.33.1**, `mcp` **2.3.0** | [`uv.lock`](../../uv.lock) |

### Transport, auth, composition

- **stdio:** [`kafka_schema_registry_unified_mcp.py`](../../kafka_schema_registry_unified_mcp.py) calls `mcp.run()` with no transport arg (FastMCP default stdio).
- **streamable HTTP:** [`remote-mcp-server.py`](../../remote-mcp-server.py) forces `transport="streamable-http"` on `MCP_PATH` (default `/mcp`). Helm uses the same.
- **Auth:** [`oauth_provider.py`](../../oauth_provider.py) `get_fastmcp_config` sets `auth` to `OAuth21BearerAuthProvider` when `ENABLE_AUTH` is on. [`edition_gate.py`](../../edition_gate.py) attaches `require_scopes` to tools and `read` to resources registered through `EditionGate.resource`. After PR #235, skill resources are gated by `AuthMiddleware(auth=skill_resource_scopes)` instead of that decorator.
- **Providers / mount / proxy:** At investigation there were no FastMCP skill providers. PR #235 adds skills; #236 uses `EditionSkillCatalogProvider` (subclass of `SkillCatalogProvider`). [`fleet.py`](../../fleet.py) `FrontRouter` still dispatches **tool calls** only; it does not proxy `skills/list` or `skills/get`.

### Protocol revision

[`protocol_version.py`](../../protocol_version.py) sets `DEFAULT_PROTOCOL_VERSION = "2026-07-28"`. Changelog `3.0.0-rc.1` states one process serves `2026-07-28` and `2025-11-25` and no longer installs its own protocol-version middleware. **We already support `2026-07-28`.** At investigation time we did not declare `io.modelcontextprotocol/skills`; PR #235 adds the provider.

[`tracing.py`](../../tracing.py) `TraceContextMiddleware` reads `traceparent` only. It does not rewrite `mcp-protocol-version` or `Authorization`.

## 2. Upgrade path

### Required FastMCP version

`fastmcp.skills.provider.SkillsDirectoryProvider` / `SkillCatalogProvider` ship in **FastMCP ≥ 4.2.0** ([Skills over MCP](https://gofastmcp.com/docs/servers/skills), [v4.2.0](https://github.com/PrefectHQ/fastmcp/releases/tag/v4.2.0)). Latest stable checked: **4.2.6** (2026-11-25). **4.2.7a1** exists the same day — do not pin the alpha. Upgrade guide: [from FastMCP 4.1](https://gofastmcp.com/docs/getting-started/upgrading/from-fastmcp-4-1). Changelog: [gofastmcp.com/docs/changelog](https://gofastmcp.com/docs/changelog).

### Breaking changes that touch us

| Change | Impact | Source |
|---|---|---|
| Python **3.11+** | On 3.10, installers stay on 4.1.x. Raise `requires-python`. CI already uses 3.11; Docker image is `python:3.14`. Done in PR #235 (`AGENTS.md` updated). | [#6377](https://github.com/PrefectHQ/fastmcp/pull/6377), upgrade guide |
| 4.1 skills API deprecated, removed in 4.3 | We do not import `fastmcp.server.providers.skills`. No migration of our code. | [PR 6280](https://github.com/PrefectHQ/fastmcp/pull/6280) |
| Authlib no longer installed with FastMCP (4.2.6) | We do not import `authlib`. | [v4.2.6](https://github.com/PrefectHQ/fastmcp/releases/tag/v4.2.6) |
| `fastmcp-tasks` needs `pydocket>=0.29.1` (4.2.3) | We floor `pydocket>=0.26.0` today. Raise with the bump. | changelog 4.2.3 |
| JWT `nbf` / OAuth hardening (4.2.1) | Retest our custom `JWTVerifier`. | changelog 4.2.1 |
| `subscriptions/listen` on for modern connections (4.2.5) | Handshake-era unchanged. Retest `server/discover`. | changelog 4.2.5 |
| Higher `opentelemetry-api` floor (4.2.1) | We already depend on OTel SDK/exporter. Retest tracing. | changelog 4.2.1 |

4.1 URI nuance (for completeness only): 4.1.2+ used `skill://<name>/SKILL.md` but also published `skill://<name>/_manifest`, keyed discovery by name, and needed `experimental_skills=True` + `SkillsExtension`. Deprecated in 4.2 / removed in 4.3 ([issue 5016](https://github.com/PrefectHQ/fastmcp/issues/5016)). We never used it.

### Official Python SDK skills extension

`mcp.server.skills.Skills` landed in [python-sdk#3485](https://github.com/modelcontextprotocol/python-sdk/pull/3485) (merged 2026-10-11) and is **not in a PyPI release**. Latest release remains **mcp 2.3.0** (2026-10-02), which we lock. Confirmed by [ext-skills implementations](https://github.com/modelcontextprotocol/ext-skills/blob/main/docs/implementations.md). Prefer the FastMCP provider over vendoring SDK `main`.

### Scratch dry-run (2026-11-29)

Scratch dir: `/tmp/skills-mcp-l6AreM/dryrun` (outside the repo). Python 3.11.13. Patched pins: `fastmcp[tasks]>=4.2.6,<4.3`, `fastmcp-tasks>=4.2.6,<4.3`, `pydocket>=0.29.1`, `requires-python>=3.11`.

```text
Resolved 98 packages in 600ms
Would install 98 packages
 + fastmcp==4.2.6
 + fastmcp-slim==4.2.6
 + fastmcp-tasks==4.2.6
 + mcp==2.3.0
 + pydocket==0.33.1
 + opentelemetry-api==1.45.2
 + opentelemetry-sdk==1.45.2
 + joserfc==1.8.0
 + jaraco-context==6.1.2
```

No conflict. `authlib` is absent from the resolve (expected on 4.2.6). Editable `-e .` failed only because the scratch copy lacked packaging files (`README.md`); the package-pin resolve is the evidence.

## 3. Skill content candidates

Static playbooks. Spec: [agentskills.io/specification](https://agentskills.io/specification) (`name` matches folder; `[a-z0-9-]`; 1–64 chars). Full drafts and tool gates: [v3.3 roadmap](../v3.3-roadmap.md).

| Skill | Edition | Scope | Tools |
|---|---|---|---|
| `registry-health` | viewer | `read` | `get_registry_insights`, `get_global_config`, `list_subjects`, `check_compatibility` |
| `schema-evolution` | editor | `write` | `get_schema`, `check_compatibility`, `guided_schema_evolution`, `register_schema` |
| `cross-registry-migration` | admin | `admin` | `compare_registries`, `find_missing_schemas`, `export_subject`, `migrate_schema` |
| `disaster-recovery` | admin | `admin` | `guided_disaster_recovery`, `export_global`, `export_context`, `restore_bundle` |
| `safe-cleanup` | admin | `admin` | `preview_bulk_operation`, `guided_context_reorganization`, `clear_context_batch`, `delete_subject` |

Dynamic / per-user content is not required. Use `SkillsDirectoryProvider`, or a startup `SkillCatalogProvider` that loads only the folders for `MCP_EDITION`. Scope admin playbooks with FastMCP `AuthMiddleware` when auth is on ([skills auth](https://gofastmcp.com/docs/servers/skills)). Existing prompts in [`mcp_prompts.py`](../../mcp_prompts.py) stay.

## 4. Prototype (scratch copy)

Scratch dir: `/tmp/skills-mcp-l6AreM/prototype`. Installed `fastmcp[tasks]==4.2.6`. Used a `SkillCatalogProvider` subclass that lists only `hello-skill` while still serving `hidden-skill` via `skills/get` (overrides `_list_skill_entries`). Also verified `SkillsDirectoryProvider` with `fastmcp list`.

### Results

| Check | Result |
|---|---|
| `fastmcp list server_dir.py --skills` | Lists both skills under `skill://…/SKILL.md` |
| `fastmcp list server.py --skills` (partial catalog) | Lists only `hello-skill` |
| `client.list_skills()` | `["hello-skill"]` |
| `client.get_skill("skill://hello-skill/SKILL.md")` | OK |
| `client.get_skill("skill://hidden-skill/SKILL.md")` | OK while absent from listing |
| Manifest `sha256` / `size` vs `resources/read` | Match (`sha256:adda45e55e5eb3bc9dabdf4f0f629d21fca4c97816d7daf247b9b30230356621`, size 179) |
| `client.read_skill(...)` | Returns `SKILL.md` |
| Existing tool `echo` | Still returns `"ping"` |
| Existing resource `proto://status` | Still returns `"ok"` |

## 5. Host compatibility

| Host | Need | Source |
|---|---|---|
| Claude Code | v2.1.331+. MCP skills ignore `allowed-tools`, hooks, `!`, `@`. Skill-name allow rules do not skip the MCP skill prompt; rules are per server. Team/Enterprise `/login`: skills off unless managed `disableDirectMcpSkills: false`. | [skills](https://code.claude.com/docs/en/skills), [permissions](https://code.claude.com/docs/en/permissions), [settings](https://code.claude.com/docs/en/settings-reference) |
| VS Code Copilot | 1.147+, `chat.agentHost.mcpSkills.enabled`, HTTP transport, `~/.copilot/mcp-config.json` (`type: http`). User approves loading instructions once or always. | [VS Code post](https://techcommunity.microsoft.com/blog/azuredevcommunityblog/skills-over-mcp-are-now-available-in-vs-code/4574580) (2026-11-18) |

The `/<server>:<skill>` slash form from secondary write-ups is **not** confirmed in the fetched Claude Code skills page. Do not document that string until primary docs say it.

### Silent blockers

- Auth on → `skills/list` returns 401 without a bearer (same as every other MCP method). Expected.
- `2025-11-25` sessions have no `extensions` capability → no skill discovery ([SEP-2640](https://modelcontextprotocol.io/seps/2640-skills-extension), [extension overview](https://modelcontextprotocol.io/extensions/skills/overview)). FastMCP serves skills discovery on modern protocol versions ([issue 5016](https://github.com/PrefectHQ/fastmcp/issues/5016)).
- Org policy `disableDirectMcpSkills`.
- Viewer edition advertising admin playbooks for tools that are not registered.
- Our tracing middleware and fleet front do not strip `mcp-protocol-version`.
- VS Code’s documented path is HTTP. Claude Code’s page does not restrict transport. Our stdio and streamable-HTTP entry points both speak JSON-RPC.

## 6. Security and operations

- Skills are third-party instructions. Review skill diffs in the same PR as the server release. Each byte change changes the manifest `sha256` and forces Claude Code to re-approve that skill version.
- Bodies name tools and gates only. No registry URLs, passwords, or internal hostnames.
- Claude Code ignores `allowed-tools` on MCP skills, so every write gate is prose (`dry_run=true`, `apply` stays false until the user confirms).
- Auth-scope skill resources with the same scopes as the tools they describe (`read` / `write` / `admin`).

### Alternatives

| Option | Recommendation |
|---|---|
| (a) FastMCP `SkillsDirectoryProvider` / `SkillCatalogProvider` | **Preferred.** Matches SEP-2640, ships in 4.2.6, tested in the scratch prototype. |
| (b) Raw `mcp.server.skills.Skills` | Blocked until an `mcp` release after 2.3.0. |
| (c) Prompts / plain resources only | Keep prompts for Claude Desktop guides. They do not give `skills/list`, hashed manifests, or host skill UIs. |

## Recommended migration and rollback

1. **M1:** `requires-python>=3.11`; pin `fastmcp[tasks]` and `fastmcp-tasks` to `>=4.2.6,<4.3`; raise `pydocket>=0.29.1`. Re-run the suite (tasks, JWT `nbf`, tracing, `subscriptions/listen`). No skills on the wire yet.
2. **M2:** Add provider + `registry-health` only. Serve in-process on front and shard. Do not rely on `FrontRouter` for skills.
3. **M3:** Add the four write playbooks; edition filter + auth scopes.
4. **M4:** Host docs + release `3.3.0`.

**Rollback:** remove the provider and skill folders; pin FastMCP / fastmcp-tasks back to 4.1.3; revert the Python floor in the same change. Skills leave the wire when the provider is gone.

## Open questions and blockers

### Confirmed

- Locked versions, transports, protocol `2026-07-28`, no current skills provider.
- Python 3.11 gate for FastMCP 4.2.
- Official SDK skills extension not released on PyPI.
- Host version floors above.
- Scratch resolve to 4.2.6 is clean; prototype list/get/read, unlisted `skills/get`, and digest match succeed; tools/resources still work beside the provider.

### Assumed (implementation will prove)

- Product suite stays green after the 4.2.6 bump (tasks, OAuth, tracing).
- Edition/auth filtering with `AuthMiddleware` matches the token matrix in the roadmap.

### Unconfirmed

- Exact Claude Code slash label for an MCP skill.
- Whether Claude Desktop (vs Claude Code) loads MCP skills.
- Live host behaviour against our OAuth protected-resource metadata.

## Reproduce the prototype

```bash
SCRATCH=$(mktemp -d /tmp/skills-mcp-XXXXXX)
PROTO="$SCRATCH/prototype"
mkdir -p "$PROTO/skills/hello-skill" "$PROTO/skills/hidden-skill"
cd "$PROTO"

uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install "fastmcp[tasks]==4.2.6"

# Write SKILL.md files, server.py / server_dir.py / verify.py as in
# /tmp/skills-mcp-l6AreM/prototype from the 2026-11-29 run, then:

fastmcp list server_dir.py --skills
fastmcp list server.py --skills
python verify.py
```

Dry-run resolve:

```bash
uv venv --python 3.11 /tmp/skills-mcp-dryrun/.venv
source /tmp/skills-mcp-dryrun/.venv/bin/activate
uv pip install --dry-run \
  "fastmcp[tasks]>=4.2.6,<4.3" \
  "fastmcp-tasks>=4.2.6,<4.3" \
  "pydocket>=0.29.1" \
  "mcp>=2.2,<3" \
  "httpx>=0.27.0" \
  "joserfc>=1.7,<2" \
  "jaraco-context>=6.1.2" \
  "opentelemetry-sdk>=1.27,<2" \
  "opentelemetry-exporter-otlp-proto-http>=1.27,<2"
```
