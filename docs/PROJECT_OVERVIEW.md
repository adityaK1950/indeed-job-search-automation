# Project Overview

Indeed Job Search Automation is a local-first Python application with a React
dashboard for organizing job searches, reviewing listings, tracking application
status, and generating reports. Search and import services normalize and
deduplicate records before saving them in SQLite or rendering an HTML report.

## Application modes

| Mode | Entry point | What it does |
|---|---|---|
| Dashboard | `python app.py` | Starts the local FastAPI API and serves the React dashboard. Search sessions and user preferences are persisted in SQLite. |
| Batch pipeline | `python main.py` | Runs enabled import providers and generates an HTML report. |
| Browser assistant | `python browser_assistant.py` | Helps with manual browser-based research, pasted job details, file imports, and report generation. It does not read Indeed page contents. |

The dashboard's Indeed Playwright provider is a separate, optional workflow.
It is disabled by default and requires both access and written-authorization
confirmation in **Configure**. The app records the user's confirmation but
cannot verify the permission itself. Do not treat a personal account or a
manual login as authorization.

The provider architecture is intended to support additional job boards and
authorized APIs in the future. New sources can feed the same normalized job
model and deduplication pipeline, broadening coverage without promising a
specific listing count. No additional job boards are currently implemented.

## Data flow

1. Load technical settings from environment variables and user preferences
   from the local database.
2. Receive job records from a supported import or an explicitly enabled
   provider.
3. Normalize records into the shared job model.
4. Apply configured filters and duplicate detection.
5. Persist dashboard search results and application state in SQLite, and/or
   generate a self-contained HTML report.

## Provider status

| Provider | Status | Notes |
|---|---|---|
| `manual_import` | Functional | Imports local CSV and JSON files. |
| `email_alerts` | Functional | Imports user-exported alert content. |
| `paste_import` | Functional | Parses user-pasted job text and URLs in the browser assistant. |
| `indeed_playwright` | Optional and gated | Dashboard browser workflow; disabled by default, requires the user's written-authorization confirmation, and pauses for manual verification. The app cannot verify authorization or guarantee access. |
| `indeed` | Guarded stub | The legacy API provider does not perform searches; an approved integration is not implemented. |

## Local-first security boundary

The dashboard API has no authentication and is intended for a single local
user. It binds to `127.0.0.1` by default. Do not expose it to a LAN, tunnel, or
public network. Database files, browser profiles, reports, and logs can contain
personal information and should remain private.

No CAPTCHA bypass, stealth behavior, proxy rotation, credential automation, or
cookie extraction is part of the project.

## Technology

- **Backend:** Python 3.11+, FastAPI, Pydantic, Uvicorn
- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **Persistence:** SQLite
- **Browser integration:** Playwright
- **Reports:** Jinja2-generated, self-contained HTML
- **Validation:** pytest, Oxlint, TypeScript build, GitHub Actions

See [Requirements](REQUIREMENTS.md), [How It Works](HOW_IT_WORKS.md), and the
root [README](../README.md) for setup and operating instructions.
