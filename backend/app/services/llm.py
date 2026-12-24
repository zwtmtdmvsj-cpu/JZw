"""大模型调用：OpenAI 兼容接口（/chat/completions），支持流式（SSE）与非流式。"""
from __future__ import annotations

import json
import time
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


def ping_llm(base_url: str, api_key: str, model: str, timeout: float = 20.0) -> dict:
    """用「候选配置」发一条最小请求，验证接口地址 / 密钥 / 模型名是否可用。

    供前端「设置」页的「测试连接」按钮调用；不修改全局配置。
    成功返回 {"reply": 文本, "latency_ms": 毫秒}，失败抛 LLMError（带可读原因）。
    """
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise LLMError("请先填写接口地址（Base URL）")
    if not (api_key or "").strip():
        raise LLMError("请先填写 API Key")
    if not (model or "").strip():
        raise LLMError("请先填写模型名称")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    payload = {
        "model": model.strip(),
        "messages": [
            {"role": "system", "content": "你是连通性测试助手，只回复 OK 两个字母。"},
            {"role": "user", "content": "ping"},
        ],
        "stream": False,
        "temperature": 0,
        "max_tokens": 8,
    }
    headers = {"Authorization": f"Bearer {api_key.strip()}", "Content-Type": "application/json"}
    t0 = time.perf_counter()
    try:
        resp = httpx.post(url, headers=headers, json=payload, timeout=httpx.Timeout(timeout, connect=10.0))
    except httpx.TimeoutException as exc:
        raise LLMError(f"连接超时（{timeout:.0f} 秒内未响应），请检查接口地址或网络") from exc
    except Exception as exc:
        raise LLMError(f"无法连接接口地址：{exc}") from exc
    latency_ms = int((time.perf_counter() - t0) * 1000)
    if resp.status_code != 200:
        body = resp.text[:300]
        raise LLMError(_friendly_error(resp.status_code, body))
    try:
        data = resp.json()
        reply = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    except Exception:
        reply = ""
    return {"reply": reply.strip()[:50], "latency_ms": latency_ms}
