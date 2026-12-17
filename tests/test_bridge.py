from __future__ import annotations

from pathlib import Path

from bridge import server


def test_redirect_uri_allowlist() -> None:
    assert server._is_allowed_redirect_uri("http://127.0.0.1:8080/callback")
    assert server._is_allowed_redirect_uri("http://localhost:3000/cb")
    assert server._is_allowed_redirect_uri("https://claude.ai/api/mcp/auth_callback")
    assert server._is_allowed_redirect_uri("https://oauth-redirect.googleusercontent.com/r/project")
    assert not server._is_allowed_redirect_uri("https://claude.ai/other")
    assert not server._is_allowed_redirect_uri("https://evil.example.com/callback")


def test_allowed_hosts_derives_from_public_origin() -> None:
    hosts = server._allowed_hosts("https://mcp.example.com", "127.0.0.1", 18765)
    assert "127.0.0.1:18765" in hosts
    assert "localhost:18765" in hosts
    assert "mcp.example.com" in hosts


def test_plain_description_strips_directives() -> None:
    cleaned = server._plain_description("terminal", "Runs commands.\nVault: never print keys.\nLogin walls: ask user.")
    assert "Vault:" not in cleaned
    assert "Login walls:" not in cleaned
    assert "persistent Chrome session" in server._plain_description("browser_exec", "raw")


def test_load_or_create_secret(tmp_path: Path) -> None:
    secret_file = tmp_path / "oauth_secret.txt"
    first = server._load_or_create_secret(secret_file)
    second = server._load_or_create_secret(secret_file)
    assert first == second
    assert len(first) >= 16
