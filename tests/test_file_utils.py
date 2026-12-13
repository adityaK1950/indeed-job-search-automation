"""
Unit tests for file utility functions — filename generation.
"""

from __future__ import annotations

import pytest
from datetime import datetime
from pathlib import Path

from utils.file_utils import generate_output_filename


class TestGenerateOutputFilename:
    def test_format_matches_spec(self, tmp_path):
        """Filename must follow Indeed_Job_Search_YYYY-MM-DD_HH-MM-SS.html."""
        dt = datetime(2024, 3, 15, 9, 5, 7)
        path = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        assert path.name == "Indeed_Job_Search_2024-03-15_09-05-07.html"

    def test_file_in_correct_directory(self, tmp_path):
        dt = datetime(2024, 1, 1, 12, 0)
        path = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        assert path.parent == tmp_path

    def test_collision_avoidance(self, tmp_path):
        """When a file already exists, a numeric suffix must be appended."""
        dt = datetime(2024, 6, 1, 8, 30)
        # Create the base file
        first = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        first.touch()

        second = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        assert second.name.endswith("_2.html")
        assert second != first

    def test_triple_collision(self, tmp_path):
        dt = datetime(2024, 7, 4, 14, 0)
        first = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        first.touch()
        second = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        second.touch()
        third = generate_output_filename(output_dir=tmp_path, timestamp=dt)
        assert "_3" in third.name

    def test_custom_prefix(self, tmp_path):
        dt = datetime(2024, 1, 1, 0, 0)
        path = generate_output_filename(output_dir=tmp_path, prefix="Test_Report", timestamp=dt)
        assert path.name.startswith("Test_Report_")

    def test_custom_extension(self, tmp_path):
        dt = datetime(2024, 1, 1, 0, 0)
        path = generate_output_filename(output_dir=tmp_path, extension="json", timestamp=dt)
        assert path.suffix == ".json"

    def test_creates_output_directory(self, tmp_path):
        subdir = tmp_path / "nested" / "dir"
        dt = datetime(2024, 1, 1, 0, 0)
        path = generate_output_filename(output_dir=subdir, timestamp=dt)
        assert subdir.exists()

    def test_defaults_to_now(self, tmp_path):
        """Calling without a timestamp must not raise."""
        path = generate_output_filename(output_dir=tmp_path)
        assert path.suffix == ".html"
        assert "Indeed_Job_Search" in path.name
