"""Registry credentials must not appear in migrate_context results."""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote

import pytest

from migration_tools import migrate_context_tool
from schema_registry_common import (
    GuardedSession,
    RegistryConfig,
    ViewOnlyError,
    public_error_message,
    redact_url_userinfo,
)
from schema_validation import create_error_response

SOURCE_PASSWORD = "p'a\"ss$w;rd&`x"
DEST_PASSWORD = "dest-only-secret-value"
URL_USER = "url-user"
URL_PASSWORD = "url-embedded-secret"
SOURCE_URL = "https://url-user:url-embedded-secret@source.example:8443/apis?api_key=query-secret&keep=1"
DEST_URL = "https://other-user:dest-url-secret@dest.example:8082/registry"
PLAIN_URL = "http://plain.example:8081"


class _Config:
    def __init__(self, url: str, user: str = "", password: str = "") -> None:
        self.url = url
        self.user = user
        self.password = password


class _Client:
    def __init__(self, url: str, user: str = "", password: str = "") -> None:
        self.config = _Config(url, user, password)


class _Manager:
    def __init__(self, registries: dict[str, _Client]) -> None:
        self._registries = registries

    def get_registry(self, name: str) -> _Client | None:
        return self._registries.get(name)


def _strings(value: Any) -> list[str]:
    """Every string stored in a tool result."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        found: list[str] = []
        for item in value.values():
            found.extend(_strings(item))
        return found
    if isinstance(value, list):
        found = []
        for item in value:
            found.extend(_strings(item))
        return found
    return []


def _assert_absent(result: dict[str, Any], secrets: list[str]) -> None:
    """The secret is absent from the JSON document and from every string."""
    serialized = json.dumps(result)
    texts = _strings(result)
    for secret in secrets:
        encoded = quote(secret, safe="")
        escaped = json.dumps(secret)[1:-1]
        assert escaped not in serialized
        assert encoded not in serialized
        assert all(secret not in text and encoded not in text for text in texts)


async def _migrate(manager: _Manager, **overrides: Any) -> dict[str, Any]:
    arguments: dict[str, Any] = {
        "source_registry": "source",
        "target_registry": "dest",
        "context": "payments",
        "target_context": "payments-prod",
        "preserve_ids": True,
        "dry_run": True,
        "migrate_all_versions": True,
        "registry_manager": manager,
        "registry_mode": "multi",
    }
    arguments.update(overrides)
    return await migrate_context_tool(**arguments)


def _flags(command: str, name: str) -> bool:
    """True when the command passes the variable by name and not by value."""
    return f"-e {name}" in command and f"-e {name}=" not in command


@pytest.mark.asyncio
async def test_both_registries_omit_passwords_and_url_userinfo() -> None:
    """Two registries: config passwords and URL credentials stay out of the result."""
    manager = _Manager(
        {
            "source": _Client(SOURCE_URL, user="source_user", password=SOURCE_PASSWORD),
            "dest": _Client(DEST_URL, user="dest_user", password=DEST_PASSWORD),
        }
    )
    result = await _migrate(manager)
    secrets = [
        SOURCE_PASSWORD,
        DEST_PASSWORD,
        URL_USER,
        URL_PASSWORD,
        "other-user",
        "dest-url-secret",
        "query-secret",
    ]
    _assert_absent(result, secrets)

    command = result["docker_command"]
    assert _flags(command, "SOURCE_PASSWORD")
    assert _flags(command, "DEST_PASSWORD")
    assert "SOURCE_USERNAME=source_user" in command
    assert "DEST_USERNAME=dest_user" in command
    assert "SOURCE_SCHEMA_REGISTRY_URL=https://source.example:8443/apis?keep=1" in command
    assert "DEST_SCHEMA_REGISTRY_URL=https://dest.example:8082/registry" in command
    assert result["migration_details"]["source"]["url"] == "https://source.example:8443/apis?keep=1"
    assert result["migration_details"]["target"]["url"] == "https://dest.example:8082/registry"
    assert "SOURCE_PASSWORD" in result["env_variables"]
    assert "DEST_PASSWORD" in result["env_variables"]
    assert all("=" not in item or not item.endswith(SOURCE_PASSWORD) for item in result["env_variables"])
    instructions = "\n".join(result["instructions"])
    assert "Export SOURCE_PASSWORD and DEST_PASSWORD in your shell before running the command." in instructions
    assert command in instructions
    assert set(result) == {
        "message",
        "reason",
        "tool",
        "documentation",
        "docker_hub",
        "docker_docs",
        "migration_details",
        "docker_command",
        "instructions",
        "env_variables",
        "warnings",
        "status",
        "source_registry",
        "target_registry",
        "dry_run",
        "registry_mode",
        "mcp_protocol_version",
        "_links",
        "_validation",
    }


@pytest.mark.asyncio
async def test_source_password_only_is_passed_by_name() -> None:
    """One registry with a password does not put that password in the result."""
    manager = _Manager(
        {
            "source": _Client(PLAIN_URL, user="source_user", password=SOURCE_PASSWORD),
            "dest": _Client("http://dest.example:8082", user="dest_user", password=""),
        }
    )
    result = await _migrate(manager)
    _assert_absent(result, [SOURCE_PASSWORD])
    command = result["docker_command"]
    assert _flags(command, "SOURCE_PASSWORD")
    assert "-e DEST_PASSWORD" not in command
    instructions = "\n".join(result["instructions"])
    assert "Export SOURCE_PASSWORD in your shell before running the command." in instructions
    assert "DEST_PASSWORD" not in instructions


@pytest.mark.asyncio
async def test_dest_password_and_source_url_credentials_are_omitted() -> None:
    """A destination password and source URL userinfo are both passed by name."""
    manager = _Manager(
        {
            "source": _Client(SOURCE_URL),
            "dest": _Client(PLAIN_URL, user="dest_user", password=DEST_PASSWORD),
        }
    )
    result = await _migrate(manager)
    _assert_absent(result, [DEST_PASSWORD, URL_USER, URL_PASSWORD, "query-secret"])
    command = result["docker_command"]
    assert _flags(command, "SOURCE_USERNAME")
    assert _flags(command, "SOURCE_PASSWORD")
    assert _flags(command, "DEST_PASSWORD")
    assert "SOURCE_USERNAME=" not in command
    assert "https://source.example:8443/apis?keep=1" in command
    instructions = "\n".join(result["instructions"])
    assert "in your shell before running the command." in instructions
    assert URL_PASSWORD not in instructions


def test_redact_url_userinfo_keeps_host_and_drops_secrets() -> None:
    """Shown registry URLs keep the address and drop embedded credentials."""
    assert redact_url_userinfo(SOURCE_URL) == "https://source.example:8443/apis?keep=1"
    assert redact_url_userinfo("https://user:p@ss@host:8081/path") == "https://host:8081/path"
    ipv6 = "https://user:token@[2001:db8::1]:4318/v1"
    assert redact_url_userinfo(ipv6) == "https://[2001:db8::1]:4318/v1"
    assert redact_url_userinfo(PLAIN_URL) == PLAIN_URL
    message = public_error_message(
        "404 Client Error: Not Found for url: https://url-user:url-embedded-secret@source.example/subjects"
    )
    assert "url-embedded-secret" not in message
    assert "https://source.example/subjects" in message


def test_registry_config_dict_and_viewonly_error_hide_userinfo() -> None:
    """Registry info and VIEWONLY errors do not repeat URL credentials."""
    config = RegistryConfig(
        name="dev",
        url=SOURCE_URL,
        user="source_user",
        password=SOURCE_PASSWORD,
        viewonly=True,
    )
    data = config.to_dict()
    _assert_absent(data, [SOURCE_PASSWORD, URL_USER, URL_PASSWORD, "query-secret"])
    assert data["password"] == "***MASKED***"
    assert data["url"] == "https://source.example:8443/apis?keep=1"
    assert SOURCE_PASSWORD not in repr(config)
    assert URL_PASSWORD not in str(config)

    session = GuardedSession(config)
    with pytest.raises(ViewOnlyError) as caught:
        session.delete(f"{SOURCE_URL}/subjects/orders")
    assert URL_PASSWORD not in str(caught.value)
    assert SOURCE_PASSWORD not in str(caught.value)


def test_error_response_drops_url_credentials() -> None:
    """Tool error text does not include credentials from a request URL."""
    result = create_error_response(
        "503 Server Error: for url: https://url-user:url-embedded-secret@source.example/subjects",
        details={"upstream": SOURCE_URL},
        error_code="UPSTREAM",
        registry_mode="multi",
    )
    _assert_absent(result, [URL_USER, URL_PASSWORD])
    assert "https://source.example/subjects" in result["error"]


def test_log_records_drop_url_userinfo(caplog: pytest.LogCaptureFixture) -> None:
    """Log messages, arguments, and tracebacks do not keep URL passwords."""
    secret = "log-password-value"
    url = f"https://user:{secret}@registry.example:8081/subjects"
    logger = logging.getLogger("test.migrate.credentials")
    with caplog.at_level(logging.INFO):
        logger.info("connecting to %s", url)
        try:
            raise RuntimeError(f"request failed for {url}")
        except RuntimeError:
            logger.exception("registry request failed")
    assert secret not in caplog.text
    assert "registry.example:8081" in caplog.text
