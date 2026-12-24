"""FastAPI 入口：启动时自动初始化数据目录与 SQLite 表，提供健康检查。

若 frontend/dist 已构建（见 scripts/start.py），同时托管前端单页应用，
这样一键启动时只需要一个端口（默认 http://127.0.0.1:8000）。
"""
from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT_DIR, settings
from .db import db_ok, init_db
from .routers import chat, documents, retrieve, sessions
from .routers import settings as settings_api

# 桌面版（PyInstaller 打包）通过环境变量指定前端构建产物位置；默认用仓库内 frontend/dist
FRONTEND_DIST = Path(os.environ.get("JZW_FRONTEND_DIST") or (ROOT_DIR / "frontend" / "dist"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.include_router(documents.router)
app.include_router(retrieve.router)
app.include_router(chat.router)
app.include_router(sessions.router)
app.include_router(settings_api.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    ok = db_ok()
    return {
        "status": "ok" if ok else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "database": "ok" if ok else "error",
        "demo_mode": settings.demo_mode,
        "llm_configured": bool(settings.llm_api_key),
        "frontend_built": (FRONTEND_DIST / "index.html").exists(),
    }


# ---- 前端静态资源（可选）：frontend/dist 存在时由后端直接托管 ----
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    """非 /api 的 GET 请求交给前端单页应用；未构建前端时返回引导信息。"""
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(404, "接口不存在")

    index = FRONTEND_DIST / "index.html"
    if not index.exists():
        return JSONResponse({
            "app": settings.app_name,
            "message": "前端尚未构建：开发模式请访问 http://127.0.0.1:5173；或执行 cd frontend && npm run build；也可运行 scripts/start.py 一键启动",
            "docs": "/docs",
            "health": "/api/health",
        })

    if full_path:
        dist_root = FRONTEND_DIST.resolve()
        candidate = (dist_root / full_path).resolve()
        if dist_root in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(index)
