from sqlmodel import Session

from backend.app.services.conversations import (
    build_follow_up_retrieval_query,
    build_recent_turn_context,
    create_conversation,
    delete_conversation,
    get_conversation_for_owner,
    list_conversation_turns,
    list_conversations_for_owner,
    list_recent_turns,
    save_conversation_turn,
    update_conversation_title,
)


def test_create_conversation_sets_workspace_owner_and_default_title(engine):
    with Session(engine) as session:
        conversation = create_conversation(
            session,
            workspace_id=1,
            owner_user_id=1,
        )

    assert conversation.id is not None
    assert conversation.workspace_id == 1
    assert conversation.owner_user_id == 1
    assert conversation.title == "Learning conversation"


def test_get_conversation_for_owner_rejects_wrong_workspace_or_owner(engine):
    with Session(engine) as session:
        conversation = create_conversation(
            session,
            workspace_id=1,
            owner_user_id=1,
            title="Chapter review",
        )

        assert get_conversation_for_owner(
            session,
            conversation_id=conversation.id,
            workspace_id=1,
            owner_user_id=1,
        ) is not None
        assert get_conversation_for_owner(
            session,
            conversation_id=conversation.id,
            workspace_id=2,
            owner_user_id=1,
        ) is None
        assert get_conversation_for_owner(
            session,
            conversation_id=conversation.id,
            workspace_id=1,
            owner_user_id=2,
        ) is None


def test_recent_turns_are_ordered_and_limited(engine):
    with Session(engine) as session:
        conversation = create_conversation(session, workspace_id=1, owner_user_id=1)
        for index in range(5):
            save_conversation_turn(
                session,
                conversation=conversation,
                question=f"Question {index}",
                answer=f"Answer {index}",
                grounded=True,
                reason=None,
                citations=[{"chunk_id": f"chunk-{index}", "filename": "notes.md"}],
            )

        turns = list_recent_turns(session, conversation_id=conversation.id, limit=3)

    assert [turn.question for turn in turns] == ["Question 2", "Question 3", "Question 4"]


def test_recent_turn_context_is_compact_and_bounded(engine):
    with Session(engine) as session:
        conversation = create_conversation(session, workspace_id=1, owner_user_id=1)
        save_conversation_turn(
            session,
            conversation=conversation,
            question="What is retrieval practice?",
            answer="Retrieval practice strengthens long-term memory by recalling learned material.",
            grounded=True,
            reason=None,
            citations=[{"filename": "notes.md", "section_heading": "Chapter 4"}],
        )
        turns = list_recent_turns(session, conversation_id=conversation.id, limit=3)

    context = build_recent_turn_context(turns)

    assert "Recent conversation:" in context
    assert "User: What is retrieval practice?" in context
    assert "Assistant: Retrieval practice strengthens long-term memory" in context
    assert "Source: notes.md / Chapter 4" in context


def test_recent_turn_context_caps_total_length_and_keeps_latest_turn(engine):
    with Session(engine) as session:
        conversation = create_conversation(session, workspace_id=1, owner_user_id=1)
        for index in range(3):
            save_conversation_turn(
                session,
                conversation=conversation,
                question=f"Question {index} " + ("q" * 900),
                answer=f"Answer {index} " + ("a" * 900),
                grounded=True,
                reason=None,
                citations=[{"filename": "notes.md", "section_heading": f"Chapter {index}"}],
            )
        turns = list_recent_turns(session, conversation_id=conversation.id, limit=3)

    context = build_recent_turn_context(turns)

    assert len(context) <= 1800
    assert "Question 2" in context
    assert "Answer 2" in context


def test_list_update_and_delete_conversations_are_owner_workspace_scoped(engine):
    with Session(engine) as session:
        older = create_conversation(session, workspace_id=1, owner_user_id=1, title="Older")
        newer = create_conversation(session, workspace_id=1, owner_user_id=1, title="Newer")
        create_conversation(session, workspace_id=2, owner_user_id=1, title="Other workspace")
        create_conversation(session, workspace_id=1, owner_user_id=2, title="Other owner")
        save_conversation_turn(
            session,
            conversation=older,
            question="Question",
            answer="Answer",
            grounded=True,
            reason=None,
            citations=[],
        )

        conversations = list_conversations_for_owner(
            session,
            workspace_id=1,
            owner_user_id=1,
        )
        conversation_titles = [conversation.title for conversation in conversations]
        renamed = update_conversation_title(session, conversation=newer, title="Renamed")
        renamed_title = renamed.title
        delete_conversation(session, conversation=older)

        remaining_turns = list_conversation_turns(session, conversation_id=older.id)

    assert conversation_titles == ["Older", "Newer"]
    assert renamed_title == "Renamed"
    assert remaining_turns == []


def test_follow_up_retrieval_query_uses_recent_question_and_source_with_bound(engine):
    with Session(engine) as session:
        conversation = create_conversation(session, workspace_id=1, owner_user_id=1)
        save_conversation_turn(
            session,
            conversation=conversation,
            question="Explain retrieval practice " + ("detail " * 200),
            answer="It strengthens memory.",
            grounded=True,
            reason=None,
            citations=[{"filename": "notes.md", "section_heading": "Chapter 4"}],
        )
        turns = list_recent_turns(session, conversation_id=conversation.id)

    query = build_follow_up_retrieval_query("What is the second point?", turns)

    assert query.startswith("What is the second point?")
    assert "Explain retrieval practice" in query
    assert "notes.md / Chapter 4" in query
    assert len(query) <= 1000
