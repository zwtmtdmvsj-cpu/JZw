"""会话管理接口：列表、详情（含全部消息与引用来源）、删除。"""
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..services import qa

router = APIRouter(prefix="/api/session", tags=["session"])


def _iso(dt) -> str:
    return dt.isoformat(timespec="seconds") if dt else ""


def _msg_dict(m: models.Message) -> dict:
    try:
        sources = json.loads(m.sources or "[]")
    except json.JSONDecodeError:
        sources = []
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "sources": sources,
        "refused": qa.is_refusal(m.content) if m.role == "assistant" else False,
        "create_time": _iso(m.create_time),
    }


@router.get("/list")
def list_sessions(db: Session = Depends(get_db)) -> dict:
    rows = list(db.scalars(select(models.ChatSession).order_by(models.ChatSession.update_time.desc())))
    return {
        "total": len(rows),
        "sessions": [
            {
                "id": s.id,
                "title": s.title,
                "create_time": _iso(s.create_time),
                "update_time": _iso(s.update_time),
            }
            for s in rows
        ],
    }


@router.get("/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db)) -> dict:
    s = db.get(models.ChatSession, session_id)
    if s is None:
        raise HTTPException(404, "会话不存在")
    msgs = list(db.scalars(
        select(models.Message).where(models.Message.session_id == s.id).order_by(models.Message.id)
    ))
    return {
        "id": s.id,
        "title": s.title,
        "create_time": _iso(s.create_time),
        "update_time": _iso(s.update_time),
        "messages": [_msg_dict(m) for m in msgs],
    }


@router.delete("/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db)) -> dict:
    s = db.get(models.ChatSession, session_id)
    if s is None:
        raise HTTPException(404, "会话不存在")
    db.delete(s)
    db.commit()
    return {"deleted": session_id}
