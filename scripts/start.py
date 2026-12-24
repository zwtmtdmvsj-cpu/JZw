#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键启动：环境自检 → 按需准备依赖 / 向量模型 / 前端 → 启动 FastAPI（同时托管前端）→ 打开浏览器。

用法（任意目录均可）：
    scripts\\start.bat                # Windows 双击或命令行
    .venv\\Scripts\\python scripts\\start.py
    python3 scripts/start.py --no-browser --port 8000

常用参数：
    --port 8000           后端端口（默认 8000）
    --host 127.0.0.1      监听地址
    --no-browser          不自动打开浏览器
    --no-install          缺少依赖 / 虚拟环境时只提示、不自动安装
    --rebuild-frontend    强制重新构建前端（npm run build）
    --no-model-download   缺少向量模型时不自动下载
    --no-seed             首次启动不自动导入 seed/ 演示语料
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV_DIR = ROOT / ".venv"
IS_WIN = os.name == "nt"
PIP_MIRROR = "https://mirrors.aliyun.com/pypi/simple/"
NPM_MIRROR = "https://registry.npmmirror.com"
MODEL_DIR = ROOT / "models" / "bge-small-zh-v1.5-onnx"
FRONTEND = ROOT / "frontend"
DIST_INDEX = FRONTEND / "dist" / "index.html"
REQUIRED_IMPORTS = "import fastapi, uvicorn, chromadb, onnxruntime, tokenizers, pymupdf, sqlalchemy, pydantic_settings, httpx, docx"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def log(msg: str) -> None:
    print(f"[start] {msg}", flush=True)


def die(msg: str) -> None:
    print(f"[start] 错误：{msg}", flush=True)
    raise SystemExit(1)


def venv_python() -> Path:
    return VENV_DIR / ("Scripts/python.exe" if IS_WIN else "bin/python")


def ensure_venv(no_install: bool) -> Path:
    py = venv_python()
    if py.exists():
        return py
    if no_install:
        die("未找到虚拟环境 .venv，且已指定 --no-install。请先执行：python -m venv .venv && .venv\\Scripts\\pip install -r backend\\requirements.txt")
    log("未找到 .venv，正在创建虚拟环境 ...")
    r = subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)])
    if r.returncode != 0 or not py.exists():
        die("创建虚拟环境失败，请确认已安装 Python 3.12+ 并可使用 python -m venv")
    return py


def ensure_deps(py: Path, no_install: bool) -> None:
    r = subprocess.run([str(py), "-c", REQUIRED_IMPORTS], capture_output=True, text=True)
    if r.returncode == 0:
        return
    if no_install:
        die("后端依赖不完整，且已指定 --no-install。请执行：.venv\\Scripts\\pip install -r backend\\requirements.txt")
    log("后端依赖不完整，正在安装（首次约 1-2 分钟，使用阿里云镜像）...")
    r = subprocess.run([
        str(py), "-m", "pip", "install", "-r", str(ROOT / "backend" / "requirements.txt"),
        "-i", PIP_MIRROR, "--trusted-host", "mirrors.aliyun.com", "--disable-pip-version-check",
    ])
    if r.returncode != 0:
        die("后端依赖安装失败，请检查网络后重试（也可参考 README 手动安装）")


def ensure_model(py: Path, allow_download: bool) -> None:
    if (MODEL_DIR / "model.onnx").exists() and (MODEL_DIR / "tokenizer.json").exists():
        return
    if not allow_download:
        die("缺少本地向量模型 models/bge-small-zh-v1.5-onnx（可执行 python scripts/download_model.py 下载）")
    log("未找到本地向量模型（约 91MB），开始从 hf-mirror 下载 ...")
    r = subprocess.run([str(py), str(ROOT / "scripts" / "download_model.py")])
    if r.returncode != 0 or not (MODEL_DIR / "model.onnx").exists():
        die("向量模型下载失败，请检查网络后重试，或参考 README 手动下载")


def _run_npm(npm: str, args: list[str]) -> None:
    cmd = [npm] + args
    r = subprocess.run(cmd, cwd=str(FRONTEND), shell=IS_WIN)
    if r.returncode != 0:
        die(f"前端命令失败：npm {' '.join(args)}")


def ensure_frontend(rebuild: bool) -> None:
    if DIST_INDEX.exists() and not rebuild:
        log("使用已构建的前端（frontend/dist）")
        return
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        die("未找到已构建的前端，且系统未安装 Node.js/npm。请安装 Node.js 20+ 后重试，或先在 frontend 目录执行 npm install && npm run build")
    log("开始构建前端（首次需 npm install，可能需要几分钟）...")
    if not (FRONTEND / "node_modules").exists():
        _run_npm(npm, ["install", f"--registry={NPM_MIRROR}", "--no-fund", "--no-audit"])
    _run_npm(npm, ["run", "build"])
    if not DIST_INDEX.exists():
        die("前端构建后仍未找到 frontend/dist/index.html")
    log("前端构建完成")


