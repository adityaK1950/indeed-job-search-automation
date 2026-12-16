from db.database import Database


def test_deleting_used_config_preserves_session_history(tmp_path):
    db = Database(tmp_path / "jobs.db")
    config_id = db.upsert_search_config(
        name="Python",
        selected_titles=["Python Developer"],
    )
    session_id = db.create_session(config_id, titles_total=1)

    db.delete_search_config(config_id)

    assert db.get_search_config(config_id) is None
    session = db.get_session(session_id)
    assert session is not None
    assert session["config_id"] is None
    assert session["status"] == "running"
