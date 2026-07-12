from __future__ import annotations

from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.models.document import DocumentStatus
from backend.app.schemas.document import (
    DocumentListResponse,
    DocumentPreviewResponse,
    DocumentRenameRequest,
    DocumentResponse,
    DocumentUpdateRequest,
    DocumentUploadResponse,
    DocumentUploadSummary,
)
from backend.app.services.documents import (
    create_document_record_with_outcome,
    delete_document_record,
    list_documents,
    mark_document_for_reindex,
    mark_workspace_documents_for_reindex,
    rename_document_record,
)
from backend.app.services.documents_detail import (
    build_document_preview,
    get_document_with_access,
    update_document_tags,
)
from backend.app.services.index_consistency import inspect_workspace_index
from backend.app.services.workspaces import get_workspace_for_owner
from backend.app.workers.document_jobs import run_document_job

router = APIRouter()


def _document_payload(document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        workspace_id=document.workspace_id,
        owner_user_id=document.owner_user_id,
        filename=document.filename,
        file_extension=document.file_extension,
        file_hash=document.file_hash,
        storage_path=document.storage_path,
        mime_type=document.mime_type,
        page_count=document.page_count,
        file_size=document.file_size,
        status=document.status.value if hasattr(document.status, "value") else str(document.status),
        tags=document.tags,
        metadata=document.extra_metadata,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _preview_payload(document, *, base_dir) -> DocumentPreviewResponse:
    preview = build_document_preview(document, base_dir=base_dir)
    return DocumentPreviewResponse(**_document_payload(document).model_dump(), **preview)


@router.get("/workspaces/{workspace_id}/documents", response_model=DocumentListResponse)
def get_workspace_documents(workspace_id: int, request: Request) -> DocumentListResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        documents = list_documents(session, workspace_id=workspace.id)
        return DocumentListResponse(items=[_document_payload(item) for item in documents])


@router.get("/workspaces/{workspace_id}/documents/{document_id}", response_model=DocumentPreviewResponse)
def get_workspace_document(workspace_id: int, document_id: int, request: Request) -> DocumentPreviewResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return _preview_payload(document, base_dir=request.app.state.settings.data_dir)


@router.patch("/workspaces/{workspace_id}/documents/{document_id}", response_model=DocumentPreviewResponse)
def update_workspace_document(
    workspace_id: int,
    document_id: int,
    request: Request,
    payload: DocumentUpdateRequest,
) -> DocumentPreviewResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        document = update_document_tags(session, document=document, tags=payload.tags)
        return _preview_payload(document, base_dir=request.app.state.settings.data_dir)


@router.delete(
    "/workspaces/{workspace_id}/documents/{document_id}",
    response_model=None,
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_workspace_document(workspace_id: int, document_id: int, request: Request) -> None:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        delete_document_record(
            session,
            document=document,
            base_dir=request.app.state.settings.data_dir,
            vector_index=request.app.state.services.vector_index,
        )
        return None


@router.post(
    "/workspaces/{workspace_id}/documents/reindex",
    response_model=dict,
    status_code=status.HTTP_202_ACCEPTED,
)
def reindex_workspace_documents(
    workspace_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        consistency = inspect_workspace_index(
            session,
            workspace_id=workspace.id,
            vector_index=request.app.state.services.vector_index,
        )
        for orphaned_document_id in consistency.orphaned_document_ids:
            request.app.state.services.vector_index.delete_document(
                workspace_id=workspace.id,
                document_id=orphaned_document_id,
            )
        documents, queued_documents = mark_workspace_documents_for_reindex(
            session,
            workspace_id=workspace.id,
            document_ids=set(consistency.missing_document_ids),
        )
        for document in queued_documents:
            background_tasks.add_task(
                run_document_job,
                request.app.state.engine,
                services=request.app.state.services,
                document_id=document.id,
                base_dir=request.app.state.settings.data_dir,
            )
        return {
            "status": "pending",
            "document_count": len(documents),
            "reindexed_count": len(queued_documents),
            "orphaned_count": len(consistency.orphaned_document_ids),
        }


@router.post(
    "/workspaces/{workspace_id}/documents/{document_id}/reindex",
    response_model=DocumentPreviewResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def reindex_workspace_document(
    workspace_id: int,
    document_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
) -> DocumentPreviewResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        if document.status not in {DocumentStatus.pending, DocumentStatus.processing}:
            document = mark_document_for_reindex(session, document=document)
            background_tasks.add_task(
                run_document_job,
                request.app.state.engine,
                services=request.app.state.services,
                document_id=document.id,
                base_dir=request.app.state.settings.data_dir,
            )
        return _preview_payload(document, base_dir=request.app.state.settings.data_dir)


@router.post(
    "/workspaces/{workspace_id}/documents/{document_id}/rename",
    response_model=DocumentPreviewResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def rename_workspace_document(
    workspace_id: int,
    document_id: int,
    request: Request,
    payload: DocumentRenameRequest,
    background_tasks: BackgroundTasks,
) -> DocumentPreviewResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        if document.status in {DocumentStatus.pending, DocumentStatus.processing}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Document is currently processing")
        normalized_filename = Path(payload.filename).name.strip()
        if normalized_filename == document.filename:
            return _preview_payload(document, base_dir=request.app.state.settings.data_dir)
        try:
            document = rename_document_record(
                session,
                document=document,
                filename=payload.filename,
                base_dir=request.app.state.settings.data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        background_tasks.add_task(
            run_document_job,
            request.app.state.engine,
            services=request.app.state.services,
            document_id=document.id,
            base_dir=request.app.state.settings.data_dir,
        )
        return _preview_payload(document, base_dir=request.app.state.settings.data_dir)


@router.post(
    "/workspaces/{workspace_id}/documents/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_documents(
    workspace_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
) -> DocumentUploadResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        services = request.app.state.services
        documents = []
        summary = DocumentUploadSummary()
        for upload in files:
            content = await upload.read()
            result = create_document_record_with_outcome(
                session,
                workspace_id=workspace.id,
                owner_user_id=user.id,
                filename=upload.filename,
                content=content,
                base_dir=request.app.state.settings.data_dir,
                mime_type=upload.content_type or "",
            )
            document = result.document
            if result.should_enqueue:
                background_tasks.add_task(
                    run_document_job,
                    request.app.state.engine,
                    services=services,
                    document_id=document.id,
                    base_dir=request.app.state.settings.data_dir,
                )
            setattr(summary, result.outcome, getattr(summary, result.outcome) + 1)
            documents.append(_preview_payload(document, base_dir=request.app.state.settings.data_dir))
        return DocumentUploadResponse(documents=documents, summary=summary)
