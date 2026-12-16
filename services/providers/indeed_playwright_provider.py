"""
Indeed Playwright Provider
==========================

Uses Playwright + Brave (or Chromium) to navigate Indeed India's public
search pages and collect the job listings that appear on screen — exactly
the same information any visitor would see in a browser.

What this provider does
------------------------
- Opens the Indeed search URL for each job title in the same Brave window.
- Reads job card data visible in the DOM (title, company, location, URL,
  posted date, salary, snippet) from the public search results page.
- Paginates through results up to RESULTS_PER_SEARCH.
- Applies a configurable delay between pages to respect Indeed's servers.

What this provider does NOT do
--------------------------------
- It does not bypass login, CAPTCHA, or any access control.
- It does not use stealth / fingerprint-spoofing techniques.
- It does not access member-only endpoints.
- It does not rotate proxies.
- It does not click "Apply" or interact with job applications.

If Indeed displays a verification or access challenge, the dashboard pauses and
waits for the user to handle it and explicitly resume. The CLI stops instead.
Neither path retries with evasion techniques.

Login handling
--------------
If Indeed redirects to a login page, the provider pauses and waits for the
user to sign in manually (up to LOGIN_WAIT_SECONDS). Once a successful
search result page is detected, automation resumes.

Indeed URL structure used
--------------------------
  https://in.indeed.com/jobs?q=<title>&l=<location>&fromage=<days>&sort=date
  
  Additional filter params are appended from config (job type, remote, etc.)
  These are standard query parameters documented in Indeed's public search URL.
"""

from __future__ import annotations

import logging
import re
import time
import urllib.parse
from datetime import date, datetime
from typing import Callable, Optional

from models.job import JobRecord, NormalisedJobRecord, ApplicationStatus
from .base_provider import BaseJobProvider, ProviderResult, ProviderStatus

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_BASE_URL = "https://in.indeed.com/jobs"
_JOBS_PER_PAGE = 15          # Indeed shows ~15 cards per page

# CSS selectors for Indeed's job card DOM structure.
# Indeed periodically changes class names; we use multiple fallbacks.
_CARD_SELECTORS = [
    "div.job_seen_beacon",
    "div[data-testid='slot-container']",
    "li.css-5lfssm",
    "div.tapItem",
]

_TITLE_SELECTORS = [
    "h2.jobTitle span[title]",
    "h2.jobTitle span",
    "a.jcs-JobTitle span",
    "[data-testid='jobTitle'] span",
    "h2[data-testid='jobTitle'] span",
]

_COMPANY_SELECTORS = [
    "[data-testid='company-name']",
    "span.companyName",
    "div[data-company-name]",
]

_LOCATION_SELECTORS = [
    "[data-testid='text-location']",
    "div.companyLocation",
    "div[data-testid='job-location']",
]

_SALARY_SELECTORS = [
    "[data-testid='attribute_snippet_testid']",
    "div.metadata div.salary-snippet",
    "span.salary-snippet-container",
]

_DATE_SELECTORS = [
    "span[data-testid='myJobsStateDate']",
    "span.date",
    "div.jobMetaDataGroup span",
]

_LINK_SELECTORS = [
    "h2.jobTitle a",
    "a.jcs-JobTitle",
    "a[data-testid='job-title-link']",
    "a[id^='job_']",
]

# Indeed login indicators
_LOGIN_URL_PATTERNS = [
    "account.indeed.com",
    "indeed.com/account",
    "indeed.com/login",
    "/auth",
    "secure.indeed.com",
]

