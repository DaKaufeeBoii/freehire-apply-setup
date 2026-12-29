# Daily Job Discovery & Alert Workflow (Antigravity + FreeHire + ntfy)

A **read-only**, **highly customizable** daily job-alert workflow for **Google Antigravity** (no blind auto-applying). It discovers new entry-level/internship tech roles matching your profile, maps each role to your best resume variant, deduplicates across runs, emails you matches via **FreeHire**, and sends instant phone push notifications via **ntfy**.

> **Scope:** This skill is **local** (kept in a custom directory such as `freehire_apply/` rather than global `~/.gemini` or `~/.agents/skills`). The **FreeHire MCP server** itself is configured globally in `~/.gemini/config/mcp_config.json`.
>
> **Customizability:** Every part of this workflow—role tracks, resume variants, location/seniority/compensation filters, cron schedule & timezone, notification channels, and fallback public feeds—can be tailored to your own setup.

---

## Architecture

```
Every day at your chosen time (Mon–Sun, via Antigravity Automations)
  │
  ├─► Antigravity Scheduled Automation (sidecar.json)
  │     ├─► Queries FreeHire MCP (or runs collector.py fallback)
  │     ├─► Filters for NEW roles matching your location, seniority & pay rules
  │     ├─► Routes each role to the best matching resume PDF
  │     ├─► Writes dated Markdown + CSV digests (deduplicated via seen_jobs.json)
  │     └─► Sends push notification via notify_ntfy.py → ntfy.sh
  │
  └─► FreeHire Email Alert (freehire/subscribe)
        └─► Emails matching new postings directly to your inbox
```

---

## Prerequisites

- **Google Antigravity** (with Automations enabled)
- **Node.js** (`npx` is used to connect remote MCP servers via `mcp-remote`)
- **Python 3.10+** (for `notify_ntfy.py` and the optional `collector.py` fallback)
- A **FreeHire** account (free tier works)
- Optional: **ntfy** mobile app (Android / iOS) for instant phone push notifications

---

## Step-by-Step Setup

### 1. Connect the FreeHire MCP Server

Add `freehire` to your Antigravity MCP config (`~/.gemini/config/mcp_config.json`):

```json
{
  "mcpServers": {
    "freehire": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://freehire.me/api/v1/mcp"]
    }
  }
}
```

1. Restart/reload Antigravity.
2. Complete the **OAuth 2.0 browser sign-in** prompt for FreeHire.
3. Verify it's live by asking Antigravity to call `freehire/get_profile`.

> **Note:** On Windows, you can use `C:\Users\<YOU>\.gemini\config\mcp_config.json`.

### 2. Set Up Your FreeHire Profile & Resume Preferences

Ask Antigravity to:
- Check your account readiness with `freehire/get_setup_status`
- Upload your base CV text verbatim with `freehire/add_cv` (optional if you already uploaded it on the site)
- Update your **specializations**, **skills**, **excluded skills**, **seniority**, **locations/work modes**, and **headline** with `freehire/update_profile`
- Verify your **screening answers** (`https://freehire.me/my/profile/screening`) — especially `authorized_countries`, `notice_period_days`, `willing_to_relocate`, and a realistic `desired_salary_amount`

### 3. Enable FreeHire Email Alerts

Ask Antigravity to run `freehire/subscribe` with `channels: ["email"]` and your preferred filters (country, seniority, categories, work mode). You can manage or pause alerts anytime at `https://freehire.me/my/notifications/searches`.

### 4. Set Up Phone Push Notifications (`ntfy`)

1. Install the free **ntfy** app on Android or iOS.
2. Pick a **private, hard-to-guess topic name** (e.g., `yourname-jobs-x8k2p9`).
3. Subscribe to that topic in the **ntfy** app.
4. Send a test notification with [notify_ntfy.py](./notify_ntfy.py):

```powershell
python notify_ntfy.py --topic yourname-jobs-x8k2p9 --title "Test" --message "Job alerts are live!"
```

### 5. Create the Daily Antigravity Automation

