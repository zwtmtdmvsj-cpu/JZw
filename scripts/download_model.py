#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载 bge-small-zh-v1.5 ONNX 模型（约 91MB）到 models/bge-small-zh-v1.5-onnx/。

用法：
    python scripts/download_model.py
    python scripts/download_model.py --mirror https://hf-mirror.com
    python scripts/download_model.py --dir D:/some/dir

默认按 hf-mirror → ModelScope → HuggingFace 顺序自动尝试（带浏览器 User-Agent、断点续传与重试）；
已存在且非空的文件自动跳过。下载完成后校验文件大小，失败会明确提示。
"""
from __future__ import annotations

import argparse
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "models" / "bge-small-zh-v1.5-onnx"

REPO = "Xenova/bge-small-zh-v1.5"
# 文件名 -> 仓库内相对路径
FILES = {
    "tokenizer.json": "tokenizer.json",
    "model.onnx": "onnx/model.onnx",
}
# 最小可接受大小（字节），防止把错误页/半截文件当成功
MIN_BYTES = {
    "tokenizer.json": 100 * 1024,
    "model.onnx": 40 * 1024 * 1024,
}

# 镜像模板：{repo} 与 {path} 会被替换
DEFAULT_MIRRORS = [
    ("hf-mirror", "https://hf-mirror.com/{repo}/resolve/main/{path}"),
    ("modelscope", "https://modelscope.cn/models/{repo}/resolve/master/{path}"),
    ("huggingface", "https://huggingface.co/{repo}/resolve/main/{path}"),
]
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _open(url: str, offset: int = 0, timeout: int = 60):
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if offset > 0:
        headers["Range"] = f"bytes={offset}-"
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout)


def download_once(url: str, dest: Path, retries: int = 3) -> None:
    """支持断点续传的单次下载（失败重试）。"""
    tmp = dest.with_name(dest.name + ".part")
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            offset = tmp.stat().st_size if tmp.exists() else 0
            with _open(url, offset) as resp:
                status = getattr(resp, "status", 200)
                total = int(resp.headers.get("Content-Length") or 0) + (offset if status == 206 else 0)
                mode = "ab" if status == 206 and offset else "wb"
                if mode == "wb":
                    offset = 0
                done = offset
                next_report = 8 * 1024 * 1024
                with open(tmp, mode) as fh:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
                        done += len(chunk)
                        if done >= next_report:
                            pct = f" {done / total * 100:.0f}%" if total else ""
                            print(f"    ... {done / 1048576:.1f} MB{pct}", flush=True)
                            next_report += 8 * 1024 * 1024
            if total and tmp.stat().st_size < total:
                raise IOError(f"下载不完整：{tmp.stat().st_size}/{total} 字节")
            tmp.replace(dest)
            return
        except urllib.error.HTTPError as exc:
            last_err = exc
            # 416：.part 已完整或 Range 越界，删掉重下
            if exc.code == 416 and tmp.exists():
                tmp.unlink(missing_ok=True)
            if exc.code in (401, 403, 404):
                break
        except Exception as exc:  # 网络中断、超时等，保留 .part 以便续传
            last_err = exc
        if attempt < retries:
            time.sleep(1.5 * attempt)
    raise RuntimeError(str(last_err) if last_err else "未知错误")


def main() -> int:
    parser = argparse.ArgumentParser(description="下载本地向量模型 bge-small-zh-v1.5（ONNX）")
    parser.add_argument("--mirror", default="", help="指定单一镜像地址（如 https://hf-mirror.com），默认自动尝试多个镜像")
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help="保存目录")
    args = parser.parse_args()

    target = Path(args.dir)
    target.mkdir(parents=True, exist_ok=True)

    if args.mirror:
        base = args.mirror.rstrip("/")
        mirrors = [("custom", f"{base}/{{repo}}/resolve/main/{{path}}")]
    else:
        mirrors = DEFAULT_MIRRORS

    for name, rel in FILES.items():
        dest = target / name
        if dest.exists() and dest.stat().st_size >= MIN_BYTES[name]:
            print(f"[skip] {dest} 已存在（{dest.stat().st_size / 1048576:.1f} MB）")
            continue
        if dest.exists():
            dest.unlink(missing_ok=True)

        ok = False
        for label, tpl in mirrors:
            url = tpl.format(repo=REPO, path=rel)
            print(f"[download] {label}: {url}", flush=True)
            try:
                download_once(url, dest)
            except Exception as exc:
                print(f"[warn] {label} 下载失败：{exc}", flush=True)
                continue
            if dest.exists() and dest.stat().st_size >= MIN_BYTES[name]:
                print(f"[ok] {dest}（{dest.stat().st_size / 1048576:.1f} MB）", flush=True)
                ok = True
                break
            print(f"[warn] {label} 返回的文件不完整，换下一个镜像重试", flush=True)
            dest.unlink(missing_ok=True)

        if not ok:
            print(
                "[error] 所有镜像均下载失败。请检查网络后重试，或手动从 ModelScope/HuggingFace 下载 "
                f"{REPO} 的 {rel} 保存为 {dest}",
                flush=True,
            )
            return 1

    print(f"[done] 模型已就绪：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
