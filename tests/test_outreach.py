from __future__ import annotations

import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

import outreach

ROOT = Path(__file__).resolve().parent.parent


def _sample_cfg() -> dict:
    return yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))


def test_prompt_text_calculates_remaining_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _sample_cfg()
    monkeypatch.setattr(
        outreach,
        "used_today",
        lambda _c: {"linkedin_invites": 0, "linkedin_messages": 0, "reddit_messages": 3, "emails": 12},
    )
    rendered, left = outreach.prompt_text(
        cfg,
        "prompts/prompt-hermes.md",
        "outreach-20261217-1000",
        datetime(2026, 12, 17, 10, 55, tzinfo=timezone.utc),
        55,
    )
    assert left == {"linkedin_invites": 0, "linkedin_messages": 0, "reddit_messages": 7, "emails": 28}
    assert "Reddit messages 7, emails 28" in rendered


def test_usage_block_respects_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _sample_cfg()
    monkeypatch.setattr(
        outreach,
        "claude_usage",
        lambda: [("Current session", 40, "14:00"), ("Current week", 96, "Mon")],
    )
    assert outreach.usage_block(cfg) == ("Current week", 96, "Mon")

    monkeypatch.setattr(outreach, "claude_usage", lambda: [("Current session", 40, "14:00")])
    assert outreach.usage_block(cfg) is None


def test_send_emails_parses_subject_and_handles_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _sample_cfg()
    monkeypatch.setattr(
        outreach,
        "used_today",
        lambda _c: {"linkedin_invites": 0, "linkedin_messages": 0, "reddit_messages": 0, "emails": 0},
    )
    pages = [
        {
            "id": "page-ok",
            "properties": {
                "Email": {"email": "contact@example.com"},
                "Draft": {"rich_text": [{"plain_text": "Subject: Hello there\n\nShort note."}]},
            },
        },
        {
            "id": "page-bad",
            "properties": {
                "Email": {"email": "missing-subject@example.com"},
                "Draft": {"rich_text": [{"plain_text": "No subject header here"}]},
            },
        },
    ]
    monkeypatch.setattr(outreach, "rows", lambda _c, _f: pages)
    sent_calls = []
    monkeypatch.setattr(outreach, "smtp_send", lambda _c, to, subj, body: sent_calls.append((to, subj, body)))
    patched = []
    monkeypatch.setattr(outreach, "notion", lambda method, path, body=None: patched.append((method, path, body)) or {})

    sent, failed = outreach.send_emails(cfg)
    assert (sent, failed) == (1, 1)
    assert sent_calls == [("contact@example.com", "Hello there", "Short note.")]
    assert patched[0][2]["properties"]["Status"]["select"]["name"] == "Sent"
    assert patched[1][2]["properties"]["Status"]["select"]["name"] == "Failed"


def test_clean_closes_duplicates_and_stale_tabs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cfg = _sample_cfg()
    monkeypatch.setattr(outreach, "STATE", tmp_path)
    monkeypatch.setattr(outreach, "RUN", tmp_path / "run.json")
    monkeypatch.setattr(outreach, "HOLD", tmp_path / "hold")
    monkeypatch.setattr(outreach, "LOG", tmp_path / "runs.log")

    old_ts = time.time() - 3600
    (tmp_path / "tab_seen.json").write_text(
        json.dumps(
            {
                "t1": {"url": "https://example.com/a", "since": old_ts},
                "t2": {"url": "https://example.com/a", "since": time.time() - 10},
                "t3": {"url": "about:blank", "since": old_ts},
            }
        ),
        encoding="utf-8",
    )
    pages_payload = [
        {"id": "t1", "type": "page", "url": "https://example.com/a"},
        {"id": "t2", "type": "page", "url": "https://example.com/a"},
        {"id": "t3", "type": "page", "url": "about:blank"},
    ]
    closed_ids = []

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    def fake_urlopen(url: str, timeout: int = 10):
        if url.endswith("/json/list"):
            return _FakeResp(json.dumps(pages_payload).encode("utf-8"))
        closed_ids.append(url.rsplit("/", 1)[-1])
        return _FakeResp(b"ok")

    monkeypatch.setattr(outreach.urllib.request, "urlopen", fake_urlopen)
    closed = outreach.clean(cfg)
    assert len(closed) == 2
    assert set(closed_ids) == {"t1", "t3"}
