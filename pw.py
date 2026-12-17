#!/usr/bin/env python3
"""Small helper for driving the Outreach Chrome during setup: pw.py '<python statements using page>'"""
from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

CDP_URL = os.environ.get("OUTREACH_CDP_URL", "http://127.0.0.1:9222")
SCREENSHOT_PATH = os.environ.get("OUTREACH_SCREENSHOT_PATH", "/tmp/outreach-debug.png")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with sync_playwright() as pw:
        ctx = pw.chromium.connect_over_cdp(CDP_URL).contexts[0]
        page = next((p for p in ctx.pages if "chatgpt.com" in p.url), None) or ctx.new_page()
        exec(sys.argv[1], {"page": page, "ctx": ctx})
        page.screenshot(path=SCREENSHOT_PATH)


if __name__ == "__main__":
    main()
