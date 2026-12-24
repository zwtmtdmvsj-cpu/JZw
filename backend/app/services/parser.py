"""文档解析器：支持 PDF / DOCX / TXT / MD，输出按页的纯文本。

- PDF 保留真实页码（chunk 的 page 字段可直接用于引用）
- DOCX / TXT / MD 没有稳定页码，page 设为 None
- 解析不到正文时抛出 ParseError（多见于扫描版 PDF，需要 OCR）
"""
from __future__ import annotations

import re
from pathlib import Path

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
MAX_FILE_SIZE_MB = 20


class ParseError(Exception):
    """解析失败：格式不支持、文件为空、PDF 加密、扫描版 PDF 等。"""


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u3000", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_pdf(path: Path) -> list[dict]:
    try:
        import pymupdf
    except ImportError as exc:
        raise ParseError("缺少依赖 pymupdf，请先安装 backend/requirements.txt") from exc

    pages: list[dict] = []
    try:
        with pymupdf.open(str(path)) as doc:
            if doc.needs_pass:
                raise ParseError("PDF 已加密，无法解析")
            for i, page in enumerate(doc, start=1):
                text = clean_text(page.get_text("text") or "")
                if text:
                    pages.append({"page": i, "text": text})
    except ParseError:
        raise
    except Exception as exc:
        raise ParseError(f"PDF 解析失败：{exc}") from exc
    return pages


def parse_docx(path: Path) -> list[dict]:
    try:
        from docx import Document
    except ImportError as exc:
        raise ParseError("缺少依赖 python-docx，请先安装 backend/requirements.txt") from exc

    try:
        doc = Document(str(path))
    except Exception as exc:
        raise ParseError(f"DOCX 解析失败：{exc}") from exc

    parts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    text = clean_text("\n\n".join(parts))
    return [{"page": None, "text": text}] if text else []


def parse_text(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ParseError("无法识别文本编码（支持 UTF-8 / GB18030）")
    text = clean_text(text)
    return [{"page": None, "text": text}] if text else []


def parse_file(path: str | Path) -> list[dict]:
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ParseError(f"暂不支持的文件类型：{ext or '无后缀'}（支持 PDF / DOCX / TXT / MD）")
    if not path.exists() or path.stat().st_size == 0:
        raise ParseError("文件为空或不存在")

    if ext == ".pdf":
        pages = parse_pdf(path)
    elif ext == ".docx":
        pages = parse_docx(path)
    else:
        pages = parse_text(path)

    pages = [p for p in pages if p["text"].strip()]
    if not pages:
        raise ParseError("未提取到正文，可能是空文件或扫描版 PDF（需要 OCR）")
    if ext == ".pdf" and sum(len(p["text"]) for p in pages) < 10:
        raise ParseError("PDF 几乎提取不到文字，疑似扫描版（需要 OCR）")
    return pages
