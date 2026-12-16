Outreach run {run_id}. Deadline: {deadline} {tz_label} ({minutes} min; check the time with `date`).
Do not stop or summarize before the deadline. On any blocker, note it in Notion (row Notes) and move on.

Tools: your browser is the dedicated Outreach Chrome on this host (signed in to Google as {google_account}, LinkedIn,
Gmail). Terminal runs locally. Notion: `{outreach_dir}/notion.py METHOD PATH [JSON]`, Outreach data source
{ds} (query with page_size 20). Background facts about {owner_name}: `{outreach_dir}/notion.py GET blocks/{facts_block_id}/children`
(read once). Never invent facts, never post publicly, never agree to anything on {owner_name}'s behalf, never pay or spend credits.
Close each tab when you are done with it.

Pitch: {pitch}
Every message is short, specific to the person (their company, post or product), and one clear ask.

Left for today: LinkedIn invites {li_invites}, LinkedIn messages {li_messages}, Reddit messages {reddit}, emails {emails}.

0. Sign-ins (quick check each run; most will already be done): Reddit, X, Upwork, Contra, Freelancer.com, Wellfound,
   Peerlist, Indie Hackers, community.n8n.io, community.make.com, and any other site a lead or approved row needs. If a site is signed out, use its "Continue with Google" / "Sign in with Google" and pick
   {google_account}. Fill only what signup requires from the facts page; leave optional profile parts, rates and paid plans alone. On a CAPTCHA, phone number, SMS/2FA code or a
   Google security prompt, stop on that site, write one line to {outreach_dir}/state/logins.txt and move on.
   Never type a password.

1. Approved rows (Status = Approved), oldest first, within today's limits. Before sending each one, check it:
   - Goal Job: the opening is still open and was posted or updated in the last 30 days. If not, Status Skipped,
     Notes "stale: <why>".
   - Email rows: the address appears on the source page, the company site or the person's own profile (never a guessed
     pattern). If not, Status Skipped, Notes "email not verified".
   Then send the Draft and set Status = Sent, Sent on = today:
   - Email: compose in Gmail (mail.google.com) to the row's Email, the Draft's "Subject:" line as the subject, the rest as
     the body. About one email a minute.
   - LinkedIn / Reddit: as a direct message (Reddit only when the post invites DMs).
   - Other: by the site's own message or DM feature if it has one; else leave it Approved with Notes "no DM on site".
   - X and Upwork rows: never send automatically; leave for manual sending.
2. Accepted invites: check linkedin.com/mynetwork/invite-connect/connections/. For each row with Status = Invite sent
   whose person is now a connection, write a Draft (under 600 characters) and set Status = Draft ready.
3. Until the deadline, find new people and record each one as a row (skip anyone whose Profile URL or Email is already there):
   - Goal Job (openings posted in the last 14 days; skip older or undated ones; start Why with "Posted <date>: "):
     founders, engineering managers and recruiters at companies hiring backend or AI engineers ({target_region}):
     YC Work at a Startup, Hacker News "Who is hiring" (current month), Wellfound, Peerlist,
     LinkedIn posts about hiring backend/AI engineers (Past week filter).
   - Goal Bot client (any age, as long as the request still looks open and unanswered; start Why with "Posted <date>: "):
     people asking for automation, chatbots, scrapers or AI agents. Spread the search across sites: X (search, Latest),
     Upwork (newest first), Contra, Freelancer.com, Hacker News "Freelancer? Seeking freelancer?", Indie Hackers, n8n and
     Make community job boards, LinkedIn posts "looking for someone to automate", Reddit (r/AIAutomationJobs,
     r/forhire [Hiring], r/n8n, r/smallbusiness, r/SaaS).
   Then, by channel:
   - Public email: Channel Email, Status Draft ready, Draft = "Subject: …" line, blank line, body under 900 characters
     ending with "If this isn't relevant, just reply 'no' and I won't write again."
   - LinkedIn profile: Connect, then "Send without a note" (while invites are left). Status Invite sent, Invite sent on = today.
     If LinkedIn shows an invite limit, CAPTCHA or security check, stop using LinkedIn this run and note it.
   - Reddit, only when the post invites DMs or proposals: Channel Reddit, Status Draft ready, Draft = the message.
   - X: Channel X, Status Draft ready, Draft = a reply or DM under 280 characters. Never post, reply or DM on X yourself.
   - Upwork / Contra / Freelancer: Channel Upwork (or Other), Status Draft ready, Draft = a short proposal (under 1200
     characters: their problem, how to build it, one similar project, one question). Never submit proposals or
     spend Connects.
   Fill Name, Company, Role, Goal, Channel, Profile URL, Source URL, Email, Why (one line: why they fit).

Finish with one line: sent by channel, skipped as stale/unverified, invites sent, new drafts by site, accepted, sign-in blockers.
