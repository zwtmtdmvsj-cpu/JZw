"""问答接口：流式（SSE）与非流式，带证据卡、引用来源与拒答，自动保存会话。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..db import SessionLocal, get_db
from ..services import qa, retrieval
from ..services.llm import LLMError

router = APIRouter(prefix="/api", tags=["chat"])
HISTORY_LIMIT = 10  # 最近 5 轮（user + assistant 各 5 条）


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    session_id: int | None = None
    top_k: int = Field(5, ge=1, le=10)
    tag: str | None = None
    mode: Literal["hybrid", "vector", "bm25"] = "hybrid"


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _prepare_turn(db: Session, req: ChatRequest) -> tuple[int, str, str, list[dict]]:
    """取/建会话 → 读历史 → 写入用户消息，返回 (session_id, title, question, history)。"""
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "问题不能为空")

    session = None
    if req.session_id is not None:
        session = db.get(models.ChatSession, req.session_id)
        if session is None:
            raise HTTPException(404, "会话不存在")
    if session is None:
        session = models.ChatSession(title=question[:30])
        db.add(session)
        db.commit()
        db.refresh(session)

    rows = list(db.scalars(
        select(models.Message)
        .where(models.Message.session_id == session.id)
        .order_by(models.Message.id.desc())
        .limit(HISTORY_LIMIT)
    ))
    history = [{"role": m.role, "content": m.content} for m in reversed(rows)]

    db.add(models.Message(session_id=session.id, role="user", content=question))
    session.update_time = datetime.now()
    db.commit()
    return session.id, session.title, question, history


def _save_assistant(session_id: int, content: str, sources: list[dict]) -> int:
    with SessionLocal() as db:
        msg = models.Message(
            session_id=session_id,
            role="assistant",
            content=content,
            sources=json.dumps(sources, ensure_ascii=False),
        )
        db.add(msg)
        session = db.get(models.ChatSession, session_id)
        if session is not None:
            session.update_time = datetime.now()
        db.commit()
        db.refresh(msg)
        return msg.id


@router.post("/chat/stream")
def chat_stream(req: ChatRequest, db: Session = Depends(get_db)):
    """SSE 流式问答：事件顺序 meta（证据卡）→ delta（逐段文本）→ done（来源与消息 ID）。"""
    if not settings.llm_api_key:
        raise HTTPException(503, "未配置 LLM_API_KEY，无法调用大模型（请在 .env 中设置）")

    session_id, title, question, history = _prepare_turn(db, req)

    def gen():
        try:
            try:
                hits = retrieval.search(question, top_k=req.top_k, tag=req.tag, mode=req.mode)
            except Exception as exc:
                yield _sse("error", {"detail": f"检索失败：{exc}"})
                return

            yield _sse("meta", {
                "session_id": session_id,
                "title": title,
                "evidence": qa.evidence_cards(hits),
            })

            if not hits:
                answer = qa.REFUSAL_TEXT + "（未检索到相关资料）"
                yield _sse("delta", {"content": answer})
                msg_id = _save_assistant(session_id, answer, [])
                yield _sse("done", {
                    "session_id": session_id, "message_id": msg_id,
                    "answer": answer, "sources": [], "refused": True,
                })
                return

            parts: list[str] = []
            try:
                for delta in qa.stream_chat(qa.build_messages(question, hits, history)):
                    parts.append(delta)
                    yield _sse("delta", {"content": delta})
            except LLMError as exc:
                yield _sse("error", {"detail": str(exc)})
                return

            answer = "".join(parts)
            sources = qa.extract_sources(answer, hits)
            msg_id = _save_assistant(session_id, answer, sources)
            yield _sse("done", {
                "session_id": session_id, "message_id": msg_id, "answer": answer,
                "sources": sources, "refused": qa.is_refusal(answer),
            })
        except Exception as exc:
            yield _sse("error", {"detail": f"服务内部错误：{exc}"})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat")
def chat(req: ChatRequest, db: Session = Depends(get_db)) -> dict:
    """非流式问答：返回完整回答、引用来源、证据卡。"""
    if not settings.llm_api_key:
        raise HTTPException(503, "未配置 LLM_API_KEY，无法调用大模型（请在 .env 中设置）")

    session_id, _title, question, history = _prepare_turn(db, req)
    try:
        hits = retrieval.search(question, top_k=req.top_k, tag=req.tag, mode=req.mode)
    except Exception as exc:
        raise HTTPException(503, f"检索失败：{exc}") from exc

    evidence = qa.evidence_cards(hits)
    if not hits:
        answer = qa.REFUSAL_TEXT + "（未检索到相关资料）"
        sources: list[dict] = []
        refused = True
    else:
        try:
            answer = qa.complete(qa.build_messages(question, hits, history))
        except LLMError as exc:
            raise HTTPException(503, str(exc)) from exc
        sources = qa.extract_sources(answer, hits)
        refused = qa.is_refusal(answer)

    msg_id = _save_assistant(session_id, answer, sources)
    return {
        "session_id": session_id,
        "message_id": msg_id,
        "answer": answer,
        "sources": sources,
        "evidence": evidence,
        "refused": refused,
    }
