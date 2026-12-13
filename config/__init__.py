"""Configuration package — exposes the validated AppConfig instance."""

from .settings import AppConfig, load_config

__all__ = ["AppConfig", "load_config"]
