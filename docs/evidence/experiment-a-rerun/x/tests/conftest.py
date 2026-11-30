from pathlib import Path

import pytest

from library_app import create_app
from library_app.db import init_db


@pytest.fixture()
def app(tmp_path: Path):
    database = tmp_path / "test-library.sqlite"
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": str(database),
            "DATABASE_BUSY_TIMEOUT_MS": 1000,
        }
    )
    with app.app_context():
        init_db()

    yield app


@pytest.fixture()
def client(app):
    return app.test_client()
