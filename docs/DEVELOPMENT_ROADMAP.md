# Development Roadmap

## Current state (v2.0 — compliant provider architecture)

| Feature | Status |
|---|---|
| Provider interface (BaseJobProvider, ProviderResult, ProviderStatus) | ✅ |
| Indeed provider stub — refuses unauthorized access, requires API key | ✅ |
| Manual import — CSV with field alias mapping | ✅ |
| Manual import — JSON (array or {"jobs": [...]}) | ✅ |
| Email alert import — JSON export | ✅ |
| Email alert import — plain-text key:value blocks | ✅ |
| Provider status panel in HTML report | ✅ |
| Source filter dropdown in HTML report | ✅ |
| Cross-provider deduplication | ✅ |
| Three-pass deduplication (ID + URL + fingerprint) | ✅ |
| Configurable filters (experience, job type, work mode, date, location) | ✅ |
| Timestamped filenames (YYYY-MM-DD_HH-MM-SS, no overwrites) | ✅ |
| Self-contained HTML report (no CDN) | ✅ |
| Card view + table view toggle | ✅ |
| Per-job application status dropdown | ✅ |
| Job description preview with expand/collapse | ✅ |
| Pagination (25 per page) | ✅ |
| Rotating file logger | ✅ |
| CLI flags (--dry-run, --titles, --config, --output) | ✅ |
| 146 unit tests (146/146 passing, 83% coverage) | ✅ |
| Full documentation suite | ✅ |
| python-jobspy removed | ✅ |
| Compliance notice in report (no jobspy mention) | ✅ |

## Known limitations

- **Indeed not functional** — requires written authorisation from Indeed and a completed `_authorised_search()` implementation.
- **Manual import is static** — data reflects the CSV/JSON snapshot at import time; no live searching.
- **Application status session-scoped** — the per-job status dropdown resets on page reload (not persisted).
- **No salary normalisation** — freeform salary strings are stored as-is; parsed `salary_min`/`salary_max` require the data source to provide structured values.
- **Email provider requires manual export** — no automated mailbox connection.

## Phase 2 — Authorised Indeed integration

Requirements before this phase can start:
1. Obtain written permission from Indeed (Publisher Programme or formal partnership).
2. Receive API credentials.
3. Implement `IndeedProvider._authorised_search()` using only approved endpoints.
4. Honour rate limits specified in the agreement.
5. Add integration tests that mock the authorised API.

## Phase 3 — Additional authorised sources

- **Naukri.com** — Naukri has an official recruiter API; evaluate availability for job-seeker use.
- **LinkedIn Jobs API** — requires LinkedIn Partner Programme approval.
- **Company career pages** — scraping is permitted by some employers on their own sites; build an ATS-page adapter for employers who explicitly allow it.

## Phase 4 — Persistence and history

- Save records to a local SQLite database.
- Persist application status across runs.
- "New since last run" mode.
- CSV / Excel export.

## Phase 5 — Notifications

- Email digest of new jobs.
- Telegram / Slack integration.
- Relevance scoring by keyword match.

## Phase 6 — UI improvements

- Persist application status in `localStorage`.
- Multi-select filter dropdowns.
- Dark mode.
- Relevance score column.
