"""Compare endpoints: document vs document, and reading a comparison again."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from app import config, rate_limit
from app.deps import get_llm, get_meta_store, get_vector_store, get_workspace_id
from app.schemas import CompareRequest, Comparison
from app.services.compare import get_comparison, load_comparison
from app.storage.base import MetaStore, VectorStore

router = APIRouter()


@router.post("/compare", response_model=Comparison)
def compare_documents(
    body: CompareRequest,
    request: Request,
    cached_only: bool = False,
    workspace_id: str = Depends(get_workspace_id),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
    llm=Depends(get_llm),
) -> Comparison:
    meta_store.touch_workspace(workspace_id)
    ip = request.client.host if request.client else "unknown"

    def count_against_limit() -> None:
        # Only a new comparison costs an LLM call; cached ones are free.
        rate_limit.limiter.check(ip, "compare", config.RATE_LIMIT_COMPARE)

    comparison = get_comparison(workspace_id, body.doc_ids, body.language, vector_store,
                                meta_store, llm, before_generate=count_against_limit,
                                cached_only=cached_only)
    if comparison is None:
        # cached_only and nothing made yet: "no content", with no LLM call and no limit used.
        return Response(status_code=204)
    return comparison


@router.get("/compare/{comparison_id}", response_model=Comparison)
def read_comparison(
    comparison_id: str,
    workspace_id: str = Depends(get_workspace_id),
    meta_store: MetaStore = Depends(get_meta_store),
) -> Comparison:
    return load_comparison(workspace_id, comparison_id, meta_store)