Create `~/.gemini/config/sidecars/daily-job-discovery/sidecar.json` (replace `<YOUR_TIMEZONE>`, `<YOUR_WORKSPACE>`, and `<YOUR_NTFY_TOPIC>`):

```json
{
  "builtin": "schedule",
  "args": [
    "CRON_TZ=<YOUR_TIMEZONE> 0 9 * * *",
    "agentapi",
    "new-conversation",
    "--",
    "Run the daily FreeHire job-discovery workflow (read-only, no auto-applying). 1) Check `freehire/get_profile` and query `freehire/search_jobs` (or run your local `job_search.py` / `collector.py` script) for NEW roles matching your seniority, location, and compensation rules. 2) Deduplicate against `seen_jobs.json`. 3) Route each role to the best matching resume PDF. 4) Write dated Markdown + CSV digests under `digests/`. 5) Send a concise phone push via `python notify_ntfy.py --topic <YOUR_NTFY_TOPIC> --title \"Daily Job Alert\" --message \"<count + top 3 new roles with pay>\"`."
  ],
  "restart_policy": "always",
  "display_name": "Daily Job Discovery Digest",
  "description": "Every day (including weekends) at 9:00 AM, discovers new matching jobs, writes digests, and notifies your phone via ntfy.",
  "agent_permissions": {
    "workspace_uris": [
      "file:///<YOUR_WORKSPACE>"
    ],
    "access_grants": [
      "command(python collector.py)",
      "command(python notify_ntfy.py)",
      "mcp(freehire/get_profile)",
      "mcp(freehire/search_jobs)",
      "mcp(freehire/check_jobs_open)"
    ]
  }
}
```

- Use `0 9 * * *` for **daily (Mon–Sun)** or `0 9 * * 1-5` for **weekdays only**.
- Common IANA timezones: `Asia/Kolkata`, `America/New_York`, `Europe/London`, `UTC`.
- Open **Automations** in Antigravity and click **Enable** — new automations always start **DISABLED** until you approve them.

---

## Optional: Agent-Assisted Apply Prep (Human-in-the-Loop)

FreeHire supports preparing applications for **specific jobs you explicitly approve** — it never submits blindly:

1. In FreeHire, go to **Account → Integrations → API keys** and enable **“Let connected agents apply for me”**.
2. Complete your screening answers at `https://freehire.me/my/profile/screening`.
3. When you spot a trusted job in your digest, ask Antigravity to run `freehire/auto_apply_start` for that specific job.
4. Open the returned `review_url`, review the tailored CV and answers, and **approve or decline** it yourself.

---

## Files in This Folder

| File | Purpose |
| --- | --- |
| [collector.py](./collector.py) | Standalone fallback collector using public no-auth feeds (Remotive, Arbeitnow, Jobicy) if FreeHire MCP is ever disconnected. |
| [notify_ntfy.py](./notify_ntfy.py) | Sends instant push notifications to your phone via `https://ntfy.sh/<topic>`. |
| `digests/` | Dated Markdown (`jobs_YYYY-MM-DD.md`) and CSV (`jobs_YYYY-MM-DD.csv`) outputs. |
| `seen_jobs.json` | Persistent deduplication store keyed by `(company, normalized_role, apply_url)`. |

---

## Customizing Resume Routing & Filters

Adapt these rules in your script and automation prompt to match your own resume variants:

| Role Track | Resume Variant |
| --- | --- |
| AI/ML & Backend AI | `*_AIDev.pdf` |
| Mobile / Android / Kotlin | `*_AppDev.pdf` |
| Forward Deployed / Applied AI | `*_FDE.pdf` |
| Full-Stack | `*_FullStack.pdf` |
| General SWE (fallback: `*_general.pdf`) | `*_Software.pdf` |

**Recommended filtering rules:**
- Exclude senior/lead/staff/principal/manager roles when targeting entry-level or internships.
- Filter internships by your minimum monthly stipend (prefer explicit pay; flag missing pay as `Unverified / Not Listed` instead of guessing).
- Keep your `ntfy` topic name private and never commit personal resumes, API keys, or OAuth tokens to a public repo.
