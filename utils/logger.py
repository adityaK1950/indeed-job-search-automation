"""
Centralised logging configuration.

Call ``setup_logging()`` once at application startup before any other
module emits log records.
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path
from typing import Optional


_CONSOLE_FORMAT = "%(asctime)s  %(levelname)-8s  %(name)s — %(message)s"
_FILE_FORMAT = "%(asctime)s  %(levelname)-8s  %(name)-35s  %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(
    level: str = "INFO",
    log_dir: Optional[Path] = None,
    log_to_file: bool = True,
    run_timestamp: Optional[str] = None,
) -> None:
    """
    Configure the root logger with a console handler and an optional
    rotating-file handler.

    Parameters
    ----------
    level:
        One of DEBUG, INFO, WARNING, ERROR, CRITICAL.
    log_dir:
        Directory where log files are stored.  Created if it does not exist.
    log_to_file:
        Whether to also write logs to a rotating file.
    run_timestamp:
        Timestamp string used to name the log file, e.g. ``20240115_143022``.
        When omitted, the file is named ``app.log``.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove any handlers that were added before setup (avoids duplicates when
    # setup_logging is called more than once, e.g. in tests).
    root_logger.handlers.clear()

    # --- Console handler ---
    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(logging.Formatter(_CONSOLE_FORMAT, datefmt=_DATE_FORMAT))
    root_logger.addHandler(console_handler)

    # --- File handler (optional) ---
    if log_to_file and log_dir is not None:
        log_dir = Path(log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        filename = f"run_{run_timestamp}.log" if run_timestamp else "app.log"
        log_path = log_dir / filename

        file_handler = logging.handlers.RotatingFileHandler(
            log_path,
            maxBytes=5 * 1024 * 1024,  # 5 MB per file
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(logging.Formatter(_FILE_FORMAT, datefmt=_DATE_FORMAT))
        root_logger.addHandler(file_handler)

    # Quiet noisy third-party loggers
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
