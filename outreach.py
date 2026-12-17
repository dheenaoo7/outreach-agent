#!/usr/bin/env python3
"""Automated outreach runner. Two engines (config `engine`, or `launch hermes|chatgpt`):
  chatgpt  a project chat in the Outreach Chrome does the work through the MCP plugin; this script starts the chat,
           answers the plugin's permission cards and nudges once.
  hermes   the Hermes agent drives the Outreach Chrome itself. Runs pause while usage is at or above
           `usage_stop_percent` and resume automatically after the reset.

  outreach.py launch [ENGINE]  start a run unless one is going (cron; prints only when something changes or is wrong)
  outreach.py watch ID   approve permission cards / nudge once until the run's deadline (started by launch)
  outreach.py emails     send Approved email rows now
  outreach.py report     today's numbers, one line
  outreach.py chrome     start the Outreach Chrome if it is not running
  outreach.py clean      close idle / duplicate / blank tabs in the Outreach Chrome (timer, every 10 minutes)
  outreach.py usage      Claude usage windows
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

HOME = Path(__file__).resolve().parent
STATE = HOME / "state"
RUN = STATE / "run.json"
LOCK = STATE / "hermes-run.lock"
HALT = STATE / "halted.json"
HOLD = STATE / "hold"  # touch while working manually in Outreach Chrome: pauses tab cleaning and restarts (2 h)
LOG = STATE / "runs.log"
NOTION = HOME / "notion.py"

COMPOSER = '[contenteditable="true"][role="textbox"]'
SEND = "button[aria-label='Send prompt'], button[aria-label='Send'], button[data-testid='send-button']"
BUSY_JS = """() => [...document.querySelectorAll('button')].some(b => b.getClientRects().length &&
  (/^stop\b|stop (generating|streaming|response)|stop-button/i.test((b.getAttribute('aria-label') || '') + ' ' + (b.getAttribute('data-testid') || ''))
   || /^(allow once|allow for this chat|always allow|allow|confirm)$/i.test(b.innerText.trim())))"""
PROMPT_JS = """(name) => [...document.querySelectorAll('[data-codex-approval-surface]')]
  .filter(c => c.getClientRects().length && c.innerText.includes('Allow ChatGPT to use ' + name + '?')).length"""
NUDGE = (
    "Continue the outreach run until the deadline: finish any approved sends, then keep finding new people "
    "and recording them in Notion. Do not stop or summarize before the deadline."
)


def held() -> bool:
    return HOLD.exists() and time.time() - HOLD.stat().st_mtime < 2 * 3600


def cfg() -> dict:
    path = Path(os.environ.get("OUTREACH_CONFIG", str(HOME / "config.yaml"))).expanduser()
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def now(c: dict) -> datetime:
    return datetime.now(ZoneInfo(c.get("timezone", "UTC")))


def log(msg: str) -> None:
    STATE.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {msg}\n")


def notion(method: str, path: str, body: dict | None = None) -> dict:
    args = [sys.executable, str(NOTION), method, path] + ([json.dumps(body)] if body is not None else [])
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(f"notion {method} {path}: {(r.stderr or r.stdout)[:300]}")
    return json.loads(r.stdout)


def rows(c: dict, flt: dict) -> list[dict]:
    out, cursor = [], None
    while True:
        body = {"filter": flt, "page_size": 20, **({"start_cursor": cursor} if cursor else {})}
        r = notion("POST", f"data_sources/{c['data_source']}/query", body)
        out += r["results"]
        if not r.get("has_more"):
            return out
        cursor = r["next_cursor"]


def text(page: dict, prop: str) -> str:
    p = page["properties"].get(prop, {})
    items = p.get("title") or p.get("rich_text") or []
    return "".join(t.get("plain_text", "") for t in items) if isinstance(items, list) else ""


def used_today(c: dict) -> dict[str, int]:
    """How many invites / messages went out today, by channel."""
    today = now(c).date().isoformat()
    invites = rows(c, {"property": "Invite sent on", "date": {"equals": today}})
    sent = rows(c, {"property": "Sent on", "date": {"equals": today}})
    by = lambda ch: sum(1 for p in sent if (p["properties"]["Channel"]["select"] or {}).get("name") == ch)
    return {
        "linkedin_invites": len(invites),
        "linkedin_messages": by("LinkedIn"),
        "reddit_messages": by("Reddit"),
        "emails": by("Email"),
    }


def smtp_send(c: dict, to: str, subject: str, body: str) -> None:
    import smtplib
    from email.message import EmailMessage
    from email.utils import parseaddr

    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = c["email_from"], to, subject
    msg.set_content(body)
    pw_path = Path(c["email_password_file"]).expanduser()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(parseaddr(c["email_from"])[1], pw_path.read_text(encoding="utf-8").strip())
        smtp.send_message(msg)


def send_emails(c: dict) -> tuple[int, int]:
    """Send Approved email rows via configured Gmail SMTP within today's email limit."""
    left = c["limits"]["emails"] - used_today(c)["emails"]
    sent = failed = 0
    flt = {
        "and": [
            {"property": "Status", "select": {"equals": "Approved"}},
            {"property": "Channel", "select": {"equals": "Email"}},
        ]
    }
    for page in rows(c, flt)[: max(left, 0)]:
        to, draft = page["properties"]["Email"]["email"], text(page, "Draft").strip()
        m = re.match(r"Subject:\s*(.+?)\n\s*\n(.*)", draft, re.S)
        if not to or not m:
            props = {
                "Status": {"select": {"name": "Failed"}},
                "Notes": {"rich_text": [{"text": {"content": "No email address or no 'Subject:' line in Draft."}}]},
            }
            failed += 1
        else:
            err = ""
            try:
                smtp_send(c, to, m.group(1).strip(), m.group(2).strip())
            except Exception as e:
                err = str(e) or type(e).__name__
            if err:
                props = {
                    "Status": {"select": {"name": "Failed"}},
                    "Notes": {"rich_text": [{"text": {"content": f"Send failed: {err[:300]}"}}]},
                }
                failed += 1
            else:
                props = {
                    "Status": {"select": {"name": "Sent"}},
                    "Sent on": {"date": {"start": now(c).date().isoformat()}},
                }
                sent += 1
        notion("PATCH", f"pages/{page['id']}", {"properties": props})
    return sent, failed


