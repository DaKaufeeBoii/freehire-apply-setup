---
name: daily-job-discovery
description: Set up and run a read-only daily job-discovery and alert workflow in Antigravity using FreeHire MCP (with a public-feed Python fallback), resume-to-role routing, compensation filtering, FreeHire email alerts, ntfy phone push notifications, and optional human-in-the-loop apply preparation (auto_apply_start). Use when the user asks to automate job search, set up FreeHire MCP alerts, route roles to multiple resumes, or configure daily ntfy/email job digests.
---

# Daily Job Discovery & Alert Workflow

Set up a **read-only**, **highly customizable** daily job-discovery workflow (no blind auto-applying) with optional human-in-the-loop application preparation via FreeHire.

> **Scope:** This skill is **local** (stored in a custom folder such as `freehire_apply/`, not in global `~/.gemini` or `~/.agents/skills`). Only the **FreeHire MCP server** is configured globally (`~/.gemini/config/mcp_config.json`).
>
> **Customizability:** Treat all role tracks, resume filename patterns, location/seniority/compensation filters, cron schedules, timezones, and notification topics below as defaults—always adapt them to the user's preferences.

## 1. MCP Preflight & Connection

1. Check if `freehire` MCP tools (`get_profile`, `search_jobs`, `subscribe`, `check_jobs_open`) are already connected.
2. If not connected, probe `https://freehire.me/api/v1/mcp`:
   - Expect `HTTP 401 Unauthorized` with `WWW-Authenticate: Bearer resource_metadata="https://freehire.me/.well-known/oauth-protected-resource/api/v1/mcp"` when unauthenticated.
   - Add `freehire` to `~/.gemini/config/mcp_config.json` (Windows: `C:\Users\<YOU>\.gemini\config\mcp_config.json`):
     ```json
     "freehire": {
       "command": "npx",
       "args": ["-y", "mcp-remote", "https://freehire.me/api/v1/mcp"]
     }
     ```
   - Ask the user to reload/restart Antigravity and complete the OAuth 2.0 browser sign-in.
   - Never fabricate listings if MCP is unavailable; use `collector.py` as a public no-auth fallback (Remotive, Arbeitnow, Jobicy).

## 2. Profile, CV & Screening Setup

Once connected:
1. Call `freehire/get_setup_status`, `freehire/get_profile`, and `freehire/screening_answers_get`.
2. Review any resume PDFs the user provides and propose:
   - Missing verified skills via `add_skills` (use `suggest_dictionary_term` if a skill is in `not_in_dictionary`).
   - A concise, role-inclusive `headline`.
   - Realistic `desired_salary_amount` and currency/period (flag unrealistically low defaults).
3. **Confirm with the user before calling `update_profile` or `screening_answers_set`.**

## 3. Resume & Role Routing

Map each role to the user's matching resume variant (adapt filenames to the user's actual PDFs):

- AI/ML & Backend AI → `*_AIDev.pdf`
- Mobile / Android / Kotlin → `*_AppDev.pdf`
- Forward Deployed / Applied AI → `*_FDE.pdf`
- Full-Stack → `*_FullStack.pdf`
- General SWE → `*_Software.pdf` (fallback: `*_general.pdf`)

## 4. Filtering, Deduplication & Output

- Exclude senior/lead/staff/principal/manager/architect roles when targeting entry-level or internships.
- Prefer explicit CTC or monthly stipend; flag missing pay as `Unverified / Not Listed` instead of guessing.
- Deduplicate across runs by `(company, normalized_role, apply_url)` using `seen_jobs.json`.
- Check shortlisted FreeHire slugs with `freehire/check_jobs_open` and drop closed postings.
- Write dated outputs under `digests/`:
  - `digests/jobs_YYYY-MM-DD.md`
  - `digests/jobs_YYYY-MM-DD.csv`
  - Columns: `Company, Role, Type, Location/Mode, Compensation, Source URL, Matched Resume, Fit Score, Rationale`

## 5. Notifications (Email + Phone Push)

1. **FreeHire Email Alert:** Call `freehire/subscribe` with `channels: ["email"]` and the user's confirmed `countries`, `seniority`, and `category` filters.
2. **Phone Push (`ntfy`):**
   - Ask the user to install **ntfy** and subscribe to a private topic name (e.g., `<name>-jobs-<random>`).
   - Send notifications using `notify_ntfy.py --topic <topic> --title "<title>" --message "<summary>"`.
   - Always test with a single confirmation push after configuring.

## 6. Daily Scheduled Automation

Create `~/.gemini/config/sidecars/daily-job-discovery/sidecar.json` with:
- `"builtin": "schedule"`
- `"args": ["CRON_TZ=<IANA_TZ> 0 9 * * *", "agentapi", "new-conversation", "--", "<self-contained prompt>"]`
  - Use `0 9 * * *` for daily (Mon–Sun) or `0 9 * * 1-5` for weekdays only.
- `"restart_policy": "always"`
- Scoped `agent_permissions` (`workspace_uris`, `command(...)`, `mcp(freehire/get_profile)`, `mcp(freehire/search_jobs)`, `mcp(freehire/check_jobs_open)`).
- Never enable the automation yourself — leave it **DISABLED** and ask the user to click **Enable** on the automation card.

## 7. Optional: Human-in-the-Loop Apply Prep

Only when the user **explicitly asks** to prepare an application for a **specific job**:
1. Confirm `agents_may_apply` is enabled in `get_setup_status` (Account → Integrations → API keys → “Let connected agents apply for me”).
2. Call `freehire/auto_apply_start` for that specific job.
3. Return the `review_url` from `freehire/auto_apply_get` so the **user** reviews, approves, or declines the application. Never approve or submit on their behalf.

## Safety Rules

- Never commit personal resume PDFs, API keys, or OAuth tokens.
- Keep the `ntfy` topic private and non-guessable.
- Never auto-apply without explicit per-job user approval.
