#!/usr/bin/env python3
"""Read-only job-discovery collector for a 2027 CS (AI/ML) grad.

Fallback collector used when FreeHire MCP (https://freehire.me/api/v1/mcp)
is unauthenticated (HTTP 401 OAuth required). No auto-applying.

Fetches public job feeds (Arbeitnow, Remotive, Jobicy), applies role-to-resume
routing, compensation & location filtering, deduplicates across runs via
seen_jobs.json, and writes a dated Markdown digest + CSV to ./digests/.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DIGEST_DIR = ROOT / "digests"
SEEN_FILE = ROOT / "seen_jobs.json"
MAX_LEADS = 30
USER_AGENT = "freehire-apply-readonly-collector/1.0"

# Step 2: Resume & Role Routing
RESUME_ROUTES: list[tuple[str, str, list[str]]] = [
    (
        "Forward Deployed / Applied AI",
        "SaiTarunReddyVelagala_FDE.pdf",
        ["forward deployed", "applied ai", "solutions engineer", "ai solutions", "field engineer"],
    ),
    (
        "Android / Kotlin",
        "SaiTarunReddyVelagala_AppDev.pdf",
        ["android", "kotlin", "jetpack compose", "mobile engineer", "mobile developer"],
    ),
    (
        "AI/ML & Backend AI",
        "SaiTarunReddyVelagala_AIDev.pdf",
        [
            "ai", "ml", "machine learning", "llm", "genai", "gen ai", "agentic",
            "deep learning", "pytorch", "nlp", "computer vision", "data science",
            "data scientist", "fastapi", "rag", "mcp",
        ],
    ),
    (
        "Full-Stack (Next.js/TS + FastAPI)",
        "SaiTarunReddyVelagala_FullStack.pdf",
        ["full-stack", "full stack", "fullstack", "next.js", "nextjs", "react", "typescript", "node.js"],
    ),
    (
        "General SWE",
        "SaiTarunReddyVelagala_Software.pdf",
        ["software engineer", "software developer", "swe", "backend", "python", "sde", "developer", "intern"],
    ),
]
FALLBACK_RESUME = "SaiTarunReddyVelagala_general.pdf"

SENIOR_EXCLUDE_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|vp|head of|architect|distinguished|5\+\s*years|6\+\s*years|7\+\s*years|8\+\s*years|10\+\s*years)\b",
    re.IGNORECASE,
)
ENTRY_SIGNAL_RE = re.compile(
    r"\b(intern|internship|trainee|graduate|new grad|junior|jr\.?|entry[- ]level|associate|apprentice|fresher|2026|2027|early career|ppo)\b",
    re.IGNORECASE,
)
INTERN_RE = re.compile(r"\b(intern|internship|trainee|apprentice)\b", re.IGNORECASE)
PPO_RE = re.compile(r"\b(ppo|pre-placement|intern.*full[- ]time)\b", re.IGNORECASE)
HYD_OR_REMOTE_INDIA_RE = re.compile(r"\b(hyderabad|remote|india|worldwide|anywhere|apac|asia)\b", re.IGNORECASE)

# Candidate skill signals from attached resumes for fit scoring
CANDIDATE_SKILLS = [
    "python", "fastapi", "pytorch", "llm", "agent", "mcp", "rag", "ollama",
    "typescript", "next.js", "nextjs", "react", "postgresql", "prisma", "supabase",
    "kotlin", "android", "jetpack compose", "ml kit", "webrtc", "websocket",
    "pytest", "sql", "rest", "api", "scapy", "anomaly", "evaluation",
]


def fetch_json(url: str, timeout: int = 20) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def normalize_role(role: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", role.lower()).strip()


def dedup_key(company: str, role: str, url: str) -> str:
    return f"{company.strip().lower()}|{normalize_role(role)}|{url.strip().lower()}"


def load_seen() -> set[str]:
    if not SEEN_FILE.exists():
        return set()
    try:
        data = json.loads(SEEN_FILE.read_text(encoding="utf-8"))
        return set(data.get("keys", []))
    except Exception:
        return set()


def save_seen(keys: set[str]) -> None:
    SEEN_FILE.write_text(
        json.dumps({"updated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "keys": sorted(keys)}, indent=2),
        encoding="utf-8",
    )


def route_resume(title: str, tags_text: str) -> tuple[str, str]:
    haystack = f"{title} {tags_text}".lower()
    for category, resume, keywords in RESUME_ROUTES:
        for kw in keywords:
            if kw in haystack:
                return category, resume
    return "General Fallback", FALLBACK_RESUME


def detect_type(title: str, description: str) -> str:
    if PPO_RE.search(title):
        return "PPO"
    if INTERN_RE.search(title):
        return "Intern"
    if INTERN_RE.search(description[:400]):
        return "Intern"
    return "FTE"


def extract_inr_monthly(text: str) -> int | None:
    """Extract approximate monthly INR stipend if explicitly present."""
    if not text:
        return None
    m = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]{4,7})\s*(?:/\s*mo|per\s*month|monthly|pm)?", text, re.IGNORECASE)
    if m:
        try:
            return int(m.group(1).replace(",", ""))
        except ValueError:
            return None
    return None


def score_fit(title: str, description: str, location: str, job_type: str, category: str) -> tuple[int, str]:
    text = f"{title} {description}".lower()
    score = 4
    reasons: list[str] = []

    if ENTRY_SIGNAL_RE.search(title):
        score += 2
        reasons.append("entry-level/intern title")
    if category in ("AI/ML & Backend AI", "Forward Deployed / Applied AI", "Android / Kotlin"):
        score += 1
        reasons.append(f"strong {category} alignment")
    elif category == "Full-Stack (Next.js/TS + FastAPI)":
        score += 1
        reasons.append("matches Next.js/TS + FastAPI stack")

    matched_skills = [s for s in CANDIDATE_SKILLS if re.search(rf"\b{re.escape(s)}\b", text)]
    if len(matched_skills) >= 3:
        score += 2
        reasons.append(f"skills: {', '.join(matched_skills[:4])}")
    elif matched_skills:
        score += 1
        reasons.append(f"skills: {', '.join(matched_skills[:3])}")

    if HYD_OR_REMOTE_INDIA_RE.search(location):
        score += 1
        reasons.append("Hyderabad/India/Remote eligible")

    score = max(1, min(10, score))
    rationale = "; ".join(reasons) if reasons else f"{job_type} match for {category} track"
    return score, rationale


def passes_compensation_rule(job_type: str, location: str, compensation: str, fit_score: int) -> bool:
    if job_type != "Intern":
        return True
    monthly_inr = extract_inr_monthly(compensation)
    if monthly_inr is None:
        # Stipend not listed; keep and flag transparently
        return True
    if HYD_OR_REMOTE_INDIA_RE.search(location):
        return monthly_inr > 20000
    # Outside Hyderabad
    if monthly_inr > 30000:
        return True
    if 24000 <= monthly_inr <= 30000 and fit_score >= 8:
        return True
    return False


def collect_remotive() -> list[dict[str, Any]]:
    url = "https://remotive.com/api/remote-jobs?category=software-dev&limit=50"
    jobs: list[dict[str, Any]] = []
    try:
        data = fetch_json(url)
        for item in data.get("jobs", []):
            sal = (item.get("salary") or "").strip()
            jobs.append(
                {
                    "company": item.get("company_name", "").strip(),
                    "role": item.get("title", "").strip(),
                    "location": (item.get("candidate_required_location") or "Remote").strip(),
                    "compensation": sal if sal else "Unverified / Not Listed",
                    "url": (item.get("url") or "").strip(),
                    "tags": " ".join(item.get("tags") or []),
                    "description": re.sub(r"<[^>]+>", " ", item.get("description") or ""),
                    "source": "Remotive",
                }
            )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[warn] Remotive fetch failed: {exc}")
    return jobs


def collect_arbeitnow() -> list[dict[str, Any]]:
    url = "https://www.arbeitnow.com/api/job-board-api"
    jobs: list[dict[str, Any]] = []
    try:
        data = fetch_json(url)
        for item in data.get("data", []):
            loc = (item.get("location") or "").strip()
            if item.get("remote"):
                loc = f"{loc} (Remote)".strip() if loc else "Remote"
            jobs.append(
                {
                    "company": item.get("company_name", "").strip(),
                    "role": item.get("title", "").strip(),
                    "location": loc or "Not specified",
                    "compensation": "Unverified / Not Listed",
                    "url": (item.get("url") or "").strip(),
                    "tags": " ".join(item.get("tags") or []),
                    "description": re.sub(r"<[^>]+>", " ", item.get("description") or ""),
                    "source": "Arbeitnow",
                }
            )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[warn] Arbeitnow fetch failed: {exc}")
    return jobs


def collect_jobicy() -> list[dict[str, Any]]:
    url = "https://jobicy.com/api/v2/remote-jobs?count=50&tag=python"
    jobs: list[dict[str, Any]] = []
    try:
        data = fetch_json(url)
        for item in data.get("jobs", []):
            sal_min = item.get("annualSalaryMin")
            sal_max = item.get("annualSalaryMax")
            cur = item.get("salaryCurrency") or ""
            if sal_min or sal_max:
                comp = f"{cur} {sal_min or '?'}–{sal_max or '?'}/yr".strip()
            else:
                comp = "Unverified / Not Listed"
            jobs.append(
                {
                    "company": item.get("companyName", "").strip(),
                    "role": item.get("jobTitle", "").strip(),
                    "location": (item.get("jobGeo") or "Remote").strip(),
                    "compensation": comp,
                    "url": (item.get("url") or "").strip(),
                    "tags": " ".join(item.get("jobIndustry") or []),
                    "description": re.sub(r"<[^>]+>", " ", item.get("jobDescription") or ""),
                    "source": "Jobicy",
                }
            )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[warn] Jobicy fetch failed: {exc}")
    return jobs


def main() -> None:
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    seen = load_seen()

    raw_jobs = collect_remotive() + collect_arbeitnow() + collect_jobicy()
    print(f"[info] Fetched {len(raw_jobs)} raw postings from public fallback feeds.")

    leads: list[dict[str, Any]] = []
    new_keys: set[str] = set()

    for job in raw_jobs:
        company = job["company"]
        role = job["role"]
        url = job["url"]
        if not company or not role or not url:
            continue

        # Exclude clearly senior roles
        if SENIOR_EXCLUDE_RE.search(role):
            continue

        key = dedup_key(company, role, url)
        if key in seen or key in new_keys:
            continue

        category, resume = route_resume(role, job["tags"])
        job_type = detect_type(role, job["description"])
        fit_score, rationale = score_fit(role, job["description"], job["location"], job_type, category)

        if not passes_compensation_rule(job_type, job["location"], job["compensation"], fit_score):
            continue

        # Require either entry-level signal or decent skill fit
        if not ENTRY_SIGNAL_RE.search(role) and fit_score < 6:
            continue

        new_keys.add(key)
        leads.append(
            {
                "Company": company,
                "Role": role,
                "Type": job_type,
                "Location/Mode": job["location"],
                "Compensation": job["compensation"],
                "Source URL": url,
                "Matched Resume": resume,
                "Fit Score": fit_score,
                "Rationale": rationale,
            }
        )

    # Sort by Fit Score descending, cap at MAX_LEADS
    leads.sort(key=lambda x: (-x["Fit Score"], x["Type"] != "Intern", x["Company"].lower()))
    leads = leads[:MAX_LEADS]

    # Persist only the emitted keys as seen
    for lead in leads:
        seen.add(dedup_key(lead["Company"], lead["Role"], lead["Source URL"]))
    save_seen(seen)

    csv_path = DIGEST_DIR / f"jobs_{today}.csv"
    md_path = DIGEST_DIR / f"jobs_{today}.md"

    fieldnames = [
        "Company",
        "Role",
        "Type",
        "Location/Mode",
        "Compensation",
        "Source URL",
        "Matched Resume",
        "Fit Score",
        "Rationale",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(leads)

    lines = [
        f"# Job Discovery Digest — {today}",
        "",
        "> **Mode:** Read-only (no auto-applying) · **Source:** Public fallback feeds (Remotive, Arbeitnow, Jobicy) because FreeHire MCP returned `401 Unauthorized` (OAuth required).",
        f"> **Leads surfaced:** {len(leads)} (capped at {MAX_LEADS}, deduplicated against `seen_jobs.json`).",
        "",
        "| Company | Role | Type | Location/Mode | Compensation | Source URL | Matched Resume | Fit | Rationale |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for lead in leads:
        esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ").strip()
        lines.append(
            f"| {esc(lead['Company'])} | {esc(lead['Role'])} | {esc(lead['Type'])} | "
            f"{esc(lead['Location/Mode'])} | {esc(lead['Compensation'])} | "
            f"[Apply]({lead['Source URL']}) | `{lead['Matched Resume']}` | "
            f"{lead['Fit Score']}/10 | {esc(lead['Rationale'])} |"
        )
    if not leads:
        lines.append("| _No new qualifying leads matched filters today._ | | | | | | | | |")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[done] Wrote {len(leads)} leads to {md_path} and {csv_path}")


if __name__ == "__main__":
    main()
