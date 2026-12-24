"""第 4 步测试：问答（非流式/SSE 流式）、引用来源、拒答、会话管理。"""
import json

from fastapi.testclient import TestClient

from app.main import app
from app.services import qa

DOC_A = """圆口铜鱼主要分布于金沙江下游河段，喜欢底质为砾石的急流环境。
调查记录显示，圆口铜鱼在巧家至宜宾江段较为常见，成鱼多栖息于深水急流。""" * 3

DOC_B = """裂腹鱼栖息于高原冷水性河流，对水温要求较低，常见于海拔较高的上游河段。
裂腹鱼的食性以底栖藻类和水生昆虫为主，产卵场多位于砾石河滩。""" * 3


def _purge(client):
    for d in client.get("/api/document/list").json()["documents"]:
        client.delete(f"/api/document/{d['id']}")
    for s in client.get("/api/session/list").json()["sessions"]:
        client.delete(f"/api/session/{s['id']}")


def _parse_sse(text: str) -> list[tuple[str, dict]]:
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


def test_chat_flow_stream_and_refusal(monkeypatch):
    calls = {"n": 0}

    def fake_stream(messages):
        calls["n"] += 1
        yield "圆口铜鱼主要分布于金沙江下游巧家至宜宾江段[1]。"
        yield "采样多见于砾石底质的急流河段。"

    monkeypatch.setattr(qa, "stream_chat", fake_stream)

    with TestClient(app) as client:
        _purge(client)
        for name, text, tag in [("a_圆口铜鱼.txt", DOC_A, "圆口铜鱼"), ("b_裂腹鱼.txt", DOC_B, "裂腹鱼")]:
            r = client.post(
                "/api/document/ingest",
                files={"file": (name, text.encode("utf-8"), "text/plain")},
                data={"tag": tag},
            )
            assert r.status_code == 200, r.text

        # 非流式问答：答案 + 引用来源 + 证据卡
        r = client.post("/api/chat", json={"question": "圆口铜鱼在哪些河段有记录？", "top_k": 3})
        assert r.status_code == 200, r.text
        d = r.json()
        assert "巧家至宜宾" in d["answer"]
        assert d["refused"] is False
        assert d["sources"] and d["sources"][0]["ref"] == 1
        assert d["sources"][0]["filename"].startswith("a_")
        assert d["evidence"] and d["evidence"][0]["ref"] == 1
        sid = d["session_id"]

        # 流式问答 + 多轮（带 session_id）
        r2 = client.post("/api/chat/stream", json={"question": "那裂腹鱼呢？", "session_id": sid, "top_k": 3})
        assert r2.status_code == 200, r2.text
        events = _parse_sse(r2.text)
        names = [e[0] for e in events]
        assert names[0] == "meta" and "delta" in names and names[-1] == "done"
        assert events[0][1]["session_id"] == sid and events[0][1]["evidence"]
        done = events[-1][1]
        assert done["answer"] and done["refused"] is False
        assert len(done["sources"]) == 1
        assert done["message_id"] > 0

        # 会话详情：2 轮共 4 条消息，助手消息带 sources
        detail = client.get(f"/api/session/{sid}").json()
        assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
        assert detail["messages"][1]["sources"][0]["ref"] == 1

        # 拒答：无召回 → 不调用大模型，直接返回固定话术
        before = calls["n"]
        r3 = client.post("/api/chat", json={"question": "澜沧江有什么鱼？", "tag": "不存在的标签"})
        assert r3.status_code == 200, r3.text
        d3 = r3.json()
        assert d3["refused"] is True and d3["sources"] == []
        assert qa.REFUSAL_TEXT in d3["answer"]
        assert calls["n"] == before

        # 会话列表、删除与 404
        lst = client.get("/api/session/list").json()
        assert lst["total"] == 2
        assert client.delete(f"/api/session/{sid}").status_code == 200
        assert client.get(f"/api/session/{sid}").status_code == 404
        assert client.delete("/api/session/999999").status_code == 404

        _purge(client)


def test_chat_requires_api_key(monkeypatch):
    from app.config import settings

    # 关闭离线演示模式：既无密钥又不允许演示时才应 503
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "demo_mode", False)
    with TestClient(app) as client:
        assert client.post("/api/chat", json={"question": "测试"}).status_code == 503
        assert client.post("/api/chat/stream", json={"question": "测试"}).status_code == 503


def test_is_refusal_variants():
    # 固定话术或简短礼貌拒答
    assert qa.is_refusal("现有知识库中未包含相关内容（未检索到相关资料）") is True
    assert qa.is_refusal("很抱歉，现有知识库中未包含相关内容，我无法回答这个问题。") is True
    assert qa.is_refusal("根据现有资料，现有知识库中未包含相关内容。") is True
    # 话术开头 + 资料不足的说明（真实模型评测中出现的常见形式）
    assert qa.is_refusal(
        "现有知识库中未包含相关内容。参考资料仅涉及圆口铜鱼的分布与食性[1]，未给出渔获量数据。"
    ) is True
    # 长回答正文中顺带提到该话术，不应判为拒答
    long_answer = "根据资料，圆口铜鱼分布于金沙江中下游[1]。" * 6 + "需要说明的是，资料不足时系统会回答现有知识库中未包含相关内容。"
    assert qa.is_refusal(long_answer) is False
    assert qa.is_refusal("圆口铜鱼分布于金沙江下游[1]。") is False
