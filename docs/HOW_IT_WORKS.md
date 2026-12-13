# How It Works

## Two entry points, one pipeline

```
                    ┌─────────────────────┐
                    │  browser_assistant  │  ← interactive use
                    └────────┬────────────┘
                             │  collects NormalisedJobRecord list
                             ▼
┌─────────────────────────────────────────────────┐
│               Shared pipeline                   │
│                                                 │
│  FilterService  →  DeduplicationService         │
│       →  ReportGenerator  →  HTML report        │
└─────────────────────────────────────────────────┘
                             ▲
                    ┌────────┴────────────┐
                    │      main.py        │  ← batch use
                    └─────────────────────┘
```

Both entry points feed the same downstream pipeline. The only difference is how records get in.

---

## Browser Assistant workflow (`browser_assistant.py`)

```
browser_assistant.py
  │
  ├─ 1. Load config from .env
  ├─ 2. Launch Chromium → open https://in.indeed.com/
  │       (browser stays open — user has full control)
  │
  ├─ 3. Print title menu (all 25 titles, grouped)
  │
  ├─ 4. Main loop — user chooses:
  │
  │   [T] Copy a title → clipboard (via pyperclip, optional)
  │       User pastes into Indeed's search box manually
  │
  │   [P] Paste job details:
  │       User copies text from an Indeed job page → pastes here
  │       PasteImportProvider.parse() extracts fields →
  │           NormalisedJobRecord appended to session list
  │
  │   [F] Import a file:
  │       ManualImportProvider loads CSV or JSON →
  │           records appended to session list
  │
  │   [S] Show collected jobs (summary table)
  │
  │   [B] Bring browser window to front
  │
  │   [G / Q] Generate report:
  │       FilterService → DeduplicationService →
  │           ReportGenerator → Indeed_Job_Search_YYYY-MM-DD_HH-MM-SS.html
  │
  └─ Exit
```

### What the browser assistant does NOT do

- Does not read, scrape or interact with Indeed's pages programmatically.
- Does not intercept network traffic.
- Does not store passwords, session cookies or tokens.
- Does not submit any form or click any button on Indeed.
- Does not bypass login, CAPTCHA or any access control.

The browser is opened with `playwright.chromium.launch(headless=False)`. After that, all Indeed interaction is 100% manual.

---

## Batch pipeline workflow (`main.py`)

```
main.py
  │
  ├─ SearchService._build_providers()
  │       → ManualImportProvider (if MANUAL_IMPORT_ENABLED)
  │       → EmailAlertProvider   (if EMAIL_ALERTS_ENABLED)
  │       → IndeedProvider       (if INDEED_ENABLED — stub, NOT_AUTHORIZED)
  │
  ├─ For each of 25 titles × each provider:
  │       provider.search_title(title, config) → ProviderResult
  │
  ├─ FilterService.apply()
  ├─ DeduplicationService.deduplicate()
  └─ ReportGenerator.generate() → HTML report
```

---

## PasteImportProvider parsing strategy

When the user pastes text from an Indeed job page:

1. **URL list mode** — if every non-empty line is a URL, create one minimal record per URL.
2. **Block mode** — split by blank lines or `---` separators, parse each block.
3. **Single block** — if no separators found, treat the whole text as one job.

For each block:
- Extract all HTTPS URLs; use the first Indeed URL found.
- Extract the `jk=` parameter from Indeed URLs as the job ID.
- Match `Key: Value` pairs against ~30 label aliases.
- Freeform salary strings go into the description context — not parsed as numbers (avoids fabrication).
- Missing fields remain `None`.

---

## Deduplication

Three passes, in priority order:

| Pass | Key | Catches |
|---|---|---|
| 1 | Board-native job ID (`jk=`) | Exact same Indeed listing |
| 2 | Canonical URL | Same URL with different tracking params |
| 3 | MD5 of title+company+location | Same job pasted twice / imported from two files |

The first occurrence is always kept. Input order determines which is "first".

---

## Indeed Provider

The `IndeedProvider` is a purposeful stub:

- Without `INDEED_API_KEY` → `is_available = False` → `UNAVAILABLE` status.
- With `INDEED_API_KEY` but no implementation → `NOT_AUTHORIZED`.
- `_authorised_search()` raises `NotImplementedError` as a guard.

This design means enabling Indeed requires both credentials **and** a reviewed implementation — not just a config flag.

---

## Report self-containment

The HTML report has no CDN dependency. All CSS and JavaScript are inline. `ALL_JOBS` is a single JSON array embedded in a `<script>` tag. The report works fully offline once generated.
