from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.main import build_app
from backend.app.services.bootstrap import bootstrap_initial_data


@pytest.fixture()
def settings(tmp_path):
    return Settings(
        data_dir=tmp_path,
        initial_admin_email="admin@example.com",
        initial_admin_password="Password123!",
    )


@pytest.fixture()
def engine(settings):
    engine = build_engine(settings)
    create_db_and_tables(engine)
    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
    return engine


@pytest.fixture()
def app(settings, engine):
    return build_app(settings, engine)


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client
