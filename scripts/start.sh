#!/usr/bin/env bash
# 一键启动（macOS / Linux）：等价于在项目根目录执行 python scripts/start.py
set -e
cd "$(dirname "$0")/.."
if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
else
  PY="python3"
fi
exec "$PY" scripts/start.py "$@"
