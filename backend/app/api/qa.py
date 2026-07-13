from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.qa import QAAskRequest, QAAskResponse
from backend.app.services.conversations import (
    build_follow_up_retrieval_query,
    build_recent_turn_context,
    get_conversation_for_owner,
    list_recent_turns,
    save_conversation_turn,
)
from backend.app.services.preferences import get_or_create_user_preference
from backend.app.services.qa import ask_workspace_question
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.post("/workspaces/{workspace_id}/qa/ask", response_model=QAAskResponse)
def ask_workspace_question_endpoint(
    workspace_id: int,
    request: Request,
    payload: QAAskRequest,
) -> QAAskResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        preference = get_or_create_user_preference(session, user_id=user.id)
        conversation = None
        conversation_context = ""
        retrieval_question = payload.question
        if payload.conversation_id is not None:
            conversation = get_conversation_for_owner(
                session,
                conversation_id=payload.conversation_id,
                workspace_id=workspace.id,
                owner_user_id=user.id,
            )
            if conversation is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
            recent_turns = list_recent_turns(session, conversation_id=conversation.id)
            conversation_context = build_recent_turn_context(recent_turns)
            retrieval_question = build_follow_up_retrieval_query(payload.question, recent_turns)
        try:
            result = ask_workspace_question(
                session=session,
                workspace_id=workspace.id,
                question=payload.question,
                mode=payload.mode,
                document_id=payload.document_id,
                tags=payload.tags,
                file_extension=payload.file_extension,
                conversation_context=conversation_context,
                retrieval_question=retrieval_question,
                answer_language=preference.answer_language,
                vector_index=request.app.state.services.vector_index,
                embedder=request.app.state.services.embedder,
                chat_provider=request.app.state.services.chat_provider,
                rerank_provider=request.app.state.services.rerank_provider,
                base_dir=request.app.state.settings.data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        if conversation is not None:
            save_conversation_turn(
                session,
                conversation=conversation,
                question=result["question"],
                answer=result["answer"],
                grounded=result["grounded"],
                reason=result["reason"],
                citations=result["citations"],
            )
        return QAAskResponse(**result, conversation_id=conversation.id if conversation is not None else None)
