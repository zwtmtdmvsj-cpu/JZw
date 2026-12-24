#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建桌面版（Electron 壳 + PyInstaller 打包的 Python 后端）。

产物：desktop/release/JZwDesk/ （便携文件夹，双击 JZwDesk.exe 即用）
结构：
    JZwDesk/
      JZwDesk.exe                 Electron 主程序（由 electron.exe 改名）
      resources/app/              桌面壳代码（package.json / main.js / splash.html / icon.ico）
      resources/jzw/backend/      PyInstaller 打包的后端（JZwBackend.exe + _internal）
      resources/jzw/models/       本地向量模型 bge-small-zh-v1.5-onnx
      resources/jzw/frontend/dist 前端构建产物
      resources/jzw/seed/         演示语料（首次启动自动导入）
      data/                       运行时自动创建（SQLite / 向量库 / uploads / logs）
      .env                        可选：放入 LLM_API_KEY 等启用在线大模型（不打进仓库）

用法：
    python desktop/build_desktop.py                 # 完整构建（含后端 PyInstaller + Electron 安装）
    python desktop/build_desktop.py --skip-backend  # 复用已有后端的 PyInstaller 产物
    python desktop/build_desktop.py --skip-electron # 复用已下载的 Electron
    python desktop/build_desktop.py --zip           # 额外生成 JZwDesk-win64.zip
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESKTOP = ROOT / "desktop"
ELECTRON_DIR = DESKTOP / "electron"
ELECTRON_DIST = ELECTRON_DIR / "node_modules" / "electron" / "dist"
BACKEND_BUILD = DESKTOP / "build" / "backend" / "JZwBackend"
RELEASE = DESKTOP / "release" / "JZwDesk"
PIP_MIRROR = "https://mirrors.aliyun.com/pypi/simple/"
NPM_MIRROR = "https://registry.npmmirror.com"
ELECTRON_MIRROR = "https://npmmirror.com/mirrors/electron/"


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None, check: bool = True) -> int:
    log("$ " + " ".join(str(c) for c in cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env)
    if check and r.returncode != 0:
        raise SystemExit(f"[build] 命令失败（退出码 {r.returncode}）：{cmd[0]}")
    return r.returncode


def ensure_electron() -> Path:
    """安装 Electron 并确保二进制已下载。"""
    env = os.environ.copy()
    env["ELECTRON_MIRROR"] = ELECTRON_MIRROR
    exe = ELECTRON_DIST / "electron.exe"
    if not (ELECTRON_DIR / "node_modules" / "electron").is_dir():
        run(["npm", "install", "--registry=" + NPM_MIRROR, "--no-audit", "--no-fund", "--no-save"], cwd=ELECTRON_DIR, env=env)
    if not rcedit_exe().exists():
        run(["npm", "install", "rcedit", "--registry=" + NPM_MIRROR, "--no-audit", "--no-fund", "--no-save"], cwd=ELECTRON_DIR, env=env)
    if not exe.exists():
        install_js = ELECTRON_DIR / "node_modules" / "electron" / "install.js"
        if not install_js.exists():
            raise SystemExit("[build] 未找到 electron 依赖，请先在 desktop/electron 下执行 npm install")
        run(["node", str(install_js)], cwd=ELECTRON_DIR, env=env)
    if not exe.exists():
        raise SystemExit("[build] Electron 二进制仍未下载成功，请检查网络或 ELECTRON_MIRROR")
    return exe


def rcedit_exe() -> Path:
    """rcedit 可执行文件（用来给 JZwDesk.exe 写入图标与版本信息）。"""
    return ELECTRON_DIR / "node_modules" / "rcedit" / "bin" / "rcedit-x64.exe"


def apply_icon_and_meta() -> None:
    """把鱼形图标 + 版本信息写进 JZwDesk.exe 的 PE 资源。"""
    rcedit = rcedit_exe()
    ico = DESKTOP / "icon.ico"
    if not rcedit.exists():
        log("[warn] 未找到 rcedit，跳过图标注入（不影响运行）")
        return
    if not ico.exists():
        log("[warn] 未找到 desktop/icon.ico，跳过图标注入")
        return
    cmd = [
        str(rcedit), str(RELEASE / "JZwDesk.exe"),
        "--set-icon", str(ico),
        "--set-version-string", "CompanyName", "JZw",
        "--set-version-string", "FileDescription", "金沙江流域特有鱼类保护智能知识库",
        "--set-version-string", "ProductName", "金沙江鱼类知识库",
        "--set-version-string", "LegalCopyright", "JZw",
        "--set-file-version", "1.0.0.0",
        "--set-product-version", "1.0.0.0",
    ]
    run(cmd)
    log("已写入图标与版本信息")


def move_aside(path: Path) -> None:
    """把旧目录改名留存（不直接删除，避免大目录批量删除被环境安全策略拦截）。"""
    if not path.exists():
        return
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = path.with_name(f"{path.name}_old_{stamp}")
    n = 1
    while target.exists():
        target = path.with_name(f"{path.name}_old_{stamp}_{n}")
        n += 1
    path.rename(target)
    log(f"旧目录已改名保留：{target}")


def build_backend() -> Path:
    """用 PyInstaller 打包 backend_main.py（onedir）。"""
    exe = BACKEND_BUILD / "JZwBackend.exe"
    move_aside(DESKTOP / "build" / "backend")
    move_aside(DESKTOP / "build" / "work")
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--name", "JZwBackend",
        "--distpath", str(DESKTOP / "build" / "backend"),
        "--workpath", str(DESKTOP / "build" / "work"),
        "--specpath", str(DESKTOP / "build"),
        "--paths", str(ROOT / "backend"),
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.loops.asyncio",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.protocols.http.h11_impl",
        "--hidden-import", "uvicorn.protocols.websockets.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "--collect-all", "chromadb",
        "--collect-all", "onnxruntime",
        "--collect-all", "tokenizers",
        "--collect-all", "pymupdf",
        "--collect-data", "docx",
        "--copy-metadata", "chromadb",
        "--copy-metadata", "onnxruntime",
        "--copy-metadata", "tokenizers",
        "--copy-metadata", "pydantic-core",
        str(DESKTOP / "backend_main.py"),
    ]
    t0 = time.time()
    run(cmd)
    if not exe.exists():
        raise SystemExit("[build] PyInstaller 未生成 JZwBackend.exe")
    log(f"后端打包完成（{time.time() - t0:.0f} 秒）：{exe}")
    return exe


