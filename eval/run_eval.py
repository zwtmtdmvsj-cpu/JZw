#!/usr/bin/env python
"""40 题评测与检索消融脚本（第 6 步）。

用法（在项目根目录执行）：
    .venv\\Scripts\\python eval\\run_eval.py                  # 只跑检索消融（离线，不调用大模型）
    .venv\\Scripts\\python eval\\run_eval.py --with-llm      # 额外跑大模型问答评测（需要可用密钥）

设计要点：
- 使用临时 DATA_DIR 构建独立向量索引，不读写 data/ 下的真实知识库；
- 默认语料为 seed/ 下的自编演示语料；可用 --corpus 指向自己的文献目录（PDF/DOCX/TXT/MD）；
- 检索消融配置：bm25 / vector / hybrid(0.7/0.3) / hybrid(0.5/0.5) / hybrid(0.3/0.7)；
- 8 道拒答题不参与检索指标（检索总会返回 Top-K），只在 --with-llm 时计算拒答准确率。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 必须在导入 app 之前设置：让 config.settings 指向临时目录，避免污染 data/
_TMP_DATA = tempfile.mkdtemp(prefix="jzw_eval_")
os.environ["DATA_DIR"] = _TMP_DATA

from app.config import settings  # noqa: E402
from app.services import bm25, evaluation as ev, extractive, qa, retrieval, vector_store  # noqa: E402
from app.services.chunker import chunk_document  # noqa: E402
from app.services.embedder import get_embedder  # noqa: E402
from app.services.llm import LLMError  # noqa: E402
from app.services.parser import SUPPORTED_EXTENSIONS, ParseError, parse_file  # noqa: E402

KS = (1, 3, 5)
CONFIGS = [
    {"name": "bm25", "mode": "bm25", "vector_weight": None, "bm25_weight": None, "desc": "仅 BM25 关键词检索"},
    {"name": "vector", "mode": "vector", "vector_weight": None, "bm25_weight": None, "desc": "仅向量语义检索"},
    {"name": "hybrid_0.7/0.3", "mode": "hybrid", "vector_weight": 0.7, "bm25_weight": 0.3, "desc": "混合：向量 0.7 / BM25 0.3"},
    {"name": "hybrid_0.5/0.5", "mode": "hybrid", "vector_weight": 0.5, "bm25_weight": 0.5, "desc": "混合：向量 0.5 / BM25 0.5（默认）"},
    {"name": "hybrid_0.3/0.7", "mode": "hybrid", "vector_weight": 0.3, "bm25_weight": 0.7, "desc": "混合：向量 0.3 / BM25 0.7"},
]
CITE_RE = re.compile(r"\[(\d{1,2})\]")


# ----------------------------------------------------------------------------- 索引
def build_index(corpus_dir: Path) -> tuple[list[dict], list[dict]]:
    """把语料目录下的文件解析→分块→向量化→写入临时向量库，返回 (文档列表, 跳过列表)。"""
    corpus_dir = corpus_dir.resolve()
    if not corpus_dir.is_dir():
        raise SystemExit(f"语料目录不存在：{corpus_dir}")
    files = [
        p for p in sorted(corpus_dir.iterdir())
        if p.is_file()
        and p.suffix.lower() in SUPPORTED_EXTENSIONS
        and p.stem.lower() != "readme"  # 语料目录里的说明文件不算知识库内容
    ]
    if not files:
        raise SystemExit(f"语料目录中没有可解析文件（支持 {sorted(SUPPORTED_EXTENSIONS)}）：{corpus_dir}")

    vector_store.reset_collection()
    embedder = get_embedder()
    docs: list[dict] = []
    skipped: list[dict] = []
    doc_id = 0
    for p in files:
        try:
            pages = parse_file(p)
            chunks = chunk_document(pages, settings.chunk_size, settings.chunk_overlap, p.name)
            if not chunks:
                skipped.append({"filename": p.name, "reason": "解析结果为空"})
                continue
            vectors = embedder.embed_documents([c["text"] for c in chunks], batch_size=16)
            doc_id += 1
            vector_store.add_chunks(doc_id, p.name, chunks, vectors, tag="eval")
            docs.append({
                "doc_id": doc_id,
                "filename": p.name,
                "chunks": len(chunks),
                "chars": sum(c["char_count"] for c in chunks),
            })
        except (ParseError, Exception) as exc:  # noqa: BLE001 单文件失败不影响其余语料
            skipped.append({"filename": p.name, "reason": str(exc)})
    return docs, skipped


def load_questions(path: Path, doc_names: set[str]) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = data.get("questions", [])
    errors: list[str] = []
    seen: set[str] = set()
    for q in questions:
        qid = q.get("id", "?")
        if qid in seen:
            errors.append(f"{qid}: 题号重复")
        seen.add(qid)
        if not q.get("question"):
            errors.append(f"{qid}: 缺少 question")
        if q.get("expected_refusal"):
            continue
        for d in q.get("gold_docs", []):
            if d not in doc_names:
                errors.append(f"{qid}: gold_docs 中的文档不在当前语料中：{d}")
        if not q.get("gold_docs"):
            errors.append(f"{qid}: 可答题缺少 gold_docs")
    if errors:
        raise SystemExit("评测题标注校验失败：\n  - " + "\n  - ".join(errors))
    return questions


# ----------------------------------------------------------------------------- 检索消融
def run_retrieval_eval(questions: list[dict], top_k: int) -> dict:
    answerable = [q for q in questions if not q.get("expected_refusal")]
    per_config: dict[str, dict] = {}
    for cfg in CONFIGS:
        rows: list[dict] = []
        for q in answerable:
            kwargs: dict = {"top_k": top_k, "mode": cfg["mode"]}
            if cfg["vector_weight"] is not None:
                kwargs["vector_weight"] = cfg["vector_weight"]
                kwargs["bm25_weight"] = cfg["bm25_weight"]
            hits = retrieval.search(q["question"], **kwargs)
            res = ev.evaluate_ranking(hits, q, ks=KS)
            top1 = hits[0] if hits else None
            rows.append({
                "id": q["id"],
                "question": q["question"],
                "type": q["type"],
                "first_relevant_rank": res["first_relevant_rank"],
                "relevant_count": res["relevant_count"],
                "hit@1": res["hit@1"],
                "hit@3": res["hit@3"],
                "hit@5": res["hit@5"],
                "mrr": res["mrr"],
                "ndcg@1": res["ndcg@1"],
                "ndcg@3": res["ndcg@3"],
                "ndcg@5": res["ndcg@5"],
                "top1_filename": top1["filename"] if top1 else None,
                "top1_chunk_index": top1.get("chunk_index") if top1 else None,
                "top1_score": top1.get("score") if top1 else None,
                "top_hits": [
                    {
                        "rank": i + 1,
                        "filename": h["filename"],
                        "chunk_index": h.get("chunk_index"),
                        "score": h.get("score"),
                        "relevant": bool(ev.is_relevant(h, q.get("gold_docs"), q.get("gold_evidence_keywords"))),
                    }
                    for i, h in enumerate(hits)
                ],
            })
        by_type: dict[str, dict] = {}
        for qtype in sorted({r["type"] for r in rows}):
            by_type[qtype] = ev.aggregate_ranking([r for r in rows if r["type"] == qtype], ks=KS)
        per_config[cfg["name"]] = {
            "config": cfg,
            "aggregate": ev.aggregate_ranking(rows, ks=KS),
            "by_type": by_type,
            "rows": rows,
        }
    return per_config


# ----------------------------------------------------------------------------- 问答评测（离线基线 / 大模型）
def _qa_row(q: dict, answer: str, refused: bool, hits: list[dict]) -> dict:
    markers = [int(m) for m in CITE_RE.findall(answer)]
    sources = qa.extract_sources(answer, hits)
    valid_refs = {s["ref"] for s in sources}
    expected_refusal = bool(q.get("expected_refusal"))
    keywords = q.get("answer_keywords_any") or []
    return {
        "id": q["id"],
        "type": q["type"],
        "expected_refusal": expected_refusal,
        "refused": refused,
        "refusal_correct": refused == expected_refusal,
        "answer_keywords_hit": any(k in answer for k in keywords) if keywords else None,
        "sources_count": len(sources),
        "cite_markers": len(markers),
        "invalid_cite_refs": sorted({m for m in markers if m not in valid_refs}),
        "evidence_hit@5": bool(
            any(ev.is_relevant(h, q.get("gold_docs"), q.get("gold_evidence_keywords")) for h in hits[:5])
        ),
        "answer_preview": answer[:180],
    }


def _qa_metrics(rows: list[dict]) -> dict:
    answerable_rows = [r for r in rows if not r["expected_refusal"]]
    refusal_rows = [r for r in rows if r["expected_refusal"]]
    total_markers = sum(r["cite_markers"] for r in rows)
    bad_markers = sum(len(r["invalid_cite_refs"]) for r in rows)

    def rate(items: list[dict], key: str) -> float:
        return round(sum(1 for r in items if r[key]) / len(items), 4) if items else 0.0

    return {
        "answerable_n": len(answerable_rows),
        "refusal_n": len(refusal_rows),
        "answer_keyword_rate": rate(answerable_rows, "answer_keywords_hit"),
        "answered_with_citation_rate": round(
            sum(1 for r in answerable_rows if r["sources_count"] > 0) / len(answerable_rows), 4
        ) if answerable_rows else 0.0,
        "false_refusal_rate": rate(answerable_rows, "refused"),
        "refusal_accuracy": rate(refusal_rows, "refusal_correct"),
        "citation_marker_total": total_markers,
        "citation_marker_invalid": bad_markers,
        "citation_valid_rate": round(1 - bad_markers / total_markers, 4) if total_markers else 0.0,
    }


def run_extractive_eval(questions: list[dict], top_k: int) -> dict:
    """离线抽取式基线（零密钥演示模式）：固定 hybrid(0.5/0.5) 检索 + extractive.compose。"""
    rows: list[dict] = []
    for q in questions:
        hits = retrieval.search(q["question"], top_k=top_k, mode="hybrid", vector_weight=0.5, bm25_weight=0.5)
        result = extractive.compose(q["question"], hits)
        rows.append(_qa_row(q, result["answer"], result["refused"], hits))
    return {"status": "ok", "min_sim": settings.demo_min_sim, "metrics": _qa_metrics(rows), "rows": rows}


def run_llm_eval(questions: list[dict], top_k: int) -> dict:
    """基于固定 hybrid(0.5/0.5) 检索结果调用大模型，评估答案关键词命中、引用与拒答。"""
    out: dict = {"status": "skipped", "reason": "", "metrics": None, "rows": []}
    if not settings.llm_api_key:
        out["reason"] = "未配置 LLM_API_KEY"
        return out

    rows: list[dict] = []
    for q in questions:
        question = q["question"]
        hits = retrieval.search(question, top_k=top_k, mode="hybrid", vector_weight=0.5, bm25_weight=0.5)
        if not hits:
            answer = qa.REFUSAL_TEXT + "（未检索到相关资料）"
            refused = True
        else:
            try:
                answer = qa.complete(qa.build_messages(question, hits, []))
            except LLMError as exc:
                out["status"] = "unavailable"
                out["reason"] = str(exc)
                out["rows"] = rows
                return out
            refused = qa.is_refusal(answer)
        rows.append(_qa_row(q, answer, refused, hits))

    out["status"] = "ok"
    out["rows"] = rows
    out["metrics"] = _qa_metrics(rows)
    return out


# ----------------------------------------------------------------------------- 报告
def fmt(x: float) -> str:
    return f"{x:.4f}"


def _display_path(p: Path) -> str:
    """项目内的路径显示为相对路径，便于仓库迁移与复现。"""
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def render_markdown(meta: dict, corpus_docs: list[dict], skipped: list[dict],
                    questions: list[dict], per_config: dict, extractive_eval: dict, llm_eval: dict) -> str:
    answerable = [q for q in questions if not q.get("expected_refusal")]
    refusal = [q for q in questions if q.get("expected_refusal")]
    type_counts: dict[str, int] = {}
    for q in answerable:
        type_counts[q["type"]] = type_counts.get(q["type"], 0) + 1
    chunk_total = sum(d["chunks"] for d in corpus_docs)

    lines: list[str] = []
    lines.append("# 检索消融与问答评测报告（40 题评测集）")
    lines.append("")
    lines.append("> 本报告由 `eval/run_eval.py` 自动生成，可一键复现（见文末命令）。")
    lines.append("> **语料说明**：默认使用 `seed/` 下自编演示语料（非真实文献），仅用于验证评测流程与系统相对表现；接入真实论文后请重新标注 `eval/questions.json` 并重跑。")
    lines.append("")
    lines.append("## 1. 评测设置")
    lines.append("")
    lines.append(f"- 语料：`{meta['corpus']}`，共 **{len(corpus_docs)} 篇文档 / {chunk_total} 个可检索片段**（分块 chunk_size={meta['chunk_size']}，overlap={meta['chunk_overlap']}）")
    if skipped:
        lines.append(f"- 因解析失败被跳过的文件：{', '.join(s['filename'] + '（' + s['reason'] + '）' for s in skipped)}")
    lines.append(f"- 评测集：`{meta['questions']}`，共 **{len(questions)} 题** = {len(answerable)} 道可答题（{'、'.join(f'{k} {v} 题' for k, v in type_counts.items())}） + {len(refusal)} 道拒答题（不参与检索指标，问答表现见第 6、7 节）")
    lines.append(f"- 检索参数：top_k = {meta['top_k']}；指标：Hit@1/3/5、MRR、nDCG@1/3/5（二值相关性）")
    lines.append("- 消融配置：" + "；".join(f"`{c['name']}`（{c['desc']}）" for c in CONFIGS))
    lines.append("")

    lines.append("## 2. 检索消融结果（32 道可答题，宏平均）")
    lines.append("")
    lines.append("| 配置 | Hit@1 | Hit@3 | Hit@5 | MRR | nDCG@3 | nDCG@5 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for c in CONFIGS:
        agg = per_config[c["name"]]["aggregate"]
        lines.append(
            f"| {c['desc']} | {fmt(agg['hit@1'])} | {fmt(agg['hit@3'])} | {fmt(agg['hit@5'])} | "
            f"{fmt(agg['mrr'])} | {fmt(agg['ndcg@3'])} | {fmt(agg['ndcg@5'])} |"
        )
    lines.append("")

    lines.append("## 3. 分题型结果（Hit@5 / MRR）")
    lines.append("")
    lines.append("| 配置 | 事实型 Hit@5 | 事实型 MRR | 方法型 Hit@5 | 方法型 MRR |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for c in CONFIGS:
        bt = per_config[c["name"]]["by_type"]
        f = bt.get("事实型", {})
        m = bt.get("方法型", {})
        lines.append(
            f"| {c['name']} | {fmt(f.get('hit@5', 0.0))} | {fmt(f.get('mrr', 0.0))} | "
            f"{fmt(m.get('hit@5', 0.0))} | {fmt(m.get('mrr', 0.0))} |"
        )
    lines.append("")

    # 关键对比：默认混合 vs 单一方式
    default = per_config["hybrid_0.5/0.5"]["aggregate"]
    vec = per_config["vector"]["aggregate"]
    bm = per_config["bm25"]["aggregate"]
    lines.append("## 4. 混合检索相对单一方式的差异（默认 0.5/0.5）")
    lines.append("")
    lines.append("| 对比 | Hit@1 差值 | Hit@5 差值 | MRR 差值 | nDCG@5 差值 |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for label, base in [("混合 − 纯向量", vec), ("混合 − 纯 BM25", bm)]:
        lines.append(
            f"| {label} | {default['hit@1'] - base['hit@1']:+.4f} | {default['hit@5'] - base['hit@5']:+.4f} | "
            f"{default['mrr'] - base['mrr']:+.4f} | {default['ndcg@5'] - base['ndcg@5']:+.4f} |"
        )
    lines.append("")
    lines.append("差值为正表示默认混合检索更优，为负表示单一方式更优，0 表示持平。8 道拒答题未计入本表。")
    lines.append("")

    lines.append("## 5. 错误分析：默认混合检索未把相关证据排在第 1 位的题目")
    lines.append("")
    rows = per_config["hybrid_0.5/0.5"]["rows"]
    imperfect = [r for r in rows if r["first_relevant_rank"] != 1]
    if not imperfect:
        lines.append("无：32 道可答题的首条命中片段均为金标准证据。")
    else:
        lines.append("| 题号 | 问题 | 首个相关证据排名 | 首位命中片段 | 说明 |")
        lines.append("| --- | --- | ---: | --- | --- |")
        for r in imperfect:
            rank = r["first_relevant_rank"]
            top1 = f"{r['top1_filename']} #{r['top1_chunk_index']}" if r["top1_filename"] else "—"
            if rank is None:
                note = "Top-5 内未召回金标准证据"
            else:
                note = f"相关证据排第 {rank} 位（仍计入 Hit@3/5 与 MRR 折损）"
            lines.append(f"| {r['id']} | {r['question']} | {rank if rank else '未命中'} | {top1} | {note} |")
    lines.append("")

    lines.append("## 6. 离线抽取式基线（零密钥演示模式，无需大模型）")
    lines.append("")
    em = extractive_eval["metrics"]
    lines.append(f"- 方式：固定默认混合检索（Top-{meta['top_k']}）→ 按句子向量相似度阈值 `DEMO_MIN_SIM={extractive_eval['min_sim']}` 从命中片段抽取 1–{extractive.MAX_SENTENCES} 句原文并标注 `[n]`，不做归纳、不调用大模型")
    lines.append("")
    lines.append("| 指标 | 数值 | 定义 |")
    lines.append("| --- | ---: | --- |")
    lines.append(f"| 答案关键词命中率 | {em['answer_keyword_rate']:.4f} | 可答题中，抽取结果包含任一预期答案关键词的比例 |")
    lines.append(f"| 带引用回答比例 | {em['answered_with_citation_rate']:.4f} | 可答题中，至少解析到 1 条来源的比例 |")
    lines.append(f"| 可答题误拒答率 | {em['false_refusal_rate']:.4f} | 可答题中，被判定为拒答的比例 |")
    lines.append(f"| 拒答准确率 | {em['refusal_accuracy']:.4f} | 拒答题中，被判定为拒答的比例（{em['refusal_n']} 题） |")
    lines.append(f"| 引用编号有效率 | {em['citation_valid_rate']:.4f} | 回答中 `[n]` 编号可在命中片段中解析到的比例（共 {em['citation_marker_total']} 个，无效 {em['citation_marker_invalid']} 个） |")
    lines.append("")
    off_miss_refusal = [r["id"] for r in extractive_eval["rows"] if r["expected_refusal"] and not r["refused"]]
    off_false = [r["id"] for r in extractive_eval["rows"] if (not r["expected_refusal"]) and (r["refused"] or not r["answer_keywords_hit"])]
    if off_miss_refusal:
        lines.append(f"- 局限：离线模式只按「句子与问题的语义相似度」判断是否有据可答。对同主题但缺少具体数据的拒答题（{'、'.join(off_miss_refusal)}），检索片段本身很相近，会抽取出相关句子而不是拒答；这类无据拒答需由大模型判断（见第 7 节）。完全无关的域外问题（句子相似度低于阈值）与检索为空时，离线模式仍能正确拒答。")
    if off_false:
        lines.append(f"- 可答题中未达预期（误拒答或关键词未命中）：{'、'.join(off_false)}。")
    if off_miss_refusal or off_false:
        lines.append("")
    lines.append("")

    lines.append("## 7. 大模型问答评测（答案关键词 / 引用 / 拒答）")
    lines.append("")
    if llm_eval["status"] == "ok":
        m = llm_eval["metrics"]
        lines.append(f"- 大模型：`{settings.llm_model}`（OpenAI 兼容接口）；拒答判定：回答以固定话术开头（允许“抱歉，”等简短礼貌语，以及话术后的资料不足说明）")
        lines.append("")
        lines.append("| 指标 | 数值 | 定义 |")
        lines.append("| --- | ---: | --- |")
        lines.append(f"| 答案关键词命中率 | {m['answer_keyword_rate']:.4f} | 可答题中，回答包含任一预期答案关键词的比例 |")
        lines.append(f"| 带引用回答比例 | {m['answered_with_citation_rate']:.4f} | 可答题中，至少解析到 1 条来源的比例 |")
        lines.append(f"| 可答题误拒答率 | {m['false_refusal_rate']:.4f} | 可答题中，被判定为拒答的比例 |")
        lines.append(f"| 拒答准确率 | {m['refusal_accuracy']:.4f} | 拒答题中，明确拒答的比例（{m['refusal_n']} 题） |")
        lines.append(f"| 引用编号有效率 | {m['citation_valid_rate']:.4f} | 回答中 `[n]` 编号可在证据卡中解析到的比例（共 {m['citation_marker_total']} 个，无效 {m['citation_marker_invalid']} 个） |")
        lines.append("")
        bad = [r for r in llm_eval["rows"] if (r["expected_refusal"] and not r["refused"]) or (not r["expected_refusal"] and (r["refused"] or not r["answer_keywords_hit"]))]
        if bad:
            lines.append("未达预期题目：")
            lines.append("")
            lines.append("| 题号 | 题型 | 是否拒答 | 答案关键词命中 | 预期 | 回答预览 |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for r in bad:
                lines.append(
                    f"| {r['id']} | {r['type']} | {'是' if r['refused'] else '否'} | "
                    f"{'—' if r['answer_keywords_hit'] is None else ('是' if r['answer_keywords_hit'] else '否')} | "
                    f"{'拒答' if r['expected_refusal'] else '作答'} | {r['answer_preview'].replace('|', '｜').replace(chr(10), ' ')} |"
                )
            lines.append("")
    else:
        reasons = {
            "skipped": "本次运行未加 `--with-llm`。",
            "unavailable": f"大模型接口不可用：{llm_eval.get('reason', '')}",
        }
        lines.append(f"**未运行**：{reasons.get(llm_eval['status'], llm_eval.get('reason', ''))}")
        lines.append("")
        lines.append("拒答题（8 题）需要真实大模型依据检索证据判断能否回答，因此当前仅完成检索侧消融；待大模型密钥可用后执行：")
        lines.append("")
        lines.append("```powershell")
        lines.append(".venv\\Scripts\\python eval\\run_eval.py --with-llm")
        lines.append("```")
    lines.append("")

    lines.append("## 8. 小结与局限")
    lines.append("")
    best_mrr = max(per_config[c["name"]]["aggregate"]["mrr"] for c in CONFIGS)
    best_names = [c["name"] for c in CONFIGS if per_config[c["name"]]["aggregate"]["mrr"] == best_mrr]
    best = per_config[best_names[0]]["aggregate"]
    tie_text = "、".join(f"`{n}`" for n in best_names)
    lines.append(f"- 检索消融：MRR 最高的配置为 {tie_text}（Hit@1={fmt(best['hit@1'])}，Hit@5={fmt(best['hit@5'])}，MRR={fmt(best['mrr'])}，nDCG@5={fmt(best['ndcg@5'])}）。")
    lines.append(f"- 默认混合检索 `hybrid_0.5/0.5`：Hit@1={fmt(default['hit@1'])}，Hit@5={fmt(default['hit@5'])}，MRR={fmt(default['mrr'])}。")
    lines.append(f"- 离线抽取式基线（零密钥）：答案关键词命中率={em['answer_keyword_rate']:.4f}、带引用比例={em['answered_with_citation_rate']:.4f}、误拒答率={em['false_refusal_rate']:.4f}、拒答准确率={em['refusal_accuracy']:.4f}；能用于无密钥演示，但不做归纳、对同主题缺数据问题拒答不可靠，演示与正式使用优先配置大模型。")
    if llm_eval["status"] == "ok":
        lm = llm_eval["metrics"]
        lines.append(f"- 大模型问答（`{settings.llm_model}`）：答案关键词命中率={lm['answer_keyword_rate']:.4f}、带引用比例={lm['answered_with_citation_rate']:.4f}、误拒答率={lm['false_refusal_rate']:.4f}、拒答准确率={lm['refusal_accuracy']:.4f}、引用编号有效率={lm['citation_valid_rate']:.4f}。")
    lines.append("- 语料为 12 篇自编演示稿（24 个片段），规模小、问题与标注均由构建者完成，指标只用于验证系统链路与相对差异，不代表在真实文献库上的绝对效果；接入真实论文后需扩充题目并重新标注后重跑。")
    lines.append("")
    lines.append("## 9. 复现命令")
    lines.append("")
    lines.append("```powershell")
    lines.append("# 仅检索消融（离线，不调用大模型，不读写 data/ 真实知识库）")
    lines.append(".venv\\Scripts\\python eval\\run_eval.py")
    lines.append("# 追加真实大模型问答评测（需要 .env 中 LLM_API_KEY 可用）")
    lines.append(".venv\\Scripts\\python eval\\run_eval.py --with-llm")
    lines.append("# 更换语料目录")
    lines.append(".venv\\Scripts\\python eval\\run_eval.py --corpus D:\\path\\to\\你的文献目录")
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- 主流程
def main() -> int:
    parser = argparse.ArgumentParser(description="40 题评测与检索消融")
    parser.add_argument("--corpus", default=str(ROOT / "seed"), help="语料目录（默认 seed/）")
    parser.add_argument("--questions", default=str(ROOT / "eval" / "questions.json"), help="评测题 JSON")
    parser.add_argument("--out", default=str(ROOT / "eval" / "results"), help="结果输出目录")
    parser.add_argument("--top-k", type=int, default=5, help="检索返回片段数（默认 5）")
    parser.add_argument("--with-llm", action="store_true", help="同时运行大模型问答评测")
    args = parser.parse_args()

    corpus_dir = Path(args.corpus).resolve()
    questions_path = Path(args.questions).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] 构建临时索引：{corpus_dir}")
    docs, skipped = build_index(corpus_dir)
    print(f"      文档 {len(docs)} 篇，片段 {sum(d['chunks'] for d in docs)} 个" + (f"，跳过 {len(skipped)} 个" if skipped else ""))

    questions = load_questions(questions_path, {d["filename"] for d in docs})
    answerable_n = sum(1 for q in questions if not q.get("expected_refusal"))
    print(f"[2/4] 加载评测题：{len(questions)} 题（可答 {answerable_n}，拒答 {len(questions) - answerable_n}）")

    print("[3/5] 检索消融：" + "、".join(c["name"] for c in CONFIGS))
    per_config = run_retrieval_eval(questions, args.top_k)
    for c in CONFIGS:
        agg = per_config[c["name"]]["aggregate"]
        print(f"      {c['name']:<16} Hit@1={agg['hit@1']:.4f} Hit@3={agg['hit@3']:.4f} Hit@5={agg['hit@5']:.4f} MRR={agg['mrr']:.4f} nDCG@5={agg['ndcg@5']:.4f}")

    print("[4/5] 离线抽取式基线评测（零密钥演示模式）…")
    extractive_eval = run_extractive_eval(questions, args.top_k)
    xe = extractive_eval["metrics"]
    print(f"      答案关键词命中率={xe['answer_keyword_rate']:.4f} 带引用比例={xe['answered_with_citation_rate']:.4f} "
          f"误拒答率={xe['false_refusal_rate']:.4f} 拒答准确率={xe['refusal_accuracy']:.4f}")

    if args.with_llm:
        print("[5/5] 大模型问答评测：调用真实接口…")
        llm_eval = run_llm_eval(questions, args.top_k)
        if llm_eval["status"] == "ok":
            m = llm_eval["metrics"]
            print(f"      答案关键词命中率={m['answer_keyword_rate']:.4f} 带引用比例={m['answered_with_citation_rate']:.4f} "
                  f"误拒答率={m['false_refusal_rate']:.4f} 拒答准确率={m['refusal_accuracy']:.4f}")
        else:
            print(f"      未完成（{llm_eval['status']}）：{llm_eval.get('reason', '')}")
    else:
        print("[5/5] 跳过 大模型问答评测（未指定 --with-llm）")
        llm_eval = {"status": "skipped", "reason": "未指定 --with-llm", "metrics": None, "rows": []}

    meta = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "corpus": _display_path(corpus_dir),
        "questions": _display_path(questions_path),
        "top_k": args.top_k,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "embed_model": settings.embed_model_dir,
        "corpus_docs": docs,
        "skipped_files": skipped,
        "question_counts": {
            "total": len(questions),
            "answerable": answerable_n,
            "refusal": len(questions) - answerable_n,
        },
    }

    details = {"meta": meta, "configs": {c["name"]: {"config": c, "aggregate": per_config[c["name"]]["aggregate"],
                                                       "by_type": per_config[c["name"]]["by_type"],
                                                       "rows": per_config[c["name"]]["rows"]} for c in CONFIGS}}
    summary = {
        "meta": meta,
        "retrieval": {c["name"]: {"aggregate": per_config[c["name"]]["aggregate"],
                                   "by_type": per_config[c["name"]]["by_type"]} for c in CONFIGS},
        "extractive_eval": {k: v for k, v in extractive_eval.items() if k != "rows"},
        "llm_eval": {k: v for k, v in llm_eval.items() if k != "rows"},
    }

    (out_dir / "retrieval_details.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "extractive_details.json").write_text(
        json.dumps(extractive_eval["rows"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if llm_eval.get("rows"):
        (out_dir / "llm_details.json").write_text(json.dumps(llm_eval["rows"], ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_markdown(meta, docs, skipped, questions, per_config, extractive_eval, llm_eval)
    (out_dir / "retrieval_summary.md").write_text(md, encoding="utf-8")
    print(f"完成：结果已写入 {out_dir}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        shutil.rmtree(_TMP_DATA, ignore_errors=True)
