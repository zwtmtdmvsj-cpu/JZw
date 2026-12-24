"""应用配置：读取项目根目录 .env，统一管理路径与密钥。"""
import json
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "金沙江流域特有鱼类保护智能知识库"
    app_version: str = "0.1.0"

    data_dir: Path = ROOT_DIR / "data"

    # 大模型（OpenAI 兼容接口）
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_temperature: float = 0.2
    llm_timeout: float = 60.0

    # 演示模式：无密钥或大模型不可用时，用离线抽取式回答兜底（不调用大模型）
    demo_mode: bool = True
    # 离线抽取式回答的句子相似度阈值（余弦，越高越保守：回答更少但更贴题）
    demo_min_sim: float = 0.6

    # 分块参数
    chunk_size: int = 700
    chunk_overlap: int = 120

    # 向量化与向量库
    embed_mode: str = "onnx"  # onnx = 本地 bge-small-zh；openai = 在线兼容接口（后续支持）
    embed_model_dir: str = "models/bge-small-zh-v1.5-onnx"
    embed_dim: int = 512

    @property
    def embed_model_path(self) -> Path:
        p = Path(self.embed_model_dir)
        return p if p.is_absolute() else ROOT_DIR / p

    @property
    def vector_db_dir(self) -> Path:
        return self.data_dir / "vector_db"

    # 混合检索融合权重（向量 / BM25）
    hybrid_vector_weight: float = 0.5
    hybrid_bm25_weight: float = 0.5

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"


settings = Settings()


# ---- 界面「设置」页保存的配置：写入 data/settings.json，加载时覆盖 .env ----
# 这样用户在前端改完大模型 API 立即生效、重启后仍保留，不必手动编辑 .env。
RUNTIME_SETTING_KEYS = ("llm_base_url", "llm_api_key", "llm_model", "llm_temperature", "demo_mode")


def runtime_settings_path() -> Path:
    """界面设置的持久化文件（随数据目录走，桌面版即 JZwDesk/data/settings.json）。"""
    return settings.data_dir / "settings.json"


def load_runtime_settings() -> None:
    """启动时读取 data/settings.json 并覆盖到全局 settings（文件不存在或损坏时忽略）。"""
    path = runtime_settings_path()
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    for key in RUNTIME_SETTING_KEYS:
        if key in data and data[key] is not None:
            setattr(settings, key, data[key])


load_runtime_settings()

