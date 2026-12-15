import pytest
from sqlalchemy.exc import OperationalError

from isfdb_ui.db import fetch_value


@pytest.fixture(scope="session")
def db():
    """Skip database tests when the local ISFDB database isn't reachable."""
    try:
        fetch_value("SELECT 1")
    except OperationalError as exc:
        pytest.skip(f"ISFDB database not available: {exc}")


@pytest.fixture(scope="session")
def client(db):
    from fastapi.testclient import TestClient

    from isfdb_ui.app import app

    return TestClient(app, follow_redirects=False)
