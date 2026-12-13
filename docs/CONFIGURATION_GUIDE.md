# Configuration Guide

All configuration lives in `.env` at the project root. Copy `.env.example` to `.env` and edit.

## Browser assistant settings

| Variable | Default | Description |
|---|---|---|
| `BROWSER_ENGINE` | `chromium` | Browser engine: `chromium`, `firefox`, or `webkit`. Chromium is recommended. |
| `BROWSER_HEADLESS` | `false` | `false` = visible window (required for manual Indeed use). `true` = no window (import-only mode). |
| `INDEED_URL` | `https://in.indeed.com/` | URL opened when the browser launches. Change to a specific search URL if you want to start pre-filtered. |

**Never store your Indeed password in `.env`** or anywhere in the project.

## Provider toggles

| Variable | Default | Description |
|---|---|---|
| `INDEED_ENABLED` | `false` | Enable the Indeed provider. **Requires written authorisation + `INDEED_API_KEY`.** |
| `MANUAL_IMPORT_ENABLED` | `true` | Import from a local CSV or JSON file. |
| `EMAIL_ALERTS_ENABLED` | `false` | Import from an exported job-alert email file. |

## Import paths

| Variable | Default | Description |
|---|---|---|
| `MANUAL_IMPORT_PATH` | *(not set)* | Path to your CSV or JSON jobs file. Used by `main.py` and `browser_assistant.py --import`. |

## Search filters

Applied after import, before deduplication. Records with a missing field always pass the filter.

| Variable | Default | Valid values |
|---|---|---|
| `EXPERIENCE_LEVEL` | *(all)* | `entry_level`, `mid_level`, `senior_level` (comma-separated) |
| `JOB_TYPE` | *(all)* | `fulltime`, `parttime`, `contract`, `temporary`, `internship` |
| `WORK_MODE` | *(all)* | `remote`, `hybrid`, `onsite` |
| `DATE_POSTED` | *(none)* | `today`, `3days`, `week`, `month` |
| `JOB_LOCATION` | *(none)* | Free text, e.g. `Bangalore` |

## Output

| Variable | Default | Description |
|---|---|---|
| `RESULTS_PER_SEARCH` | `30` | Max records per job title (applies to file import too). |
| `OUTPUT_DIR` | `output` | Report destination directory. |
| `REPORT_TITLE` | `Job Search Results` | Shown in the HTML report header. |
| `OPEN_REPORT_AFTER_RUN` | `false` | Auto-open the report in your browser when done. |

## Logging

| Variable | Default | Description |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL` |
| `LOG_DIR` | `logs` | Log file directory. |
| `LOG_TO_FILE` | `true` | Write to a rotating file (5 MB, 5 backups). |

## CLI flags

```bash
# Browser assistant
python browser_assistant.py                         # full interactive mode
python browser_assistant.py --headless              # no browser, paste/import only
python browser_assistant.py --import data/jobs.csv  # import file and exit
python browser_assistant.py --config my.env

# Batch pipeline
python main.py                                      # run all enabled providers
python main.py --dry-run                            # validate config only
python main.py --titles "Python Developer" "LLM Engineer"
python main.py --output /path/to/report.html
```

## Clipboard support (optional)

Install `pyperclip` to enable the copy-to-clipboard feature in the title menu:

```bash
pip install pyperclip
```

Without pyperclip the title is printed to the terminal so you can copy it manually.

## Minimum working `.env`

```env
BROWSER_ENGINE=chromium
BROWSER_HEADLESS=false
INDEED_URL=https://in.indeed.com/

MANUAL_IMPORT_ENABLED=true
MANUAL_IMPORT_PATH=data/sample_jobs.csv

OUTPUT_DIR=output
REPORT_TITLE=Job Search Results
LOG_LEVEL=INFO
```
