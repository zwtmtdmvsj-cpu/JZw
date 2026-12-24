"""轻量中文 BM25：CJK 字符二元组 + 英数词，弥补向量检索对术语/编号不敏感。

- 无需 jieba 等额外依赖
- 语料直接取自 Chroma 集合，按 (片段数, 语料修订号) 缓存
"""
from __future__ import annotations

import math
import re
from collections import Counter

_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_ALNUM = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """中文按相邻二字切片，英文/数字按整词；统一小写。"""
    text = (text or "").lower()
    tokens = _ALNUM.findall(text)
    for run in _CJK_RUN.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


class BM25Index:
    def __init__(self, items: list[dict], k1: float = 1.5, b: float = 0.75):
        self.items = items
        self.k1 = k1
        self.b = b
        self.n_docs = len(items)
        self.doc_tokens = [tokenize(it["text"]) for it in items]
        self.doc_lens = [len(t) for t in self.doc_tokens]
        self.avgdl = (sum(self.doc_lens) / self.n_docs) if self.n_docs else 0.0
        self.tfs = [Counter(toks) for toks in self.doc_tokens]
        self.df: Counter = Counter()
        for tf in self.tfs:
            for term in tf:
                self.df[term] += 1

    def search(self, query: str, top_k: int = 5, tag: str | None = None) -> list[dict]:
        q_terms = set(tokenize(query))
        if not q_terms or not self.n_docs or self.avgdl <= 0:
            return []

        scored: list[tuple[float, int]] = []
        for i, item in enumerate(self.items):
            if tag and (item["meta"].get("tag") or "") != tag:
                continue
            tf = self.tfs[i]
            dl = self.doc_lens[i]
            score = 0.0
            for term in q_terms:
                f = tf.get(term, 0)
                if not f:
                    continue
                idf = math.log(1 + (self.n_docs - self.df[term] + 0.5) / (self.df[term] + 0.5))
                score += idf * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            if score > 0:
                scored.append((score, i))

        scored.sort(key=lambda x: x[0], reverse=True)
        hits: list[dict] = []
        for score, i in scored[:top_k]:
            item = self.items[i]
            meta = item["meta"]
            page = meta.get("page", -1)
            hits.append({
                "chunk_id": item["chunk_id"],
                "text": item["text"],
                "bm25_score": round(float(score), 4),
                "doc_id": meta.get("doc_id"),
                "filename": meta.get("filename"),
                "page": page if page and page > 0 else None,
                "chunk_index": meta.get("chunk_index"),
                "tag": meta.get("tag") or None,
            })
        return hits


_cache_key: tuple | None = None
_cache_index: BM25Index | None = None


def get_index() -> BM25Index:
    """按 (当前片段数, 语料修订号) 缓存 BM25 索引，语料变更时自动重建。"""
    global _cache_key, _cache_index
    from . import vector_store

    key = (vector_store.count(), vector_store.REVISION)
    if _cache_index is None or _cache_key != key:
        _cache_index = BM25Index(vector_store.all_chunks())
        _cache_key = key
    return _cache_index
