"""第 6 步测试：检索评测指标（相关性判定 / Hit@K / MRR / nDCG）与 40 题标注文件有效性。"""
import json
import math
from pathlib import Path

from app.services import evaluation as ev
from app.services.chunker import chunk_document
from app.services.parser import parse_file

ROOT = Path(__file__).resolve().parents[2]


def _hit(filename="a.md", text="圆口铜鱼栖息于砾石急流河段", score=1.0):
    return {"filename": filename, "text": text, "score": score}


def test_is_relevant_requires_doc_and_keyword():
    q = {"gold_docs": ["a.md"], "gold_evidence_keywords": ["砾石"]}
    assert ev.is_relevant(_hit("a.md", "底质为砾石"), q["gold_docs"], q["gold_evidence_keywords"]) is True
    assert ev.is_relevant(_hit("b.md", "底质为砾石"), q["gold_docs"], q["gold_evidence_keywords"]) is False
    assert ev.is_relevant(_hit("a.md", "底质为泥沙"), q["gold_docs"], q["gold_evidence_keywords"]) is False
    # 未给关键词时，同文档片段即算相关
    assert ev.is_relevant(_hit("a.md", "任意内容"), ["a.md"], []) is True
    # 拒答题 gold_docs 为空 → 永不相关
    assert ev.is_relevant(_hit("a.md", "任意内容"), [], []) is False


def test_ndcg_at_k_binary_relevance():
    # 相关证据排第 1：nDCG=1
    assert ev.ndcg_at_k([1, 0, 0], 3) == 1.0
    # 相关证据排第 3：DCG=1/log2(4)=0.5，IDCG=1 → 0.5
    assert abs(ev.ndcg_at_k([0, 0, 1], 3) - 0.5) < 1e-9
    # 两条相关证据排在 1、3：DCG=1+0.5=1.5，IDCG=1+1/log2(3)
    expected = (1.0 + 0.5) / (1.0 + 1.0 / math.log2(3))
    assert abs(ev.ndcg_at_k([1, 0, 1], 3) - expected) < 1e-9
    # 截断在 K 之外
    assert ev.ndcg_at_k([0, 0, 0, 1], 3) == 0.0
    # 没有相关证据
    assert ev.ndcg_at_k([0, 0, 0], 3) == 0.0
    assert ev.ndcg_at_k([], 5) == 0.0


def test_evaluate_ranking_metrics():
    q = {"gold_docs": ["a.md"], "gold_evidence_keywords": ["砾石"]}
    hits = [_hit("b.md", "无关"), _hit("c.md", "无关"), _hit("a.md", "底质为砾石"), _hit("a.md", "其他")]
    r = ev.evaluate_ranking(hits, q, ks=(1, 3, 5))
    assert r["first_relevant_rank"] == 3
    assert r["hit@1"] == 0.0 and r["hit@3"] == 1.0 and r["hit@5"] == 1.0
    assert r["mrr"] == round(1 / 3, 4)
    assert r["ndcg@3"] == round(0.5, 4)  # 1 条相关排第 3
    assert r["relevant_count"] == 1

    perfect = ev.evaluate_ranking([_hit("a.md", "有砾石")], q, ks=(1, 3, 5))
    assert perfect["hit@1"] == 1.0 and perfect["mrr"] == 1.0 and perfect["ndcg@5"] == 1.0

    miss = ev.evaluate_ranking([_hit("b.md", "无关")], q, ks=(1, 3, 5))
    assert miss["first_relevant_rank"] is None and miss["mrr"] == 0.0 and miss["hit@5"] == 0.0


def test_aggregate_ranking():
    rows = [{"mrr": 1.0, "hit@1": 1.0, "hit@3": 1.0, "hit@5": 1.0, "ndcg@1": 1.0, "ndcg@3": 1.0, "ndcg@5": 1.0},
            {"mrr": 0.5, "hit@1": 0.0, "hit@3": 1.0, "hit@5": 1.0, "ndcg@1": 0.0, "ndcg@3": 0.5, "ndcg@5": 0.5}]
    agg = ev.aggregate_ranking(rows, ks=(1, 3, 5))
    assert agg["n"] == 2
    assert agg["mrr"] == 0.75 and agg["hit@1"] == 0.5 and agg["hit@3"] == 1.0 and agg["ndcg@3"] == 0.75
    assert ev.aggregate_ranking([]) == {"n": 0}


def test_eval_question_set_is_valid():
    data = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    questions = data["questions"]
    assert len(questions) == 40
    ids = [q["id"] for q in questions]
    assert len(set(ids)) == 40
    assert [q["id"] for q in questions] == [f"Q{i:02d}" for i in range(1, 41)]

    types = {}
    for q in questions:
        types[q["type"]] = types.get(q["type"], 0) + 1
    assert types.get("拒答型") == 8
    assert sum(v for k, v in types.items() if k != "拒答型") == 32

    # 预先把 seed 语料切块，校验每道可答题的 gold_docs 存在、且关键词确实能在该文档某片段中找到
    corpus_dir = ROOT / "seed"
    chunks_by_doc = {}
    for f in sorted(corpus_dir.glob("sample_*.md")):
        chunks_by_doc[f.name] = [c["text"] for c in chunk_document(parse_file(f), 700, 120, f.name)]

    for q in questions:
        if q["type"] == "拒答型" or q.get("expected_refusal"):
            assert q["gold_docs"] == [] and q["gold_evidence_keywords"] == []
            continue
        assert q["gold_docs"], f"{q['id']} 缺少 gold_docs"
        assert q["answer_keywords_any"], f"{q['id']} 缺少 answer_keywords_any"
        matched = False
        for doc in q["gold_docs"]:
            assert doc in chunks_by_doc, f"{q['id']} gold_doc 不存在：{doc}"
            for text in chunks_by_doc[doc]:
                if any(k in text for k in q["gold_evidence_keywords"]):
                    matched = True
        assert matched, f"{q['id']} 的证据关键词未在 gold_docs 的任何片段中出现"
