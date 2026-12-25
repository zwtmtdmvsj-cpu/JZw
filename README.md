# 金沙江流域特有鱼类保护智能知识库

> Jinsha River Basin Endemic Fish Conservation Knowledge Base  
> 传智杯 AI 创新应用挑战赛 · 赛道方向 2「场景化轻量 RAG 知识库」

A lightweight, reproducible RAG knowledge base for endemic fish conservation in the Jinsha River Basin (e.g. *Schizothorax* spp., *Coreius guichenoti*). It combines structured sampling-record queries with literature retrieval; every answer must cite its evidence or explicitly refuse.

---

## 一、项目简介

面向流域生态保护与鱼类学研究场景，把「物种资料 + 采样记录 + 研究方法 + 保护政策」组织成一个可溯源的智能问答系统：

- **事实型问题**（某物种在某河段、某年份前后的采样记录）→ 走结构化数据查询，结果逐行可核对
- **方法 / 政策 / 机理型问题** → 走「向量 + BM25」混合检索，基于文献片段回答
- 所有回答附带**证据卡**（文献名 + 页码 + 原文片段，或数据行 + 字段值）；检索不到证据时明确回答「现有知识库中未包含相关内容」，**不编造**

## 二、当前进度

- [x] 项目骨架、目录规范、`AGENTS.md` AI 协同规约
- [x] FastAPI 后端骨架 + SQLite 自动建表（documents / sessions / messages）+ `GET /api/health`
- [x] 文档解析与中文分块（PDF/DOCX/TXT/MD，chunk_size=700 / overlap=120，PDF 保留页码）+ `POST /api/document/parse` 上传预览接口
- [x] Chroma 向量库入库（`POST /api/document/ingest`、列表/删除/重建）
- [x] 向量 Top-K 检索（`POST /api/retrieve`，bge-small-zh ONNX 本地向量化）
- [x] BM25 + 向量混合检索（`POST /api/retrieve` 支持 `hybrid` / `vector` / `bm25`，权重默认 0.5/0.5 可调）
- [x] 流式问答 + 引用来源 + 拒答（`POST /api/chat/stream` SSE，`/api/chat` 非流式，会话列表/详情/删除）
- [x] Vue3 前端（问答页流式渲染 + 证据卡 + 会话侧栏；知识库管理页上传/删除/重建 + 检索测试）
- [x] 40 题评测集与消融表（`eval/`：BM25 / 向量 / 3 组混合权重对照 + 离线抽取式基线与真实大模型问答评测，报告见 `eval/results/retrieval_summary.md`）
- [x] 零密钥离线演示模式（抽取式回答，无 Key 可用、大模型失败自动兜底）与一键启动脚本（`scripts/start.bat` / `start.sh`，单端口托管前端）
- [x] 前端升级液态玻璃主题并采用「舍勒绿 · 马丁绿 · 蒸栗色」配色（舍勒绿 `#3C7A17` / 马丁绿 `#BBC773` / 蒸栗色 `#F8F2C7`；图标/按钮配色保持不变，页面背景改为 5 段 RGB 渐变 `4,37,9 → 9,66,23 → 22,95,57 → 81,143,92 → 188,213,172`；全部按钮升级为 WebGL 液态玻璃材质：背景先渲染到 `paintComposeRT` 并生成 mipmap → 玻璃层按 SDF 高度场、双界面折射、Face/Inner/Outer 三路采样、边缘色散与 GGX 四点掠射高光绘制 → 文字/图标/命中区作为 Content 层保持在最上；无 WebGL2 自动回退 CSS 玻璃），`frontend/dist` 随仓库提交、`scripts/package.py` 一键打提交包
- [x] 桌面版（Electron 壳 + PyInstaller 打包后端，双击 `JZwDesk.exe` 即出现独立窗口，无需命令行与浏览器；源码在 `desktop/`）
- [x] 界面「设置」页：分「通用 / 大模型 API / 系统信息 / 说明」四个分区；支持界面语言切换（简体中文 / English，全站界面文案即时切换并记住选择）与界面主题切换（浅色 / 深色（夜间），立即生效并记住选择）、服务商预设、密钥掩码、测试连接、保存即生效并落盘 `data/settings.json`
- [ ] 演示视频、技术文档

