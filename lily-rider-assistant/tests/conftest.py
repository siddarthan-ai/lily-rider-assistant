"""Pytest fixtures providing isolated Flask test app and SQLite database."""

from __future__ import annotations

import os
import sys

import pytest

# Ensure project root is importable
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app


@pytest.fixture()
def app(tmp_path):
    """Create a Flask app wired to a fresh temporary SQLite database per test."""
    db_file = tmp_path / "test_lily.db"
    test_app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
        }
    )
    yield test_app


@pytest.fixture()
def client(app):
    """Return Flask test client."""
    return app.test_client()
