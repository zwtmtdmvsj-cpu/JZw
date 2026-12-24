#!/usr/bin/env python3
"""把项目打成可提交的压缩包 JZw-submit.zip。

包含：源码、README/文档、评测集与报告、演示语料、启动脚本、前端构建产物（frontend/dist）。
排除：.git、.venv、node_modules、data（运行时数据库/上传文件/向量库）、models（模型文件，首次启动自动下载）、
      .env（密钥）、缓存与临时文件。

用法：
    python scripts/package.py                # 输出到项目根目录 JZw-submit.zip
    python scripts/package.py --out D:/x.zip
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 任意层级出现即整目录排除
EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "data",
    "models",
    "logs",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".vite",
    ".idea",
    ".vscode",
    "vector_db",
    "uploads",
    ".workbuddy",
    "build",  # desktop/build（PyInstaller 中间产物）
    "release",  # desktop/release（桌面版便携文件夹，体积约 780 MB，单独分发）
}

# 文件名精确匹配排除
EXCLUDE_FILES = {".env", ".env.local", ".DS_Store", "Thumbs.db", "JZw-submit.zip"}

# 后缀排除
EXCLUDE_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".log",
    ".zip",
    ".tmp",
    ".swp",
}


def is_excluded(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDE_DIRS for part in rel.parts[:-1]):
        return True
    name = path.name
    if name in EXCLUDE_FILES or name.startswith(".env.") and name not in {".env.example"}:
        return True
    if name.startswith(".tmp_"):
        return True
    if path.suffix.lower() in EXCLUDE_SUFFIXES:
        return True
    return False


def collect_files() -> list[Path]:
    files: list[Path] = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        if is_excluded(p):
            continue
        # 保留 models/.gitkeep（占位目录说明），其余模型文件已在目录级排除
        if p.relative_to(ROOT).parts[0] == "models":
            continue
        files.append(p)
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description="打包提交用的 JZw-submit.zip")
    ap.add_argument("--out", default=str(ROOT / "JZw-submit.zip"), help="输出 zip 路径")
    args = ap.parse_args()
    out = Path(args.out).resolve()

    files = collect_files()
    required = [
        ROOT / "README.md",
        ROOT / "scripts" / "start.py",
        ROOT / "scripts" / "start.bat",
        ROOT / "scripts" / "start.sh",
        ROOT / "frontend" / "dist" / "index.html",
        ROOT / "seed",
        ROOT / "eval" / "questions.json",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.exists()]
    if missing:
        print("[package] 警告：缺少关键文件/目录：" + "、".join(missing))
        print("[package] 若缺少 frontend/dist，请先在 frontend 目录执行 npm run build")

    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in files:
            zf.write(p, arcname=str(Path("JZw") / p.relative_to(ROOT)).replace("\\", "/"))

    # 顶层组成统计
    top: dict[str, int] = {}
    for p in files:
        key = p.relative_to(ROOT).parts[0]
        top[key] = top.get(key, 0) + 1
    size_mb = out.stat().st_size / 1024 / 1024

    print(f"[package] 已生成：{out}")
    print(f"[package] 文件数：{len(files)}，压缩包大小：{size_mb:.2f} MB")
    print("[package] 顶层组成：" + "，".join(f"{k}({v})" for k, v in sorted(top.items())))
    print("[package] 已排除：.git / .venv / node_modules / data / models / .env / 缓存文件")
    print("[package] 提交包解压后：Windows 双击 scripts\\start.bat（或运行 .venv 创建后的 python scripts/start.py）即可启动。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
