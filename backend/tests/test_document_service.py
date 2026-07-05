from datetime import datetime
from pathlib import Path

from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.document import Document, DocumentStatus
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import claim_pending_document, create_document_record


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


def test_create_document_record_updates_existing_filename_with_new_content(tmp_path: Path) -> None:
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
            content=b"first version",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        first_hash = first.file_hash
        first.status = DocumentStatus.completed
        first.extra_metadata = {"extracted_text": "first version", "ocr_error": None}
        session.add(first)
        session.commit()
        session.refresh(first)

        updated = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"second version",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )

        documents = session.exec(select(Document)).all()
        stored = settings.data_dir / updated.storage_path

        assert updated.id == first.id
        assert updated.file_hash != first_hash
        assert updated.file_size == len(b"second version")
        assert updated.status == DocumentStatus.pending
        assert updated.extra_metadata == {}
        assert stored.read_bytes() == b"second version"
        assert len(documents) == 1


def test_claim_pending_document_transitions_document_once_across_sessions(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as setup_session:
        bootstrap_initial_data(setup_session, settings)
        document = create_document_record(
            setup_session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"claim me once",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        original_updated_at = datetime(2000, 1, 1, 0, 0, 0)
        document.updated_at = original_updated_at
        setup_session.add(document)
        setup_session.commit()
        document_id = document.id

    with Session(engine, expire_on_commit=False) as first_session, Session(engine, expire_on_commit=False) as second_session:
        first_seen = first_session.get(Document, document_id)
        second_seen = second_session.get(Document, document_id)

        assert first_seen is not None
        assert second_seen is not None
        assert first_seen.status == DocumentStatus.pending
        assert second_seen.status == DocumentStatus.pending

        first_session.commit()
        second_session.commit()

        claimed = claim_pending_document(first_session, document_id=document_id)
        claimed_again = claim_pending_document(second_session, document_id=document_id)

    with Session(engine) as verify_session:
        refreshed = verify_session.get(Document, document_id)

        assert claimed is not None
        assert claimed.status == DocumentStatus.processing
        assert claimed.updated_at > original_updated_at
        assert claimed_again is None
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.processing
        assert refreshed.updated_at == claimed.updated_at


def test_claim_pending_document_returns_none_for_missing_or_non_pending_document(tmp_path: Path) -> None:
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
            content=b"already completed",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.completed
        session.add(document)
        session.commit()

        missing = claim_pending_document(session, document_id=999)
        completed = claim_pending_document(session, document_id=document.id)

        assert missing is None
        assert completed is None


def test_claim_pending_document_does_not_rewrite_loser_session_identity_map(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as setup_session:
        bootstrap_initial_data(setup_session, settings)
        document = create_document_record(
            setup_session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"claim me carefully",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        original_updated_at = datetime(2000, 1, 1, 0, 0, 0)
        document.updated_at = original_updated_at
        setup_session.add(document)
        setup_session.commit()
        document_id = document.id

    with Session(engine, expire_on_commit=False) as winner_session, Session(
        engine, expire_on_commit=False
    ) as loser_session:
        winner_document = winner_session.get(Document, document_id)
        loser_document = loser_session.get(Document, document_id)

        assert winner_document is not None
        assert loser_document is not None
        assert loser_document.status == DocumentStatus.pending
        assert loser_document.updated_at == original_updated_at

        winner_session.commit()
        loser_session.commit()

        claimed = claim_pending_document(winner_session, document_id=document_id)
        failed_claim = claim_pending_document(loser_session, document_id=document_id)

    with Session(engine) as verify_session:
        refreshed = verify_session.get(Document, document_id)

        assert claimed is not None
        assert failed_claim is None
        assert loser_document.status == DocumentStatus.pending
        assert loser_document.updated_at == original_updated_at
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.processing
        assert refreshed.updated_at == claimed.updated_at
