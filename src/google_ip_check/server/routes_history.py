"""历史批次、单出口记录、跨批次漂移 Diff 与多格式（含脱敏）导出接口。"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from ..engine.analytics import build_history_trends
from ..engine.diff import diff_batch_reports
from ..models import BatchDiffReport, BatchReport, BatchSummaryRow, HistoryTrendPoint, SingleProbeReport
from ..privacy import DeterministicMasker
from ..storage.exporters import render_html_report, render_markdown_report

router = APIRouter(prefix="/api/history", tags=["history"])


@router.get("/batches", response_model=list[BatchSummaryRow])
async def list_batches(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> list[BatchSummaryRow]:
    return request.app.state.store.list_batches(limit=limit)


@router.get("/trends", response_model=list[HistoryTrendPoint])
async def get_trends(request: Request, limit: int = Query(default=20, ge=1, le=100)) -> list[HistoryTrendPoint]:
    reports = request.app.state.store.list_recent_batch_reports(limit=limit)
    return build_history_trends(reports)


@router.get("/batches/{run_id}", response_model=BatchReport)
async def get_batch(run_id: str, request: Request) -> BatchReport:
    report = request.app.state.store.get_batch(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="未找到指定批次记录。")
    return report


@router.delete("/batches/{run_id}")
async def delete_batch(run_id: str, request: Request) -> dict[str, bool]:
    ok = request.app.state.store.delete_batch(run_id)
    if not ok:
        raise HTTPException(status_code=404, detail="未找到指定批次记录。")
    return {"ok": True}


@router.get("/singles", response_model=list[SingleProbeReport])
async def list_singles(request: Request, limit: int = Query(default=20, ge=1, le=100)) -> list[SingleProbeReport]:
    return request.app.state.store.list_singles(limit=limit)


@router.get("/diff", response_model=BatchDiffReport)
async def compare_batches(
    request: Request,
    base: str = Query(..., description="基线批次 ID"),
    target: str = Query(..., description="对比目标批次 ID"),
) -> BatchDiffReport:
    store = request.app.state.store
    base_rep = store.get_batch(base)
    target_rep = store.get_batch(target)
    if not base_rep or not target_rep:
        raise HTTPException(status_code=404, detail="基线或目标批次不存在。")
    return diff_batch_reports(base_rep, target_rep)


@router.post("/batches/{run_id}/export")
async def export_batch(
    run_id: str,
    request: Request,
    format: Literal["html", "md", "json"] = Query(default="html"),
    masked: bool = Query(default=False),
) -> Response:
    store = request.app.state.store
    report = store.get_batch(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="未找到指定批次记录。")
    settings = store.get_settings()
    suffix = "_masked" if masked else ""

    if format == "html":
        content = render_html_report(report, masked=masked, mask_keywords=settings.mask_keywords)
        return Response(
            content=content,
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{run_id}{suffix}.html"'},
        )
    if format == "md":
        content = render_markdown_report(report, masked=masked, mask_keywords=settings.mask_keywords)
        return Response(
            content=content,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{run_id}{suffix}.md"'},
        )
    obj = DeterministicMasker(settings.mask_keywords).mask_batch_report(report) if masked else report
    return Response(
        content=obj.model_dump_json(indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{run_id}{suffix}.json"'},
    )
