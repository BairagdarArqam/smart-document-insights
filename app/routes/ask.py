"""The Ask endpoint: a question in, a cited answer out."""

from fastapi import APIRouter, Depends

from app import config
from app.deps import get_embedder, get_llm, get_meta_store, get_vector_store, get_workspace_id
from app.rate_limit import limit
from app.schemas import Answer, AskRequest
from app.services.answer import ask
from app.services.embed import Embedder
from app.storage.base import MetaStore, VectorStore

router = APIRouter()


@router.post(
    "/ask",
    response_model=Answer,
    dependencies=[Depends(limit("ask", config.RATE_LIMIT_ASK))],
)
def ask_question(
    request: AskRequest,
    workspace_id: str = Depends(get_workspace_id),
    embedder: Embedder = Depends(get_embedder),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
    llm=Depends(get_llm),
) -> Answer:
    meta_store.touch_workspace(workspace_id)
    return ask(request.question, workspace_id, embedder, vector_store, meta_store, llm,
               request.doc_ids, request.answer_language)
