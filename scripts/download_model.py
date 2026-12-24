#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载 bge-small-zh-v1.5 ONNX 模型（约 91MB）到 models/bge-small-zh-v1.5-onnx/。

用法：python scripts/download_model.py [--mirror https://hf-mirror.com]
默认走 hf-mirror 国内镜像；已存在的文件自动跳过。
"""
import argparse
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "models" / "bge-small-zh-v1.5-onnx"

FILES = {
    "tokenizer.json": "Xenova/bge-small-zh-v1.5/resolve/main/tokenizer.json",
    "model.onnx": "Xenova/bge-small-zh-v1.5/resolve/main/onnx/model.onnx",
}


def download(url: str, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(url, timeout=120) as resp, open(tmp, "wb") as fh:
        shutil.copyfileobj(resp, fh, length=1024 * 1024)
    tmp.replace(dest)


def main() -> int:
    parser = argparse.ArgumentParser(description="下载本地向量模型")
    parser.add_argument("--mirror", default="https://hf-mirror.com", help="模型镜像地址")
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help="保存目录")
    args = parser.parse_args()

    target = Path(args.dir)
    target.mkdir(parents=True, exist_ok=True)

    for name, rel in FILES.items():
        dest = target / name
        if dest.exists() and dest.stat().st_size > 0:
            print(f"[skip] {dest} 已存在（{dest.stat().st_size / 1048576:.1f} MB）")
            continue
        url = f"{args.mirror.rstrip('/')}/{rel}"
        print(f"[download] {url}")
        try:
            download(url, dest)
        except Exception as exc:
            print(f"[error] 下载失败：{exc}")
            return 1
        print(f"[ok] {dest}（{dest.stat().st_size / 1048576:.1f} MB）")

    print(f"[done] 模型已就绪：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
