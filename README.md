# 金沙江流域特有鱼类保护智能知识库

> 传智杯 AI 创新应用挑战赛 · 场景化轻量 RAG 知识库（施工中）

## 项目简介
双通道问答：事实型问题查结构化采样数据，方法 / 政策 / 机理问题查文献；所有回答附证据卡（文献 + 页码 + 原文片段），无据则拒答。

## 快速启动（待完成后补全）
```bash
git clone <repo_url>
cd JZw
cp .env.example .env
python scripts/daily.py --no-push   # 仅示例，实际启动命令见后续版本
```

## 目录结构
```
backend/      后端（FastAPI + SQLite + Chroma）
frontend/     前端（Vue3 + Element Plus）
docs/ai-log/  每日 AI 协同日志
docs/prompts/ 系统提示词版本快照
seed/         种子语料与示例数据
scripts/      启动 / 日志脚本
```

## AI 开发过程
见 `docs/ai-log/` 与 git 提交历史。
