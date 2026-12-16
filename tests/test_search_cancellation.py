from api import main as api_main


def test_cancel_finalization_runs_after_releasing_search_lock(monkeypatch):
    observed = []

    def finish_search(*args):
        acquired = api_main._search_lock.acquire(timeout=0.1)
        observed.append(acquired)
        if acquired:
            api_main._search_lock.release()
        assert acquired

    monkeypatch.setattr(api_main, "_finish_search", finish_search)
    with api_main._search_lock:
        api_main._search_state["cancel_requested"] = True
    try:
        assert api_main._finish_cancelled_search_if_requested(
            1, object(), 0, [], object()
        )
        assert observed == [True]
    finally:
        with api_main._search_lock:
            api_main._search_state.update({
                "running": False,
                "cancel_requested": False,
                "status": "idle",
                "session_id": None,
                "current_title": "",
                "current_index": 0,
                "total_titles": 0,
                "found": 0,
                "duplicates": 0,
                "error": None,
                "elapsed_seconds": 0,
                "started_at": None,
            })
