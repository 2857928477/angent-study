from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session, select

from backend.app.models.preference import UserPreference


def get_or_create_user_preference(session: Session, *, user_id: int) -> UserPreference:
    preference = session.exec(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).first()
    if preference is not None:
        return preference
    preference = UserPreference(user_id=user_id)
    session.add(preference)
    session.commit()
    session.refresh(preference)
    return preference


def update_user_preference(
    session: Session,
    *,
    preference: UserPreference,
    default_search_mode: str | None,
    answer_language: str | None,
    default_qa_scope: str | None,
) -> UserPreference:
    if default_search_mode is not None:
        preference.default_search_mode = default_search_mode
    if answer_language is not None:
        preference.answer_language = answer_language
    if default_qa_scope is not None:
        preference.default_qa_scope = default_qa_scope
    preference.updated_at = datetime.now(timezone.utc)
    session.add(preference)
    session.commit()
    session.refresh(preference)
    return preference
