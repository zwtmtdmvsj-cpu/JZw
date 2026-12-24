"""文档解析与分块测试：覆盖 PDF / DOCX / TXT 与分块约束。"""
from pathlib import Path

import pytest

from app.services.chunker import chunk_document, split_text
from app.services.parser import ParseError, parse_file


def make_pdf(path: Path, pages: list[str]) -> None:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontname="china-s", fontsize=11)
    doc.save(str(path))
    doc.close()


def test_parse_pdf_keeps_page_numbers(tmp_path):
    pdf = tmp_path / "demo.pdf"
    make_pdf(pdf, [
        "第一页：金沙江流域鱼类采样记录说明。" * 4,
        "第二页：圆口铜鱼栖息地环境因子说明。" * 4,
    ])
    pages = parse_file(pdf)
    assert [p["page"] for p in pages] == [1, 2]
    assert "第一页" in pages[0]["text"]
    assert "第二页" in pages[1]["text"]


def test_parse_docx(tmp_path):
    from docx import Document

    path = tmp_path / "note.docx"
    doc = Document()
    doc.add_paragraph("文档解析测试：这是一段用于验证 DOCX 提取的中文文字。")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "物种"
    table.rows[0].cells[1].text = "裂腹鱼"
    doc.save(path)

    pages = parse_file(path)
    assert len(pages) == 1
    assert pages[0]["page"] is None
    assert "验证 DOCX 提取" in pages[0]["text"]
    assert "物种 | 裂腹鱼" in pages[0]["text"]


def test_parse_txt_gb18030(tmp_path):
    path = tmp_path / "gbk.txt"
    path.write_bytes("GB18030 编码的中文文本：分块测试。".encode("gb18030"))
    pages = parse_file(path)
    assert "分块测试" in pages[0]["text"]


def test_parse_empty_file_raises(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_bytes(b"")
    with pytest.raises(ParseError):
        parse_file(path)


def test_parse_blank_pdf_raises_ocr_hint(tmp_path):
    import pymupdf

    pdf = tmp_path / "blank.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(pdf))
    doc.close()
    with pytest.raises(ParseError, match="OCR"):
        parse_file(pdf)


def test_split_text_respects_size_and_overlap():
    text = "".join(
        f"第{i}句：金沙江流域鱼类采样记录与栖息地环境信息需要规范整理。" for i in range(1, 81)
    )
    chunks = split_text(text, chunk_size=700, chunk_overlap=120)
    assert len(chunks) >= 4
    assert all(0 < len(c) <= 700 for c in chunks)
    for prev, cur in zip(chunks, chunks[1:]):
        assert cur.startswith(prev[-120:])


def test_split_text_rejects_bad_params():
    with pytest.raises(ValueError):
        split_text("内容", chunk_size=100, chunk_overlap=100)
    with pytest.raises(ValueError):
        split_text("内容", chunk_size=0, chunk_overlap=0)


def test_chunk_document_does_not_cross_pages(tmp_path):
    pdf = tmp_path / "two.pdf"
    make_pdf(pdf, [
        "甲页内容：采样点位于巧家段。" * 12,
        "乙页内容：环境因子包括流速与底质。" * 12,
    ])
    pages = parse_file(pdf)
    chunks = chunk_document(pages, chunk_size=300, chunk_overlap=60, doc_name="two.pdf")
    assert len(chunks) >= 2
    assert [c["chunk_index"] for c in chunks] == list(range(len(chunks)))
    page1 = [c for c in chunks if c["page"] == 1]
    page2 = [c for c in chunks if c["page"] == 2]
    assert page1 and page2
    assert all("甲页内容" in c["text"] and "乙页内容" not in c["text"] for c in page1)
    assert all("乙页内容" in c["text"] and "甲页内容" not in c["text"] for c in page2)
