"""检索评测指标：证据相关性判定、Hit@K、MRR、nDCG@K（二值相关性）。

只依赖检索结果字典（filename / text），与具体检索实现解耦，便于单测与复现。
"""
from __future__ import annotations

import math
from collections.abc import Sequence

DEFAULT_KS = (1, 3, 5)


def is_relevant(
    hit: dict,
    gold_docs: Sequence[str] | None,
    gold_keywords: Sequence[str] | None = None,
) -> bool:
    """一条检索片段是否为金标准证据：来自 gold_docs 指定文档，且（若给出关键词）包含任一证据关键词。"""
    docs = [d for d in (gold_docs or []) if d]
    if not docs:
        return False
    filename = hit.get("filename") or ""
    if not any(filename == d or d in filename for d in docs):
        return False
    kws = [k for k in (gold_keywords or []) if k]
    if not kws:
        return True
    text = hit.get("text") or ""
    return any(k in text for k in kws)


def ndcg_at_k(relevances: Sequence[int | float], k: int) -> float:
    """二值相关性的 nDCG@K；没有任何相关证据时返回 0。"""
    if k <= 0:
        return 0.0
    total_rel = sum(1 for r in relevances if r)
    if total_rel == 0:
        return 0.0
    dcg = sum((1.0 if r else 0.0) / math.log2(i + 2) for i, r in enumerate(relevances[:k]))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(total_rel, k)))
    return dcg / idcg if idcg > 0 else 0.0


def evaluate_ranking(
    hits: Sequence[dict],
    question: dict,
    ks: Sequence[int] = DEFAULT_KS,
) -> dict:
    """对单题、单个配置的排序结果计算 Hit@K、MRR、nDCG@K。"""
    ordered_ks = tuple(sorted(set(ks)))
    ordered_hits = list(hits or [])
    rels = [
        1
        if is_relevant(h, question.get("gold_docs"), question.get("gold_evidence_keywords"))
        else 0
        for h in ordered_hits
    ]
    first = next((i + 1 for i, r in enumerate(rels) if r), None)
    max_k = max(ordered_ks) if ordered_ks else 0
    out: dict = {
        "first_relevant_rank": first,
        "relevant_count": int(sum(rels[:max_k])) if max_k else 0,
        "mrr": round(1.0 / first, 4) if first else 0.0,
    }
    for k in ordered_ks:
        out[f"hit@{k}"] = 1.0 if any(rels[:k]) else 0.0
        out[f"ndcg@{k}"] = round(ndcg_at_k(rels, k), 4)
    return out


def aggregate_ranking(rows: Sequence[dict], ks: Sequence[int] = DEFAULT_KS) -> dict:
    """对多题结果求均值（宏平均）。"""
    ordered_ks = tuple(sorted(set(ks)))
    items = list(rows)
    n = len(items)
    if n == 0:
        return {"n": 0}
    agg: dict = {"n": n, "mrr": round(sum(r.get("mrr", 0.0) for r in items) / n, 4)}
    for k in ordered_ks:
        agg[f"hit@{k}"] = round(sum(r.get(f"hit@{k}", 0.0) for r in items) / n, 4)
        agg[f"ndcg@{k}"] = round(sum(r.get(f"ndcg@{k}", 0.0) for r in items) / n, 4)
    return agg
