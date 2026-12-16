# How It Works

The project has three user-facing workflows that share job models and
downstream processing where appropriate: the local dashboard, the batch
import/report pipeline, and the manual browser assistant.

## Dashboard

```text
Browser UI
   │
   ▼
FastAPI on 127.0.0.1 ───► SQLite database
   │                           ▲
   ├── Search configuration    │
   ├── Search lifecycle        │
   └── Optional gated browser provider
                               │
                    Normalize → Filter → Deduplicate
                               │
                               └──► Search history and HTML report
```

The dashboard persists preferences, search sessions, jobs, and application
statuses in local SQLite. The search worker is single-user and local. The API
does not provide authentication and must not be exposed to a network.

### Optional Indeed browser workflow

The dashboard's Playwright provider is disabled by default. It will not start
unless both the browser-search setting and the user's written-authorization
confirmation are enabled. That confirmation records the user's attestation;
the application cannot check Indeed's permissions or terms for them.

When verification is detected, the worker pauses for the user. It resumes only
after the user explicitly requests continuation and the provider confirms the
challenge is no longer present. The project does not bypass CAPTCHA or other
access controls.

For Brave, the app connects to an already-running browser started with a local
CDP endpoint. It does not launch a fallback browser when connection fails and
disconnects without closing Brave. A normal Brave process cannot be attached
retroactively.

## Batch import and report pipeline

```text
main.py
  └── SearchService
      ├── ManualImportProvider (CSV / JSON)
      ├── EmailAlertProvider (user-exported alert files)
      └── IndeedProvider (guarded API stub; performs no search)
           │
           ▼
      Normalize → Filter → Deduplicate → HTML report
```

The API provider named `indeed` remains a stub until an authorized integration
has been implemented. Adding an API key alone does not enable searches.

## Manual browser assistant

`browser_assistant.py` is a helper for manual research. Depending on the
selected action, the user can copy a job title, paste job details, import a
local CSV/JSON file, review collected records, or generate a report. It does
not scrape or read Indeed pages, submit forms, or automate page interactions.

## Import and processing

Supported input includes local CSV/JSON files, exported email-alert content,
and text or URLs that a user manually pastes into the assistant. Each source
is normalized into the shared job-record model. Missing fields remain empty;
the application does not invent employer or salary data.

Filters are applied after import. A record with a missing field is not
discarded solely because that field cannot be compared. Deduplication uses
job IDs where available, canonical URLs, and a title/company/location
fingerprint.

## Reports

Reports are timestamped, self-contained HTML files. Their CSS and JavaScript
are embedded, so a generated report can be viewed offline. Dashboard reports
are associated with their search session; batch reports are written to the
configured output directory.
