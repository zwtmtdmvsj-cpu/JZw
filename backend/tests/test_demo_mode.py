"""第 7 步测试：零密钥离线演示模式（抽取式回答）、大模型失败自动降级、前端单页托管。"""
import json

from fastapi.testclient import TestClient

from app.config import settings
from app.main import FRONTEND_DIST, app
from app.routers import chat as chat_router
from app.services import extractive, qa
from app.services.llm import LLMError

DOC_A = (
    "圆口铜鱼主要分布于金沙江下游河段，喜欢底质为砾石的急流环境。"
    "调查记录显示，圆口铜鱼在巧家至宜宾江段较为常见，成鱼多栖息于深水急流。" * 2
)
DOC_B = (
    "裂腹鱼栖息于高原冷水性河流，对水温要求较低，常见于海拔较高的上游河段。"
    "裂腹鱼的食性以底栖藻类和水生昆虫为主，产卵场多位于砾石河滩。" * 2
)


def _purge(client):
    for d in client.get("/api/document/list").json()["documents"]:
        client.delete(f"/api/document/{d['id']}")
    for s in client.get("/api/session/list").json()["sessions"]:
        client.delete(f"/api/session/{s['id']}")


def _ingest(client):
    for name, text, tag in [("a_圆口铜鱼.txt", DOC_A, "圆口铜鱼"), ("b_裂腹鱼.txt", DOC_B, "裂腹鱼")]:
        r = client.post(
            "/api/document/ingest",
            files={"file": (name, text.encode("utf-8"), "text/plain")},
            data={"tag": tag},
        )
        assert r.status_code == 200, r.text


def _parse_sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        ev = None
        data = None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if ev:
            events.append((ev, data or {}))
    return events


def test_extractive_compose_basics():
    hits = [{
        "text": "## 分类与分布\n\n本文件为演示与评测用的自编整理稿。\n\n圆口铜鱼主要分布于金沙江下游河段，喜欢底质为砾石的急流环境。",
        "filename": "a.md",
    }]
    r = extractive.compose("圆口铜鱼分布在哪些河段？", hits)
    assert r["refused"] is False
    assert extractive.DEMO_MARK in r["answer"]
    assert "金沙江下游" in r["answer"] and "[1]" in r["answer"]
    assert "本文件为演示与评测用" not in r["answer"]
    assert "##" not in r["answer"]

    # 无检索结果 / 单句相似度不够 → 固定拒答
    for hits_i, th in [([], None), (hits, 0.999)]:
        r2 = extractive.compose("圆口铜鱼分布在哪些河段？", hits_i, min_sim=th)
        assert r2["refused"] is True and r2["answer"].startswith(qa.REFUSAL_TEXT)


def test_demo_mode_without_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "demo_mode", True)

    with TestClient(app) as client:
        _purge(client)
        _ingest(client)

        # 非流式：不调用大模型，返回离线抽取式回答 + 证据卡 + 提示
        r = client.post("/api/chat", json={"question": "圆口铜鱼主要分布在哪些河段？", "top_k": 3})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["answer_mode"] == "demo" and d["refused"] is False
        assert extractive.DEMO_MARK in d["answer"] and "[1]" in d["answer"]
        assert d["sources"] and d["sources"][0]["ref"] == 1
        assert d["sources"][0]["filename"].startswith("a_")
        assert "未配置大模型密钥" in d["note"]
        assert d["evidence"]
        sid = d["session_id"]

        # 流式：meta(answer_mode=demo) → 多个 delta → done(demo)
        r2 = client.post("/api/chat/stream", json={"question": "圆口铜鱼在哪些江段较为常见？", "session_id": sid, "top_k": 3})
        assert r2.status_code == 200, r2.text
        events = _parse_sse(r2.text)
        names = [e[0] for e in events]
        assert names[0] == "meta" and "delta" in names and names[-1] == "done"
        meta = events[0][1]
        assert meta["answer_mode"] == "demo" and meta["session_id"] == sid and meta["evidence"]
        deltas = [e[1]["content"] for e in events if e[0] == "delta"]
        assert len(deltas) > 1
        done = events[-1][1]
        assert done["answer_mode"] == "demo" and done["refused"] is False
        assert "巧家至宜宾" in "".join(deltas) and "未配置大模型密钥" in done["note"]
        assert done["sources"] and done["sources"][0]["ref"] == 1

        # 检索不到任何片段（标签过滤）→ 直接拒答，不进入抽取
        r3 = client.post("/api/chat", json={"question": "圆口铜鱼吃什么？", "tag": "不存在的标签"})
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["refused"] is True and d3["answer"].startswith(qa.REFUSAL_TEXT)
        assert d3["answer_mode"] == "demo" and d3["note"] == chat_router.DEMO_NOTE_NO_HITS and d3["sources"] == []

        r4 = client.post("/api/chat/stream", json={"question": "圆口铜鱼吃什么？", "tag": "不存在的标签"})
        assert r4.status_code == 200
        ev4 = _parse_sse(r4.text)
        done4 = ev4[-1][1]
        assert done4["refused"] is True and done4["answer_mode"] == "demo"
        assert done4["note"] == chat_router.DEMO_NOTE_NO_HITS

        # 纯域外问题：无相关句子 → 抽取式拒答
        r5 = client.post("/api/chat", json={"question": "今天天气怎么样？做红烧肉要放什么调料？", "top_k": 3})
        assert r5.status_code == 200
        assert r5.json()["refused"] is True

        _purge(client)


