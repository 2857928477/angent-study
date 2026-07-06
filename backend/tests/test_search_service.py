from backend.app.services.search import (
    combine_search_candidates,
    keyword_score,
    rank_keyword_candidates,
)
from backend.app.services.vector_index import SearchResult, VectorChunk


def test_keyword_score_matches_partial_tokens_case_insensitively() -> None:
    score = keyword_score("Retriev", "retrieval pipeline details")

    assert score > 0.5


def test_rank_keyword_candidates_orders_best_match_first() -> None:
    candidates = [
        VectorChunk(
            chunk_id="1",
            document_id=1,
            workspace_id=1,
            text="retrieval pipeline details",
            embedding=[],
            metadata={},
        ),
        VectorChunk(
            chunk_id="2",
            document_id=2,
            workspace_id=1,
            text="cooking recipe notes",
            embedding=[],
            metadata={},
        ),
    ]

    ranked = rank_keyword_candidates(workspace_id=1, query="retriev", candidates=candidates)

    assert ranked[0].document_id == 1
    assert ranked[0].score > ranked[1].score


def test_rank_keyword_candidates_filters_candidates_by_workspace() -> None:
    candidates = [
        VectorChunk(
            chunk_id="workspace-1",
            document_id=1,
            workspace_id=1,
            text="retrieval pipeline details",
            embedding=[],
            metadata={},
        ),
        VectorChunk(
            chunk_id="workspace-2",
            document_id=2,
            workspace_id=2,
            text="retrieval pipeline details from another workspace",
            embedding=[],
            metadata={},
        ),
    ]

    ranked = rank_keyword_candidates(workspace_id=1, query="retrieval", candidates=candidates)

    assert [item.workspace_id for item in ranked] == [1]
    assert [item.document_id for item in ranked] == [1]


def test_combine_search_candidates_merges_semantic_and_keyword_scores() -> None:
    semantic = [
        SearchResult(
            chunk_id="1",
            document_id=1,
            workspace_id=1,
            text="retrieval pipeline details",
            score=0.4,
            metadata={},
        )
    ]
    keyword = [
        SearchResult(
            chunk_id="1",
            document_id=1,
            workspace_id=1,
            text="retrieval pipeline details",
            score=1.0,
            metadata={},
        ),
        SearchResult(
            chunk_id="2",
            document_id=2,
            workspace_id=1,
            text="embeddings overview",
            score=0.2,
            metadata={},
        ),
    ]

    combined = combine_search_candidates(semantic_results=semantic, keyword_results=keyword, top_k=5)

    assert combined[0].document_id == 1
    assert combined[0].score > combined[1].score
