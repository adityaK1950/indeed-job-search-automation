# Troubleshooting

## Browser does not open

**"playwright is not installed"**
```bash
pip install playwright
python -m playwright install chromium
```

**"Executable doesn't exist"** after installing playwright
```bash
python -m playwright install chromium
```
This downloads the Chromium binary (~180 MB). It only needs to be done once.

**Browser opens but closes immediately**  
Check that `BROWSER_HEADLESS=false` in `.env`. In headless mode the browser exits as soon as the script finishes (use `--headless` only for import-only workflows).

---

## Clipboard does not work (title copy)

Install `pyperclip`:
```bash
pip install pyperclip
```
On Windows you may also need: `pip install pywin32`

Without pyperclip the title is printed to the terminal — copy it manually.

---

## Pasted text produces no records

**Cause:** The text has no recognisable key-value pairs or URLs.

**Fix:** Try one of these formats:

```
Job Title: Python Developer
Company: Acme Corp
Location: Bangalore
Link: https://in.indeed.com/viewjob?jk=abc12345
```

Or just paste the job URL:
```
https://in.indeed.com/viewjob?jk=abc12345
```

For multiple jobs, separate blocks with a blank line or `---`.

---

## Import file not found

**Cause:** `MANUAL_IMPORT_PATH` points to a path that does not exist.

**Fix:** Use an absolute path, or run the script from the project root:
```bash
cd D:\Indeed-Job-Search-Automation
python browser_assistant.py --import data/sample_jobs.csv
```

---

## Report shows 0 jobs

1. Check that your CSV/JSON file has a `title` or `job_title` column.
2. Set `LOG_LEVEL=DEBUG` in `.env` and look for "skipping" or "discarded" in the log.
3. All records may have been filtered out — clear `EXPERIENCE_LEVEL`, `JOB_TYPE`, `WORK_MODE` in `.env`.
4. All records may be duplicates from a previous run. Try pasting fresh jobs.

---

## "No providers are registered"

Enable at least one provider in `.env`:
```env
MANUAL_IMPORT_ENABLED=true
```

---

## Tests fail with ModuleNotFoundError

Run pytest from the project root:
```bash
cd D:\Indeed-Job-Search-Automation
python -m pytest tests/
```

---

## PermissionError writing report or log

Run from a directory you own, or set `OUTPUT_DIR` and `LOG_DIR` to writable paths in `.env`.

---

## "INDEED_ENABLED=true but API key missing"

The Indeed provider requires both `INDEED_ENABLED=true` AND a valid `INDEED_API_KEY`.  
More importantly: enabling Indeed without a formal partnership agreement violates their Terms of Service. The provider returns `UNAVAILABLE` without a key — this is intentional.

---

## Increase verbosity

```env
LOG_LEVEL=DEBUG
```
Or dry-run to validate config:
```bash
python browser_assistant.py --headless --dry-run  # not supported yet — use main.py
python main.py --dry-run
```
