"""Overview endpoints: a document's Overview, and the list of sections."""

from fastapi import APIRouter, Depends, Request, Response

from app import config, rate_limit
from app.deps import get_llm, get_map_llm, get_meta_store, get_vector_store, get_workspace_id
from app.schemas import Overview, SectionInfo
from app.sections import PACKS
from app.services.overview import get_overview
from app.storage.base import MetaStore, VectorStore

router = APIRouter()


@router.get("/documents/{doc_id}/overview", response_model=Overview)
def document_overview(
    doc_id: str,
    request: Request,
    language: str = "auto",
    cached_only: bool = False,
    workspace_id: str = Depends(get_workspace_id),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
    llm=Depends(get_llm),
    map_llm=Depends(get_map_llm),
) -> Overview:
    meta_store.touch_workspace(workspace_id)
    ip = request.client.host if request.client else "unknown"

    def count_against_limit() -> None:
        # Only a new Overview costs LLM calls, so only that counts; cached opens are free.
        rate_limit.limiter.check(ip, "overview", config.RATE_LIMIT_OVERVIEW)

    overview = get_overview(workspace_id, doc_id, language, vector_store, meta_store, llm,
                            map_llm, before_generate=count_against_limit,
                            cached_only=cached_only)
    if overview is None:
        # cached_only and nothing made yet: "no content", with no LLM call and no limit used.
        return Response(status_code=204)
    return overview


@router.get("/sections", response_model=list[SectionInfo])
def list_sections() -> list[SectionInfo]:
    return [SectionInfo(key=pack.key, name=pack.name, starter_questions=pack.starter_questions,
                        report_templates=[pack.report])
            for pack in PACKS.values()]
