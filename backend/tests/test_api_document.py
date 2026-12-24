"""上传解析接口测试：POST /api/document/parse。"""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def make_pdf(path: Path, pages: list[str]) -> None:
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontname="china-s", fontsize=11)
    doc.save(str(path))
    doc.close()


def test_parse_endpoint_pdf(tmp_path):
    pdf = tmp_path / "demo.pdf"
    make_pdf(pdf, [
        "第一篇：金沙江流域鱼类采样记录与河段环境说明。" * 8,
        "第二篇：裂腹鱼与圆口铜鱼的分布记录整理说明。" * 8,
    ])
    with TestClient(app) as client:
        with open(pdf, "rb") as fh:
            resp = client.post(
                "/api/document/parse?preview=2",
                files={"file": ("demo.pdf", fh, "application/pdf")},
            )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["filename"] == "demo.pdf"
    assert data["file_type"] == "pdf"
    assert data["has_page_numbers"] is True
    assert data["page_count"] == 2
    assert data["chunk_count"] >= 2
    assert len(data["chunks"]) == 2
    assert all(c["char_count"] <= 700 for c in data["chunks"])
    assert data["chunks"][0]["page"] == 1


def test_parse_endpoint_rejects_bad_type():
    with TestClient(app) as client:
        resp = client.post(
            "/api/document/parse",
            files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
        )
    assert resp.status_code == 400


def test_parse_endpoint_rejects_empty():
    with TestClient(app) as client:
        resp = client.post(
            "/api/document/parse",
            files={"file": ("empty.txt", b"", "text/plain")},
        )
    assert resp.status_code == 400
