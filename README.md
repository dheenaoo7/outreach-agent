# outreach-agent

Automated, human-in-the-loop multi-channel outreach orchestrator backed by Notion, Playwright/CDP Chrome, and dual LLM agent engines (Hermes Agent and ChatGPT).

## Highlights

- **Human-in-the-loop Notion workflow**: Leads are researched and drafted as `Draft ready`; nothing sends until manually changed to `Approved`.
- **Dual execution engines**: Supports a local autonomous agent (`hermes`) with subscription usage gating, plus a browser-driven fallback (`chatgpt`) via an MCP bridge.
- **Channel safety & quotas**: Enforces per-day channel limits (LinkedIn, Reddit, Email), verifies email addresses against source pages, and skips stale openings.
- **Persistent browser lifecycle**: Dedicated Chromium/Chrome CDP profile managed by `systemd --user` with automated idle/duplicate tab cleanup and a manual `state/hold` pause switch.

> Pipeline components and deployment templates are being rolled out incrementally via Pull Request #1.
