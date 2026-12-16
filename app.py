"""
Indeed Job Search Automation — unified startup script.

Starts the FastAPI backend on port 8000 and serves the React dashboard.

Usage:
    python app.py              # start the dashboard
    python app.py --open       # start and open the dashboard
    python app.py --port 9000  # use a different port

Install frontend dependencies once with `npm install` in frontend/.
The dashboard bundle is built automatically on first startup.
"""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

logging.basicConfig(
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def _build_frontend_if_needed() -> bool:
    project_dir = Path(__file__).resolve().parent
    frontend_dir = project_dir / "frontend"
    index_path = project_dir / "api" / "static" / "index.html"
    if index_path.is_file():
        return True

    if not (frontend_dir / "node_modules").is_dir():
        logger.error(
            "Frontend dependencies are missing. Run `npm install` in %s first.",
            frontend_dir,
        )
        return False

    logger.info("Building dashboard frontend...")
    result = subprocess.run(
        "npm run build",
        cwd=frontend_dir,
        shell=True,
        check=False,
    )
    if result.returncode != 0:
        logger.error("Frontend build failed with exit code %d.", result.returncode)
        return False
    return True


def _open_browser_delayed(url: str, delay: float = 2.0) -> None:
    def _open():
        time.sleep(delay)
        webbrowser.open(url)
    threading.Thread(target=_open, daemon=True).start()


def main() -> None:
    parser = argparse.ArgumentParser(description="Indeed Job Search Dashboard")
    parser.add_argument("--port",   type=int, default=8000)
    parser.add_argument("--host",   default="127.0.0.1")
    parser.add_argument("--reload", action="store_true", help="Enable hot-reload (dev only)")
    parser.add_argument("--open",   action="store_true", help="Open browser when ready")
    parser.add_argument("--log-level", default="info")
    args = parser.parse_args()

    # Ensure required directories exist
    for d in ("output", "logs", "data"):
        Path(d).mkdir(exist_ok=True)

    # Set output dir env for the API
    os.environ.setdefault("OUTPUT_DIR", "output")

    if not _build_frontend_if_needed():
        raise SystemExit(1)

    if args.open:
        _open_browser_delayed(f"http://{args.host}:{args.port}", delay=2.5)

    logger.info("Starting Indeed Job Search API on http://%s:%d", args.host, args.port)
    logger.info("API docs:      http://%s:%d/docs", args.host, args.port)
    logger.info("Dashboard:     http://%s:%d", args.host, args.port)

    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level=args.log_level,
    )


if __name__ == "__main__":
    main()