def set_thinking(page, target: str) -> str:
    page.locator("button[aria-label='Select ChatGPT model']").first.click(timeout=10000)
    time.sleep(1.2)
    slider = page.locator("[role=menu] [role=slider]").first
    if not slider.count():  # projects show a locked model row first; clicking it reveals the slider
        page.locator("[role=menu] [role=group]").first.click()
        time.sleep(1.2)
        slider = page.locator("[role=menu] [role=slider]").first
    label = ""
    if slider.count():
        slider.focus()
        page.keyboard.press("End")
        for _ in range(6):
            time.sleep(0.5)
            label = page.locator("[role=menu] [role=status]").first.inner_text().strip()
            if label.lower().startswith(target.lower()):
                break
            page.keyboard.press("ArrowLeft")
    page.keyboard.press("Escape")
    return label


def type_and_send(page, message: str) -> None:
    box = page.locator(COMPOSER).first
    box.click(timeout=10000)
    page.keyboard.press("Meta+A")  # clear any leftover draft
    page.keyboard.press("Backspace")
    page.keyboard.insert_text(message)
    time.sleep(1)
    if box.inner_text().strip()[:60] != message.strip()[:60]:
        raise RuntimeError("message not verified in the composer")
    page.locator(SEND).first.click(timeout=10000)


def ensure_chrome(c: dict, restart: bool = False) -> None:
    """Start the Outreach Chrome (systemd user unit outreach-chrome); restart=True gives each run a fresh Chrome."""
    env = {**os.environ, "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"}
    if restart and not held():
        subprocess.run(["systemctl", "--user", "restart", "outreach-chrome"], timeout=90, env=env)
        time.sleep(8)
    for attempt in range(60):
        try:
            urllib.request.urlopen(c["cdp"] + "/json/version", timeout=5).close()
            return
        except OSError:
            if attempt == 0:
                subprocess.run(["systemctl", "--user", "start", "outreach-chrome"], timeout=60, env=env)
            time.sleep(1)
    raise RuntimeError("Outreach Chrome did not start")


