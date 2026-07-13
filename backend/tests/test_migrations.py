from sqlalchemy import inspect, text
from sqlmodel import Session

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.main import build_app
from backend.app.models.user import User
from backend.app.models.workspace import Workspace


def test_build_app_upgrades_new_database_to_alembic_head(tmp_path):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    engine = build_engine(settings)

    app = build_app(settings, engine)

    tables = set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()

    assert {
        "alembic_version",
        "conversation",
        "conversationturn",
        "document",
        "sessiontoken",
        "user",
        "userpreference",
        "workspace",
    }.issubset(tables)
    assert revision == "20260713_0002"
    app.state.services.close()
    engine.dispose()


def test_build_app_baselines_existing_database_without_losing_data(tmp_path):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    with Session(engine) as session:
        user = User(email="existing@example.com", password_hash="existing-hash", is_admin=True)
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = int(user.id)
        workspace = Workspace(name="Existing workspace", owner_user_id=user.id)
        session.add(workspace)
        session.commit()
        session.refresh(workspace)
        workspace_id = int(workspace.id)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE conversationturn"))
        connection.execute(text("DROP TABLE conversation"))
        connection.execute(text("DROP TABLE sessiontoken"))

    assert "alembic_version" not in inspect(engine).get_table_names()

    app = build_app(settings, engine)

    with Session(engine) as session:
        preserved_user = session.get(User, user_id)
        preserved_workspace = session.get(Workspace, workspace_id)
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()

    assert preserved_user is not None
    assert preserved_user.email == "existing@example.com"
    assert preserved_workspace is not None
    assert preserved_workspace.name == "Existing workspace"
    assert revision == "20260713_0002"
    assert {"conversation", "conversationturn", "sessiontoken", "userpreference"}.issubset(
        inspect(engine).get_table_names()
    )
    app.state.services.close()
    engine.dispose()
