"""环境自检、订阅 YAML 上传与偏好设置接口。"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Annotated

import yaml
from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from ..clash.discovery import inspect_environment
from ..models import AppSettings, EnvInfo

router = APIRouter(prefix="/api", tags=["settings"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.get("/env", response_model=EnvInfo)
async def get_env() -> EnvInfo:
    return inspect_environment()


@router.get("/settings", response_model=AppSettings)
async def get_settings(request: Request) -> AppSettings:
    return request.app.state.store.get_settings()


@router.put("/settings", response_model=AppSettings)
async def update_settings(body: AppSettings, request: Request) -> AppSettings:
    return request.app.state.store.save_settings(body)


@router.post("/profile/upload")
async def upload_profile(request: Request, file: Annotated[UploadFile, File()]) -> dict[str, str]:
    filename = file.filename or "uploaded.yaml"
    if not filename.lower().endswith((".yaml", ".yml")):
        raise HTTPException(status_code=400, detail="仅支持上传 .yaml / .yml 订阅文件。")
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="订阅文件超出 10MB 限制。")
    try:
        parsed = yaml.safe_load(raw.decode("utf-8", errors="strict"))
        if not isinstance(parsed, dict) or ("proxies" not in parsed and "proxy-providers" not in parsed):
            raise HTTPException(status_code=400, detail="YAML 格式不符合 Clash 配置规范（缺少 proxies 或 proxy-providers）。")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无法解析 YAML 文件: {exc}") from exc

    upload_dir: Path = request.app.state.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    upload_id = f"up_{uuid.uuid4().hex[:12]}"
    safe_base = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:64]
    dest = upload_dir / f"{upload_id}_{safe_base}"
    dest.write_bytes(raw)
    request.app.state.uploads[upload_id] = str(dest)
    return {"upload_id": upload_id, "filename": Path(filename).name}


@router.delete("/profile/upload/{upload_id}")
async def delete_upload(upload_id: str, request: Request) -> dict[str, bool]:
    path = request.app.state.uploads.pop(upload_id, None)
    if path and Path(path).is_file():
        try:
            Path(path).unlink()
        except Exception:
            pass
    return {"ok": True}