def prompt_text(c: dict, file: str, run_id: str, deadline: datetime, minutes: int) -> tuple[str, dict[str, int]]:
    used, lim = used_today(c), c["limits"]
    left = {k: max(lim[k] - used[k], 0) for k in lim}
    template = (HOME / file).read_text(encoding="utf-8")
    rendered = template.format(
        run_id=run_id,
        deadline=deadline.strftime("%H:%M"),
        tz_label=c.get("tz_label", c.get("timezone", "UTC")),
        minutes=minutes,
        plugin=c.get("plugin_name", "Outreach Agent"),
        owner_name=c.get("owner_name", "the owner"),
        google_account=c.get("google_account", "you@example.com"),
        outreach_dir=str(HOME),
        ds=c["data_source"],
        facts_block_id=c.get("facts_block_id", ""),
        pitch=c.get("pitch", "Software / AI engineer open to full-time roles and automation projects."),
        target_region=c.get("target_region", "Remote"),
        li_invites=left["linkedin_invites"],
        li_messages=left["linkedin_messages"],
        reddit=left["reddit_messages"],
        emails=left["emails"],
    )
    return rendered, left


def claude_usage() -> list[tuple[str, int, str]]:
    """Claude subscription windows from `claude -p /usage` (local; costs no tokens): [(name, percent used, resets)]."""
    claude_bin = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    try:
        r = subprocess.run(
            [claude_bin, "-p", "/usage"],
            capture_output=True,
            text=True,
            timeout=90,
            stdin=subprocess.DEVNULL,
        )
    except Exception:
        return []
    return [
        (m[0].strip(), int(m[1]), m[2].strip())
        for m in re.findall(r"^(Current [^:]+):\s*(\d+)% used\s*·\s*resets (.+)$", r.stdout, re.M)
    ]


def usage_block(c: dict) -> tuple[str, int, str] | None:
    """The Claude window that is too full to start or continue a run, else None. Unknown usage does not block:
    a truly empty allowance makes the run fail fast and the next launch tries again."""
    stop = c.get("usage_stop_percent", 95)
    return next((w for w in claude_usage() if w[1] >= stop), None)