def test_llm_failure_falls_back_to_demo(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    monkeypatch.setattr(settings, "demo_mode", True)

    def boom(messages):
        raise LLMError("大模型接口返回 402：Insufficient Balance")

    monkeypatch.setattr(qa, "stream_chat", boom)

    with TestClient(app) as client:
        _purge(client)
        _ingest(client)

        # 非流式：密钥在但调用失败 → 自动降级，note 带原始错误摘要
        r = client.post("/api/chat", json={"question": "圆口铜鱼主要分布在哪些河段？", "top_k": 3})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["answer_mode"] == "demo_fallback" and d["refused"] is False
        assert extractive.DEMO_MARK in d["answer"] and "[1]" in d["answer"] and d["sources"]
        assert "大模型接口不可用" in d["note"] and "402" in d["note"]

        # 流式：meta 仍声明 llm，失败后输出离线内容，done 标注 demo_fallback
        r2 = client.post("/api/chat/stream", json={"question": "圆口铜鱼在哪些江段较为常见？", "top_k": 3})
        assert r2.status_code == 200
        ev = _parse_sse(r2.text)
        assert ev[0][0] == "meta" and ev[0][1]["answer_mode"] == "llm"
        done = ev[-1][1]
        assert ev[-1][0] == "done" and done["answer_mode"] == "demo_fallback"
        assert "402" in done["note"] and done["sources"] and done["refused"] is False
        text = "".join(e[1]["content"] for e in ev if e[0] == "delta")
        assert extractive.DEMO_MARK in text and "巧家至宜宾" in text

        # 关闭演示模式后：不再降级，非流式 503、流式以 error 事件结束
        monkeypatch.setattr(settings, "demo_mode", False)
        r3 = client.post("/api/chat", json={"question": "圆口铜鱼在哪些江段较为常见？"})
        assert r3.status_code == 503 and "402" in r3.json()["detail"]
        r4 = client.post("/api/chat/stream", json={"question": "圆口铜鱼在哪些江段较为常见？"})
        assert r4.status_code == 200
        ev4 = _parse_sse(r4.text)
        assert ev4[-1][0] == "error" and "402" in ev4[-1][1]["detail"]
        assert not any(e[0] == "done" for e in ev4)

        _purge(client)


def test_health_and_spa_static():
    with TestClient(app) as client:
        h = client.get("/api/health").json()
        assert h["status"] == "ok"
        assert "llm_configured" in h and "frontend_built" in h
        # 未知 API 路径必须是 JSON 404，而不是被单页回退吞掉
        assert client.get("/api/not-exist").status_code == 404
        # 首页与前端路由：已构建 dist 时返回 HTML，未构建时返回引导 JSON（均 200）
        for path in ["/", "/knowledge"]:
            r = client.get(path)
            assert r.status_code == 200
            if (FRONTEND_DIST / "index.html").exists():
                assert "text/html" in r.headers["content-type"]
            else:
                assert "message" in r.json()
