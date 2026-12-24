"""第 2 步测试：向量化、Chroma 入库、检索、删除与重建。"""
import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from app.services.embedder import get_embedder

DOC_A = """圆口铜鱼主要分布于金沙江下游河段，喜欢底质为砾石的急流环境。
调查记录显示，圆口铜鱼在巧家至宜宾江段较为常见，成鱼多栖息于深水急流。
采样时多在流速较快的砾石滩捕获圆口铜鱼幼鱼，栖息地水质清澈。""" * 3

DOC_B = """裂腹鱼栖息于高原冷水性河流，对水温要求较低，常见于海拔较高的上游河段。
裂腹鱼的食性以底栖藻类和水生昆虫为主，产卵场多位于砾石河滩。
高原河流的梯级水电开发会影响裂腹鱼的栖息地连通性。""" * 3


def test_embedder_shape_norm_and_similarity():
    embedder = get_embedder()
    vectors = embedder.embed_documents(["圆口铜鱼分布于金沙江下游", "裂腹鱼栖息于高原冷水河流"])
    assert vectors.shape == (2, 512)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4)

    query = embedder.embed_queries(["圆口铜鱼生活在哪里"])[0]
    sims = vectors @ query
    assert sims[0] > sims[1]


def test_ingest_retrieve_list_delete_rebuild():
    with TestClient(app) as client:
        for old in client.get("/api/document/list").json()["documents"]:
            client.delete(f"/api/document/{old['id']}")
        r1 = client.post(
            "/api/document/ingest",
            files={"file": ("a_圆口铜鱼.txt", DOC_A.encode("utf-8"), "text/plain")},
            data={"tag": "圆口铜鱼"},
        )
        assert r1.status_code == 200, r1.text
        d1 = r1.json()
        assert d1["status"] == "indexed"
        assert d1["chunk_count"] >= 1

        r2 = client.post(
            "/api/document/ingest",
            files={"file": ("b_裂腹鱼.txt", DOC_B.encode("utf-8"), "text/plain")},
            data={"tag": "裂腹鱼"},
        )
        assert r2.status_code == 200, r2.text
        d2 = r2.json()

        rr = client.post("/api/retrieve", json={"query": "圆口铜鱼在哪些河段有记录？", "top_k": 3})
        assert rr.status_code == 200, rr.text
        hits = rr.json()["hits"]
        assert hits and hits[0]["filename"].startswith("a_")
        assert all(0.0 <= h["score"] <= 1.0001 for h in hits)

        rt = client.post("/api/retrieve", json={"query": "冷水性河流", "top_k": 3, "tag": "裂腹鱼"})
        assert rt.status_code == 200
        assert all(h["tag"] == "裂腹鱼" for h in rt.json()["hits"])

        rl = client.get("/api/document/list").json()
        assert rl["total"] == 2
        assert rl["vector_count"] == d1["chunk_count"] + d2["chunk_count"]

        rd = client.delete(f"/api/document/{d1['id']}")
        assert rd.status_code == 200
        hits2 = client.post("/api/retrieve", json={"query": "圆口铜鱼在哪些河段有记录？", "top_k": 5}).json()["hits"]
        assert all(not h["filename"].startswith("a_") for h in hits2)

        rb = client.post("/api/document/rebuild")
        assert rb.status_code == 200, rb.text
        assert rb.json()["reindexed"] == 1
        assert rb.json()["vector_count"] == d2["chunk_count"]

        rd404 = client.delete("/api/document/999999")
        assert rd404.status_code == 404
