"""大模型调用：OpenAI 兼容接口（/chat/completions），支持流式（SSE）与非流式。"""
from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from ..config import settings


class LLMError(Exception):
    """大模型接口不可用、鉴权失败、余额不足等。"""


def _endpoint() -> str:
    base = (settings.llm_base_url or "").strip().rstrip("/")
    if not base:
        raise LLMError("未配置 LLM_BASE_URL（请在 .env 中设置）")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _headers() -> dict:
    if not settings.llm_api_key:
        raise LLMError("未配置 LLM_API_KEY（请在 .env 中设置）")
    return {"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json"}


def _payload(messages: list[dict], stream: bool) -> dict:
    if not settings.llm_model:
        raise LLMError("未配置 LLM_MODEL（请在 .env 中设置）")
    return {
        "model": settings.llm_model,
        "messages": messages,
        "stream": stream,
        "temperature": settings.llm_temperature,
    }


def _friendly_error(status: int, body: str) -> str:
    """把上游 HTTP 错误转成对用户更可读的提示，同时保留原始响应片段便于排查。"""
    hint = {
        401: "鉴权失败，请检查 LLM_API_KEY 是否正确",
        402: "账户余额不足，请到模型服务商控制台充值，或更换 LLM_API_KEY / LLM_BASE_URL",
        429: "请求过于频繁或额度已用尽，请稍后再试",
    }.get(status)
    msg = f"大模型接口返回 {status}：{body[:300]}"
    return f"{msg}（{hint}）" if hint else msg


def stream_chat(messages: list[dict]) -> Iterator[str]:
    """逐步产出模型回答文本（解析上游 SSE）。"""
    url = _endpoint()
    headers = _headers()
    payload = _payload(messages, stream=True)
    try:
        with httpx.stream(
            "POST", url, headers=headers, json=payload,
            timeout=httpx.Timeout(settings.llm_timeout, connect=15.0),
        ) as resp:
            if resp.status_code != 200:
                body = resp.read().decode("utf-8", errors="ignore")
                raise LLMError(_friendly_error(resp.status_code, body))
            for line in resp.iter_lines():
                if not line:
                    continue
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                content = delta.get("content")
                if content:
                    yield content
    except LLMError:
        raise
    except httpx.TimeoutException as exc:
        raise LLMError("大模型接口请求超时") from exc
    except Exception as exc:
        raise LLMError(f"调用大模型失败：{exc}") from exc
