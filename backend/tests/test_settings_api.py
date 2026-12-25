"""「设置」接口测试：读取脱敏、保存并落盘、留空保留密钥、清除密钥、参数校验与连通性测试前置校验。"""
import json

import pytest
from fastapi.testclient import TestClient

from app.config import runtime_settings_path, settings
from app.main import app

_FIELDS = ("llm_base_url", "llm_api_key", "llm_model", "llm_temperature", "demo_mode")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    saved = {k: getattr(settings, k) for k in _FIELDS}
    settings.llm_base_url = ""
    settings.llm_api_key = ""
    settings.llm_model = ""
    settings.llm_temperature = 0.2
    settings.demo_mode = True
    with TestClient(app) as c:
        yield c
    for k, v in saved.items():
        setattr(settings, k, v)


def test_get_default_is_offline(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    data = r.json()
    assert data["llm_api_key_set"] is False
    assert data["llm_api_key_masked"] == ""
    assert data["llm_configured"] is False
    assert data["mode"] == "offline"
    assert any(p["id"] == "deepseek" for p in data["presets"])
    # 系统信息字段（设置页「系统信息」展示）
    assert data["app_version"]
    assert data["data_dir"]
    assert data["hybrid_weights"] == {"vector": 0.5, "bm25": 0.5}


def test_put_saves_and_masks_key(client, tmp_path):
    r = client.put("/api/settings", json={
        "llm_base_url": "https://api.deepseek.com/v1/",
        "llm_api_key": "sk-abcdef1234567890",
        "llm_model": "deepseek-chat",
        "llm_temperature": 0.3,
        "demo_mode": True,
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["saved"] is True
    assert data["llm_configured"] is True
    assert data["mode"] == "online"
    assert data["llm_base_url"] == "https://api.deepseek.com/v1"  # 去掉末尾斜杠
    assert data["llm_api_key_masked"] == "sk-****7890"
    assert "sk-abcdef1234567890" not in r.text  # 接口不回传明文密钥

    saved = json.loads(runtime_settings_path().read_text(encoding="utf-8"))
    assert saved["llm_api_key"] == "sk-abcdef1234567890"
    assert saved["llm_model"] == "deepseek-chat"
    assert saved["demo_mode"] is True
    assert saved["llm_temperature"] == 0.3


def test_put_without_key_keeps_existing(client):
    client.put("/api/settings", json={
        "llm_base_url": "https://api.deepseek.com/v1", "llm_api_key": "sk-keep-9999", "llm_model": "deepseek-chat",
    })
    r = client.put("/api/settings", json={
        "llm_base_url": "https://api.deepseek.com/v1", "llm_api_key": "", "llm_model": "deepseek-reasoner",
    })
    assert r.status_code == 200
    data = r.json()
    assert data["llm_api_key_set"] is True
    assert data["llm_model"] == "deepseek-reasoner"
    assert settings.llm_api_key == "sk-keep-9999"


def test_put_clear_key_returns_to_offline(client):
    client.put("/api/settings", json={
        "llm_base_url": "https://api.deepseek.com/v1", "llm_api_key": "sk-clear-0000", "llm_model": "deepseek-chat",
    })
    r = client.put("/api/settings", json={
        "llm_base_url": "https://api.deepseek.com/v1", "llm_model": "deepseek-chat", "clear_api_key": True,
    })
    assert r.status_code == 200
    data = r.json()
    assert data["llm_api_key_set"] is False
    assert data["llm_configured"] is False
    assert data["mode"] == "offline"


def test_put_rejects_bad_base_url_and_missing_model(client):
    r = client.put("/api/settings", json={"llm_base_url": "api.deepseek.com", "llm_model": "deepseek-chat"})
    assert r.status_code == 400
    assert "http" in r.json()["detail"]

    r = client.put("/api/settings", json={"llm_base_url": "https://api.deepseek.com/v1", "llm_api_key": "sk-x", "llm_model": ""})
    assert r.status_code == 400
    assert "模型名称" in r.json()["detail"]


def test_post_test_without_config_reports_missing(client):
    r = client.post("/api/settings/test", json={})
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is False
    assert data["message"]
