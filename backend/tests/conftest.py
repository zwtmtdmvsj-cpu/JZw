"""测试全局配置：把数据目录指向临时目录，避免污染真实 data/。"""
import os
import tempfile
from pathlib import Path

_TMP_DATA_DIR = Path(tempfile.mkdtemp(prefix="jzw_test_"))
os.environ["DATA_DIR"] = str(_TMP_DATA_DIR)
