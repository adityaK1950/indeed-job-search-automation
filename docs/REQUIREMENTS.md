# Requirements

## Runtime

- Python **3.11 or newer** (the project is tested on Python 3.12).
- Node.js **20.19+ or 22.12+** and npm to install/build the React dashboard.
- Windows is required for automatic installed-browser detection. The Python
  import/report pipeline can also be used on other supported Python platforms.
- An installed supported browser is needed for browser workflows. Browser
  availability depends on the selected browser and Playwright support.

## Python dependencies

Install the project's runtime and test dependencies from the repository root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` includes:

| Package | Purpose |
|---|---|
| FastAPI, Uvicorn, Pydantic | Local dashboard API |
| Playwright | Optional browser integration |
| python-dotenv | Technical environment configuration |
| Jinja2 | HTML reports |
| pandas | Data-frame-based import adapters |
| pytest, pytest-cov | Automated tests |

The dashboard frontend has its own lockfile and dependencies:

```powershell
Push-Location frontend
npm ci
npm run build
Pop-Location
```

The build writes generated static files to `api/static/`, which is ignored by
Git and can be recreated at any time.

## Optional Playwright browser installation

The app can use detected installed browsers. If you choose a Playwright-managed
browser rather than an installed browser executable, install its browser
runtime with:

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
```

Brave attachment is different: Brave must already be running with a
loopback-only remote-debugging endpoint. See the [README](../README.md#brave-attach-to-an-existing-session).

## Development checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q

Push-Location frontend
npm ci
npm run lint
npm run build
Pop-Location
```

GitHub Actions runs these checks on Windows for pull requests to `main`.

## Data and configuration

- `.env.example` documents technical settings; `.env` is local and must never
  be committed.
- Search preferences, job records, and dashboard sessions are stored in the
  local SQLite database under `data/`.
- Generated reports are written under `output/`; logs are written under
  `logs/`.
- The dashboard is unauthenticated and for local use only. Do not expose it to
  a network.
