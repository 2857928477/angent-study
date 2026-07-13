from __future__ import annotations

from fastapi import APIRouter, Request
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.preference import UserPreferenceResponse, UserPreferenceUpdateRequest
from backend.app.services.preferences import get_or_create_user_preference, update_user_preference

router = APIRouter()


def _preference_payload(preference) -> UserPreferenceResponse:
    return UserPreferenceResponse(
        default_search_mode=preference.default_search_mode,
        answer_language=preference.answer_language,
        default_qa_scope=preference.default_qa_scope,
        updated_at=preference.updated_at,
    )


@router.get("/preferences", response_model=UserPreferenceResponse)
def get_preferences(request: Request) -> UserPreferenceResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        preference = get_or_create_user_preference(session, user_id=user.id)
        return _preference_payload(preference)


@router.patch("/preferences", response_model=UserPreferenceResponse)
def update_preferences(
    request: Request,
    payload: UserPreferenceUpdateRequest,
) -> UserPreferenceResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        preference = get_or_create_user_preference(session, user_id=user.id)
        preference = update_user_preference(
            session,
            preference=preference,
            default_search_mode=payload.default_search_mode,
            answer_language=payload.answer_language,
            default_qa_scope=payload.default_qa_scope,
        )
        return _preference_payload(preference)
