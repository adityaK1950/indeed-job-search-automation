# Project Structure

```
Indeed-Job-Search-Automation/
│
├── main.py                               # Batch pipeline entry point
├── browser_assistant.py                  # Interactive browser assistant entry point
│
├── config/
│   ├── __init__.py
│   ├── job_titles.py                     # 25 job title strings
│   └── settings.py                       # AppConfig + load_config()
│
├── services/
│   ├── __init__.py
│   ├── search_service.py                 # Provider orchestrator
│   ├── extraction_service.py             # DataFrame → JobRecord
│   ├── filter_service.py                 # AND-logic post-import filters
│   ├── dedup_service.py                  # Three-pass deduplication
│   └── providers/
│       ├── __init__.py
│       ├── base_provider.py              # BaseJobProvider ABC, ProviderResult, ProviderStatus
│       ├── indeed_provider.py            # Stub — NOT_AUTHORIZED until API + permission
│       ├── manual_import_provider.py     # CSV / JSON file import (functional)
│       ├── email_alert_provider.py       # Email export import (functional)
│       └── paste_import_provider.py      # Pasted text / URL parser (new)
│
├── models/
│   ├── __init__.py
│   └── job.py                            # JobRecord, NormalisedJobRecord, ApplicationStatus
│
├── reports/
│   ├── __init__.py
│   ├── report_generator.py               # Jinja2 render + provider-status section
│   └── templates/
│       └── report.html.jinja2            # Self-contained HTML/CSS/JS report
│
├── utils/
│   ├── __init__.py
│   ├── logger.py                         # Rotating file + console logger
│   └── file_utils.py                     # Timestamped filename, collision avoidance
│
├── data/
│   ├── sample_jobs.csv                   # 15 sample records (CSV)
│   └── sample_jobs.json                  # 11 sample records (JSON)
│
├── tests/
│   ├── __init__.py
│   ├── test_base_provider.py
│   ├── test_indeed_provider.py
│   ├── test_manual_import_provider.py
│   ├── test_email_alert_provider.py
│   ├── test_paste_import_provider.py     # (new) paste parsing tests
│   ├── test_browser_assistant.py         # (new) browser assistant tests
│   ├── test_search_service.py
│   ├── test_report_provider_status.py
│   ├── test_filter_service.py
│   ├── test_dedup_service.py
│   ├── test_extraction_service.py
│   ├── test_file_utils.py
│   └── test_report_generator.py
│
├── docs/                                 # All Markdown documentation
├── output/                               # Generated HTML reports
├── logs/                                 # Rotating log files
│
├── .env.example                          # Template — copy to .env
├── .env
├── .gitignore
└── requirements.txt
```

## Entry points

| Script | Purpose |
|---|---|
| `python browser_assistant.py` | Interactive: opens browser, copyable title menu, paste collection |
| `python browser_assistant.py --import file.csv` | Direct import: load a file and generate a report immediately |
| `python browser_assistant.py --headless` | No browser: paste/import-only terminal mode |
| `python main.py` | Batch pipeline: runs all enabled providers against all 25 titles |

## Responsibility map

| File | Responsibility |
|---|---|
| `browser_assistant.py` | Browser lifecycle, title menu, paste collection, report trigger |
| `services/providers/paste_import_provider.py` | Parse free-form text / URL lists into NormalisedJobRecord |
| `services/providers/manual_import_provider.py` | CSV/JSON file import with field alias mapping |
| `services/providers/indeed_provider.py` | Compliance guard — refuses all unauthorized access |
| `services/search_service.py` | Orchestrates providers, aggregates summaries |
| `services/filter_service.py` | Stateless AND-logic filters |
| `services/dedup_service.py` | Fingerprinting, URL normalisation, deduplication |
| `models/job.py` | Single source of truth for job data shape |
| `reports/report_generator.py` | Bridges domain model + summaries to Jinja2 |
