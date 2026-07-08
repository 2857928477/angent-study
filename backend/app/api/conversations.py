from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationTurnResponse,
)
from backend.app.services.conversations import (
    create_conversation,
    get_conversation_for_owner,
    list_recent_turns,
)
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


def _conversation_payload(conversation, turns) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        workspace_id=conversation.workspace_id,
        owner_user_id=conversation.owner_user_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        turns=[
            ConversationTurnResponse(
                id=turn.id,
                question=turn.question,
                answer=turn.answer,
                grounded=turn.grounded,
                reason=turn.reason,
                citations=turn.citations,
                created_at=turn.created_at,
            )
            for turn in turns
        ],
    )


@router.post(
    "/workspaces/{workspace_id}/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workspace_conversation(
    workspace_id: int,
    request: Request,
    payload: ConversationCreateRequest,
) -> ConversationResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        conversation = create_conversation(
            session,
            workspace_id=workspace.id,
            owner_user_id=user.id,
            title=payload.title,
        )
        return _conversation_payload(conversation, [])


@router.get(
    "/workspaces/{workspace_id}/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
def get_workspace_conversation(
    workspace_id: int,
    conversation_id: int,
    request: Request,
) -> ConversationResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        conversation = get_conversation_for_owner(
            session,
            conversation_id=conversation_id,
            workspace_id=workspace.id,
            owner_user_id=user.id,
        )
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        turns = list_recent_turns(session, conversation_id=conversation.id)
        return _conversation_payload(conversation, turns)
