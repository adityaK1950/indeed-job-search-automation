"""Provider defaults must not enable unauthorized Indeed collection."""

from config.settings import AppConfig, load_config


def test_indeed_playwright_is_disabled_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("INDEED_PLAYWRIGHT_ENABLED", raising=False)
    monkeypatch.delenv("INDEED_WRITTEN_AUTHORIZATION", raising=False)

    config = load_config(env_file=tmp_path / "missing.env")

    assert AppConfig().indeed_playwright_enabled is False
    assert AppConfig().indeed_written_authorization is False
    assert config.indeed_playwright_enabled is False
    assert config.indeed_written_authorization is False
    assert "indeed_playwright" not in config.enabled_providers


def test_playwright_toggle_alone_does_not_authorize_collection(monkeypatch, tmp_path):
    monkeypatch.setenv("INDEED_PLAYWRIGHT_ENABLED", "true")
    monkeypatch.delenv("INDEED_WRITTEN_AUTHORIZATION", raising=False)

    config = load_config(env_file=tmp_path / "missing.env")

    assert config.indeed_playwright_enabled is True
    assert config.indeed_written_authorization is False
    assert "indeed_playwright" not in config.enabled_providers


def test_collection_requires_written_authorization_and_provider_toggle(monkeypatch, tmp_path):
    monkeypatch.setenv("INDEED_PLAYWRIGHT_ENABLED", "true")
    monkeypatch.setenv("INDEED_WRITTEN_AUTHORIZATION", "true")

    config = load_config(env_file=tmp_path / "missing.env")

    assert "indeed_playwright" in config.enabled_providers
