"""中文友好的递归字符分块：段落 → 句号 → 逗号 逐级切分。

- 默认 chunk_size=700、chunk_overlap=120（可在 .env 中调整）
- 分块不跨页，保证 chunk 的 page 字段始终指向唯一页码
- 每一块的长度严格 ≤ chunk_size
"""
from __future__ import annotations

DEFAULT_SEPARATORS = [
    "\n\n", "\n",
    "。", "！", "？", "；",
    ". ", "! ", "? ", "; ",
    "，", ", ", " ",
    "",
]


def _split_by_separators(text: str, separators: list[str], max_len: int) -> list[str]:
    """把 text 切成尽量保留语义边界的片段，每片 ≤ max_len。"""
    if len(text) <= max_len:
        return [text] if text.strip() else []

    sep = None
    rest: list[str] = []
    for i, s in enumerate(separators):
        if s == "":
            break
        if s in text:
            sep = s
            rest = separators[i + 1:]
            break

    if sep is None:
        return [
            text[i:i + max_len]
            for i in range(0, len(text), max_len)
            if text[i:i + max_len].strip()
        ]

    raw_parts = text.split(sep)
    pieces = [
        part + (sep if i < len(raw_parts) - 1 else "")
        for i, part in enumerate(raw_parts)
        if (part + sep).strip()
    ]

    out: list[str] = []
    cur = ""
    for piece in pieces:
        if not piece.strip():
            continue
        if len(piece) > max_len:
            if cur:
                out.append(cur)
                cur = ""
            out.extend(_split_by_separators(piece.strip(), rest, max_len))
        elif len(cur) + len(piece) > max_len:
            out.append(cur)
            cur = piece
        else:
            cur += piece
    if cur.strip():
        out.append(cur)
    return out


def split_text(text: str, chunk_size: int = 700, chunk_overlap: int = 120) -> list[str]:
    """把一段文字切成带重叠的块，返回的每一块长度 ≤ chunk_size。"""
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap 必须满足 0 ≤ overlap < chunk_size")

    text = (text or "").strip()
    if not text:
        return []

    # 先按 chunk_size - overlap 的容量切基础段，再在每段前拼接上一段的尾部 overlap
    base_len = chunk_size - chunk_overlap
    pieces = _split_by_separators(text, DEFAULT_SEPARATORS, base_len)

    chunks: list[str] = []
    prev = ""
    for i, piece in enumerate(pieces):
        piece = piece.strip()
        if not piece:
            continue
        if i > 0 and chunk_overlap > 0 and prev:
            piece = prev[-chunk_overlap:] + piece
        chunks.append(piece)
        prev = piece
    return chunks


def chunk_document(
    pages: list[dict],
    chunk_size: int = 700,
    chunk_overlap: int = 120,
    doc_name: str = "",
) -> list[dict]:
    """把 parse_file 返回的页列表切成 chunk 列表（带页码与序号）。"""
    result: list[dict] = []
    for page in pages:
        for text in split_text(page["text"], chunk_size, chunk_overlap):
            result.append({
                "doc": doc_name,
                "chunk_index": len(result),
                "page": page.get("page"),
                "text": text,
                "char_count": len(text),
            })
    return result