> 状态说明：当前为可演示版本。后端已完成文档解析入库、向量/BM25 混合检索、大模型流式问答与零密钥离线抽取式演示回答；前端已完成问答页与知识库管理页，并由后端单端口托管（构建后直接访问 <http://127.0.0.1:8000/>）；评测方面已完成 40 题评测集、检索消融、离线基线与真实大模型问答评测（已用 DeepSeek 实测）。真实大模型问答需在 `.env` 配置可用的 `LLM_API_KEY`。

## 三、技术栈

| 层级        | 选型                               | 作用                      |
| --------- | -------------------------------- | ----------------------- |
| 后端框架      | Python 3.12+ / FastAPI           | REST API、`/docs` 自动接口文档 |
| 业务数据库     | SQLite + SQLAlchemy 2            | 文档元数据、会话、消息             |
| 向量库       | Chroma（本地持久化）                    | 存放文献片段向量                |
| Embedding | bge-small-zh-v1.5（ONNX Runtime）  | 本地中文向量化，免 GPU、免 torch   |
| 检索        | 向量 Top-K + BM25 混合               | 语义召回 + 术语精确匹配           |
| 大模型       | OpenAI 兼容接口（DeepSeek / 通义 / 豆包等） | 基于检索上下文生成回答             |
| 前端        | Vue 3 + Vite + Element Plus      | 问答、知识库管理界面              |
| 启动        | `scripts/` 一键脚本 + `.env`         | 10 分钟复现，密钥隔离            |

## 四、目录结构

```text
JZw/
├── backend/            # FastAPI 后端（app/：配置、数据库、模型、接口）
│   ├── app/
│   │   ├── main.py     # 应用入口、CORS、健康检查
│   │   ├── config.py   # 读取 .env、路径与开关
│   │   ├── db.py       # SQLite 引擎、自动建表
│   │   └── models.py   # documents / sessions / messages
│   └── requirements.txt
├── frontend/           # Vue3 前端（src/views：ChatView 问答页、KnowledgeView 知识库页、SettingsView 设置页；src/components：AnswerText、EvidenceCards）
├── seed/               # 示例语料（12 篇自编演示稿，可在知识库页上传入库；真实论文 PDF 不进仓库）
├── eval/               # 40 题评测集、消融脚本与自动生成的评测报告（eval/results/）
├── models/             # 本地向量模型文件（不进仓库）
├── docs/
│   ├── ai-log/         # 每日 AI 协同日志（真实交互记录）
│   └── prompts/        # 系统提示词版本快照
├── scripts/            # 启动脚本（start.py/bat/sh）、打包脚本（package.py）、模型下载与日志脚本
├── desktop/            # 桌面版：Electron 壳（electron/）、PyInstaller 后端入口（backend_main.py）、构建脚本（build_desktop.py）、产物在 release/（不进仓库）
├── AGENTS.md           # 给 AI 编程工具的项目约束
├── .env.example        # 环境变量模板
└── README.md
```

## 五、快速开始（当前可运行部分）

### 环境要求

- Python 3.12 及以上（开发实测 3.13）——**运行必备**
- Node.js 20 LTS 及以上——**仅前端开发或重新构建前端时需要**（`frontend/dist` 已随仓库提交，评委运行无需 Node）
- Git——仅克隆仓库时需要

### 一键启动（推荐，Windows 双击或命令行）

```powershell
# 在项目根目录执行；也可直接双击 scripts\start.bat
.venv\Scripts\python scripts\start.py        # macOS / Linux: bash scripts/start.sh
```

脚本会自动完成：检查/创建 `.venv` 与依赖（缺失时用阿里云 pip 镜像安装）→ 下载向量模型（缺失时）→ 使用预构建前端（缺失时才构建）→ **知识库为空时自动导入 `seed/` 下 12 篇演示语料**（标签「演示语料」，已有文献则跳过）→ 后台启动 uvicorn → 轮询 `/api/health` → 打开浏览器 <http://127.0.0.1:8000/>。若服务已在运行则直接打开页面；默认端口被其他程序占用时会自动改用下一个空闲端口（8001–8010）；Python 版本低于 3.10 会直接给出中文提示。