def launch_hermes(c: dict) -> None:
    STATE.mkdir(exist_ok=True)
    with open(LOCK, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # the previous Hermes run is still working
    block = usage_block(c)
    if block:
        if not HALT.exists():  # say it once, not every launch
            HALT.write_text(json.dumps(block), encoding="utf-8")
            print(
                f"Outreach paused: Claude {block[0].lower()} is {block[1]}% used. It resumes by itself after the "
                f"reset ({block[2]})."
            )
        log(f"halted: {block}")
        return
    if HALT.exists():
        HALT.unlink()
        print("Outreach resumed: Claude usage has reset.")
    ensure_chrome(c, restart=True)
    run_id = "outreach-" + now(c).strftime("%Y%m%d-%H%M")
    subprocess.Popen(
        [sys.executable, __file__, "hermes-run", run_id],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=LOG.open("a", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )


def hermes_run(c: dict, run_id: str) -> None:
    """One Hermes agent run; a watchdog stops it early if Claude usage reaches the stop line."""
    STATE.mkdir(exist_ok=True)
    h, t = c["hermes"], now(c)
    minutes = h.get("run_minutes", 55)
    deadline = t + timedelta(minutes=minutes)
    with open(LOCK, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prompt, left = prompt_text(c, h.get("prompt_file", "prompts/prompt-hermes.md"), run_id, deadline, minutes)
        RUN.write_text(json.dumps({"run_id": run_id, "engine": "hermes", "deadline": deadline.isoformat()}), encoding="utf-8")
        usage = STATE / "runs" / f"{run_id}.usage.json"
        usage.parent.mkdir(exist_ok=True)
        hermes_bin = str(Path(h["bin"]).expanduser())
        hermes_home = str(Path(h["home"]).expanduser())
        cmd = [
            hermes_bin,
            "--usage-file",
            str(usage),
            "chat",
            "--query-file",
            "-",
            "-Q",
            "--source",
            "tool",
            "--provider",
            h["provider"],
            "-m",
            h["model"],
            "--reasoning",
            h.get("reasoning", "high"),
            "-t",
            h.get("toolsets", "browser,terminal,web"),
            "--run-budget",
            str(minutes * 60),
        ]
        env = {**os.environ, "HERMES_HOME": hermes_home, "BU_CDP_URL": c["cdp"]}
        log(f"{run_id} hermes started ({h['provider']}/{h['model']}) left={left}")
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            start_new_session=True,
        )
        stopped = []

        def watchdog() -> None:
            while proc.poll() is None:
                time.sleep(300)
                block = proc.poll() is None and usage_block(c)
                if block:
                    stopped.append(block)
                    proc.terminate()

        threading.Thread(target=watchdog, daemon=True).start()
        try:
            output, _ = proc.communicate(prompt, timeout=minutes * 60 + 300)
        except subprocess.TimeoutExpired:
            proc.kill()
            output = "timed out"
        u = json.loads(usage.read_text(encoding="utf-8")) if usage.exists() else {}
        status = f"stopped at Claude usage {stopped[0][:2]}" if stopped else f"exit {proc.returncode}"
        log(
            f"{run_id} {status} api_calls={u.get('api_calls')} tool_calls={u.get('tool_calls')} "
            f"summary={output.strip()[-400:]!r}"
        )


def launch(c: dict, engine: str | None = None) -> None:
    if not c.get("enabled"):
        return
    if (engine or c.get("engine", "chatgpt")) == "hermes":
        return launch_hermes(c)
    if not c.get("project_url"):
        sys.exit("outreach: project_url is not set in config.yaml")
    STATE.mkdir(exist_ok=True)
    t = now(c)
    prior = json.loads(RUN.read_text(encoding="utf-8")) if RUN.exists() else {}
    if prior.get("deadline") and datetime.fromisoformat(prior["deadline"]) > t:
        return  # the previous run is still going
    with open(LOCK, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # a Hermes run is using the browser
    ensure_chrome(c, restart=True)  # fresh Chrome keeps memory low and CDP responsive
    sent, failed = send_emails(c) if c.get("email_via") == "smtp" else (0, 0)
    run_id, deadline = "outreach-" + t.strftime("%Y%m%d-%H%M"), t + timedelta(minutes=c["run_minutes"])
    prompt_file = c.get("chatgpt_prompt_file", "prompts/prompt-chatgpt.md")
    prompt, left = prompt_text(c, prompt_file, run_id, deadline, c["run_minutes"])
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        ctx = pw.chromium.connect_over_cdp(c["cdp"]).contexts[0]
        page = ctx.new_page()
        page.goto(c["project_url"], wait_until="domcontentloaded", timeout=60000)
        page.locator(COMPOSER).first.wait_for(timeout=30000)
        thinking = set_thinking(page, c.get("thinking", "Extra High"))
        type_and_send(page, prompt)
        for _ in range(120):  # the chat URL starts as a temporary placeholder
            if "/c/" in page.url and "local-chatgpt" not in page.url:
                break
            time.sleep(0.5)
        url = page.url
    RUN.write_text(
        json.dumps({"run_id": run_id, "url": url, "deadline": deadline.isoformat(), "thinking": thinking}),
        encoding="utf-8",
    )
    log(f"{run_id} launched {url} thinking={thinking!r} emails_sent={sent} emails_failed={failed} left={left}")
    subprocess.Popen(
        [sys.executable, __file__, "watch", run_id],
        start_new_session=True,
        stdout=LOG.open("a", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )


def approve_card(page, name: str) -> None:
    """Answer one 'Allow ChatGPT to use <plugin>?' card, preferring 'for this conversation'."""
    card = page.locator("[data-codex-approval-surface]", has_text=f"Allow ChatGPT to use {name}?").last
    options = card.locator("button[aria-label='Approval options']")
    if options.count():
        options.click(timeout=5000)
        time.sleep(0.8)
        items = page.locator("[role=menu] [role^=menuitem]")
        for i in range(items.count()):
            if re.search(r"for this (conversation|chat)|always allow", items.nth(i).inner_text(), re.I):
                items.nth(i).click(timeout=5000)
                return
        page.keyboard.press("Escape")
    card.locator("button", has_text="Allow once").click(timeout=5000)


def watch(c: dict, run_id: str) -> None:
    from playwright.sync_api import sync_playwright

    run = json.loads(RUN.read_text(encoding="utf-8"))
    if run.get("run_id") != run_id:
        return
    deadline, name = datetime.fromisoformat(run["deadline"]), c["plugin_name"]
    nudges, idle_since = 0, None
    while now(c) < deadline:
        try:
            with sync_playwright() as pw:  # reconnect every pass: a long-lived CDP connection goes stale
                ctx = pw.chromium.connect_over_cdp(c["cdp"], timeout=30000).contexts[0]
                page = next((p for p in ctx.pages if p.url.split("?")[0] == run["url"].split("?")[0]), None)
                if page is None or "local-chatgpt" in run["url"]:
                    page = next(
                        (
                            p
                            for p in ctx.pages
                            if "/c/" in p.url
                            and "local-chatgpt" not in p.url
                            and run_id in p.locator("main").last.inner_text()
                        ),
                        page,
                    )
                    if page is not None and page.url != run["url"]:
                        run["url"] = page.url
                        RUN.write_text(json.dumps(run), encoding="utf-8")
                if page:
                    while page.evaluate(PROMPT_JS, name):
                        approve_card(page, name)
                        time.sleep(1.5)
                    busy = page.evaluate(BUSY_JS)
                    idle_since = None if busy else (idle_since or time.time())
                    late = now(c) > deadline - timedelta(minutes=5)
                    if idle_since and time.time() - idle_since > 20 and nudges < c.get("max_nudges", 1) and not late:
                        set_thinking(page, c.get("thinking", "Extra High"))
                        type_and_send(page, NUDGE)
                        nudges, idle_since = nudges + 1, None
                        log(f"{run_id} nudge {nudges}")
        except Exception as e:
            log(f"{run_id} watch: {str(e).splitlines()[0][:200]}")
        time.sleep(3)
    log(f"{run_id} finished")


def clean(c: dict) -> list[str]:
    """Close tabs nobody needs: duplicates, blank tabs idle 5 min, and tabs whose URL has not changed for
    `idle_tab_minutes` (default 30). The current ChatGPT run chat stays; at least one tab always stays."""
    if held():
        return []
    STATE.mkdir(exist_ok=True)
    with urllib.request.urlopen(c["cdp"] + "/json/list", timeout=10) as r:
        pages = [p for p in json.load(r) if p.get("type") == "page"]
    seen_path, t = STATE / "tab_seen.json", time.time()
    old = json.loads(seen_path.read_text(encoding="utf-8")) if seen_path.exists() else {}
    seen = {
        p["id"]: old[p["id"]] if old.get(p["id"], {}).get("url") == p["url"] else {"url": p["url"], "since": t}
        for p in pages
    }
    run = json.loads(RUN.read_text(encoding="utf-8")) if RUN.exists() else {}
    current = run.get("url", "").split("?")[0] if run.get("deadline", "") > now(c).isoformat() else ""
    closed, urls = [], set()
    for p in sorted(pages, key=lambda p: -seen[p["id"]]["since"]):  # newest first, so the older duplicate goes
        idle = (t - seen[p["id"]]["since"]) / 60
        blank = p["url"] in ("about:blank", "chrome://newtab/") or p["url"].startswith("chrome://new-tab-page")
        dup = p["url"] in urls and p["url"].startswith("http")
        urls.add(p["url"])
        stale = idle > (5 if blank else c.get("idle_tab_minutes", 30))
        if (dup or stale) and p["url"].split("?")[0] != current and len(pages) - len(closed) > 1:
            try:
                urllib.request.urlopen(f"{c['cdp']}/json/close/{p['id']}", timeout=10).close()
                closed.append(p["url"][:80])
                seen.pop(p["id"], None)
            except Exception:
                pass
    seen_path.write_text(json.dumps(seen), encoding="utf-8")
    if closed:
        log(f"clean: closed {len(closed)} of {len(pages)} tabs")
    return closed


def report(c: dict) -> None:
    used, lim = used_today(c), c["limits"]
    waiting = len(rows(c, {"property": "Status", "select": {"equals": "Draft ready"}}))
    print(
        "Outreach today: "
        + ", ".join(f"{k.replace('_', ' ')} {used[k]}/{lim[k]}" for k in lim)
        + f"; {waiting} drafts waiting for your OK."
    )


def main() -> None:
    c, cmd = cfg(), (sys.argv[1:] or ["launch"])
    if cmd[0] == "launch":
        launch(c, cmd[1] if len(cmd) > 1 else None)
    elif cmd[0] == "hermes-run":
        hermes_run(c, cmd[1])
    elif cmd[0] == "clean":
        clean(c)
    elif cmd[0] == "usage":
        print(claude_usage())
    elif cmd[0] == "watch":
        watch(c, cmd[1])
    elif cmd[0] == "emails":
        print("sent %d, failed %d" % send_emails(c))
    elif cmd[0] == "chrome":
        ensure_chrome(c)
    elif cmd[0] == "report":
        report(c)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
