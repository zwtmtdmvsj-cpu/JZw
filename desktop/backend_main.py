#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""桌面版内置后端入口（由 Electron 壳启动，也用于 PyInstaller 打包）。

职责：确定数据目录 / 模型 / 前端 / 语料路径 → 首次空库自动导入 seed 语料 → 启动 uvicorn。
所有路径可由环境变量覆盖（Electron 主进程会传入）：
    DATA_DIR              可写数据目录（SQLite、向量库、uploads、logs）
    EMBED_MODEL_DIR       本地向量模型目录
    JZW_FRONTEND_DIST     前端构建产物目录
    JZW_SEED_DIR          演示语料目录
    JZW_PORT / --port     监听端口（仅 127.0.0.1）
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path


def project_root() -> Path:
    """开发模式（未冻结）下为仓库根目录；冻结后返回 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _prepare_env() -> tuple[Path, Path]:
    """必须在导入后端配置之前设置环境变量（config 在导入时读取 DATA_DIR / 模型路径）。"""
    root = project_root()
    if not getattr(sys, "frozen", False):
        backend_dir = root / "backend"
        if str(backend_dir.resolve()) not in sys.path:
            sys.path.insert(0, str(backend_dir.resolve()))
    data_dir = Path(os.environ.get("DATA_DIR") or (root / "data"))
    os.environ["DATA_DIR"] = str(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    return root, data_dir


ROOT, DATA_DIR = _prepare_env()

# 顶层导入（PyInstaller 静态分析会把整个 app 包收进可执行文件）
from app import db as APP_DB  # noqa: E402
from app import main as APP_MAIN  # noqa: E402
from app.services import demo_seed as DEMO_SEED  # noqa: E402


def setup_logging() -> None:
    """统一 UTF-8 输出到 stdout（由 Electron 主进程收集写入 data/logs/backend.log，避免重复/乱码）。"""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass
    handlers = [logging.StreamHandler(sys.stdout)] if sys.stdout is not None else []
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", handlers=handlers, force=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="金沙江鱼类知识库桌面版后端")
    parser.add_argument("--port", type=int, default=int(os.environ.get("JZW_PORT", "8000")))
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    setup_logging()
    log = logging.getLogger("jzw_backend")
    log.info(
        "后端入口启动：frozen=%s root=%s data=%s port=%s frontend=%s model=%s",
        getattr(sys, "frozen", False),
        ROOT,
        DATA_DIR,
        args.port,
        os.environ.get("JZW_FRONTEND_DIST", "(默认)"),
        os.environ.get("EMBED_MODEL_DIR", "(默认)"),
    )

    APP_DB.init_db()

    seed_dir = Path(os.environ.get("JZW_SEED_DIR") or (ROOT / "seed"))
    try:
        with APP_DB.SessionLocal() as db:
            res = DEMO_SEED.seed_demo_corpus(db, seed_dir=seed_dir, tag="演示语料")
        if res["skipped"]:
            log.info("知识库已有文献，跳过演示语料导入")
        else:
            log.info("演示语料导入：%s / %s 篇（%s）", res["imported"], res["total"], seed_dir)
            for item in res["failed"]:
                log.warning("演示语料导入失败：%s —— %s", item["filename"], item["error"])
    except Exception:  # noqa: BLE001 导入失败不阻塞后端启动
        log.exception("演示语料导入异常（忽略，继续启动）")

    import uvicorn

    log.info("开始监听 http://%s:%s/", args.host, args.port)
    uvicorn.run(APP_MAIN.app, host=args.host, port=args.port, log_level="warning", access_log=False, log_config=None)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
