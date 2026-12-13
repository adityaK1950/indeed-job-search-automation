"""
Report generator — renders the Jinja2 HTML template and writes the output file.
"""

from __future__ import annotations

import json
import logging
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from models.job import NormalisedJobRecord
from config.settings import AppConfig

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).parent / "templates"
_MAIN_TEMPLATE = "report.html.jinja2"


class ReportGenerator:
    """
    Render an interactive HTML report from job records and provider summaries.

    Parameters
    ----------
    config:
        Validated AppConfig.
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._env = Environment(
            loader=FileSystemLoader(str(_TEMPLATE_DIR)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self._env.filters["tojson"] = lambda v: json.dumps(
            v, default=str, ensure_ascii=False
        )

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def generate(
        self,
        unique_records: list[NormalisedJobRecord],
        duplicate_count: int,
        total_raw_count: int,
        output_path: Path,
        provider_summaries: Optional[list] = None,
        generated_at: Optional[datetime] = None,
        # Legacy parameter kept for backwards compatibility with tests
        failed_titles: Optional[list[str]] = None,
    ) -> Path:
        """
        Render the HTML report and write it to *output_path*.

        Parameters
        ----------
        unique_records:
            Deduplicated, filtered job records to display.
        duplicate_count:
            Number of duplicates that were removed.
        total_raw_count:
            Total raw results before filtering and deduplication.
        output_path:
            Path where the HTML file is written.
        provider_summaries:
            List of ``ProviderSummary`` objects from ``SearchService``.
        generated_at:
            Timestamp shown in the report footer.  Defaults to now.
        failed_titles:
            Legacy parameter — list of titles with no results (pre-provider
            architecture).  Used only by existing unit tests.
        """
        generated_at = generated_at or datetime.now()
        output_path = Path(output_path)

        logger.info("Rendering HTML report to: %s", output_path)

        jobs_data = [r.to_dict() for r in unique_records]

        # Build filter-dropdown values from actual data
        locations    = sorted({r.location       for r in unique_records if r.location})
        job_types    = sorted({r.job_type        for r in unique_records if r.job_type})
        work_modes   = sorted({r.work_mode       for r in unique_records if r.work_mode})
        exp_levels   = sorted({r.experience_level for r in unique_records if r.experience_level})
        keywords     = sorted({r.search_keyword  for r in unique_records if r.search_keyword})
        companies    = sorted({r.company         for r in unique_records if r.company})
        sources      = sorted({r.source          for r in unique_records if r.source})

        # Serialise provider summaries for the template
        provider_status_rows = []
        if provider_summaries:
            for s in provider_summaries:
                provider_status_rows.append({
                    "name": s.provider_name,
                    "enabled": s.enabled,
                    "overall": s.overall_status,
                    "searched": s.titles_searched,
                    "succeeded": s.titles_succeeded,
                    "empty": s.titles_empty,
                    "failed": s.titles_failed,
                    "not_authorized": s.titles_not_authorized,
                    "unavailable": s.titles_unavailable,
                    "total_records": s.total_records,
                    "errors": s.errors[:3],  # cap at 3 to keep report tidy
                })

        template_ctx = {
            # Report metadata
            "report_title": self._config.report_title,
            "generated_at": generated_at.strftime("%d %B %Y, %H:%M:%S"),
            "job_location_filter": self._config.job_location or "No location filter",

            # Summary numbers
            "total_raw": total_raw_count,
            "total_unique": len(unique_records),
            "duplicate_count": duplicate_count,

            # Provider status
            "provider_status_rows": provider_status_rows,

            # Legacy failed_titles support (for existing tests)
            "failed_titles": failed_titles or [],
            "failed_count": len(failed_titles) if failed_titles else 0,

            # Jobs JSON
            "jobs": jobs_data,

            # Filter dropdowns
            "filter_locations":  locations,
            "filter_job_types":  job_types,
            "filter_work_modes": work_modes,
            "filter_exp_levels": exp_levels,
            "filter_keywords":   keywords,
            "filter_companies":  companies,
            "filter_sources":    sources,

            # Config echo
            "config_summary": self._config.to_dict(),
        }

        template = self._env.get_template(_MAIN_TEMPLATE)
        html_content = template.render(**template_ctx)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html_content, encoding="utf-8")

        logger.info("Report written: %s", output_path.resolve())

        if self._config.open_report_after_run:
            self._open_in_browser(output_path)

        return output_path

    @staticmethod
    def _open_in_browser(path: Path) -> None:
        try:
            webbrowser.open(path.resolve().as_uri())
            logger.info("Opened report in default browser.")
        except Exception as exc:
            logger.warning("Could not open browser: %s", exc)