def check_python() -> None:
    """启动前检查 Python 版本，给出明确提示而不是让依赖安装莫名失败。"""
    v = sys.version_info
    if v < (3, 10):
        die(f"当前 Python 版本为 {v.major}.{v.minor}，本软件需要 Python 3.10 及以上（推荐 3.12+），请升级后重试")
    if v < (3, 12):
        log(f"提示：当前 Python 为 {v.major}.{v.minor}（推荐 3.12+）；若依赖安装失败，请升级 Python 后重试")


def seed_demo(py: Path) -> None:
    """知识库为空时把 seed/ 下演示语料自动入库，让首次运行打开即可提问。"""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    log("检查知识库：若为空，自动导入 seed/ 演示语料 ...")
    r = subprocess.run([str(py), str(ROOT / "scripts" / "init_demo.py")], env=env)
    if r.returncode != 0:
        log("提示：演示语料导入未完成（不影响启动，可稍后在「知识库管理」页手动上传 seed/ 下的文件）")


def health(host: str, port: int, timeout: float = 1.5) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def mode_text(h: dict) -> str:
    if h.get("llm_configured"):
        return "在线大模型（已配置 LLM_API_KEY）"
    if h.get("demo_mode"):
        return "离线演示模式（未配置 LLM_API_KEY，使用离线抽取式回答）"
    return "未配置大模型（DEMO_MODE=0，问答接口会提示 503）"


def main() -> int:
    parser = argparse.ArgumentParser(description="一键启动金沙江鱼类保护知识库（后端 + 已构建前端）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-install", action="store_true")
    parser.add_argument("--rebuild-frontend", action="store_true")
    parser.add_argument("--no-model-download", action="store_true")
    parser.add_argument("--no-seed", action="store_true", help="首次启动不自动导入 seed/ 演示语料")
    args = parser.parse_args()

    check_python()

    host = args.host
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{probe_host}:{args.port}/"

    # 已有本服务在运行：直接打开页面，避免端口冲突
    existing = health(probe_host, args.port)
    if existing and existing.get("app"):
        log(f"检测到服务已在运行：{url}")
        log(f"回答模式：{mode_text(existing)}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    if port_in_use(probe_host, args.port):
        alt = next((p for p in range(args.port + 1, args.port + 11) if not port_in_use(probe_host, p)), None)
        if alt is None:
            die(f"端口 {args.port}–{args.port + 10} 均被占用，请换一个端口，例如：python scripts/start.py --port 9000")
        log(f"端口 {args.port} 已被其他程序占用，自动改用端口 {alt}")
        args.port = alt
        url = f"http://{probe_host}:{args.port}/"

    py = ensure_venv(args.no_install)
    ensure_deps(py, args.no_install)
    ensure_model(py, not args.no_model_download)
    ensure_frontend(args.rebuild_frontend)
    if not args.no_seed:
        seed_demo(py)

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    cmd = [str(py), "-m", "uvicorn", "app.main:app", "--host", host, "--port", str(args.port)]
    log(f"启动服务：{url}（按 Ctrl+C 停止）")
    proc = subprocess.Popen(cmd, cwd=str(ROOT / "backend"), env=env)
    try:
        deadline = time.time() + 90
        h = None
        while time.time() < deadline:
            if proc.poll() is not None:
                print(f"[start] 错误：服务启动失败（退出码 {proc.returncode}），请查看上方日志", flush=True)
                return 1
            h = health(probe_host, args.port)
            if h:
                break
            time.sleep(0.5)
        if not h:
            print("[start] 错误：等待服务就绪超时（90 秒）", flush=True)
            return 1

        bar = "=" * 64
        print(bar, flush=True)
        print("  金沙江流域特有鱼类保护智能知识库 · 已启动", flush=True)
        print(f"  使用界面：{url}", flush=True)
        print(f"  接口文档：{url}docs", flush=True)
        print(f"  回答模式：{mode_text(h)}", flush=True)
        print("  在终端按 Ctrl+C 即可停止服务", flush=True)
        print(bar, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        return proc.wait()
    except KeyboardInterrupt:
        log("收到停止信号，正在关闭服务 ...")
        return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
        log("已停止")


if __name__ == "__main__":
    sys.exit(main())
