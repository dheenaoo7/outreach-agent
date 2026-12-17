# outreach-agent

Automated, human-in-the-loop multi-channel outreach orchestrator backed by Notion, Playwright/CDP Chrome, and dual LLM agent engines (Hermes Agent and ChatGPT).

## Features

- **Human-in-the-loop CRM (`notion.py`)**: Leads are discovered and drafted in Notion as `Draft ready`; messages only send after manual review (`Approved`).
- **Dual execution engines (`outreach.py`)**:
  - `hermes` (default): Runs a local Hermes Agent session over Chrome CDP with a background usage watchdog that auto-pauses near quota limits (`usage_stop_percent`) and auto-resumes after reset.
  - `chatgpt` (fallback): Drives a ChatGPT Project chat over CDP via Playwright, approving MCP plugin cards and nudging once if idle before the deadline.
- **Per-channel daily limits**: Live quota tracking from Notion across LinkedIn invites, LinkedIn messages, Reddit DMs, and Email.
- **Optional direct Gmail SMTP delivery**: Parses `Subject:` drafts and updates Notion row status (`Sent` / `Failed`).
- **Browser hygiene**: Dedicated Chrome profile managed via `systemd --user` with a 10-minute idle/duplicate tab cleaner and a manual `state/hold` pause switch.
- **OAuth 2.1 MCP bridge (`bridge/server.py`)**: Exposes allow-listed Hermes tools over Streamable HTTP (OAuth 2.1 + PKCE + DCR) or `stdio`.

## Repository Layout

```text
.
├── bridge/
│   └── server.py                # OAuth 2.1 + stdio MCP bridge for Hermes tools
├── deploy/systemd/              # User-level systemd unit templates (*.example)
├── docs/architecture.md         # Component and safety design
├── prompts/
│   ├── prompt-hermes.md         # Parameterized Hermes engine prompt
│   └── prompt-chatgpt.md        # Parameterized ChatGPT engine prompt
├── scripts/check_pii.py         # Automated secret/PII hygiene check
├── tests/                       # Pytest unit test suite
├── config.example.yaml          # Annotated configuration template
├── .env.example                 # Environment variable template
├── notion.py                    # Stdlib Notion REST API wrapper
├── outreach.py                  # Main orchestrator CLI
└── pw.py                        # Quick CDP debugging helper
```

## Quickstart

1. **Create a virtualenv and install dependencies**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure secrets and settings**:
   ```bash
   cp .env.example .env
   cp config.example.yaml config.yaml
   ```
   Edit `.env` (`NOTION_API_KEY`) and `config.yaml` (Notion `data_source`, `facts_block_id`, `owner_name`, `google_account`, `limits`, and engine paths). Neither `.env` nor `config.yaml` is tracked by git.

3. **Expected Notion database properties**:
   - `Name` (title), `Company` (rich text), `Role` (rich text)
   - `Goal` (select: `Job`, `Bot client`), `Channel` (select: `Email`, `LinkedIn`, `Reddit`, `X`, `Upwork`, `Other`)
   - `Status` (select: `Draft ready`, `Approved`, `Invite sent`, `Sent`, `Skipped`, `Failed`)
   - `Email` (email), `Profile URL` (url), `Source URL` (url)
   - `Draft` (rich text), `Why` (rich text), `Notes` (rich text)
   - `Sent on` (date), `Invite sent on` (date)

4. **Deploy user-level systemd units (Linux)**:
   Copy the templates from `deploy/systemd/*.example` into `~/.config/systemd/user/` (removing `.example`), then enable them:
   ```bash
   systemctl --user daemon-reload
   systemctl --user enable --now outreach-chrome.service outreach-clean.timer
   ```

## CLI Usage

```bash
./outreach.py launch           # Launch default engine (from config.yaml)
./outreach.py launch hermes    # Launch Hermes engine explicitly
./outreach.py launch chatgpt   # Launch ChatGPT fallback engine
./outreach.py report           # One-line daily quota and pending draft summary
./outreach.py emails           # Send Approved email rows via SMTP
./outreach.py clean            # Close idle/duplicate/blank Chrome tabs
./outreach.py chrome           # Ensure Outreach Chrome is running
./outreach.py usage            # Print current Claude usage windows
```

Touch `state/hold` while working interactively in the Outreach Chrome browser to pause automated restarts and tab cleanup for 2 hours.

## Verification

```bash
python3 scripts/check_pii.py
python3 -m py_compile notion.py outreach.py pw.py bridge/server.py scripts/check_pii.py
pytest -v
```

## License

MIT — see [LICENSE](LICENSE).
