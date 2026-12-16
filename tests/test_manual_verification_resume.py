import threading
import time

import pytest
from fastapi import HTTPException

from api import main as api_main


def _set_search_state(**values):
    with api_main._search_lock:
        api_main._search_state.update(values)


def _reset_search_state():
    with api_main._search_lock:
        api_main._search_state.update({
            "running": False,
            "session_id": None,
            "current_title": "",
            "current_index": 0,
            "total_titles": 0,
            "found": 0,
            "duplicates": 0,
            "status": "idle",
            "error": None,
            "elapsed_seconds": 0,
            "started_at": None,
            "cancel_requested": False,
            "verification_required": False,
        })
    api_main._verification_resume_event.clear()


def _wait_until_paused():
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        with api_main._search_lock:
            if api_main._search_state["status"] == "paused_verification":
                return
        time.sleep(0.005)
    raise AssertionError("Search worker did not pause for verification")


def test_resume_endpoint_only_accepts_paused_verification():
    _reset_search_state()
    try:
        with pytest.raises(HTTPException) as exc_info:
            api_main.resume_search()
        assert exc_info.value.status_code == 409

        _set_search_state(
            running=True,
            status="paused_verification",
            cancel_requested=False,
        )
        response = api_main.resume_search()
        assert "only if the page no longer shows" in response["message"]
        assert api_main._verification_resume_event.is_set()
        with api_main._search_lock:
            assert api_main._search_state["status"] == "checking_verification"
    finally:
        _reset_search_state()


def test_pause_waits_for_explicit_resume():
    _reset_search_state()
    result = []
    worker = threading.Thread(
        target=lambda: result.append(
            api_main._wait_for_manual_verification_resume()
        )
    )
    try:
        _set_search_state(running=True, cancel_requested=False)
        worker.start()
        _wait_until_paused()
        assert result == []

        api_main.resume_search()
        worker.join(timeout=1)

        assert not worker.is_alive()
        assert result == [True]
    finally:
        _reset_search_state()
        if worker.is_alive():
            api_main._verification_resume_event.set()
            worker.join(timeout=1)


def test_cancel_releases_worker_waiting_for_verification():
    _reset_search_state()
    result = []
    worker = threading.Thread(
        target=lambda: result.append(
            api_main._wait_for_manual_verification_resume()
        )
    )
    try:
        _set_search_state(running=True, cancel_requested=False)
        worker.start()
        _wait_until_paused()

        api_main.cancel_search()
        worker.join(timeout=1)

        assert not worker.is_alive()
        assert result == [False]
    finally:
        _reset_search_state()
        if worker.is_alive():
            api_main._verification_resume_event.set()
            worker.join(timeout=1)
