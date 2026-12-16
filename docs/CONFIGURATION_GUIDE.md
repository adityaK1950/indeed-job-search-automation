# Configuration Guide

Technical settings live in `.env` at the project root. Dashboard search
preferences are stored in the local SQLite database. Copy `.env.example` to
`.env` only when changing technical settings.

## Browser assistant settings

| Variable | Default | Description |
|---|---|---|
| `BROWSER_ENGINE` | `chromium` | Browser engine: `chromium`, `firefox`, `webkit`, or `brave` (existing CDP session). |
| `BROWSER_HEADLESS` | `false` | Controls app-launched browsers. Brave CDP attachment uses the already-open window. |
| `INDEED_URL` | `https://in.indeed.com/` | URL opened when the browser launches. Change to a specific search URL if you want to start pre-filtered. |
| `BRAVE_CDP_ENDPOINT` | `http://127.0.0.1:9222` | Loopback-only endpoint used when Brave is selected. Brave must already be running with CDP enabled and an Indeed tab open. |

When using Brave, close all Brave windows and start it with a local debugging
endpoint before launching the app:

```powershell
$brave = "$env:LOCALAPPDATA\BraveSoftware\Brave-Browser\Application\brave.exe"
if (-not (Test-Path $brave)) {
  $brave = "$env:ProgramFiles\BraveSoftware\Brave-Browser\Application\brave.exe"
}
& $brave --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222
```

Open Indeed manually in that window, then select **Brave** in the app. A normal
Brave process cannot be attached retroactively. The app will not launch a
separate browser if CDP connection fails or there is no Indeed tab. Remote
debugging grants local software control of that browser; close it when done.
Some Brave versions may not expose an existing default profile over CDP. Do not
copy cookies or disable protections; use manual browsing/import if attachment
is unsupported.

**Never store your Indeed password in `.env`** or anywhere in the project. A
login session is not permission to automate collection.

## Provider toggles

| Variable | Default | Description |
|---|---|---|
| `INDEED_ENABLED` | `false` | Enable the Indeed provider. **Requires written authorisation + `INDEED_API_KEY`.** |
| Configure → Indeed browser search access | Off | Dashboard switches for browser collection and written-authorization confirmation. Saved in SQLite, not `.env`. |
| `MANUAL_IMPORT_ENABLED` | `true` | Import from a local CSV or JSON file. |
| `EMAIL_ALERTS_ENABLED` | `false` | Import from an exported job-alert email file. |

The dashboard refuses to start an Indeed search unless both Configure-page
switches are on. Turn them on only after Indeed has given written permission
specifically covering automated collection. Get that permission through
Indeed's official contact/business/partner channels; a login is not permission.
The app cannot verify the permission itself. The environment variables
`INDEED_PLAYWRIGHT_ENABLED` and `INDEED_WRITTEN_AUTHORIZATION` are for the
legacy CLI only. `INDEED_ENABLED` is a separate API-provider toggle; that API
provider is not implemented yet. Never use CAPTCHA bypass, stealth, proxy
rotation, or access-control evasion.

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
MANUAL_IMPORT_PATH=

OUTPUT_DIR=output
REPORT_TITLE=Job Search Results
LOG_LEVEL=INFO
```
