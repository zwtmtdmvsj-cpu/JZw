"""系统设置接口：在前端「设置」页配置大模型 API（OpenAI 兼容接口），保存后立即生效。

存储位置：`<data_dir>/settings.json`（桌面版即 JZwDesk/data/settings.json），启动时由
`config.load_runtime_settings()` 读入并覆盖 `.env` 的值；密钥只保存在本机，接口只返回掩码。
"""
from __future__ import annotations

import json
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import RUNTIME_SETTING_KEYS, runtime_settings_path, settings
from ..services.llm import LLMError, ping_llm

router = APIRouter(prefix="/api/settings", tags=["settings"])

# 常见 OpenAI 兼容服务商预设：选一个自动填接口地址与模型名，仍可手动修改
LLM_PRESETS = [
    {
        "id": "deepseek",
        "label": "DeepSeek（推荐）",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "key_url": "https://platform.deepseek.com/api_keys",
    },
    {
        "id": "qwen",
        "label": "通义千问 · 阿里云百炼（兼容模式）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "key_url": "https://bailian.console.aliyun.com/",
    },
    {
        "id": "zhipu",
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
    },
    {
        "id": "moonshot",
        "label": "Moonshot（Kimi）",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "key_url": "https://platform.moonshot.cn/console/api-keys",
    },
    {
        "id": "siliconflow",
        "label": "硅基流动 SiliconFlow",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "Qwen/Qwen2.5-7B-Instruct",
        "key_url": "https://cloud.siliconflow.cn/account/ak",
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "key_url": "https://platform.openai.com/api-keys",
    },
    {
        "id": "custom",
        "label": "自定义（任意 OpenAI 兼容接口）",
        "base_url": "",
        "model": "",
        "key_url": "",
    },
]


def _mask_key(key: str) -> str:
    """密钥脱敏展示：只保留前 3 位与后 4 位。"""
    key = key or ""
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:3]}****{key[-4:]}"


def _snapshot() -> dict:
    configured = bool(settings.llm_base_url and settings.llm_api_key and settings.llm_model)
    return {
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "llm_api_key_set": bool(settings.llm_api_key),
        "llm_api_key_masked": _mask_key(settings.llm_api_key),
        "llm_temperature": settings.llm_temperature,
        "demo_mode": settings.demo_mode,
        "llm_configured": configured,
        # 在线 = 三项齐全且离线演示未关闭；否则回答走离线抽取式
        "mode": "online" if configured else "offline",
        "presets": LLM_PRESETS,
        "settings_file": str(runtime_settings_path()),
        # 系统信息（只读，供设置页「系统信息」展示）
        "app_name": settings.app_name,
        "app_version": settings.app_version,
        "data_dir": str(settings.data_dir),
        "embed_mode": settings.embed_mode,
        "embed_model_dir": settings.embed_model_dir,
        "hybrid_weights": {"vector": settings.hybrid_vector_weight, "bm25": settings.hybrid_bm25_weight},
    }


@router.get("")
def get_settings() -> dict:
    return _snapshot()


class SettingsIn(BaseModel):
    llm_base_url: str = Field("", max_length=300, description="OpenAI 兼容接口地址，如 https://api.deepseek.com/v1")
    llm_api_key: str | None = Field(None, max_length=400, description="API Key；留空/不传表示保持原密钥不变")
    clear_api_key: bool = Field(False, description="为 true 时清除已保存的密钥（回到离线演示模式）")
    llm_model: str = Field("", max_length=120, description="模型名称，如 deepseek-chat")
    llm_temperature: float | None = Field(None, ge=0, le=2, description="温度 0~2，越高回答越发散")
    demo_mode: bool = Field(True, description="大模型未配置或调用失败时，是否降级为离线抽取式回答")


def _validate_base_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(400, "接口地址需为 http:// 或 https:// 开头的完整 URL，例如 https://api.deepseek.com/v1")
    return url


@router.put("")
def update_settings(body: SettingsIn) -> dict:
    base_url = _validate_base_url(body.llm_base_url)
    model = (body.llm_model or "").strip()

    # 密钥：显式清除 > 填了新密钥 > 留空保持原值
    if body.clear_api_key:
        api_key = ""
    elif (body.llm_api_key or "").strip():
        api_key = body.llm_api_key.strip()
    else:
        api_key = settings.llm_api_key

    if api_key and (not base_url or not model):
        raise HTTPException(400, "填写了 API Key 时，接口地址与模型名称都不能为空")

    settings.llm_base_url = base_url
    settings.llm_api_key = api_key
    settings.llm_model = model
    if body.llm_temperature is not None:
        settings.llm_temperature = float(body.llm_temperature)
    settings.demo_mode = bool(body.demo_mode)

    path = runtime_settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {key: getattr(settings, key) for key in RUNTIME_SETTING_KEYS}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        raise HTTPException(500, f"保存设置失败，无法写入 {path}：{exc}") from exc

    result = _snapshot()
    result["saved"] = True
    return result


class TestIn(BaseModel):
    llm_base_url: str = Field("", max_length=300)
    llm_api_key: str | None = Field(None, max_length=400, description="留空则用已保存的密钥测试")
    llm_model: str = Field("", max_length=120)


@router.post("/test")
def test_settings(body: TestIn) -> dict:
    """用表单里的当前值（未保存也可以）发一条最小请求，验证连通性。"""
    base_url = (body.llm_base_url or "").strip() or settings.llm_base_url
    api_key = (body.llm_api_key or "").strip() or settings.llm_api_key
    model = (body.llm_model or "").strip() or settings.llm_model
    try:
        info = ping_llm(base_url, api_key, model)
    except LLMError as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": True, "message": "连接成功，大模型接口可用", "latency_ms": info["latency_ms"], "reply": info["reply"]}
