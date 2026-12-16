<div align="center">

<img src="assets/readme-hero.svg" alt="Illustration of the local-first job search dashboard" width="100%" />

<h1>Indeed Job Search Automation</h1>

<h3>A calmer, more organized way to manage your job search.</h3>

Collect job leads from permitted sources, keep them in one private workspace,
track applications, and turn your search into a useful report.

<br />

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/UI-React-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-20232A?logo=typescript&logoColor=3178C6)
![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)
![Local first](https://img.shields.io/badge/Privacy-local--first-2563EB)

**A portfolio project built for personal, local use. Not a hosted multi-user service.**

[Quick start](#-get-started) ·
[What it does](#-inside-the-workspace) ·
[How it works](#-under-the-hood) ·
[Privacy & safe use](#-privacy-and-safe-use) ·
[Development](#-development)

</div>

---

## ✨ Inside the workspace

| | |
|---|---|
| **Overview** | See collected jobs, application activity, and recent search sessions at a glance. |
| **Search setup** | Organize job titles, saved configurations, locations, and optional filters in the dashboard. |
| **Job tracker** | Review saved listings and update application status in one place. |
| **Reports** | Generate and open self-contained HTML reports from completed sessions. |
| **Flexible inputs** | Use the existing CSV/JSON and exported email-alert import pipeline when browser search is unavailable or not authorized. |
| **Browser handoff** | Detect installed browsers; Brave can be attached only when it was started with a local debugging endpoint. |

The app is designed to keep the everyday workflow simple: configure once, review
results in the dashboard, and keep your own search history on your device.

> [!IMPORTANT]
> Indeed browser collection is **off by default**. A logged-in account or personal
> use is not permission to automate access. Enable it only if you have explicit
> written authorization for the specific automated activity. The app records your
> confirmation; it cannot verify that authorization for you. When a verification
> challenge appears, handle it yourself—the application does not bypass it.

## 🚀 Get started

### You’ll need

- Python **3.11 or newer**
- Node.js **20.19+ or 22.12+** and npm (required to build the dashboard)
- Windows for automatic browser detection; manual imports and the core pipeline
  can also be used on other supported Python platforms

### Install and launch (PowerShell)

Run these commands from the repository root:

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Push-Location frontend
npm ci
npm run build
Pop-Location

.\.venv\Scripts\python.exe app.py --open
```

Open **http://127.0.0.1:8000**. The first frontend build writes generated files
to `api/static/`; those files are intentionally ignored by Git and can be
recreated with `npm run build` from `frontend/`.

<details>
<summary><strong>Useful commands</strong></summary>

```powershell
# Start without opening a browser
.\.venv\Scripts\python.exe app.py

# Change the local port
.\.venv\Scripts\python.exe app.py --port 9000 --open

# Run the legacy import/report pipeline with your own CSV or JSON
.\.venv\Scripts\python.exe main.py --import data\jobs.csv

# Rebuild the dashboard after frontend changes
Push-Location frontend
npm run build
Pop-Location
```

API documentation is available at **http://127.0.0.1:8000/docs** while the app
is running. It is an unauthenticated local API; keep it on loopback.

</details>

## 🧭 How it works

```mermaid
flowchart LR
    U[You] --> UI[React dashboard]
    UI --> API[FastAPI on loopback]
    API --> DB[(Local SQLite database)]
    API --> S[Search and import services]
    S --> I[CSV / JSON / email exports]
    S --> A[Authorized browser workflow]
    S --> P[Normalize and deduplicate]
    P --> DB
    DB --> R[HTML reports]
    DB --> UI
```

The dashboard and the original Python pipeline share the project’s data and
processing services. The browser workflow is deliberately gated; imports and
report generation remain useful without browser collection.

<details>
<summary><strong>Brave: attach to an existing session</strong></summary>

Playwright cannot attach to a Brave window that was started normally. To use
the app’s optional Brave connection, close Brave first and start it with a
loopback-only debugging endpoint:

```powershell
$brave = "$env:LOCALAPPDATA\BraveSoftware\Brave-Browser\Application\brave.exe"
if (-not (Test-Path $brave)) {
  $brave = "$env:ProgramFiles\BraveSoftware\Brave-Browser\Application\brave.exe"
}
& $brave --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222
```

Open the relevant page manually, select Brave in Configure, and start only
operations you are authorized to perform. The app attaches to the existing
browser; it does not launch a second session as a fallback and disconnects
without closing Brave.

Remote debugging grants local software control over that browser. Keep the
endpoint bound to `127.0.0.1`, do not share it with other machines, and close
Brave when finished. Do not copy browser cookies, weaken browser protections,
or attempt to evade access controls.

</details>

## 🔐 Privacy and safe use

- **Local by default:** the dashboard listens on `127.0.0.1`; there is no
  account system, authentication layer, or multi-user isolation.
- **Do not expose it:** do not bind the app to `0.0.0.0`, publish it through a
  tunnel, or put it behind a public URL. A local API is not a production
  internet service.
- **Your data stays yours:** SQLite data is stored under `data/`; reports go to
  `output/`; logs go to `logs/`. Treat these as personal data and back them up
  carefully.
- **Keep secrets out of Git:** `.env` is ignored. Use `.env.example` as the
  technical-settings reference; never put passwords, cookies, or browser data
  in configuration files.
- **Respect source rules:** use only sources and automated operations you are
  permitted to use. There are no CAPTCHA bypasses, stealth plugins, proxy
  rotation, cookie extraction, or automated credential entry.

## 🧰 Technology

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" />
  <img alt="React" src="https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB" />
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white" />
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" />
  <img alt="Playwright" src="https://img.shields.io/badge/Playwright-2EAD33?logo=playwright&logoColor=white" />
</p>

| Layer | Tools |
|---|---|
| Dashboard | React, TypeScript, Vite, Tailwind CSS |
| API | FastAPI, Pydantic, Uvicorn |
| Local persistence | SQLite |
| Browser integration | Playwright, with explicit browser and authorization gates |
| Data and reports | Python services, CSV/JSON imports, Jinja2 HTML reports |
| Quality checks | pytest, TypeScript build, Oxlint, GitHub Actions |

## 🧪 Development

Run the checks from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q

Push-Location frontend
npm ci
npm run lint
npm run build
Pop-Location
```

Pull requests to `main` run the same Python and frontend checks on Windows via
GitHub Actions. Browser and Indeed interactions are not required for the test
suite.

### Project map

```text
api/                 FastAPI routes and generated dashboard bundle
config/              Defaults, settings, and predefined job titles
db/                  SQLite schema and persistence layer
frontend/            React + TypeScript dashboard
models/              Job and provider data models
reports/             HTML report generator and template
services/            Search, import, normalization, filtering, and providers
tests/               Automated Python tests
```

## 🗺️ Scope and next steps

This repository is a local-first portfolio application, not a hosted commercial
service. Before considering network or multi-user deployment, it would need an
authentication and authorization design, deployment-specific secret handling,
operational monitoring, and a reviewed data-protection model. Do not expose the
current unauthenticated API to a network.

The Indeed API provider remains a guarded stub. Dashboard browser collection
requires explicit user authorization and may pause for manual verification;
the application does not guarantee that any third-party site will allow access.

### On the roadmap: more job boards

The project is intended to grow beyond a single board. Future work can add
separate provider adapters for additional job boards and authorized APIs, then
normalize and deduplicate their results in the shared workspace. The goal is
broader coverage and more opportunities to review—not a promise of a specific
number of listings. Each integration must follow that source's documented
access rules and authorization requirements; no additional boards are
currently implemented.

## 🤝 Contributing

Issues and pull requests are welcome. Please keep changes focused, add tests for
behavior changes, and preserve the local-only security boundary and provider
authorization gates. Never include a real `.env`, database, browser profile,
job-search export, or report containing personal data in a pull request.

There is not yet a `LICENSE` file. Choose a license before inviting others to
reuse or distribute the project; until then, do not assume it is open source.

---

<div align="center">

**Built to make the job-search workflow clearer—not to automate around a site’s rules.**

</div>