常用参数：`--host`、`--port`、`--no-browser`（不自动开浏览器）、`--no-install`（缺依赖不自动安装）、`--rebuild-frontend`（强制重新构建前端）、`--no-model-download`、`--no-seed`（不自动导入演示语料）。

> 界面采用「液态玻璃」视觉风格 + 舍勒绿 / 马丁绿 / 蒸栗色配色：页面底色为 5 段 RGB 渐变（`rgb(4,37,9)` → `rgb(9,66,23)` → `rgb(22,95,57)` → `rgb(81,143,92)` → `rgb(188,213,172)`，135° 斜向），叠加半透明毛玻璃面板、顶部高光与细亮边；主色为舍勒绿（`#3C7A17`），马丁绿（`#BBC773`）作次级强调与浅色渐变，蒸栗色（`#F8F2C7`）用于 Logo 图标、品牌副标题、暖色提示底与警告标签，图标与按钮配色保持不变。所有按钮（Element Plus 各类按钮、设置分区标签、主题/语言分段单选、会话删除、证据卡开关/展开、示例问题卡等）由 `frontend/src/liquid/` 的 WebGL2 引擎渲染真实液态玻璃：背景（渐变 + 面板合成）先渲染到 `paintComposeRT` 并生成 mipmap，玻璃层用 SDF 高度场、双界面折射、Face/Inner/Outer 三路采样、边缘色散与 GGX + Smith 四点掠射高光得到材质，按钮 DOM 文字/图标/命中区始终位于最上层（Content 层，不参与折射与模糊）；不支持 WebGL2 时自动回退原有 CSS 玻璃。设置页可在「浅色 / 深色（夜间）」间切换，深色模式在渐变上叠加夜色遮罩（只压暗、不改色相）并使用深色玻璃，保证浅色文字可读；不支持 `backdrop-filter` 的旧浏览器会自动降级为实色底。

### 打包提交（上传压缩包用）

```powershell
.venv\Scripts\python scripts\package.py      # 在项目根目录生成 JZw-submit.zip
```

压缩包包含源码、`README`/文档/评测报告/演示语料/启动脚本与**前端构建产物 `frontend/dist`**；排除 `.git`、`.venv`、`node_modules`、`data`、`models`、`.env` 及缓存文件。解压后双击 `scripts\start.bat` 即可启动（首次会自动装依赖、下模型，无需 Node）。

- **在线模式**：`.env` 配置可用 `LLM_API_KEY` → 大模型流式问答；若大模型调用失败（余额不足、限流等）且 `DEMO_MODE=1`，自动降级为离线抽取式回答并在界面提示原因。
- **零密钥离线演示模式**：未配置 `LLM_API_KEY` 且 `DEMO_MODE=1`（默认）→ 不调用任何大模型，直接从混合检索命中的原文片段中抽取最相关的 1–3 句（向量余弦相似度阈值 `DEMO_MIN_SIM=0.6`）并标注 `[n]` 来源；证据不足或检索为空时仍明确拒答。适合评委现场无网/无 Key 演示；它与在线模式共用同一套检索、证据卡与前端界面。

### 桌面版（双击 exe 独立窗口运行，录演示视频推荐）

成品在 `desktop/release/JZwDesk/`（便携文件夹，约 780 MB，不随 git 提交，本地构建产物）：

```
JZwDesk/
  JZwDesk.exe            双击启动（已写入鱼形图标与版本信息）
  使用说明.txt
  resources/app/         Electron 主进程（main.js、splash.html、图标）
  resources/jzw/         内置后端 JZwBackend.exe、bge-small-zh 模型、frontend/dist、seed 演示语料
```

