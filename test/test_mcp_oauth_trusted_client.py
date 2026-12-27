"""Auto-approval at registration covers the configured origins only, compared whole."""

import pytest

from blueprints.mcp_oauth import _is_trusted_client

CALLBACK = "https://claude.ai/api/mcp/auth_callback"


@pytest.fixture(autouse=True)
def origins(monkeypatch):
    monkeypatch.setenv("MCP_HTTP_CORS_ORIGINS", "https://claude.ai, https://chatgpt.com/")


@pytest.mark.parametrize(
    "uris",
    [
        [CALLBACK],
        ["https://chatgpt.com/connector_platform_oauth_redirect"],
        ["HTTPS://Claude.AI/api/mcp/auth_callback"],
        [CALLBACK, "https://chatgpt.com/cb"],
    ],
)
def test_configured_origin_is_trusted(uris):
    assert _is_trusted_client(uris)


@pytest.mark.parametrize(
    "uri",
    [
        "https://claude.ai.evil.example/cb",
        "https://claude.aievil.example/cb",
        "https://claude.ai@evil.example/cb",
        "https://claude.ai:pw@evil.example/cb",
        "https://evil.example\\@claude.ai/cb",
        "https://claude.ai\t.evil.example/cb",
        "https://evil.example/https://claude.ai/cb",
        "https://sub.claude.ai/cb",
        "https://claude.ai:8443/cb",
        "http://claude.ai/cb",
        "https://[claude.ai/cb",
        "claude.ai/cb",
        "",
    ],
)
def test_other_address_is_not_trusted(uri):
    assert not _is_trusted_client([uri])
    assert not _is_trusted_client([CALLBACK, uri])


def test_nothing_is_trusted_without_origins_or_uris(monkeypatch):
    assert not _is_trusted_client([])
    for value in ("", " , ", "claude.ai"):
        monkeypatch.setenv("MCP_HTTP_CORS_ORIGINS", value)
        assert not _is_trusted_client([CALLBACK])
        assert not _is_trusted_client(["", "claude.ai/cb"])