# Strong signals only; generic words such as "robot" or "rate limit" also
# commonly appear in ordinary job descriptions.
_BLOCK_URL_PATH_PATTERNS = (
    "/captcha",
    "/challenge",
    "/verification",
    "/verify",
)
_BLOCK_BODY_PATTERNS = (
    "captcha challenge",
    "captcha verification",
    "complete the captcha",
    "solve the captcha",
    "additional verification required",
    "are you a human",
    "you are a human",
    "are you a robot",
    "not a robot",
    "verify you are human",
    "access denied",
    "rate limit exceeded",
    "too many requests",
    "unusual traffic",
    "automated requests",
)


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class IndeedPlaywrightProvider(BaseJobProvider):
    """
    Collect publicly visible Indeed job listings using Playwright.

    Parameters
    ----------
    page:
        A Playwright ``Page`` object for an already-open browser session.
        Pass ``None`` to disable this provider (it will return UNAVAILABLE).
    request_delay: float
        Seconds to wait between page requests. Default 2.5.
    page_load_timeout: int
        Milliseconds to wait for a page to load. Default 20_000.
    login_wait_seconds: int
        How long to wait for the user to log in if Indeed shows a login page.
    max_retries: int
        How many times to retry a failed page load before giving up on a title.
    """

    def __init__(
        self,
        page=None,
        request_delay: float = 2.5,
        page_load_timeout: int = 20_000,
        login_wait_seconds: int = 120,
        max_retries: int = 2,
        manual_verification_handler: Optional[Callable[[], bool]] = None,
        verification_resolved_handler: Optional[Callable[[], None]] = None,
    ) -> None:
        self._page = page
        self._request_delay = request_delay
        self._page_load_timeout = page_load_timeout
        self._login_wait_seconds = login_wait_seconds
        self._max_retries = max_retries
        self._manual_verification_handler = manual_verification_handler
        self._verification_resolved_handler = verification_resolved_handler
        self._blocked = False   # once blocked, stop all further searches
        self._blocked_detail: Optional[str] = None

    # ------------------------------------------------------------------
    # BaseJobProvider interface
    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        return "indeed_playwright"

    @property
    def is_available(self) -> bool:
        return self._page is not None and not self._blocked

    @property
    def blocked_detail(self) -> Optional[str]:
        return self._blocked_detail

    def search_title(self, title: str, config) -> ProviderResult:
        """Search Indeed for one job title and return all visible results."""
        if self._page is None:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.UNAVAILABLE,
                error_detail="No Playwright page provided.",
            )
        if self._blocked:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.UNAVAILABLE,
                error_detail="Provider stopped after block/CAPTCHA detection.",
            )

        records: list[NormalisedJobRecord] = []
        date_found = datetime.now()

        # Build URL parameters
        params = _build_search_params(title, config)
        url = f"{_BASE_URL}?{params}"

        logger.info("[indeed_playwright] Searching: %s", title)
        logger.debug("[indeed_playwright] URL: %s", url)

        pages_fetched = 0
        max_pages = max(1, (config.results_per_search + _JOBS_PER_PAGE - 1) // _JOBS_PER_PAGE)

        while pages_fetched < max_pages and len(records) < config.results_per_search:
            page_url = url if pages_fetched == 0 else _add_start_param(url, pages_fetched * _JOBS_PER_PAGE)

            attempt = 0
            page_records = None
            while attempt <= self._max_retries:
                result = self._fetch_page(page_url, title, date_found)
                if result is None:
                    # Fatal: verification/access challenge or login timeout
                    if records:
                        return ProviderResult(
                            provider_name=self.name,
                            search_title=title,
                            status=ProviderStatus.SUCCESS,
                            records=records,
                        )
                    return ProviderResult(
                        provider_name=self.name,
                        search_title=title,
                        status=ProviderStatus.UNAVAILABLE,
                        error_detail=self._blocked_detail or "Search stopped.",
                    )
                if isinstance(result, list):
                    page_records = result
                    break
                # Transient error — retry
                attempt += 1
                if attempt <= self._max_retries:
                    logger.warning(
                        "[indeed_playwright] Retrying page %d for '%s' (attempt %d/%d)",
                        pages_fetched + 1, title, attempt, self._max_retries,
                    )
                    time.sleep(self._request_delay * 2)

            if page_records is None:
                logger.error("[indeed_playwright] All retries failed for '%s' page %d", title, pages_fetched + 1)
                break

            if not page_records:
                logger.info("[indeed_playwright] No more results for '%s' at page %d", title, pages_fetched + 1)
                break

            records.extend(page_records)
            pages_fetched += 1
            logger.info(
                "[indeed_playwright] '%s': page %d → %d cards (total %d)",
                title, pages_fetched, len(page_records), len(records),
            )

            # Respect Indeed's servers
            if pages_fetched < max_pages and len(records) < config.results_per_search:
                time.sleep(self._request_delay)

        if not records:
            return ProviderResult(
                provider_name=self.name,
                search_title=title,
                status=ProviderStatus.SUCCESS_EMPTY,
            )

        # Trim to requested limit
        records = records[: config.results_per_search]
        return ProviderResult(
            provider_name=self.name,
            search_title=title,
            status=ProviderStatus.SUCCESS,
            records=records,
        )

    # ------------------------------------------------------------------
    # Page fetching
    # ------------------------------------------------------------------

    def _stop_if_challenged(self, url: str, body_text: str) -> bool:
        if not _is_blocked(url, body_text):
            return False

        while self._manual_verification_handler:
            if not self._manual_verification_handler():
                break

            current_url = self._page.url
            try:
                current_body = self._page.inner_text("body", timeout=5_000).lower()
            except Exception:
                current_body = ""
            if not _is_blocked(current_url, current_body):
                if self._verification_resolved_handler:
                    self._verification_resolved_handler()
                logger.info(
                    "[indeed_playwright] Manual verification cleared; resuming "
                    "after explicit user confirmation."
                )
                return False

        logger.error(
            "[indeed_playwright] Indeed displayed a verification or access "
            "challenge. Stopping without retrying, navigating away, or bypassing it."
        )
        print(
            "\n  [Indeed] Additional verification or access restriction detected.\n"
            "  Automation has stopped. Handle the page manually in Brave.\n"
        )
        self._blocked = True
        self._blocked_detail = (
            "Indeed displayed an additional verification or access "
            "challenge. Automation stopped; handle the page manually in "
            "Brave. This search will not resume automatically."
        )
        return True

    def _fetch_page(
        self, url: str, title: str, date_found: datetime
    ):
        """
        Navigate to ``url`` and extract job cards.

        Returns:
          list[NormalisedJobRecord]  — success (may be empty)
          "transient_error"          — retriable failure
          None                       — fatal (blocked / login timeout)
        """
        existing_url = self._page.url
        try:
            existing_body = self._page.inner_text("body", timeout=5_000).lower()
        except Exception:
            existing_body = ""
        if self._stop_if_challenged(existing_url, existing_body):
            return None

        try:
            self._page.goto(url, timeout=self._page_load_timeout, wait_until="domcontentloaded")
        except Exception as exc:
            logger.warning("[indeed_playwright] Navigation error: %s", exc)
            return "transient_error"

        current_url = self._page.url

        # ── Check for login wall ─────────────────────────────────────────
        if _is_login_page(current_url):
            logger.info(
                "[indeed_playwright] Indeed login page detected. "
                "Waiting up to %ds for manual sign-in…",
                self._login_wait_seconds,
            )
            print(
                f"\n  [LOGIN] Indeed requires login.\n"
                f"  Please sign in in the Brave window.\n"
                f"  Waiting up to {self._login_wait_seconds}s…\n"
            )
            signed_in = self._wait_for_login(url)
            if not signed_in:
                if not self._blocked:
                    logger.error(
                        "[indeed_playwright] Login wait timed out. Stopping provider."
                    )
                    self._blocked = True
                    self._blocked_detail = (
                        "Indeed login did not complete before the configured wait "
                        "expired. Automation stopped."
                    )
                return None
            current_url = self._page.url

        # ── Check for CAPTCHA / block ────────────────────────────────────
        try:
            body_text = self._page.inner_text("body", timeout=5_000).lower()
        except Exception:
            body_text = ""

        if self._stop_if_challenged(current_url, body_text):
            return None

        # ── Extract job cards ────────────────────────────────────────────
        try:
            records = self._extract_cards(title, date_found)
        except Exception as exc:
            logger.error("[indeed_playwright] Card extraction error: %s", exc, exc_info=True)
            return "transient_error"

        return records

    # ------------------------------------------------------------------
    # Login wait
    # ------------------------------------------------------------------

    def _wait_for_login(self, original_url: str) -> bool:
        """
        Poll until the page is no longer a login page or timeout expires.
        Returns True if login succeeded, False on timeout.
        """
        deadline = time.time() + self._login_wait_seconds
        while time.time() < deadline:
            time.sleep(2)
            current = self._page.url
            try:
                body_text = self._page.inner_text("body", timeout=5_000).lower()
            except Exception:
                body_text = ""
            if self._stop_if_challenged(current, body_text):
                return False
            if not _is_login_page(current):
                logger.info("[indeed_playwright] Login detected — resuming.")
                # Navigate to the original search after login
                try:
                    self._page.goto(
                        original_url,
                        timeout=self._page_load_timeout,
                        wait_until="domcontentloaded",
                    )
                except Exception:
                    pass
                return True
        return False

    # ------------------------------------------------------------------
    # Card extraction
    # ------------------------------------------------------------------

    def _extract_cards(
        self, title: str, date_found: datetime
    ) -> list[NormalisedJobRecord]:
        """Extract all job cards visible on the current page."""
        records: list[NormalisedJobRecord] = []

        # Find card container using fallback selectors
        cards = []
        for sel in _CARD_SELECTORS:
            try:
                cards = self._page.query_selector_all(sel)
                if cards:
                    logger.debug("[indeed_playwright] Cards found with selector: %s", sel)
                    break
            except Exception:
                continue

        if not cards:
            logger.debug("[indeed_playwright] No job cards found on page.")
            return []

        for card in cards:
            try:
                rec = self._extract_one_card(card, title, date_found)
                if rec:
                    records.append(rec)
            except Exception as exc:
                logger.debug("[indeed_playwright] Card parse error (skipping): %s", exc)

        return records

    def _extract_one_card(self, card, title: str, date_found: datetime) -> Optional[NormalisedJobRecord]:
        """Extract a single job card element into a NormalisedJobRecord."""
        # Title
        job_title = _card_text(card, _TITLE_SELECTORS) or _card_attr(card, _LINK_SELECTORS, "title")
        if not job_title:
            return None

        # Company
        company = _card_text(card, _COMPANY_SELECTORS)

        # Location
        location = _card_text(card, _LOCATION_SELECTORS)

        # Salary
        salary_raw = _card_text(card, _SALARY_SELECTORS)

        # Date
        date_text = _card_text(card, _DATE_SELECTORS)
        date_posted = _parse_indeed_date(date_text)

        # URL & job ID
        job_url, job_id = _extract_url_and_id(card)

        # Discard cards that have no valid Indeed job URL.
        # These are ad cards whose href is a tracking redirect with no jk= param.
        if not job_url:
            logger.debug("[indeed_playwright] Skipping card with no valid job URL (ad/redirect card).")
            return None

        # Description snippet
        description = None
        for desc_sel in ["div.job-snippet", "ul.jobsearch-ResultsList-items ~ div", "div[data-testid='jobDesc']", "div.heading6"]:
            try:
                el = card.query_selector(desc_sel)
                if el:
                    description = el.inner_text().strip() or None
                    break
            except Exception:
                pass

        raw = JobRecord(
            job_id=job_id,
            job_url=job_url,
            title=job_title,
            company=company,
            location=location,
            description=description,
            salary_min=None,
            salary_max=None,
            salary_currency=None,
            salary_interval=None,
            date_posted=date_posted,
            date_found=date_found,
            search_keyword=title,
            source="indeed",
            application_status=ApplicationStatus.NOT_APPLIED,
        )

        # Store raw salary string in description if present and no parsed salary
        if salary_raw and raw.description:
            raw.description = raw.description.rstrip() + f"\nSalary: {salary_raw}"
        elif salary_raw:
            raw.description = f"Salary: {salary_raw}"

        return NormalisedJobRecord.from_raw(raw)


# ---------------------------------------------------------------------------
# URL building helpers
# ---------------------------------------------------------------------------


def _build_search_params(title: str, config) -> str:
    """Build the Indeed query string from title and config."""
    params: dict[str, str] = {}
    params["q"] = title
    params["sort"] = "date"

    # Location
    if config.job_location:
        params["l"] = config.job_location
    else:
        params["l"] = "India"

    # Date filter
    if config.date_posted:
        days_map = {"today": "1", "3days": "3", "week": "7", "month": "30"}
        fromage = days_map.get(config.date_posted)
        if fromage:
            params["fromage"] = fromage

    # Job type — Indeed uses jt= parameter
    if config.job_types:
        jt_map = {
            "fulltime": "fulltime",
            "parttime": "parttime",
            "contract": "contract",
            "temporary": "temporary",
            "internship": "internship",
        }
        for jt in config.job_types:
            mapped = jt_map.get(jt.lower())
            if mapped:
                params["jt"] = mapped
                break

    # Remote — Indeed uses rbl= or remotejob=1
    if config.work_modes and "remote" in config.work_modes:
        params["remotejob"] = "1"

    # Experience level — Indeed uses explvl= parameter
    if config.experience_levels:
        explvl_map = {
            "entry_level": "entry_level",
            "mid_level": "mid_level",
            "senior_level": "senior_level",
        }
        for el in config.experience_levels:
            mapped = explvl_map.get(el.lower())
            if mapped:
                params["explvl"] = mapped
                break

    return urllib.parse.urlencode(params)


def _add_start_param(url: str, start: int) -> str:
    """Add or update the start= pagination parameter in a URL."""
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query)
    qs["start"] = [str(start)]
    new_query = urllib.parse.urlencode({k: v[0] for k, v in qs.items()})
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


