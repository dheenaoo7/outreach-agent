from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import notion

ROOT = Path(__file__).resolve().parent.parent


def test_config_example_has_required_keys() -> None:
    cfg = yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))
    for key in ("enabled", "timezone", "cdp", "data_source", "limits", "engine", "hermes"):
        assert key in cfg
    for ch in ("linkedin_invites", "linkedin_messages", "reddit_messages", "emails"):
        assert ch in cfg["limits"]


def test_prompt_templates_format_cleanly() -> None:
    cfg = yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))
    context = {
        "run_id": "outreach-20261216-1000",
        "deadline": "10:55",
        "tz_label": cfg["tz_label"],
        "minutes": 55,
        "plugin": cfg["plugin_name"],
        "owner_name": cfg["owner_name"],
        "google_account": cfg["google_account"],
        "outreach_dir": "~/outreach",
        "ds": cfg["data_source"],
        "facts_block_id": cfg["facts_block_id"],
        "pitch": cfg["pitch"],
        "target_region": cfg["target_region"],
        "li_invites": 5,
        "li_messages": 5,
        "reddit": 10,
        "emails": 40,
    }
    for rel in ("prompts/prompt-hermes.md", "prompts/prompt-chatgpt.md"):
        rendered = (ROOT / rel).read_text(encoding="utf-8").format(**context)
        assert "outreach-20261216-1000" in rendered
        assert "{" not in rendered and "}" not in rendered


def test_notion_get_api_key_prefers_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOTION_API_KEY", "test-token-value")
    assert notion.get_api_key() == "test-token-value"


def test_notion_get_api_key_reads_env_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("NOTION_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("OTHER=1\nNOTION_API_KEY='file-token-value'\n", encoding="utf-8")
    monkeypatch.setenv("NOTION_ENV_FILE", str(env_file))
    assert notion.get_api_key() == "file-token-value"
