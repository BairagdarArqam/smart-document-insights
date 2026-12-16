"""Reports endpoints: make a report from a template, read it again, export it as Markdown."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse, Response

from app import config, rate_limit
from app.deps import get_embedder, get_llm, get_meta_store, get_vector_store, get_workspace_id
from app.schemas import Report, ReportRequest
from app.services.embed import Embedder
from app.services.report import get_report, load_report
from app.storage.base import MetaStore, VectorStore

router = APIRouter()


@router.post("/reports", response_model=Report)
def make_report(
    body: ReportRequest,
    request: Request,
    cached_only: bool = False,
    workspace_id: str = Depends(get_workspace_id),
    embedder: Embedder = Depends(get_embedder),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
    llm=Depends(get_llm),
) -> Report:
    meta_store.touch_workspace(workspace_id)
    ip = request.client.host if request.client else "unknown"

    def count_against_limit() -> None:
        # Only a new report costs an LLM call, so only that counts; cached ones are free.
        rate_limit.limiter.check(ip, "report", config.RATE_LIMIT_REPORT)

    report = get_report(workspace_id, body.doc_ids, body.template, body.language, embedder,
                        vector_store, meta_store, llm, before_generate=count_against_limit,
                        cached_only=cached_only)
    if report is None:
        # cached_only and nothing made yet: "no content", with no LLM call and no limit used.
        return Response(status_code=204)
    return report


@router.get("/reports/{report_id}", response_model=Report)
def read_report(
    report_id: str,
    workspace_id: str = Depends(get_workspace_id),
    meta_store: MetaStore = Depends(get_meta_store),
) -> Report:
    return load_report(workspace_id, report_id, meta_store)


@router.get("/reports/{report_id}/markdown", response_class=PlainTextResponse)
def export_report(
    report_id: str,
    workspace_id: str = Depends(get_workspace_id),
    meta_store: MetaStore = Depends(get_meta_store),
) -> PlainTextResponse:
    """The report as a .md file download."""
    report = load_report(workspace_id, report_id, meta_store)
    filename = report.template.replace(".", "_") + ".md"
    return PlainTextResponse(report.markdown, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})
