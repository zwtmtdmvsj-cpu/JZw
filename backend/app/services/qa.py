"""问答服务：拼装 Prompt、抽取引用编号、生成证据卡。"""
from __future__ import annotations

import re

from ..config import ROOT_DIR
from .llm import stream_chat

REFUSAL_TEXT = "现有知识库中未包含相关内容"
PROMPT_FILE = ROOT_DIR / "docs" / "prompts" / "system_v1.md"
_CITE_RE = re.compile(r"\[(\d{1,2})\]")

_FALLBACK_PROMPT = (
    "你是「金沙江流域特有鱼类保护智能知识库」的问答助手。"
    "只能依据【参考资料】回答，不得编造；资料不足时回答“现有知识库中未包含相关内容”；"
    "引用来源用 [编号] 标注。"
)


def load_system_prompt() -> str:
    try:
        return PROMPT_FILE.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_PROMPT


def build_context(hits: list[dict]) -> str:
    """把检索片段排成带编号的参考资料块，供模型引用。"""
    blocks: list[str] = []
    for i, h in enumerate(hits, start=1):
        header = f"[{i}] 来源：{h['filename']}"
        if h.get("page"):
            header += f"（第 {h['page']} 页）"
        blocks.append(f"{header}\n{h['text']}")
    return "\n\n".join(blocks) if blocks else "（无）"


def build_messages(question: str, hits: list[dict], history: list[dict] | None = None) -> list[dict]:
    messages: list[dict] = [{"role": "system", "content": load_system_prompt()}]
    for m in history or []:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"]})
    user_content = (
        f"【参考资料】\n{build_context(hits)}\n\n"
        f"【问题】\n{question}\n\n"
        "请严格依据参考资料回答，并用 [编号] 标注来源；资料不足时直接回答“现有知识库中未包含相关内容”。"
    )
    messages.append({"role": "user", "content": user_content})
    return messages


def evidence_cards(hits: list[dict]) -> list[dict]:
    """所有召回片段 → 证据卡（先展示给用户，可展开原文）。"""
    return [
        {
            "ref": i,
            "chunk_id": h["chunk_id"],
            "filename": h["filename"],
            "page": h.get("page"),
            "score": h.get("score"),
            "vector_score": h.get("vector_score"),
            "bm25_score": h.get("bm25_score"),
            "text": h["text"],
        }
        for i, h in enumerate(hits, start=1)
    ]


def extract_sources(answer: str, hits: list[dict]) -> list[dict]:
    """只保留回答中实际引用（[n]）的来源，按编号排序。"""
    cited = sorted({int(n) for n in _CITE_RE.findall(answer or "")})
    out: list[dict] = []
    for n in cited:
        if 1 <= n <= len(hits):
            h = hits[n - 1]
            out.append({
                "ref": n,
                "chunk_id": h["chunk_id"],
                "filename": h["filename"],
                "page": h.get("page"),
                "snippet": h["text"][:160],
                "score": h.get("score"),
            })
    return out


REFUSAL_MAX_CHARS = 80


def is_refusal(answer: str) -> bool:
    """仅当回答本身基本就是拒答话术时判为拒答；长篇回答里顺带提到该话术不算。"""
    text = (answer or "").strip()
    if REFUSAL_TEXT not in text:
        return False
    compact = "".join(ch for ch in text if not ch.isspace())
    return len(compact) <= REFUSAL_MAX_CHARS


def complete(messages: list[dict]) -> str:
    """非流式回答：复用流式接口聚合全文（便于测试打桩）。"""
    return "".join(stream_chat(messages))