运行行为：双击后先弹出磨砂启动画面 → 自动挑一个空闲端口拉起内置后端（等 `/api/health` 就绪，首次约 9 秒，含导入 12 篇演示语料）→ 主窗口（1380×900）直接加载页面；单实例锁（重复双击只激活已有窗口）；关闭窗口即结束后端进程。数据全部便携保存在 `JZwDesk/data/`（SQLite、上传文献、向量库、会话、`logs/desktop.log` 与 `logs/backend.log`），删掉 `data/` 可恢复初始状态；若 exe 所在目录不可写则退回 `%LOCALAPPDATA%\JZwDesk\data`。

- 默认**离线演示模式**；把含 `LLM_API_KEY` 的 `.env` 放到 `JZwDesk.exe` 同目录（或 `data/.env`）后重新打开即在线模式（读取顺序：环境变量 > exe 同目录 `.env` > `data/.env`）。
- 也可用环境变量 `JZW_DATA_DIR`（数据目录）、`JZW_AUTOCLOSE=<秒>`（冒烟测试自动退出并写 `DESKTOP_CHECK`）。
- 重新构建（需已装 Python 依赖与 Node）：`.venv\Scripts\python desktop\build_desktop.py`（可选 `--skip-electron`、`--skip-backend`、`--zip` 生成 `desktop/release/JZwDesk-win64.zip`、`--skip-backend --skip-electron` 仅重新组装）。
- 技术路线说明：原计划用 pywebview + PyInstaller，但本机 WebView2 导航挂起（`loaded` 事件 16 秒后仍拿不到 URL，`evaluate_js` 报 `Main window failed to start`），经排查无解后改用 **Electron 45 作壳 + PyInstaller 打包 FastAPI 后端**，实测可稳定打开；细节与踩坑见 `desktop/README.md`。

### 下载向量模型（首次必须，约 91 MB）

模型文件不进 git，首次运行前执行：

```bash
python scripts/download_model.py
```

脚本会依次尝试 `hf-mirror.com` → `modelscope.cn` → `huggingface.co`，下载 `bge-small-zh-v1.5` 的 `tokenizer.json` 与 `model.onnx` 到 `models/bge-small-zh-v1.5-onnx/`（带浏览器 User-Agent、断点续传与重试；已存在则跳过；也可用 `--mirror` 指定单一镜像）。

### 启动后端

```bash
git clone https://github.com/zwtmtdmvsj-cpu/JZw.git
cd JZw

python -m venv .venv
# Windows:
.venv\Scripts\pip install -r backend\requirements.txt
# macOS / Linux:
# .venv/bin/pip install -r backend/requirements.txt

cd backend
# Windows:
..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
# macOS / Linux:
# ../.venv/bin/python -m uvicorn app.main:app --port 8000
```

访问：

- 健康检查：<http://127.0.0.1:8000/api/health>
- 接口文档：<http://127.0.0.1:8000/docs>
- 上传入库示例：`curl.exe -F "file=@D:\某文档.pdf" -F "tag=圆口铜鱼" http://127.0.0.1:8000/api/document/ingest`
- 检索示例：`curl.exe -X POST http://127.0.0.1:8000/api/retrieve -H "Content-Type: application/json" -d "{\"query\":\"圆口铜鱼在哪些河段有记录\",\"top_k\":3}"`
- 流式问答示例（需先在 `.env` 配置可用的 `LLM_API_KEY`）：`curl.exe -N -X POST http://127.0.0.1:8000/api/chat/stream -H "Content-Type: application/json" -d "{\"question\":\"圆口铜鱼的产卵场有什么特点\",\"top_k\":3}"`；接口会依次推送 `meta`（含证据卡）、`delta`（增量文本）、`done`（完整回答与引用）；若大模型服务返回 402，会提示「账户余额不足」，请充值或更换服务商/密钥。

首次启动会自动创建 `data/` 目录与 `data/app.db`（含 documents / sessions / messages 三张表）。

### 启动前端

完成一键启动或 `frontend` 构建后，前端已由后端托管：直接访问 <http://127.0.0.1:8000/>（`/knowledge` 为知识库管理页）。如需前端开发热更新，再另开终端：

```bash
cd frontend
npm install --registry=https://registry.npmmirror.com
npm run dev
```

