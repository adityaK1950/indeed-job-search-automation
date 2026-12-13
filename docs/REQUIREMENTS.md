# Requirements

## Runtime dependencies

| Package | Version | Purpose |
|---|---|---|
| python-dotenv | ≥ 1.0.0 | Loads `.env` into environment variables |
| Jinja2 | ≥ 3.1.0 | HTML report templating |
| pandas | ≥ 2.0.0 | Used by `ExtractionService` for DataFrame-based adapters |

**`python-jobspy` has been intentionally removed.**  
Indeed's Terms of Service prohibit automated scraping without written permission.  
See `docs/PROJECT_OVERVIEW.md` for the full explanation.

## Development / test dependencies

| Package | Version | Purpose |
|---|---|---|
| pytest | ≥ 7.4.0 | Test runner |
| pytest-cov | ≥ 4.1.0 | Coverage reporting |
| ruff | ≥ 0.1.0 | Linter (optional, dev-only) |

## Python version

Python **3.11 or later** is required.

## Installation

```bash
# 1. Clone / download the project
cd Indeed-Job-Search-Automation

# 2. (Recommended) create a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
cp .env.example .env
# Edit .env — set MANUAL_IMPORT_PATH to your jobs file

# 5. Try the included sample data
python main.py --dry-run          # validate config
python main.py                    # run with data/sample_jobs.csv

# 6. Import your own data
# Edit MANUAL_IMPORT_PATH in .env to point to your CSV or JSON file
python main.py
```

## System requirements

- Windows, macOS or Linux
- No internet access required (manual import mode works fully offline)
- No Indeed account required
- No API key required for manual import
