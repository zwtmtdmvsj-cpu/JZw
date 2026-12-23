# AGENTS.md — 给 AI 编程工具的项目规约

> 本文件是「意图控制」的第一层：无论用哪个 AI 工具（Trae / Cursor / VS Code 插件），开工前先读它。

## 一句话项目
金沙江流域特有鱼类保护智能知识库（传智杯 AI 创新应用挑战赛 · 场景化轻量 RAG 知识库赛道）。

## 核心设计：双通道 + 证据链
- **事实型问题**（某物种在某河段/某年后有无采样记录）→ 走结构化数据查询（SQLite / CSV 过滤），结果逐行可核对
- **方法 / 政策 / 机理型问题** → 走向量 + BM25 混合检索（Chroma）
- 两条通道的输出都必须带 **证据卡**：文献名 + 页码 + 原文片段，或 数据行 + 字段值
- 检索不到证据 → 必须回答"现有知识库中未包含相关内容"，禁止编造

## 技术栈（未经确认不得更换）
- 后端：Python 3.12+ / FastAPI / SQLAlchemy 2.x + SQLite（`data/app.db`）
- 向量库：Chroma（持久化目录 `data/vector_db`）
- Embedding：bge-small-zh-v1.5，ONNX 运行时，本地模型文件放 `models/`
- 检索：向量 Top-K + BM25 混合，支持元数据过滤（物种、文献类型）
- 前端：Vue 3 + Vite + Element Plus
- 大模型：OpenAI 兼容接口，`.env` 配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`
- 启动：`scripts/` 一键启动脚本；**必须提供零密钥离线演示模式**

## 目录约定
```
backend/    后端代码（app/ 包，routes / services / models / db）
frontend/   前端代码（Vue3）
docs/ai-log/  每日 AI 协同日志（按日期一文件）
docs/prompts/ 系统提示词各版本快照
seed/       种子语料与示例数据（进仓库）
data/       运行时生成（数据库、向量库、上传文件，不进仓库）
models/     本地模型文件（不进仓库，README 说明下载方式）
scripts/    启动、日志、初始化脚本
```

## 硬性规则
1. 任何密钥不进代码、不进 git；只允许 `.env`（已忽略）+ `.env.example`（占位符）
2. 回答必须带引用；无证据必须拒答；不得编造物种分布、文献结论、采样数据
3. 每次只让 AI 完成一个**可验收**的小功能；验收通过立刻 commit
4. commit 信息格式：`type(scope): 说明`（如 `feat(rag): 文档解析与分块`）
5. 每次迭代结束，在 `docs/ai-log/` 当天文件补一条交互记录（意图、prompt、结果、验收结论）
6. 禁止一次性生成整个项目；禁止把整段 AI 代码不经审核直接提交
7. 原始 CNKI 论文 PDF 不入库；仓库只放自建知识卡 / 开放获取语料 / 元数据
