#!/usr/bin/env python3
"""Minimal Notion API CLI without exposing the API key to prompts: notion.py METHOD PATH [JSON_BODY]

  notion.py GET pages/<id>
  notion.py GET blocks/<id>/children?page_size=100
  notion.py POST data_sources/<id>/query '{"filter": ...}'
  notion.py PATCH pages/<id> '{"properties": ...}'
  notion.py POST pages '{"parent": ..., "properties": ...}'
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

NOTION_VERSION = "2025-09-03"
DEFAULT_ENV_PATH = Path.home() / ".hermes" / ".env"


def get_api_key() -> str:
    env_key = os.environ.get("NOTION_API_KEY", "").strip()
    if env_key:
        return env_key
    env_file = Path(os.environ.get("NOTION_ENV_FILE", str(DEFAULT_ENV_PATH))).expanduser()
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "NOTION_API_KEY":
                val = v.strip().strip("'\"")
                if val:
                    return val
    sys.exit("NOTION_API_KEY missing (set NOTION_API_KEY or configure NOTION_ENV_FILE)")


def request(method: str, path: str, body: bytes | None = None, api_key: str | None = None) -> dict:
    token = api_key or get_api_key()
    req = urllib.request.Request(
        f"https://api.notion.com/v1/{path.lstrip('/')}",
        data=body,
        method=method.upper(),
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1].upper() not in ("GET", "POST", "PATCH"):
        sys.exit(__doc__)
    method, path = sys.argv[1].upper(), sys.argv[2].lstrip("/")
    body = sys.argv[3].encode("utf-8") if len(sys.argv) > 3 else None
    try:
        data = request(method, path, body=body)
        print(json.dumps(data, ensure_ascii=False)[:200000])
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode(errors='replace')[:2000]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
