from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.user import User
from backend.app.models.workspace import Workspace
from backend.app.services.bootstrap import bootstrap_initial_data


def test_bootstrap_initial_admin_and_workspace(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        initial_admin_email="admin@example.com",
        initial_admin_password="Password123!",
    )
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)

        user = session.exec(select(User)).one()
        workspace = session.exec(select(Workspace)).one()

        assert user.email == "admin@example.com"
        assert user.is_admin is True
        assert workspace.owner_user_id == user.id
        assert workspace.name == settings.default_workspace_name
