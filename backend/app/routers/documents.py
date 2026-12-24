"""文档接口：解析预览、入库（解析→分块→向量化→Chroma）、列表、删除、重建索引。"""
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..db import get_db
from ..services import indexer, vector_store
from ..services.chunker import chunk_document
from ..services.embedder import EmbeddingError
from ..services.parser import MAX_FILE_SIZE_MB, SUPPORTED_EXTENSIONS, ParseError, parse_file

router = APIRouter(prefix="/api/document", tags=["document"])


def _upload_dir() -> Path:
    d = settings.data_dir / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _doc_to_dict(doc: models.Document) -> dict:
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "tag": doc.tag,
        "chunk_count": doc.chunk_count,
        "upload_time": doc.upload_time.isoformat(timespec="seconds"),
        "status": doc.status,
    }


async def _save_upload(file: UploadFile) -> tuple[Path, str, str]:
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(400, f"暂不支持的文件类型：{ext or '无后缀'}（支持 PDF / DOCX / TXT / MD）")
    content = await file.read()
    if not content:
        raise HTTPException(400, "上传的文件为空")
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(413, f"文件超过 {MAX_FILE_SIZE_MB} MB 上限")
    saved = _upload_dir() / f"{uuid4().hex[:8]}_{filename}"
    saved.write_bytes(content)
    return saved, filename, ext


@router.post("/parse")
async def parse_document(
    file: UploadFile = File(...),
    preview: int = Query(5, ge=0, le=100, description="返回的片段数量；0 表示返回全部"),
) -> dict:
    """上传文档并返回解析、分块结果（只预览，不入库、不向量化、不留存文件）。"""
    saved, filename, ext = await _save_upload(file)
    try:
        pages = parse_file(saved)
    except ParseError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        saved.unlink(missing_ok=True)

    chunks = chunk_document(
        pages,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        doc_name=filename,
    )
    shown = chunks if preview == 0 else chunks[:preview]
    return {
        "filename": filename,
        "file_type": ext.lstrip("."),
        "page_count": max((p["page"] or 0 for p in pages), default=0),
        "has_page_numbers": pages[0]["page"] is not None,
        "chunk_count": len(chunks),
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "total_chars": sum(c["char_count"] for c in chunks),
        "chunks": shown,
    }


@router.post("/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    tag: str = Form("", description="可选标签，如 物种名 / 文献类型"),
    db: Session = Depends(get_db),
) -> dict:
    """上传文档并完整入库：解析 → 分块 → 向量化 → 写入 Chroma 与 SQLite。"""
    saved, filename, _ext = await _save_upload(file)
    try:
        doc = indexer.index_document(db, saved, filename, tag=tag.strip())
    except ParseError as exc:
        saved.unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc
    except EmbeddingError as exc:
        saved.unlink(missing_ok=True)
        raise HTTPException(503, f"向量模型不可用：{exc}") from exc
    except vector_store.VectorStoreError as exc:
        raise HTTPException(503, f"向量库不可用：{exc}") from exc
    except Exception as exc:
        saved.unlink(missing_ok=True)
        raise HTTPException(500, f"入库失败：{exc}") from exc

    data = _doc_to_dict(doc)
    data["vector_count"] = vector_store.count()
    return data


@router.get("/list")
def list_documents(db: Session = Depends(get_db)) -> dict:
    docs = list(db.scalars(select(models.Document).order_by(models.Document.id.desc())))
    return {
        "total": len(docs),
        "documents": [_doc_to_dict(d) for d in docs],
        "vector_count": vector_store.count(),
    }


@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)) -> dict:
    doc = db.get(models.Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    indexer.delete_document(db, doc)
    return {"deleted": doc_id, "vector_count": vector_store.count()}


@router.post("/rebuild")
def rebuild_index(db: Session = Depends(get_db)) -> dict:
    """按数据库记录重建整个向量库（清空集合后重新入库）。"""
    try:
        result = indexer.rebuild_index(db)
    except ParseError as exc:
        raise HTTPException(400, str(exc)) from exc
    except EmbeddingError as exc:
        raise HTTPException(503, f"向量模型不可用：{exc}") from exc
    result["vector_count"] = vector_store.count()
    return result