打开 <http://127.0.0.1:5173> 即可（开发服务器已把 `/api` 代理到 `8000`）：

- **智能问答**（`/`）：输入问题或点击示例问题，回答会流式输出并标注 `[n]` 引用，下方附带可展开原文的**证据卡**；检索不到依据时显示「资料不足 · 已拒答」。左侧可新建对话、回看或删除历史会话；底部可切换检索模式（混合 / 仅向量 / 仅 BM25）、Top-K 与标签过滤，生成中可随时「停止」。
- **知识库管理**（`/knowledge`）：拖拽上传文献（PDF / DOCX / TXT / MD，≤20 MB）并打标签入库；查看文献列表、删除文献、重建索引；底部「检索测试」无需调用大模型即可查看混合检索召回片段与各路得分。
- 开发模式下 Vite 已把 `/api` 代理到 `http://127.0.0.1:8000`，无需改后端地址；前端生产构建用 `npm run build`（产物在 `frontend/dist/`）。
- 想快速体验：一键启动首次运行时已自动把 `seed/` 下 12 篇自编演示语料入库（标签「演示语料」）；也可在知识库管理页继续上传自己的文献，或执行 `.venv\Scripts\python scripts\init_demo.py --force` 手动追加导入。

### 设置页（语言切换与大模型 API）

打开应用（桌面版或浏览器版都一样）→ 左侧栏 **「设置」**，页面顶部是三张状态卡（当前回答模式 / 当前模型 / API Key 掩码）与分区标签，下方按分区切换：

- **通用**：界面语言（**简体中文 / English**，胶囊单选或右上角语言下拉，切换后菜单、按钮、表单、提示立即变成所选语言并保存在本机；文献原文、模型回答与后端报错详情保持原语言）、界面主题（**浅色 / 深色（夜间）**，胶囊单选，点击立即切换并保存在本机 `localStorage` 的 `jzw.theme`，下次打开自动保持；深色主题覆盖问答页、知识库页、设置页以及下拉、弹窗、轻提示等浮层，配色由 `styles.css` 中 `html[data-theme="dark"]` 令牌统一控制）；
- **大模型 API**：见下方；
- **系统信息**：应用名称/版本、回答模式、当前模型、向量模型、混合检索权重、数据目录、配置文件路径、Swagger 文档链接（只读，来自后端 `/api/settings`）；
- **说明**：保存即生效、配置优先级（`settings.json` > `.env`）、离线演示能力边界与密钥安全提醒。

**大模型 API** 分区内分「连接与密钥」「生成与兜底」两组，填写：

- **服务商预设**：选 DeepSeek / 通义千问（百炼兼容模式）/ 智谱 GLM / Moonshot / 硅基流动 / OpenAI / 自定义，自动填入接口地址与模型名；
- **接口地址 Base URL**（如 `https://api.deepseek.com/v1`）、**API Key**（密码框，只显示掩码 `sk-****xxxx`，留空保存表示不修改）、**模型名称**（如 `deepseek-chat`）；
- **温度**与**离线兜底**开关（大模型失败时是否自动降级为离线抽取式回答）；
- **测试连接**：用当前表单里的值（不必先保存）发一条极小的请求，返回耗时或失败原因（401 密钥错、402 余额不足、超时等）；
- **保存设置**：立即生效，无需重启；写在本机数据目录 `settings.json`（桌面版 `JZwDesk\data\settings.json`，网页版 `data/settings.json`），**优先于 `.env`**；可随时「清除密钥」切回离线演示模式。

对应接口：`GET /api/settings`（读取，密钥仅掩码，另含系统信息字段）、`PUT /api/settings`（保存）、`POST /api/settings/test`（测试连接）。

> 界面语言与界面主题属于本机界面偏好，只保存在本机浏览器/桌面端存储（`jzw.lang` / `jzw.theme`），不写入 `settings.json`，也不会同步到其他设备；`frontend/src/theme.js` 负责切换 `<html data-theme="dark">`，`frontend/index.html` 在首屏前预读主题避免深色刷新时闪白。

### 环境变量

