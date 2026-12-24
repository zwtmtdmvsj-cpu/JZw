"""本地中文向量化：bge-small-zh-v1.5（ONNX Runtime，无需 torch）。

模型目录需包含：model.onnx + tokenizer.json（README 有下载说明）
- 文档：直接编码
- 查询：加 bge 官方推荐的中文检索指令前缀后再编码
- 池化：CLS（取 last_hidden_state 第 0 个 token），随后做 L2 归一化
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..config import settings

QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："
MAX_LENGTH = 512


class EmbeddingError(Exception):
    """向量模型缺失或推理失败。"""


class OnnxEmbedder:
    def __init__(self, model_dir: str | Path, max_length: int = MAX_LENGTH):
        self.model_dir = Path(model_dir)
        model_path = self.model_dir / "model.onnx"
        tok_path = self.model_dir / "tokenizer.json"
        if not model_path.exists() or not tok_path.exists():
            raise EmbeddingError(
                f"缺少向量模型文件：{model_path} 或 {tok_path} 不存在（下载方式见 README）"
            )

        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise EmbeddingError("缺少依赖 onnxruntime / tokenizers，请安装 backend/requirements.txt") from exc

        tokenizer = Tokenizer.from_file(str(tok_path))
        if hasattr(tokenizer, "compile"):
            # tokenizers 1.x：配置截断/填充后编译为可执行分词器
            from tokenizers import Padding, Truncation

            tokenizer.truncation = Truncation(max_length=max_length)
            tokenizer.padding = Padding(pad_id=0, pad_token="[PAD]")
            self.tokenizer = tokenizer.compile()
        else:
            tokenizer.enable_truncation(max_length=max_length)
            tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
            self.tokenizer = tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input_names = {i.name for i in self.session.get_inputs()}

    def _run_batch(self, texts: list[str]) -> np.ndarray:
        encodings = self.tokenizer.encode_batch(texts)
        feed: dict[str, np.ndarray] = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
        }
        if "token_type_ids" in self.input_names:
            feed["token_type_ids"] = np.array([e.type_ids for e in encodings], dtype=np.int64)
        outputs = self.session.run(None, {k: v for k, v in feed.items() if k in self.input_names})
        hidden = outputs[0]
        vecs = hidden[:, 0, :] if hidden.ndim == 3 else hidden
        return vecs.astype(np.float32)

    def embed_documents(self, texts: list[str], batch_size: int = 16) -> np.ndarray:
        """编码文档片段，返回 L2 归一化后的向量矩阵（n, 512）。"""
        if not texts:
            return np.zeros((0, settings.embed_dim), dtype=np.float32)
        parts = [self._run_batch(texts[i:i + batch_size]) for i in range(0, len(texts), batch_size)]
        vectors = np.vstack(parts)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vectors / norms

    def embed_queries(self, queries: list[str], batch_size: int = 16) -> np.ndarray:
        """编码用户问题（自动加检索指令前缀）。"""
        return self.embed_documents([QUERY_PREFIX + q for q in queries], batch_size=batch_size)


_embedder: OnnxEmbedder | None = None


def get_embedder() -> OnnxEmbedder:
    """进程内单例，避免每次请求重复加载模型。"""
    global _embedder
    if _embedder is None:
        _embedder = OnnxEmbedder(settings.embed_model_path)
    return _embedder
