"""入库流水线：解析 → 分块 → 向量化 → Chroma 入库 → 写 documents 表。"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from . import vector_store
from .chunker import chunk_document
from .embedder import get_embedder
from .parser import ParseError, parse_file

EMBED_BATCH = 16


def index_document(db: Session, file_path: Path, filename: str, tag: str = "") -> models.Document:
    """解析并向量化一篇已保存到本地的文档，写入数据库与向量库。"""
    pages = parse_file(file_path)  # 解析失败抛 ParseError（调用方已保存文件，可随后清理）
    chunks = chunk_document(
        pages,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        doc_name=filename,
    )
    if not chunks:
        raise ParseError("文档切分后没有任何片段")

    embedder = get_embedder()
    vectors = embedder.embed_documents([c["text"] for c in chunks], batch_size=EMBED_BATCH)

    doc = models.Document(
        filename=filename,
        file_type=Path(filename).suffix.lower().lstrip("."),
        file_path=str(file_path),
        tag=tag,
        chunk_count=len(chunks),
        status="indexing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        vector_store.add_chunks(doc.id, filename, chunks, vectors, tag=tag)
    except Exception:
        doc.status = "failed"
        db.commit()
        raise

    doc.status = "indexed"
    db.commit()
    db.refresh(doc)
    return doc


def delete_document(db: Session, doc: models.Document) -> None:
    """删除向量、本地文件与数据库记录。"""
    vector_store.delete_document(doc.id)
    try:
        Path(doc.file_path).unlink(missing_ok=True)
    except OSError:
        pass
    db.delete(doc)
    db.commit()


def rebuild_index(db: Session) -> dict:
    """重建整个向量库：清空集合后，按数据库记录重新入库。"""
    docs = list(db.scalars(select(models.Document).order_by(models.Document.id)))
    vector_store.reset_collection()

    reindexed = 0
    missing: list[str] = []
    for doc in docs:
        path = Path(doc.file_path)
        if not path.exists():
            doc.status = "missing"
            missing.append(doc.filename)
            continue
        pages = parse_file(path)
        chunks = chunk_document(pages, settings.chunk_size, settings.chunk_overlap, doc.filename)
        vectors = get_embedder().embed_documents([c["text"] for c in chunks], batch_size=EMBED_BATCH)
        try:
            vector_store.add_chunks(doc.id, doc.filename, chunks, vectors, tag=doc.tag or "")
        except Exception:
            doc.status = "failed"
            continue
        doc.chunk_count = len(chunks)
        doc.status = "indexed"
        reindexed += 1
    db.commit()
    return {"documents": len(docs), "reindexed": reindexed, "missing_files": missing}
