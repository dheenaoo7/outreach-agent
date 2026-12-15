#!/usr/bin/env python3
"""Repository hygiene check: detect accidental secrets, emails, or machine-specific paths."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", "state"}
SKIP_SUFFIXES = {".pyc", ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ico"}

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("OpenAI/Anthropic key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Notion token", re.compile(r"\b(?:ntn_|secret_)[A-Za-z0-9]{20,}\b")),
    ("real email address", re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.com\b|users\.noreply\.github\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("hardcoded user home path", re.compile(r"(?:/home/[a-zA-Z0-9._-]+|/Users/[a-zA-Z0-9._-]+)")),
    ("ngrok tunnel hostname", re.compile(r"[a-z0-9-]+\.ngrok(?:-free)?\.(?:app|io)", re.I)),
    ("Tailscale domain", re.compile(r"[a-z0-9-]+\.tail[0-9a-f]+\.ts\.net", re.I)),
    ("ChatGPT project UUID", re.compile(r"chatgpt\.com/g/g-p-[0-9a-f]{24,}", re.I)),
]

ALLOWLIST_VALUES = {
    "ntn_replace_with_your_notion_integration_token",
    "mail.google.com",
}


def scan(root: Path = ROOT) -> list[str]:
    findings: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        if rel.as_posix() == "scripts/check_pii.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in RULES:
                for match in pattern.finditer(line):
                    token = match.group(0)
                    if token in ALLOWLIST_VALUES:
                        continue
                    findings.append(f"{rel}:{lineno}: matched {label} ({token})")
    return findings


def main() -> int:
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT
    findings = scan(target)
    if findings:
        print("PII/secret hygiene check FAILED:")
        for item in findings:
            print(f"  - {item}")
        return 1
    print(f"PII/secret hygiene check passed ({target}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
