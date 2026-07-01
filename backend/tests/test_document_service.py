from pathlib import Path

from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.document import Document
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import create_document_record


def test_create_document_record_writes_file_under_document_id(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"hello world",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )

        stored = settings.data_dir / document.storage_path

        assert stored.exists()
        assert str(document.id) in document.storage_path
        assert stored.read_bytes() == b"hello world"


def test_create_document_record_reuses_duplicate_hash_in_same_workspace(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        first = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"duplicate",
            base_dir=settings.data_dir,
        )
        second = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="other-name.txt",
            content=b"duplicate",
            base_dir=settings.data_dir,
        )

        documents = session.exec(select(Document)).all()

        assert first.id == second.id
        assert len(documents) == 1