# ---------------------------------------------------------------------------
# DOM extraction helpers
# ---------------------------------------------------------------------------


def _card_text(card, selectors: list[str]) -> Optional[str]:
    """Return stripped inner text of the first matching selector, or None."""
    for sel in selectors:
        try:
            el = card.query_selector(sel)
            if el:
                text = el.inner_text().strip()
                if text:
                    return text
        except Exception:
            continue
    return None


def _card_attr(card, selectors: list[str], attr: str) -> Optional[str]:
    """Return an attribute value from the first matching selector."""
    for sel in selectors:
        try:
            el = card.query_selector(sel)
            if el:
                val = el.get_attribute(attr)
                if val:
                    return val.strip()
        except Exception:
            continue
    return None


def _extract_url_and_id(card) -> tuple[Optional[str], Optional[str]]:
    """
    Extract job URL and ID from a job card.

    Rules
    -----
    - Use an Indeed job link containing a ``jk=`` job-ID parameter.
    - Indeed's ``/rc/clk`` tracking link is accepted when it contains a job ID
      and normalized to the direct job URL.
    - Do not synthesize a URL from card metadata when no job link is present.
    """
    for sel in _LINK_SELECTORS:
        try:
            el = card.query_selector(sel)
            if not el:
                continue
            href = el.get_attribute("href") or ""
            if not href:
                continue

            parsed = urllib.parse.urlparse(
                urllib.parse.urljoin("https://in.indeed.com", href)
            )
            host = (parsed.hostname or "").lower()
            if host != "indeed.com" and not host.endswith(".indeed.com"):
                continue

            path = parsed.path.lower().rstrip("/")
            if path.startswith("/pagead/") or path in {"/clk", "/aclk"}:
                continue

            job_ids = urllib.parse.parse_qs(parsed.query).get("jk", [])
            if not job_ids or not re.fullmatch(r"[A-Za-z0-9]+", job_ids[0]):
                continue
            job_id = job_ids[0]
            job_url = _canonical_job_url(parsed.geturl())
            return job_url, job_id
        except Exception:
            continue

    return None, None


