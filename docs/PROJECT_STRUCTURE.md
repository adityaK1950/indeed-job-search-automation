# Project Structure

```text
.
├── app.py                         # Starts the local dashboard/API
├── main.py                        # Batch import and report pipeline
├── browser_assistant.py           # Manual browser/paste/import workflow
├── api/
│   └── main.py                    # FastAPI routes and dashboard worker
├── config/
│   ├── job_titles.py              # Predefined job title taxonomy
│   └── settings.py                # Typed technical configuration
├── db/
│   ├── database.py                # SQLite access and persistence
│   └── schema.sql                 # Database schema
├── frontend/
│   └── src/                       # React + TypeScript dashboard
├── models/
│   └── job.py                     # Job and application-status models
├── reports/
│   ├── report_generator.py        # HTML report generation
│   └── templates/                 # Self-contained report template
├── services/
│   ├── browser_detector.py        # Installed browser detection
│   ├── brave_cdp.py               # Local Brave CDP attachment
│   ├── search_service.py          # Legacy import-provider orchestration
│   └── providers/                 # Browser, API guard, and import providers
├── tests/                         # Python test suite
├── docs/                          # Project and configuration documentation
├── data/                          # Local database and sample import files
├── output/                        # Generated HTML reports
└── logs/                          # Local application logs
```

Runtime data such as the SQLite database, browser profiles, reports, logs,
frontend build output, and virtual environments is excluded from Git.

## Entry points

| Command | Purpose |
|---|---|
| `python app.py --open` | Start the local dashboard and open it in a browser. |
| `python main.py --import path\to\jobs.csv` | Import a CSV or JSON file through the batch pipeline. |
| `python browser_assistant.py` | Open the manual browser/paste/import assistant. |
| `python browser_assistant.py --headless` | Run the browser assistant without launching a browser. |

## Responsibility map

| Area | Responsibility |
|---|---|
| `api/main.py` | Dashboard API, search-session lifecycle, and static frontend serving |
| `db/` | SQLite schema, migrations, and local persistence |
| `frontend/` | Overview, search, jobs, configuration, and reports views |
| `services/providers/` | Provider contract and job input integrations |
| `services/browser_detector.py` | Windows browser detection and metadata |
| `services/brave_cdp.py` | Loopback-only connection to an already-running Brave session |
| `services/filter_service.py` | Post-import filtering |
| `services/dedup_service.py` | Job ID, canonical URL, and fingerprint deduplication |
| `reports/` | Self-contained HTML report generation |
| `tests/` | Unit and API tests; no live Indeed access is needed to run them |
