"""演示语料自动导入（scripts/init_demo.py + services/demo_seed.py）测试。"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "init_demo.py"


def _run(seed_dir: Path, data_dir: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["DATA_DIR"] = str(data_dir)
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--seed-dir", str(seed_dir)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


def test_seed_demo_corpus_only_when_empty(tmp_path):
    seed_dir = tmp_path / "seed"
    seed_dir.mkdir()
    (seed_dir / "README.md").write_text("# 说明文件，不应被导入", encoding="utf-8")
    (seed_dir / "demo_01.md").write_text(
        "# 圆口铜鱼知识卡\n\n圆口铜鱼主要栖息在砾石底质、水流较急的河段。\n",
        encoding="utf-8",
    )
    data_dir = tmp_path / "data"

    # 1) 空库：导入 1 篇（README 被跳过）
    r1 = _run(seed_dir, data_dir)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    assert "已导入 1 / 1 篇" in r1.stdout

    # 2) 已有文献：再次运行应跳过，不重复入库
    r2 = _run(seed_dir, data_dir)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert "跳过" in r2.stdout
    assert "已导入" not in r2.stdout
