"""首次启动时的演示语料自动导入：知识库为空时把 seed/ 下的文档入库。

只做「空库播种」，不覆盖已有知识库：用户已上传文献（或已导入过演示语料）时直接跳过。
"""
from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..config import ROOT_DIR, settings
from . import indexer
from .parser import SUPPORTED_EXTENSIONS

DEFAULT_SEED_DIR = ROOT_DIR / "seed"
DEMO_TAG = "演示语料"


def seed_files(seed_dir: Path) -> list[Path]:
    """seed 目录下可入库的文件（按文件名排序，跳过 README 说明文件）。"""
    if not seed_dir.is_dir():
        return []
    return [
        p
        for p in sorted(seed_dir.iterdir())
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS and p.stem.lower() != "readme"
    ]


def document_count(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(models.Document)) or 0)


def seed_demo_corpus(
    db: Session,
    seed_dir: str | Path | None = None,
    tag: str = DEMO_TAG,
    only_if_empty: bool = True,
) -> dict:
    """把 seed 目录下的文档复制到 data/uploads 并入库；返回导入结果摘要。"""
    seed = Path(seed_dir) if seed_dir else DEFAULT_SEED_DIR
    result: dict = {
        "seed_dir": str(seed),
        "skipped": False,
        "reason": "",
        "total": 0,
        "imported": 0,
        "failed": [],
    }
    if not seed.is_dir():
        result["reason"] = "seed 目录不存在"
        return result
    if only_if_empty and document_count(db) > 0:
        result["skipped"] = True
        result["reason"] = "知识库已有文献，跳过演示语料导入"
        return result

    files = seed_files(seed)
    result["total"] = len(files)
    upload_dir = settings.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    for src in files:
        dest = upload_dir / src.name
        try:
            if not dest.exists():
                shutil.copy2(src, dest)
            indexer.index_document(db, dest, src.name, tag=tag)
            result["imported"] += 1
        except Exception as exc:  # noqa: BLE001 单个文件失败不影响其余
            result["failed"].append({"filename": src.name, "error": str(exc)})
    return result
