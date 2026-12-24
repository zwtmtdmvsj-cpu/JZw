"""第 3 步测试：BM25 分词、纯 BM25 / 纯向量 / 混合检索。"""
from fastapi.testclient import TestClient

from app.main import app
from app.services.bm25 import tokenize

DOC_CODE = "现场采样记录：样本编号 JZ-2009-0417，采集于金沙江巧家段砾石滩，共 12 尾。" * 4
DOC_FISH = "圆口铜鱼主要分布于金沙江下游河段，喜欢底质为砾石的急流环境。" * 4
DOC_OTHER = "裂腹鱼栖息于高原冷水性河流，产卵场多位于砾石河滩。" * 4


def _purge(client):
    for d in client.get("/api/document/list").json()["documents"]:
        client.delete(f"/api/document/{d['id']}")


def test_tokenize_chinese_bigrams_and_alnum():
    toks = tokenize("圆口铜鱼 JZ-2009 巧家段")
    assert "圆口" in toks and "铜鱼" in toks
    assert "jz" in toks and "2009" in toks
    assert "巧家" in toks


def test_bm25_and_hybrid_modes():
    with TestClient(app) as client:
        _purge(client)
        for name, text, tag in [
            ("code.txt", DOC_CODE, "记录"),
            ("fish.txt", DOC_FISH, "圆口铜鱼"),
            ("other.txt", DOC_OTHER, "裂腹鱼"),
        ]:
            r = client.post(
                "/api/document/ingest",
                files={"file": (name, text.encode("utf-8"), "text/plain")},
                data={"tag": tag},
            )
            assert r.status_code == 200, r.text

        rb = client.post("/api/retrieve", json={"query": "JZ-2009-0417 样本编号", "top_k": 3, "mode": "bm25"})
        assert rb.status_code == 200, rb.text
        hb = rb.json()["hits"]
        assert hb and hb[0]["filename"] == "code.txt"
        assert hb[0]["bm25_score"] > 0 and hb[0]["vector_score"] is None

        rv = client.post("/api/retrieve", json={"query": "圆口铜鱼喜欢什么环境", "top_k": 3, "mode": "vector"})
        assert rv.status_code == 200, rv.text
        hv = rv.json()["hits"]
        assert hv and hv[0]["filename"] == "fish.txt"
        assert hv[0]["vector_score"] is not None and hv[0]["bm25_score"] is None

        rh = client.post("/api/retrieve", json={"query": "圆口铜鱼喜欢什么环境", "top_k": 3})
        assert rh.status_code == 200, rh.text
        hh = rh.json()["hits"]
        assert hh[0]["filename"] == "fish.txt"
        assert hh[0]["vector_score"] is not None
        assert "score" in hh[0] and "matched_by" in hh[0]
        assert rh.json()["mode"] == "hybrid"

        rt = client.post("/api/retrieve", json={"query": "砾石河滩", "top_k": 3, "tag": "裂腹鱼"})
        assert rt.status_code == 200
        assert rt.json()["hits"] and all(h["tag"] == "裂腹鱼" for h in rt.json()["hits"])

        bad = client.post("/api/retrieve", json={"query": "x", "vector_weight": 0, "bm25_weight": 0})
        assert bad.status_code == 400

        _purge(client)
