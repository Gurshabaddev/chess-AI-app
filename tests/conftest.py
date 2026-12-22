import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend.db import Database
from backend.main import create_app


@pytest.fixture
def database(tmp_path):
    # Use an empty, randomly named schema. Never truncate an existing database.
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        db = Database("sqlite:///" + str(tmp_path / "test.db"))
        db.migrate()
        yield db
        db.engine.dispose()
        return
    schema = "test_" + uuid.uuid4().hex
    url = make_url(url.replace("postgresql://", "postgresql+psycopg://", 1))
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text("create schema " + schema))
    db = Database(url.update_query_dict({"options": "-csearch_path=" + schema}))
    try:
        db.migrate()
        yield db
    finally:
        db.engine.dispose()
        with admin.begin() as conn:
            conn.execute(text("drop schema " + schema + " cascade"))
        admin.dispose()


@pytest.fixture
def client(database):
    with TestClient(create_app(database, False)) as c:
        yield c


@pytest.fixture
def player(client):
    assert (
        client.post(
            "/api/register", json={"name": "testuser", "password": "test-only-pass"}
        ).status_code
        == 201
    )
    return client
