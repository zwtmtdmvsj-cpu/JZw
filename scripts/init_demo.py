#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 seed/ 下的演示语料导入知识库（默认仅在知识库为空时导入）。

用法：
    python scripts/init_demo.py                 # 知识库为空才导入（一键启动脚本默认调用）
    python scripts/init_demo.py --force         # 无论是否已有文献都追加导入
    python scripts/init_demo.py --seed-dir D:/my_corpus --tag 我的语料
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description="导入 seed/ 演示语料到知识库")
    parser.add_argument("--seed-dir", default=str(ROOT / "seed"), help="语料目录（默认 seed/）")
    parser.add_argument("--tag", default="演示语料", help="写入文献的标签")
    parser.add_argument("--if-empty", action="store_true", help="仅在知识库为空时导入（默认行为）")
    parser.add_argument("--force", action="store_true", help="即使知识库已有文献也追加导入")
    args = parser.parse_args()

    from app.db import SessionLocal, init_db
    from app.services.demo_seed import seed_demo_corpus

    init_db()
    with SessionLocal() as db:
        res = seed_demo_corpus(
            db,
            seed_dir=args.seed_dir,
            tag=args.tag,
            only_if_empty=not args.force,
        )

    if res["skipped"]:
        print(f"[seed] {res['reason']}", flush=True)
        return 0
    if res["total"] == 0:
        print(f"[seed] 未找到可导入语料：{res['seed_dir']}（{res['reason'] or '目录中没有支持的文档'}）", flush=True)
        return 0
    print(f"[seed] 已导入 {res['imported']} / {res['total']} 篇演示语料到知识库（标签：{args.tag}）", flush=True)
    for item in res["failed"]:
        print(f"[seed] 失败：{item['filename']} —— {item['error']}", flush=True)
    if res["imported"] == 0:
        print("[seed] 没有成功导入任何文档，请检查向量模型与目录权限", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
