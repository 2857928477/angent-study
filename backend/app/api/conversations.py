from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationTurnResponse,
    ConversationUpdateRequest,
)
from backend.app.services.conversations import (
    create_conversation,
    delete_conversation,
    get_conversation_for_owner,
    list_conversation_turns,
    list_conversations_for_owner,
    update_conversation_title,
)
from backend.app.services.exports import render_conversation_markdown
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
    "/workspaces/{workspace_id}/conversations",
    response_model=list[ConversationResponse],
)
def list_workspace_conversations(
    workspace_id: int,
    request: Request,
) -> list[ConversationResponse]:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        conversations = list_conversations_for_owner(
            session,
            workspace_id=workspace.id,
            owner_user_id=user.id,
        )
        return [_conversation_payload(conversation, []) for conversation in conversations]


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
        turns = list_conversation_turns(session, conversation_id=conversation.id)
        return _conversation_payload(conversation, turns)


@router.patch(
    "/workspaces/{workspace_id}/conversations/{conversation_id}",
    response_model=ConversationResponse,
)
def update_workspace_conversation(
    workspace_id: int,
    conversation_id: int,
    request: Request,
    payload: ConversationUpdateRequest,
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
        try:
            updated = update_conversation_title(session, conversation=conversation, title=payload.title)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        turns = list_conversation_turns(session, conversation_id=updated.id)
        return _conversation_payload(updated, turns)


@router.delete(
    "/workspaces/{workspace_id}/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_workspace_conversation(
    workspace_id: int,
    conversation_id: int,
    request: Request,
) -> Response:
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
        delete_conversation(session, conversation=conversation)
        return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/workspaces/{workspace_id}/conversations/{conversation_id}/export")
def export_workspace_conversation(
    workspace_id: int,
    conversation_id: int,
    request: Request,
) -> Response:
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
        turns = list_conversation_turns(session, conversation_id=conversation.id)
        content = render_conversation_markdown(conversation=conversation, turns=turns)
        return Response(
            content=content,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="conversation-{conversation.id}.md"'},
        )
