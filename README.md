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
- [x] 40 题评测集与消融表（`eval/`：BM25 / 向量 / 3 组混合权重对照 + 真实大模型问答评测，报告见 `eval/results/retrieval_summary.md`）
- [ ] 零密钥离线演示模式、一键启动脚本、演示视频、技术文档

> 状态说明：当前为可演示版本。后端已完成文档解析入库、向量/BM25 混合检索、大模型流式问答；前端已完成问答页与知识库管理页；评测方面已完成 40 题评测集与检索消融（已用 DeepSeek 实测大模型问答评测）。真实大模型问答需在 `.env` 配置可用的 `LLM_API_KEY`。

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
├── frontend/           # Vue3 前端（src/views：ChatView 问答页、KnowledgeView 知识库页；src/components：AnswerText、EvidenceCards）
├── seed/               # 示例语料（12 篇自编演示稿，可在知识库页上传入库；真实论文 PDF 不进仓库）
├── eval/               # 40 题评测集、消融脚本与自动生成的评测报告（eval/results/）
├── models/             # 本地向量模型文件（不进仓库）
├── docs/
│   ├── ai-log/         # 每日 AI 协同日志（真实交互记录）
│   └── prompts/        # 系统提示词版本快照
├── scripts/            # 日志与启动脚本
├── AGENTS.md           # 给 AI 编程工具的项目约束
├── .env.example        # 环境变量模板
└── README.md
```

## 五、快速开始（当前可运行部分）

### 环境要求

- Python 3.12 及以上（开发实测 3.13）
- Node.js 20 LTS 及以上（前端阶段使用）
- Git

### 下载向量模型（首次必须，约 91 MB）

模型文件不进 git，首次运行前执行：

```bash
python scripts/download_model.py
```

脚本会从 `https://hf-mirror.com` 下载 `bge-small-zh-v1.5` 的 `tokenizer.json` 与 `model.onnx` 到 `models/bge-small-zh-v1.5-onnx/`（已存在则跳过；也可用 `--mirror` 换源）。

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

另开一个终端（保持后端运行）：

```bash
cd frontend
npm install --registry=https://registry.npmmirror.com
npm run dev
```

打开 <http://127.0.0.1:5173> 即可使用：

- **智能问答**（`/`）：输入问题或点击示例问题，回答会流式输出并标注 `[n]` 引用，下方附带可展开原文的**证据卡**；检索不到依据时显示「资料不足 · 已拒答」。左侧可新建对话、回看或删除历史会话；底部可切换检索模式（混合 / 仅向量 / 仅 BM25）、Top-K 与标签过滤，生成中可随时「停止」。
- **知识库管理**（`/knowledge`）：拖拽上传文献（PDF / DOCX / TXT / MD，≤20 MB）并打标签入库；查看文献列表、删除文献、重建索引；底部「检索测试」无需调用大模型即可查看混合检索召回片段与各路得分。
- 开发模式下 Vite 已把 `/api` 代理到 `http://127.0.0.1:8000`，无需改后端地址；前端生产构建用 `npm run build`（产物在 `frontend/dist/`）。
- 想快速体验：把 `seed/` 下的「自编演示语料」（12 篇，文中已注明非真实文献）在知识库管理页上传入库即可。

### 环境变量

复制 `.env.example` 为 `.env` 后按需填写；`.env` 已被 git 忽略，密钥不入库。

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

> 语料为自编演示稿、规模小且 Hit@5 已饱和，以上指标用于验证评测链路与相对差异，不代表真实文献库上的绝对效果；接入真实论文后请替换 `--corpus` 并重新标注、扩充题目。

## 六、AI 协同开发过程

本项目按「意图 → Prompt → AI 生成 → 人工验收 → 提交」的节奏分模块迭代，过程可追溯：

- `docs/ai-log/`：每日协同日志（真实 prompt、踩坑与修复、验收结论）
- `docs/prompts/`：系统提示词版本快照
- `AGENTS.md`：约束 AI 输出的技术栈与硬性规则
- Git 提交历史：细粒度提交，`type(scope): 说明`

## 七、路线图

1. 文档解析与分块 → 2. Chroma 向量入库 → 3. 混合检索 → 4. 流式问答与引用 → 5. 前端 → 6. 评测集与消融 → 7. 一键启动与离线演示 → 8. 演示视频与技术文档

## 八、声明

- 开源协议：MIT License（见 `LICENSE`）
- 知识库仅收录自建物种知识卡、开放获取文献摘要与示例数据，不包含受版权保护的论文全文
- 采样坐标若涉及珍稀物种精确分布，展示时将脱敏至河段/县级
- 本项目为竞赛作品，回答内容不构成正式生态调查或保护决策依据
