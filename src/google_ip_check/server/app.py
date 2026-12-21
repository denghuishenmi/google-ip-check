"""FastAPI 应用工厂（聚合 API、安全中间件与预打包 SPA 静态托管）。"""

from __future__ import annotations

import mimetypes
import tempfile
from pathlib import Path

# 修正部分 Windows 环境注册表把 .js 误映射为 text/plain，导致 ES 模块脚本被 nosniff 拦截白屏
mimetypes.init()
for _ext, _mime in (
    (".js", "application/javascript"),
    (".mjs", "application/javascript"),
    (".cjs", "application/javascript"),
    (".css", "text/css"),
    (".svg", "image/svg+xml"),
    (".json", "application/json"),
    (".wasm", "application/wasm"),
    (".woff2", "font/woff2"),
):
    mimetypes.add_type(_mime, _ext, strict=True)

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from ..engine.runner import BatchJobManager
from ..storage.database import HistoryStore
from . import routes_history, routes_scan, routes_script, routes_settings
from .auth import LocalSecurityMiddleware, SecurityState

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEV_DIST_DIR = Path(__file__).resolve().parents[3] / "web" / "dist"


def _resolve_static_dir() -> Path | None:
    if (STATIC_DIR / "index.html").is_file():
        return STATIC_DIR
    if (DEV_DIST_DIR / "index.html").is_file():
        return DEV_DIST_DIR
    return None


def create_app(
    *,
    db_path: Path | None = None,
    allowed_hosts: set[str] | None = None,
    bootstrap_token: str | None = None,
) -> FastAPI:
    app = FastAPI(
        title="google-ip-check API",
        version="2.0.0",
        description="谷歌出口归属地与 Clash 全节点纯净度并发检测控制台 API",
    )

    sec_state = SecurityState(allowed_hosts=allowed_hosts, bootstrap_token=bootstrap_token)
    app.state.security = sec_state
    app.state.store = HistoryStore(db_path=db_path)
    app.state.job_manager = BatchJobManager()
    app.state.upload_dir = Path(tempfile.gettempdir()) / "google_ip_check_uploads"
    app.state.uploads = {}

    app.add_middleware(LocalSecurityMiddleware, state=sec_state)

    app.include_router(routes_settings.router)
    app.include_router(routes_scan.router)
    app.include_router(routes_history.router)
    app.include_router(routes_script.router)

    static_root = _resolve_static_dir()
    if static_root is not None:
        assets_dir = static_root / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found")
            static_resolved = static_root.resolve()
            target = (static_root / full_path).resolve()
            if full_path and target.is_file() and target.is_relative_to(static_resolved):
                return FileResponse(str(target))
            return FileResponse(str(static_root / "index.html"))
    else:

        @app.get("/", include_in_schema=False)
        async def missing_frontend():
            return HTMLResponse(
                "<h2>前端尚未构建</h2><p>请先在 <code>web/</code> 目录运行 <code>npm ci && npm run build</code>。</p>",
                status_code=200,
            )

    return app