def _canonical_job_url(url: str) -> str:
    """Strip tracking parameters, keep only the job identity params."""
    try:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        job_ids = qs.get("jk", [])
        if parsed.path.lower().rstrip("/") == "/rc/clk" and job_ids:
            return "https://in.indeed.com/viewjob?" + urllib.parse.urlencode(
                {"jk": job_ids[0]}
            )

        clean = {k: v[0] for k, v in qs.items() if k in {"jk", "q", "l"}}
        return urllib.parse.urlunparse(
            parsed._replace(query=urllib.parse.urlencode(clean))
        )
    except Exception:
        return url


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------


_DATE_RE_DAYS = re.compile(r"(\d+)\+?\s*day", re.IGNORECASE)
_DATE_RE_HOURS = re.compile(r"(\d+)\s*hour", re.IGNORECASE)
_DATE_RE_JUST_NOW = re.compile(r"just\s*posted|today|just\s*now", re.IGNORECASE)


def _parse_indeed_date(text: Optional[str]) -> Optional[date]:
    """Parse Indeed's relative date strings like '3 days ago', '1 hour ago'."""
    if not text:
        return None
    text = text.strip()
    today = datetime.now().date()

    if _DATE_RE_JUST_NOW.search(text):
        return today

    m = _DATE_RE_DAYS.search(text)
    if m:
        days = int(m.group(1))
        from datetime import timedelta
        return today - timedelta(days=days)

    m = _DATE_RE_HOURS.search(text)
    if m:
        return today  # same day

    return None


# ---------------------------------------------------------------------------
# Block / login detection
# ---------------------------------------------------------------------------


def _is_login_page(url: str) -> bool:
    url_lower = url.lower()
    return any(p in url_lower for p in _LOGIN_URL_PATTERNS)


def _is_blocked(url: str, body_text: str) -> bool:
    path = urllib.parse.urlsplit(url).path.lower()
    body = body_text.lower()
    return (
        any(pattern in path for pattern in _BLOCK_URL_PATH_PATTERNS)
        or any(pattern in body for pattern in _BLOCK_BODY_PATTERNS)
    )
