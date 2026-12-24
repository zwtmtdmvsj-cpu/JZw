"""Chroma 向量库封装：集合 fish_ecology_kb，余弦相似度检索。"""
from __future__ import annotations

import numpy as np

from ..config import settings

COLLECTION_NAME = "fish_ecology_kb"

_client = None
REVISION = 0  # 语料变更计数：每次增/删/清空后 +1，用于让 BM25 缓存失效


def _bump() -> None:
    global REVISION
    REVISION += 1


class VectorStoreError(Exception):
    """向量库操作失败。"""


def _get_client():
    global _client
    if _client is None:
        try:
            import chromadb
        except ImportError as exc:
            raise VectorStoreError("缺少依赖 chromadb，请安装 backend/requirements.txt") from exc
        settings.vector_db_dir.mkdir(parents=True, exist_ok=True)
        try:
            _client = chromadb.PersistentClient(path=str(settings.vector_db_dir))
        except Exception as exc:
            raise VectorStoreError(f"初始化 Chroma 失败：{exc}") from exc
    return _client


def get_collection():
    client = _get_client()
    try:
        return client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:
        raise VectorStoreError(f"获取集合失败：{exc}") from exc


def chunk_id(doc_id: int, chunk_index: int) -> str:
    return f"d{doc_id}_c{chunk_index}"


def add_chunks(doc_id: int, filename: str, chunks: list[dict], embeddings: np.ndarray, tag: str = "") -> int:
    """把一篇文档的全部片段写入向量库。"""
    if len(chunks) != len(embeddings):
        raise VectorStoreError("片段数量与向量数量不一致")
    if not chunks:
        return 0
    col = get_collection()
    ids = [chunk_id(doc_id, int(c["chunk_index"])) for c in chunks]
    docs = [c["text"] for c in chunks]
    metadatas = [
        {
            "doc_id": int(doc_id),
            "filename": filename,
            "chunk_index": int(c["chunk_index"]),
            "page": int(c["page"]) if c.get("page") else -1,
            "char_count": int(c["char_count"]),
            "tag": tag or "",
        }
        for c in chunks
    ]
    try:
        col.add(
            ids=ids,
            documents=docs,
            embeddings=[e.tolist() for e in embeddings],
            metadatas=metadatas,
        )
    except Exception as exc:
        raise VectorStoreError(f"写入向量库失败：{exc}") from exc
    _bump()
    return len(ids)


def delete_document(doc_id: int) -> None:
    col = get_collection()
    try:
        col.delete(where={"doc_id": int(doc_id)})
    except Exception as exc:
        raise VectorStoreError(f"删除向量失败：{exc}") from exc
    _bump()


def all_chunks() -> list[dict]:
    """读取集合内全部片段（供 BM25 等关键词检索构建索引）。"""
    col = get_collection()
    try:
        data = col.get(include=["documents", "metadatas"])
    except Exception as exc:
        raise VectorStoreError(f"读取片段失败：{exc}") from exc
    return [
        {"chunk_id": cid, "text": text, "meta": meta or {}}
        for cid, text, meta in zip(data["ids"], data["documents"], data["metadatas"])
    ]


def query(embedding: np.ndarray, top_k: int = 5, tag: str | None = None) -> list[dict]:
    """余弦相似度检索，返回按 score（1 - 余弦距离）降序的片段列表。"""
    col = get_collection()
    total = col.count()
    if total == 0:
        return []
    n_results = max(1, min(int(top_k), total))
    where = {"tag": tag} if tag else None
    try:
        res = col.query(
            query_embeddings=[embedding.tolist()],
            n_results=n_results,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        raise VectorStoreError(f"检索失败：{exc}") from exc

    hits: list[dict] = []
    for i, cid in enumerate(res["ids"][0]):
        meta = res["metadatas"][0][i] or {}
        distance = float(res["distances"][0][i])
        page = meta.get("page", -1)
        hits.append({
            "chunk_id": cid,
            "text": res["documents"][0][i],
            "score": round(1.0 - distance, 4),
            "doc_id": meta.get("doc_id"),
            "filename": meta.get("filename"),
            "page": page if page and page > 0 else None,
            "chunk_index": meta.get("chunk_index"),
            "tag": meta.get("tag") or None,
        })
    return hits


def count() -> int:
    return get_collection().count()


def reset_collection() -> None:
    """删除整个集合（重建索引时使用）。"""
    client = _get_client()
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    _bump()
