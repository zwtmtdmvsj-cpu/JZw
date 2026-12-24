"""检索编排：向量 Top-K + BM25 Top-K，按权重归一化融合（默认各 0.5）。"""
from __future__ import annotations

from ..config import settings
from . import bm25, vector_store
from .embedder import get_embedder

MODES = ("hybrid", "vector", "bm25")


def _entry(hit: dict) -> dict:
    return {
        "chunk_id": hit["chunk_id"],
        "text": hit["text"],
        "doc_id": hit["doc_id"],
        "filename": hit["filename"],
        "page": hit["page"],
        "chunk_index": hit["chunk_index"],
        "tag": hit["tag"],
        "score": 0.0,
        "vector_score": None,
        "bm25_score": None,
        "matched_by": [],
    }


def search(
    query: str,
    top_k: int = 5,
    tag: str | None = None,
    mode: str = "hybrid",
    vector_weight: float | None = None,
    bm25_weight: float | None = None,
) -> list[dict]:
    if mode not in MODES:
        raise ValueError(f"mode 必须是 {MODES} 之一")

    vw = settings.hybrid_vector_weight if vector_weight is None else float(vector_weight)
    bw = settings.hybrid_bm25_weight if bm25_weight is None else float(bm25_weight)
    if vw < 0 or bw < 0 or vw + bw <= 0:
        raise ValueError("vector_weight 与 bm25_weight 必须非负且不能同时为 0")

    candidate_k = max(top_k * 4, 20)
    merged: dict[str, dict] = {}
    norm: dict[str, dict] = {}

    if mode in ("hybrid", "vector"):
        qvec = get_embedder().embed_queries([query])[0]
        vec_hits = vector_store.query(qvec, top_k=candidate_k, tag=tag)
        vmax = max((h["score"] for h in vec_hits), default=0.0) or 1.0
        for h in vec_hits:
            item = merged.setdefault(h["chunk_id"], _entry(h))
            if "vector" not in item["matched_by"]:
                item["matched_by"].append("vector")
            item["vector_score"] = round(float(h["score"]), 4)
            norm.setdefault(h["chunk_id"], {})["vector"] = max(0.0, float(h["score"])) / vmax

    if mode in ("hybrid", "bm25"):
        bm_hits = bm25.get_index().search(query, top_k=candidate_k, tag=tag)
        bmax = max((h["bm25_score"] for h in bm_hits), default=0.0) or 1.0
        for h in bm_hits:
            item = merged.setdefault(h["chunk_id"], _entry(h))
            if "bm25" not in item["matched_by"]:
                item["matched_by"].append("bm25")
            item["bm25_score"] = round(float(h["bm25_score"]), 4)
            norm.setdefault(h["chunk_id"], {})["bm25"] = float(h["bm25_score"]) / bmax

    results: list[dict] = []
    for cid, item in merged.items():
        ns = norm.get(cid, {})
        if mode == "vector":
            score = ns.get("vector", 0.0)
        elif mode == "bm25":
            score = ns.get("bm25", 0.0)
        else:
            score = vw * ns.get("vector", 0.0) + bw * ns.get("bm25", 0.0)
        item["score"] = round(float(score), 4)
        results.append(item)

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]
