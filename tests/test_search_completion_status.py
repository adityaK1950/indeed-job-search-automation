from types import SimpleNamespace

from api.main import _search_completion_status


def _summary(*, succeeded=0, empty=0, failed=0, unavailable=0):
    return SimpleNamespace(
        titles_succeeded=succeeded,
        titles_empty=empty,
        titles_failed=failed,
        titles_unavailable=unavailable,
    )


def test_search_status_distinguishes_empty_success_from_failure():
    assert _search_completion_status(_summary(empty=2)) == "completed"
    assert _search_completion_status(_summary(succeeded=1, failed=1)) == "partial"
    assert _search_completion_status(_summary(unavailable=1)) == "failed"