复制 `.env.example` 为 `.env` 后按需填写；`.env` 已被 git 忽略，密钥不入库。桌面版把 `.env` 放在 `JZwDesk.exe` 同目录（或 `JZwDesk\data\.env`）即可作为初始值；之后在界面「设置」页保存的配置会覆盖它。

### 评测（40 题与检索消融）

```bash
# 在项目根目录执行；使用临时数据目录，不影响 data/ 下的真实知识库
.venv\Scripts\python eval\run_eval.py                # 仅检索消融（离线，不调用大模型）
.venv\Scripts\python eval\run_eval.py --with-llm    # 追加真实大模型问答评测（需 LLM_API_KEY 可用）
```

评测集 `eval/questions.json`：40 题 = 32 道可答题（事实型 14 / 方法型 18）+ 8 道拒答题，逐题标注金标准文档与证据关键词。最新报告见 [`eval/results/retrieval_summary.md`](eval/results/retrieval_summary.md)，说明见 [`eval/README.md`](eval/README.md)。

当前演示语料（12 篇 / 24 个片段）上的检索消融结果（32 道可答题）：

| 配置 | Hit@1 | Hit@3 | Hit@5 | MRR | nDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 仅 BM25 | 0.9062 | 1.0000 | 1.0000 | 0.9531 | 0.9660 |
| 仅向量 | 0.8125 | 0.9688 | 1.0000 | 0.8880 | 0.9138 |
| 混合 向量 0.7 / BM25 0.3 | 0.9688 | 1.0000 | 1.0000 | 0.9844 | 0.9904 |
| **混合 向量 0.5 / BM25 0.5（默认）** | **0.9688** | **1.0000** | **1.0000** | **0.9844** | **0.9904** |
| 混合 向量 0.3 / BM25 0.7 | 0.9375 | 1.0000 | 1.0000 | 0.9688 | 0.9789 |

大模型问答评测（DeepSeek，40 题）：答案关键词命中率 1.0000、带引用回答比例 1.0000、可答题误拒答率 0.0000、拒答准确率 1.0000、引用编号有效率 1.0000（155 个 `[n]` 标记全部可解析）。

离线抽取式基线（零密钥演示模式，固定默认混合 Top-5 + 句子相似度阈值，不调用大模型）：32 道可答题答案关键词命中率 1.0000、带引用比例 1.0000、误拒答率 0.0000、引用编号有效率 1.0000（86 个 `[n]`）；但 8 道「同主题但缺具体数据」的拒答题拒答准确率为 **0.0000**——离线模式只按句子语义相似度判断有无依据，无法识别「资料里没有这个具体数字」，这类拒答需在线大模型判断。域外无关问题与检索为空时离线模式仍能正确拒答。该局限已在评测报告第 6 节如实列出。

> 语料为自编演示稿、规模小且 Hit@5 已饱和，以上指标用于验证评测链路与相对差异，不代表真实文献库上的绝对效果；接入真实论文后请替换 `--corpus` 并重新标注、扩充题目。

## 六、AI 协同开发过程

本项目按「意图 → Prompt → AI 生成 → 人工验收 → 提交」的节奏分模块迭代，过程可追溯：

- `docs/ai-log/`：每日协同日志（真实 prompt、踩坑与修复、验收结论）
- `docs/prompts/`：系统提示词版本快照
- `AGENTS.md`：约束 AI 输出的技术栈与硬性规则
- Git 提交历史：细粒度提交，`type(scope): 说明`

## 七、路线图

1. 文档解析与分块 → 2. Chroma 向量入库 → 3. 混合检索 → 4. 流式问答与引用 → 5. 前端 → 6. 评测集与消融 → 7. 一键启动与离线演示 → 7.5 桌面版（Electron 壳，双击 exe 运行）→ 8. 演示视频与技术文档

## 八、声明

- 开源协议：MIT License（见 `LICENSE`）
- 知识库仅收录自建物种知识卡、开放获取文献摘要与示例数据，不包含受版权保护的论文全文
- 采样坐标若涉及珍稀物种精确分布，展示时将脱敏至河段/县级
- 本项目为竞赛作品，回答内容不构成正式生态调查或保护决策依据
