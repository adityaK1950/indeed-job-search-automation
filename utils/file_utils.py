"""
File-system helpers: output filename generation, directory management.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def generate_output_filename(
    output_dir: Path,
    prefix: str = "Indeed_Job_Search",
    extension: str = "html",
    timestamp: datetime | None = None,
) -> Path:
    """
    Build a unique, timestamped output filename.

    Format: ``{prefix}_YYYY-MM-DD_HH-MM-SS.{extension}``

    If a file with that name already exists (same second), a numeric suffix
    ``_2``, ``_3``, … is appended to avoid overwriting.

    Parameters
    ----------
    output_dir:
        Target directory.  Created if it does not exist.
    prefix:
        Filename prefix (default ``Indeed_Job_Search``).
    extension:
        File extension without leading dot (default ``html``).
    timestamp:
        ``datetime`` to use.  Defaults to ``datetime.now()``.

    Returns
    -------
    Path
        Full path of the new file.  The file itself is not created.
    """
    if timestamp is None:
        timestamp = datetime.now()

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    base_name = f"{prefix}_{timestamp.strftime('%Y-%m-%d_%H-%M-%S')}"
    candidate = output_dir / f"{base_name}.{extension}"

    if not candidate.exists():
        logger.debug("Output filename: %s", candidate)
        return candidate

    # Collision avoidance
    counter = 2
    while True:
        candidate = output_dir / f"{base_name}_{counter}.{extension}"
        if not candidate.exists():
            logger.debug("Output filename (deduplicated): %s", candidate)
            return candidate
        counter += 1


def ensure_directory(path: Path) -> Path:
    """Create *path* (and any parents) if it does not exist; return it."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_timestamp_string(dt: datetime | None = None) -> str:
    """Return a compact timestamp string suitable for log filenames."""
    dt = dt or datetime.now()
    return dt.strftime("%Y%m%d_%H%M%S")
