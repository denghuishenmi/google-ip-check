"""批量扫描、增量重测、取消、单节点深检与 SSE 实时事件流接口。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..engine.runner import (
    BatchJobManager,
    EventCallback,
    run_batch_scan,
    run_single_deep_probe,
    run_single_probe_via_node,
)
from ..models import (
    BatchReport,
    BatchScanRequest,
    JobStartResponse,
    RetryScanRequest,
    ScanEvent,
    SingleProbeReport,
    SingleScanRequest,
)
from ..privacy import redact_proxy_credentials
from ..storage.database import HistoryStore
from ..storage.exporters import save_batch_exports

router = APIRouter(prefix="/api/scans", tags=["scans"])


def _resolve_profile_path(request: Request, profile_path: str | None, upload_id: str | None) -> tuple[str | None, str | None]:
    if upload_id:
        p = request.app.state.uploads.get(upload_id)
        if not p or not Path(p).is_file():
            raise HTTPException(status_code=400, detail="上传的临时订阅不存在或已过期，请重新上传。")
        return p, upload_id
    return profile_path, None


def _wrap_persist_batch(store: HistoryStore, export_reports: bool, on_event: EventCallback) -> EventCallback:
    async def _inner(ev: ScanEvent) -> None:
        if ev.event in ("completed", "cancelled") and "report" in ev.data:
            report = BatchReport.model_validate(ev.data["report"])
            store.save_batch(report)
            if export_reports and not report.cancelled:
                try:
                    save_batch_exports(report)
                except Exception:
                    pass
        res = on_event(ev)
        if asyncio.iscoroutine(res):
            await res

    return _inner


def _wrap_persist_single(store: HistoryStore, on_event: EventCallback) -> EventCallback:
    async def _inner(ev: ScanEvent) -> None:
        if ev.event == "completed" and "report" in ev.data:
            report = SingleProbeReport.model_validate(ev.data["report"])
            store.save_single(report)
        res = on_event(ev)
        if asyncio.iscoroutine(res):
            await res

    return _inner


@router.get("/active")
async def get_active_job(request: Request) -> dict[str, str | None]:
    manager: BatchJobManager = request.app.state.job_manager
    active = manager.active_batch_job()
    return {"job_id": active.job_id if active else None, "kind": active.kind if active else None}


@router.post("/batch", response_model=JobStartResponse)
async def start_batch_scan(body: BatchScanRequest, request: Request) -> JobStartResponse:
    manager: BatchJobManager = request.app.state.job_manager
    store: HistoryStore = request.app.state.store
    profile_path, used_upload = _resolve_profile_path(request, body.profile_path, body.upload_id)

    def _cleanup() -> None:
        if used_upload:
            p = request.app.state.uploads.pop(used_upload, None)
            if p and Path(p).is_file():
                try:
                    Path(p).unlink()
                except Exception:
                    pass

    try:
        job = manager.start_job(
            "batch",
            lambda jid, cancel_ev, publish: run_batch_scan(
                profile_path=profile_path,
                mihomo_bin=body.mihomo_bin,
                workers=body.workers,
                timeout=body.timeout,
                include_regex=body.include_regex,
                exclude_regex=body.exclude_regex,
                ip_version=body.ip_version,
                retry_incomplete=body.retry_incomplete,
                job_id=jid,
                cancel_event=cancel_ev,
                on_event=_wrap_persist_batch(store, body.export_reports, publish),
            ),
            exclusive_batch=True,
            cleanup_cb=_cleanup,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return JobStartResponse(job_id=job.job_id, kind="batch")


@router.post("/retry", response_model=JobStartResponse)
async def start_retry_scan(body: RetryScanRequest, request: Request) -> JobStartResponse:
    manager: BatchJobManager = request.app.state.job_manager
    store: HistoryStore = request.app.state.store
    parent = store.get_batch(body.parent_run_id)
    if not parent:
        raise HTTPException(status_code=404, detail=f"未找到父批次记录: {body.parent_run_id}")

    if body.preset == "incomplete_or_error":
        targets = [n.node for n in parent.nodes if n.verdict in ("INCOMPLETE", "ERROR", "SPLIT")]
    elif body.preset == "non_clean":
        targets = [n.node for n in parent.nodes if n.verdict != "CLEAN"]
    else:
        targets = list(dict.fromkeys(body.node_names))

    if not targets:
        raise HTTPException(status_code=400, detail="没有符合重测条件的节点。")

    profile_path, _ = _resolve_profile_path(request, body.profile_path or parent.profile_path, body.upload_id)
    base_nodes = [n for n in parent.nodes if n.node not in set(targets)]

    try:
        job = manager.start_job(
            "retry",
            lambda jid, cancel_ev, publish: run_batch_scan(
                profile_path=profile_path,
                workers=body.workers,
                timeout=body.timeout,
                ip_version=body.ip_version,
                retry_incomplete=False,
                target_nodes=targets,
                base_nodes_to_merge=base_nodes,
                is_retry=True,
                parent_run_id=parent.run_id,
                job_id=jid,
                cancel_event=cancel_ev,
                on_event=_wrap_persist_batch(store, False, publish),
            ),
            exclusive_batch=True,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return JobStartResponse(job_id=job.job_id, kind="retry")


@router.post("/single", response_model=JobStartResponse)
async def start_single_scan(body: SingleScanRequest, request: Request) -> JobStartResponse:
    manager: BatchJobManager = request.app.state.job_manager
    store: HistoryStore = request.app.state.store

    if body.mode == "clash_node":
        if not body.node_name:
            raise HTTPException(status_code=400, detail="节点深检模式必须指定 node_name。")
        profile_path, _ = _resolve_profile_path(request, body.profile_path, body.upload_id)
        job = manager.start_job(
            "single",
            lambda jid, _cancel_ev, publish: run_single_probe_via_node(
                node_name=body.node_name or "",
                profile_path=profile_path,
                timeout=body.timeout,
                ip_version=body.ip_version,
                appengine_url=body.appengine_url or None,
                maps_key=body.maps_key or None,
                job_id=jid,
                on_event=_wrap_persist_single(store, publish),
            ),
            exclusive_batch=False,
        )
    else:
        proxy = body.proxy.strip() if body.mode == "proxy" and body.proxy else None
        safe_proxy = redact_proxy_credentials(proxy)
        label = f"代理: {safe_proxy}" if safe_proxy else "本机当前出口"
        job = manager.start_job(
            "single",
            lambda jid, _cancel_ev, publish: run_single_deep_probe(
                proxy=proxy,
                target_label=label,
                timeout=body.timeout,
                appengine_url=body.appengine_url or None,
                maps_key=body.maps_key or None,
                track_state=body.track_state and not proxy,
                job_id=jid,
                on_event=_wrap_persist_single(store, publish),
            ),
            exclusive_batch=False,
        )
    return JobStartResponse(job_id=job.job_id, kind="single")


@router.post("/{job_id}/cancel")
async def cancel_scan(job_id: str, request: Request) -> dict[str, bool]:
    manager: BatchJobManager = request.app.state.job_manager
    ok = manager.cancel_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="任务不存在或已结束。")
    return {"ok": True}


@router.get("/{job_id}/events")
async def stream_job_events(job_id: str, request: Request) -> StreamingResponse:
    manager: BatchJobManager = request.app.state.job_manager
    job = manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在或已过期。")

    queue = job.subscribe()

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if ev is None:
                    break
                payload = json.dumps(ev.model_dump(), ensure_ascii=False)
                yield f"event: {ev.event}\ndata: {payload}\n\n"
        finally:
            job.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