def copytree(src: Path, dst: Path) -> None:
    if not src.exists():
        raise SystemExit(f"[build] 缺少目录：{src}")
    shutil.copytree(src, dst, dirs_exist_ok=True)


def assemble() -> None:
    """组装便携文件夹 desktop/release/JZwDesk/。"""
    if not (ELECTRON_DIST / "electron.exe").exists():
        raise SystemExit("[build] 缺少 Electron 发行目录，请先执行 ensure_electron")
    if not (BACKEND_BUILD / "JZwBackend.exe").exists():
        raise SystemExit("[build] 缺少后端 PyInstaller 产物，请先构建后端")

    release_parent = RELEASE.parent
    in_place = False
    if RELEASE.exists():
        try:
            move_aside(release_parent)
        except OSError as exc:
            # 旧目录里有被占用的文件（如 data 被其他进程打开）时无法改名：改为原地覆盖组装
            in_place = True
            log(f"[warn] 旧发布目录无法改名（{exc}），改为原地覆盖组装：{RELEASE}")
    release_parent.mkdir(parents=True, exist_ok=True)

    # 1) Electron 运行时 → 改名 JZwDesk.exe
    if in_place:
        shutil.copytree(ELECTRON_DIST, RELEASE, dirs_exist_ok=True)
        (RELEASE / "electron.exe").replace(RELEASE / "JZwDesk.exe")
    else:
        shutil.copytree(ELECTRON_DIST, RELEASE)
        (RELEASE / "electron.exe").rename(RELEASE / "JZwDesk.exe")
    apply_icon_and_meta()
    default_app = RELEASE / "resources" / "default_app.asar"
    if default_app.exists():
        default_app.unlink()

    # 2) 桌面壳代码 resources/app
    app_dir = RELEASE / "resources" / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "main.js", "splash.html"):
        shutil.copy2(ELECTRON_DIR / name, app_dir / name)
    shutil.copy2(DESKTOP / "icon.ico", app_dir / "icon.ico")

    # 3) 后端 / 模型 / 前端 / 语料 → resources/jzw
    jzw = RELEASE / "resources" / "jzw"
    copytree(BACKEND_BUILD, jzw / "backend")
    copytree(ROOT / "models" / "bge-small-zh-v1.5-onnx", jzw / "models" / "bge-small-zh-v1.5-onnx")
    copytree(ROOT / "frontend" / "dist", jzw / "frontend" / "dist")
    copytree(ROOT / "seed", jzw / "seed")

    # 4) 说明文件（不放 .env）
    (RELEASE / "使用说明.txt").write_text(
        "金沙江流域特有鱼类保护智能知识库 · 桌面版\n"
        "============================================\n\n"
        "1. 双击 JZwDesk.exe 即可打开应用（首次启动会在本目录自动创建 data 文件夹并导入 seed 演示语料，需几秒钟）。\n"
        "2. 默认处于离线演示模式（不调用大模型）；连接大模型有两种方式：\n"
        "   （1）打开软件 → 左侧「设置」页 → 填写接口地址、API Key、模型名称 → 测试连接 → 保存设置（立即生效，推荐）；\n"
        "   （2）把含 LLM_API_KEY 的 .env 文件放到 JZwDesk.exe 同一目录后重新打开（界面保存的配置优先于 .env）。\n"
        "3. 数据（文献、向量库、会话、日志）都保存在本目录 data 下；删除 data 文件夹可恢复初始状态。\n"
        "4. 常见问题：若窗口未弹出，请查看 data\\logs\\desktop.log 与 data\\logs\\backend.log；\n"
        "   也可使用网页版兜底：项目根目录 scripts\\start.bat。\n",
        encoding="utf-8",
    )

    log(f"桌面版已生成：{RELEASE / 'JZwDesk.exe'}")


