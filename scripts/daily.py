#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日日志提交脚本：确保当天日志存在 → git add → commit → push。"""
import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "docs" / "ai-log"
TEMPLATE = LOG_DIR / "_TEMPLATE.md"


def run(args, check=False):
    return subprocess.run(["git", *args], cwd=str(ROOT), text=True,
                          capture_output=True, encoding="utf-8", errors="replace", check=check)


def ensure_today_log(today: str) -> Path:
    path = LOG_DIR / f"{today}.md"
    if path.exists():
        return path
    if TEMPLATE.exists():
        text = TEMPLATE.read_text(encoding="utf-8").replace("YYYY-MM-DD", today)
        text = text.replace("# AI 协同日志模板\n# 使用方式：复制本文件为 YYYY-MM-DD.md，把占位符替换为当天内容\n\n", "")
        path.write_text(text, encoding="utf-8")
        print(f"[new] 已从模板创建当天日志：{path}")
    else:
        path.write_text(f"# AI 协同日志 · {today}\n\n## 今日目标\n- \n", encoding="utf-8")
        print(f"[new] 已创建当天日志：{path}")
    return path


def is_blank_log(path: Path) -> bool:
    body = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.strip().startswith("#")]
    return not body


def main() -> int:
    ap = argparse.ArgumentParser(description="JZw 每日日志提交")
    ap.add_argument("--no-push", action="store_true", help="只提交不推送")
    ap.add_argument("--message", default="", help="自定义提交信息")
    args = ap.parse_args()

    if not (ROOT / ".git").exists():
        print("[error] 当前目录不是 git 仓库，请先在项目根目录执行 git init")
        return 2

    today = dt.date.today().isoformat()
    log = ensure_today_log(today)
    if is_blank_log(log):
        print(f"[hint] {log.name} 还没有实际内容，记得补上今天的交互记录")

    add = run(["add", "-A"])
    if add.returncode != 0:
        print(f"[error] git add 失败：{add.stderr.strip()}")
        return 1
    status = run(["status", "--porcelain"])
    if not status.stdout.strip():
        print("[ok] 工作区干净，今天没有需要提交的改动")
        return 0

    msg = args.message or f"docs(ai-log): {today}"
    commit = run(["commit", "-m", msg])
    if commit.returncode != 0:
        print(f"[error] git commit 失败：\n{commit.stderr.strip() or commit.stdout.strip()}")
        print("[hint] 若提示身份未配置：git config user.name / user.email")
        return 1
    print("[ok] 已提交：" + (commit.stdout.strip().splitlines() or [msg])[-1])

    if args.no_push:
        print("[skip] --no-push，未推送")
        return 0
    push = run(["push", "origin", "HEAD"])
    if push.returncode != 0:
        print(f"[warn] 推送失败：{push.stderr.strip() or push.stdout.strip()}")
        print("[hint] 检查：git remote -v / GitHub 认证（Git Credential Manager 或 gh auth login）")
        return 1
    print("[ok] 已推送到 origin")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
