"""Test database setup.

By default tests use a throwaway SQLite file. Set MISE_TEST_DATABASE_URL to run the
same tests against Postgres, e.g.
    MISE_TEST_DATABASE_URL=postgresql+psycopg://mise:mise@localhost:5432/mise_test pytest
(the Postgres database is wiped first).
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient


def _reset_postgres(url: str) -> None:
    from sqlalchemy import create_engine, text

    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def _database(tmp_path_factory):
    url = os.environ.get("MISE_TEST_DATABASE_URL")
    if url:
        from mise.db import database_url

        os.environ["DATABASE_URL"] = url
        _reset_postgres(database_url())
    else:
        os.environ["DATABASE_URL"] = f"sqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"
    yield


@pytest.fixture(scope="session")
def client(_database):
    from mise.api import app

    with TestClient(app) as c:  # `with` runs startup: migrations + seeding
        yield c


@pytest.fixture(scope="session")
def stores(client):
    return {s["name"]: s for s in client.get("/api/stores").json()}
