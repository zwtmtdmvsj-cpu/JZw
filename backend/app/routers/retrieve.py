"""检索接口：支持 hybrid（默认）/ vector / bm25 三种模式。"""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import settings
from ..services import retrieval, vector_store
from ..services.embedder import EmbeddingError

router = APIRouter(prefix="/api", tags=["retrieve"])


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(5, ge=1, le=20)
    tag: str | None = Field(None, description="可选标签过滤")
    mode: Literal["hybrid", "vector", "bm25"] = Field("hybrid", description="检索模式")
    vector_weight: float | None = Field(None, ge=0, le=1, description="混合模式下的向量权重")
    bm25_weight: float | None = Field(None, ge=0, le=1, description="混合模式下的 BM25 权重")


@router.post("/retrieve")
def retrieve(req: RetrieveRequest) -> dict:
    vw = settings.hybrid_vector_weight if req.vector_weight is None else req.vector_weight
    bw = settings.hybrid_bm25_weight if req.bm25_weight is None else req.bm25_weight
    if vw + bw <= 0:
        raise HTTPException(400, "vector_weight 与 bm25_weight 不能同时为 0")

    try:
        hits = retrieval.search(
            req.query,
            top_k=req.top_k,
            tag=req.tag,
            mode=req.mode,
            vector_weight=vw,
            bm25_weight=bw,
        )
    except EmbeddingError as exc:
        raise HTTPException(503, f"向量模型不可用：{exc}") from exc
    except vector_store.VectorStoreError as exc:
        raise HTTPException(503, f"向量库不可用：{exc}") from exc

    return {
        "query": req.query,
        "mode": req.mode,
        "weights": {"vector": vw, "bm25": bw},
        "top_k": req.top_k,
        "hits": hits,
    }
