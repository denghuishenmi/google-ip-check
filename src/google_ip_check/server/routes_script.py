"""Script.js 白名单 Diff 预览、自动备份原子写回与回滚接口。"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException

from ..clash.script_writer import (
    apply_script_update,
    list_backups,
    preview_script_diff,
    rollback_backup,
)
from ..models import (
    ScriptApplyRequest,
    ScriptApplyResponse,
    ScriptBackupEntry,
    ScriptPreviewRequest,
    ScriptPreviewResponse,
    ScriptRollbackRequest,
)

router = APIRouter(prefix="/api/script", tags=["script"])


@router.post("/preview", response_model=ScriptPreviewResponse)
async def preview_diff(body: ScriptPreviewRequest) -> ScriptPreviewResponse:
    try:
        return preview_script_diff(
            body.target_path,
            body.regex,
            pattern_mode=body.pattern_mode,
            variable_name=body.variable_name,
            custom_pattern=body.custom_pattern,
            group_name=body.group_name,
        )
    except (ValueError, FileNotFoundError, re.error) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/apply", response_model=ScriptApplyResponse)
async def apply_diff(body: ScriptApplyRequest) -> ScriptApplyResponse:
    try:
        return apply_script_update(
            body.target_path,
            body.regex,
            body.expected_sha256,
            pattern_mode=body.pattern_mode,
            variable_name=body.variable_name,
            custom_pattern=body.custom_pattern,
            group_name=body.group_name,
        )
    except (ValueError, FileNotFoundError, re.error) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/backups", response_model=list[ScriptBackupEntry])
async def get_backups() -> list[ScriptBackupEntry]:
    return list_backups()


@router.post("/rollback", response_model=ScriptApplyResponse)
async def rollback(body: ScriptRollbackRequest) -> ScriptApplyResponse:
    try:
        return rollback_backup(body.backup_id, body.target_path)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