def dir_size_mb(p: Path) -> float:
    total = 0
    for f in p.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return total / 1048576


def make_zip() -> Path:
    zip_path = DESKTOP / "release" / "JZwDesk-win64.zip"
    if zip_path.exists():
        zip_path.unlink()
    import zipfile

    t0 = time.time()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as zf:
        for f in sorted(RELEASE.rglob("*")):
            if f.is_file():
                zf.write(f, arcname=str(Path("JZwDesk") / f.relative_to(RELEASE)).replace("\\", "/"))
    log(f"已生成压缩包：{zip_path}（{zip_path.stat().st_size / 1048576:.0f} MB，{time.time() - t0:.0f} 秒）")
    return zip_path


def main() -> int:
    ap = argparse.ArgumentParser(description="构建 JZw 桌面版（Electron + PyInstaller 后端）")
    ap.add_argument("--skip-backend", action="store_true", help="跳过 PyInstaller 后端构建（复用已有产物）")
    ap.add_argument("--skip-electron", action="store_true", help="跳过 Electron 安装/下载")
    ap.add_argument("--zip", action="store_true", help="额外生成 JZwDesk-win64.zip")
    args = ap.parse_args()

    if not args.skip_electron:
        ensure_electron()
    if not args.skip_backend:
        build_backend()
    assemble()
    log(f"便携文件夹体积：{dir_size_mb(RELEASE):.0f} MB → {RELEASE}")
    if args.zip:
        make_zip()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
