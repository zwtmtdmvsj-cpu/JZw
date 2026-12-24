"""离线演示模式：不调用大模型，用检索片段抽取原文句子组成带 [n] 引用的回答。

适用于没有 LLM_API_KEY、或大模型接口不可用（欠费/超时）时的降级演示：
- 句子打分 = 问题向量与句子向量的余弦相似度 + 少量字面重合加权（术语/编号更稳）
- 低于相似度阈值则不回答，返回固定拒答话术，避免硬凑无关句子
- 输出格式与 LLM 回答一致：每条句子末尾带 [n] 编号，可被 extract_sources 解析为证据卡来源
"""
from __future__ import annotations

import re

import numpy as np

from ..config import settings
from .bm25 import tokenize
from .embedder import get_embedder
from .qa import REFUSAL_TEXT

DEMO_MARK = "（离线演示模式 · 抽取式回答，未调用大模型）"
DEMO_REFUSAL_SUFFIX = "（离线演示模式：未找到足够相关的原文依据）"
MAX_SENTENCES = 3
MIN_SENTENCE_CHARS = 12
# 除绝对阈值外，只保留与最佳句子相差不超过该幅度的句子，避免拼入弱相关句子
RELATIVE_SIM_MARGIN = 0.08

_SENT_SPLIT = re.compile(r"(?<=[。！？!?；;])|\n+")
# 语料头部说明性文字不参与抽取（避免把“本文件为演示与评测用…”当答案）
_SKIP_FRAGMENTS = (
    "本文件为演示与评测用",
    "自编整理稿",
    "非文献原文",
    "数值与结论请以正式",
    "具体方法选择应结合",
    "具体监测方案应结合",
    "具体工程与管理措施需",
    "地理数据请以正式",
    "具体结论请以正式",
)


def split_sentences(text: str) -> list[str]:
    """把片段切成可读的句子，去掉标题符号、Markdown 强调与说明性文字。"""
    out: list[str] = []
    for raw in _SENT_SPLIT.split(text or ""):
        s = (raw or "").strip()
        if not s:
            continue
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"^>\s*", "", s)
        s = re.sub(r"^\s*[-*+]\s+", "", s)
        s = s.replace("**", "").replace("`", "").strip()
        if len(s) < MIN_SENTENCE_CHARS:
            continue
        if any(frag in s for frag in _SKIP_FRAGMENTS):
            continue
        out.append(s)
    return out


def score_candidates(question: str, hits: list[dict]) -> list[dict]:
    """给候选句打分，按相关度降序返回。每条：hit(0 起)、sent(段内序号)、text、sim、score、overlap。"""
    items: list[tuple[int, int, str]] = []
    for hi, h in enumerate(hits):
        for si, sent in enumerate(split_sentences(h.get("text", ""))):
            items.append((hi, si, sent))
    if not items:
        return []

    embedder = get_embedder()
    qvec = embedder.embed_queries([question])[0].astype(np.float32)
    vecs = embedder.embed_documents([s for _, _, s in items]).astype(np.float32)
    sims = vecs @ qvec
    q_tokens = set(tokenize(question))

    scored: list[dict] = []
    for (hi, si, sent), sim in zip(items, sims):
        overlap = len(q_tokens & set(tokenize(sent)))
        scored.append({
            "hit": hi,
            "sent": si,
            "text": sent,
            "sim": round(float(sim), 4),
            "overlap": overlap,
            # 语义相似度为主，字面重合最多加 0.09，避免长句或术语堆叠主导排序
            "score": round(float(sim) + 0.015 * min(overlap, 6), 4),
        })
    scored.sort(key=lambda c: (-c["score"], c["hit"], c["sent"]))
    return scored


def select_sentences(
    candidates: list[dict],
    min_sim: float,
    max_sentences: int = MAX_SENTENCES,
) -> list[dict]:
    """按相似度阈值挑选句子（去重），再按原文出现顺序排列以便阅读。"""
    chosen: list[dict] = []
    for c in candidates:
        if c["sim"] < min_sim:
            continue
        if any(c["text"] == d["text"] for d in chosen):
            continue
        chosen.append(c)
        if len(chosen) >= max_sentences:
            break
    chosen.sort(key=lambda x: (x["hit"], x["sent"]))
    return chosen


def compose(
    question: str,
    hits: list[dict],
    min_sim: float | None = None,
    max_sentences: int = MAX_SENTENCES,
) -> dict:
    """生成离线演示回答，返回 {answer, refused, sentences}。"""
    if not hits:
        return {"answer": f"{REFUSAL_TEXT}{DEMO_REFUSAL_SUFFIX}", "refused": True, "sentences": []}

    threshold = settings.demo_min_sim if min_sim is None else float(min_sim)
    candidates = score_candidates(question, hits)
    if candidates:
        threshold = max(threshold, candidates[0]["sim"] - RELATIVE_SIM_MARGIN)
    chosen = select_sentences(candidates, threshold, max_sentences)
    if not chosen:
        return {"answer": f"{REFUSAL_TEXT}{DEMO_REFUSAL_SUFFIX}", "refused": True, "sentences": []}

    lines = [DEMO_MARK, ""]
    for c in chosen:
        lines.append(f"- {c['text']}[{c['hit'] + 1}]")
    return {"answer": "\n".join(lines), "refused": False, "sentences": chosen}
