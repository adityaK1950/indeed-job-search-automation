# Development Roadmap

This roadmap reflects the current local-first application. It avoids promising
an API integration or public deployment that does not exist yet.

## Implemented

- FastAPI backend and React/TypeScript dashboard.
- SQLite persistence for settings, search configurations, sessions, jobs, and
  application status.
- Search title selection, saved configurations, filters, and search history.
- Browser detection and safe local Brave CDP attachment without launching a
  fallback browser.
- Explicit authorization gates for the optional dashboard Indeed browser
  workflow, with human-controlled pause/resume for verification.
- CSV/JSON, exported email-alert, and manual paste import flows.
- Filtering, deduplication, and self-contained HTML reports.
- Python test suite and Windows GitHub Actions checks for backend and frontend.

## Known limitations

- The dashboard API has no authentication and is intended for local,
  single-user use. Network or multi-user deployment is not supported.
- The application cannot verify that a user has written permission to automate
  a third-party service. The authorization control is an attestation, not a
  permission check.
- The Indeed API provider is a guarded stub. An approved API integration is
  not implemented.
- Dashboard browser collection can be blocked, unavailable, or require manual
  verification; the app does not bypass access controls or guarantee results.
- Dashboard file-import workflows are not yet available; use the existing
  CLI/browser-assistant import paths.
- There is no `LICENSE` file yet; select one before inviting others to reuse or
  distribute the project.

## Possible next steps

1. Decide and document the project's license.
2. Add dashboard import flows that reuse the existing import providers.
3. Extend the provider architecture to additional job boards and authorized
   APIs. Normalize results into the shared job model and deduplicate across
   sources to broaden coverage; listing volume will depend on each source.
4. Implement an Indeed integration only if an approved API and written
   authorization are obtained; test it against documented API terms.
5. If network deployment is ever required, first design authentication,
   authorization, data isolation, secret management, and operational
   monitoring. Do not deploy the current unauthenticated API publicly.
