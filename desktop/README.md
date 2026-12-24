# 桌面版（Electron 壳 + PyInstaller 打包的 Python 后端）

> 双击 `JZwDesk.exe` → 启动画面 → 原生应用窗口里打开知识库前端（不再依赖浏览器、不需要安装 Python / Node）。
> 技术路线与网易云音乐、抖音桌面端类似：Electron（内置 Chromium）作为窗口外壳，内部拉起打包好的 Python 后端进程，数据全部留在本机。

## 成品位置

构建完成后在 `desktop/release/JZwDesk/`（便携文件夹，约 780 MB）：

```text
JZwDesk/
├── JZwDesk.exe                 # 双击启动（由 electron.exe 改名）
├── 使用说明.txt
├── resources/
│   ├── app/                    # 桌面壳代码：main.js / splash.html / icon.ico
│   └── jzw/
│       ├── backend/            # PyInstaller 打包的后端（JZwBackend.exe + _internal）
│       ├── models/             # 本地向量模型 bge-small-zh-v1.5-onnx
│       ├── frontend/dist/      # 前端构建产物（液态玻璃界面）
│       └── seed/               # 演示语料（首次启动自动导入）
├── data/                       # 首次运行时自动创建：SQLite、向量库、uploads、logs、electron 缓存
└── .env（可选）                 # 放到 JZwDesk.exe 同目录即可启用在线大模型
```

## 运行行为

1. 双击 `JZwDesk.exe`：立即显示半透明磨砂启动画面（logo + 进度条）。
2. 主进程选择空闲端口（仅监听 `127.0.0.1`），启动 `resources/jzw/backend/JZwBackend.exe`。
3. 后端首次启动：建库 → 若知识库为空自动导入 `seed/` 下 12 篇演示语料 → 启动 FastAPI。
4. 健康检查通过后窗口切换为主界面（1380×900，可最大化），标题「金沙江流域特有鱼类保护智能知识库」。
5. 关闭窗口 → 自动结束后端进程树（`taskkill /T /F`）；多开时聚焦已有窗口（单实例锁）。
6. 密钥：默认不带 `.env`，进入**离线演示模式**（抽取式回答）；把含 `LLM_API_KEY` 的 `.env` 放到 `JZwDesk.exe` 同目录或 `data/.env` 后重启，即切换**在线大模型**。
7. 日志：`data/logs/desktop.log`（壳）、`data/logs/backend.log`（后端 stdout/stderr）。

## 开发运行（不打包）

```powershell
# 在项目根目录；需要 .venv（含后端依赖）与 desktop/electron/node_modules（Electron）
cd desktop\electron
$env:ELECTRON_MIRROR = "https://npmmirror.com/mirrors/electron/"
npm install --registry=https://registry.npmmirror.com

cd ..\..\desktop\electron
# 注意：若当前终端继承了 ELECTRON_RUN_AS_NODE 环境变量需先清除（WorkBuddy 等 IDE 内置终端可能设置）
$env:ELECTRON_RUN_AS_NODE = $null
.\node_modules\electron\dist\electron.exe .
```

开发模式下主进程会用 `python desktop/backend_main.py`（项目 `.venv`）启动后端，数据目录为项目根 `data/`。

## 重新构建

```powershell
# 一次性完整构建（后端 PyInstaller + Electron 检查 + 组装便携文件夹）
.venv\Scripts\python desktop\build_desktop.py

# 只改了后端 Python 代码：重打后端并重新组装
.venv\Scripts\python desktop\build_desktop.py --skip-electron

# 只改了桌面壳（main.js / splash.html / 图标）：跳过 PyInstaller
.venv\Scripts\python desktop\build_desktop.py --skip-backend --skip-electron

# 额外打成 zip
.venv\Scripts\python desktop\build_desktop.py --skip-backend --skip-electron --zip
```

构建依赖见 `desktop/requirements-desktop.txt`（PyInstaller、Pillow）与 Node 20+（Electron 45）。

## 冒烟测试（自动化）

设置环境变量 `JZW_AUTOCLOSE=<秒>` 后启动，程序会在主界面加载完成后用 `executeJavaScript` 核对 `document.title` 与 `.app-shell` 是否存在，写入 `data/logs/desktop.log` 的 `DESKTOP_CHECK {...}` 行并自动退出：

```powershell
$env:JZW_AUTOCLOSE = "4"
.\JZwDesk.exe
Get-Content .\data\logs\desktop.log -Tail 6
```

## 设计说明与踩坑

- **为什么不用 pywebview**：最初尝试 `pywebview + WebView2`，在本机（WorkBuddy 沙箱环境）窗口能弹出（`shown` 事件触发）但 WebView2 导航到本地页面会挂起不返回，无法确认界面可用；Electron 自带 Chromium 一次验证通过，且对 Win10/11 无 WebView2 运行时依赖，因此改用 Electron 壳 + PyInstaller 后端。
- **为什么不用 onefile**：后端采用 `--onedir` 形式（`JZwBackend.exe + _internal/`），启动更快，也避免每次启动把数百 MB 解压到临时目录。
- **打包踩坑 1**：PyInstaller 的 `--specpath` 会改变 spec 中相对路径的基准，`--paths backend` 必须写绝对路径；同时在 `backend_main.py` 顶层静态导入 `app` 包，确保业务模块被打进 PYZ。
- **打包踩坑 2**：`desktop/` 下曾有一个与 `backend/app` 同名的 `app.py`（pywebview 入口遗留），PyInstaller 分析脚本目录时把它当成 `app` 模块，导致冻结后 `import app.db` 失败 —— 已删除；`desktop/` 顶层不要再放名为 `app.py` 的文件。
- **打包踩坑 3**：冻结后的后端默认 stdout 为 GBK，经 Electron 管道写入 UTF-8 日志会出现乱码 → `backend_main.py` 启动时统一 `reconfigure(encoding="utf-8")`，并只在 stdout 打日志（由 Electron 收集为 `backend.log`），不再重复写文件。
- **环境变量**：WorkBuddy 终端会设置 `ELECTRON_RUN_AS_NODE=1`，导致 Electron 以纯 Node 方式运行、`require('electron')` 返回 undefined → 测试/构建脚本里用 `env -u ELECTRON_RUN_AS_NODE` 或 `$env:ELECTRON_RUN_AS_NODE = $null` 清除；普通用户双击 exe 不受影响。
