# Project Overview

**Job Search Automation** is a modular Python 3.12 application that collects job listings from authorised sources, normalises and deduplicates them, and produces a timestamped interactive HTML report.

## Why unauthorized Indeed scraping was removed

The original v1.0 implementation used `python-jobspy` to query Indeed India.  Before a line of code was written, the project investigated Indeed's access policy and found:

- Indeed's **Terms of Service** explicitly prohibit bots, scrapers and AI agents from accessing or data-mining the site without express written permission.
- Indeed's **robots.txt** for `in.indeed.com` disallows the exact paths that any scraper must use (`/jobs/IN/`, `/job/`, `/viewjob`, etc.).
- `python-jobspy` accesses those disallowed paths without authorisation.

Using `python-jobspy` for Indeed is a Terms of Service violation regardless of whether it works technically.  The contradiction between acknowledging this restriction and implementing it anyway is not acceptable.

**`python-jobspy` has been removed from the codebase entirely.**  The application will never make an unauthorised request to Indeed or any other platform.

## Architecture in one sentence

Job data enters only through explicitly authorised **providers**; all downstream processing (normalisation, filtering, deduplication, HTML rendering) is source-agnostic.

## End-to-end flow

1. Load and validate configuration from `.env`.
2. Instantiate enabled providers (manual import, email alerts, future authorised APIs).
3. For each of the 25 configured job titles, ask every provider to search/import.
4. Collect `NormalisedJobRecord` objects from all providers.
5. Apply post-import filters (experience level, job type, work mode, date).
6. Deduplicate across all providers using a three-pass strategy.
7. Render a self-contained interactive HTML report.
8. Name the report `Indeed_Job_Search_YYYY-MM-DD_HH-MM-SS.html` and prevent overwriting.

## Currently functional providers

| Provider | Status | Description |
|---|---|---|
| `manual_import` | **✅ Functional** | Import from a local CSV or JSON file |
| `email_alerts` | **✅ Functional** | Import from an exported job-alert email file |
| `indeed` | **🔒 Stub — requires authorisation** | Returns NOT_AUTHORIZED until an API key and approved integration exist |

## Technology stack

| Concern | Library |
|---|---|
| HTML templates | Jinja2 ≥ 3.1 |
| Data frames (ExtractionService) | pandas ≥ 2.0 |
| Configuration | python-dotenv ≥ 1.0 |
| Testing | pytest ≥ 7.4, pytest-cov ≥ 4.1 |

## Python version

Python 3.11 or later is required.  Developed and tested on Python 3.12.
