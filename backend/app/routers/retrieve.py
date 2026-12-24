"""检索接口：问题 → 向量化 → Chroma 余弦 Top-K。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services import vector_store
from ..services.embedder import EmbeddingError, get_embedder

router = APIRouter(prefix="/api", tags=["retrieve"])


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(5, ge=1, le=20)
    tag: str | None = Field(None, description="可选标签过滤")


@router.post("/retrieve")
def retrieve(req: RetrieveRequest) -> dict:
    try:
        vec = get_embedder().embed_queries([req.query])[0]
    except EmbeddingError as exc:
        raise HTTPException(503, f"向量模型不可用：{exc}") from exc
    try:
        hits = vector_store.query(vec, top_k=req.top_k, tag=req.tag)
    except vector_store.VectorStoreError as exc:
        raise HTTPException(503, f"向量库不可用：{exc}") from exc
    return {"query": req.query, "top_k": req.top_k, "hits": hits}
