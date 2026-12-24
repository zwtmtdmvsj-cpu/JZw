"""文档接口：上传 → 解析 → 分块（第 1 步，暂未写入向量库）。"""
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from ..config import settings
from ..services.chunker import chunk_document
from ..services.parser import MAX_FILE_SIZE_MB, SUPPORTED_EXTENSIONS, ParseError, parse_file

router = APIRouter(prefix="/api/document", tags=["document"])
UPLOAD_DIR = settings.data_dir / "uploads"


@router.post("/parse")
async def parse_document(
    file: UploadFile = File(...),
    preview: int = Query(5, ge=0, le=100, description="返回的片段数量；0 表示返回全部"),
) -> dict:
    """上传文档并返回解析、分块结果（只预览，不入库、不向量化）。"""
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(400, f"暂不支持的文件类型：{ext or '无后缀'}（支持 PDF / DOCX / TXT / MD）")

    content = await file.read()
    if not content:
        raise HTTPException(400, "上传的文件为空")
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(413, f"文件超过 {MAX_FILE_SIZE_MB} MB 上限")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved = UPLOAD_DIR / f"{uuid4().hex[:8]}_{filename}"
    saved.write_bytes(content)

    try:
        pages = parse_file(saved)
    except ParseError as exc:
        saved.unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc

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
        "saved_path": f"data/uploads/{saved.name}",
        "page_count": max((p["page"] or 0 for p in pages), default=0),
        "has_page_numbers": pages[0]["page"] is not None,
        "chunk_count": len(chunks),
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "total_chars": sum(c["char_count"] for c in chunks),
        "chunks": shown,
    }
