# Architecture Overview

`outreach-agent` automates lead discovery, draft preparation, and approved outreach delivery while keeping a human in the approval loop.

## Core Components

1. **Notion CRM Layer (`notion.py`)**
   - Thin stdlib wrapper over the Notion REST API (`2025-09-03`).
   - Loads `NOTION_API_KEY` from the environment or a local `.env` file without exposing credentials to agent prompts.

2. **Prompt & Config Templates (`config.example.yaml`, `prompts/`)**
   - Parameterized run rules (`prompts/prompt-hermes.md`, `prompts/prompt-chatgpt.md`) injecting remaining daily channel budgets, deadlines, Notion data source IDs, and owner-specific context from `config.yaml`.

3. **Orchestrator (`outreach.py`)**
   - **Hermes engine**: Runs a bounded agent session over Chrome CDP with a background watchdog checking subscription usage (`usage_stop_percent`) to auto-pause and auto-resume after quota resets.
   - **ChatGPT engine**: Drives a ChatGPT Project over CDP, sets reasoning effort, approves plugin permission cards, and sends at most one nudge before the deadline.
   - **SMTP mailer**: Optional direct Gmail SMTP sender for `Approved` email rows (`Subject:` header parsing + Notion status transitions).
   - **Tab hygiene & hold lock**: Periodic `clean` command closes stale, blank, and duplicate Chrome tabs unless `state/hold` is touched for manual work.

4. **OAuth 2.1 MCP Bridge (`bridge/server.py`, `pw.py`)**
   - Exposes allow-listed local agent tools over Streamable HTTP (OAuth 2.1 + PKCE + Dynamic Client Registration + passkey login) or `stdio`.
   - `pw.py` provides a quick CDP inspection helper for setup and debugging.

5. **Deployment (`deploy/systemd/`)**
   - User-level `systemd` unit templates for dedicated Chrome CDP, optional MCP tunnel client, and a 10-minute idle-tab cleanup timer.

## Safety Model

- **No unapproved sends**: New leads are written as `Draft ready`; sends happen only when a row is marked `Approved`.
- **Freshness & verification checks**: Job openings older than the configured window and unverified email addresses are marked `Skipped`.
- **Daily limits**: Per-channel quotas (`linkedin_invites`, `linkedin_messages`, `reddit_messages`, `emails`) are computed live from Notion before every run.
- **No secret commits**: `config.yaml`, `state/`, `.env`, and OAuth token state are gitignored and guarded by `scripts/check_pii.py`.
