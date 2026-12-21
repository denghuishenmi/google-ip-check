"""异步扫描调度器、事件总线、秒级取消与单节点深检联动。"""

from __future__ import annotations

import asyncio
import datetime
import json
import os
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from ..clash.discovery import find_any_active_profile, find_clash_verge_dir, find_flclash_dir, find_mihomo_binary
from ..clash.sandbox import MihomoSandbox
from ..privacy import redact_proxy_credentials, redact_url_secrets
from ..models import (
    BatchReport,
    NodeResult,
    ScanEvent,
    SingleProbeReport,
    StateChange,
    StateDiff,
)
from ..probes.client import create_async_client
from ..probes.external import (
    lookup_ip_geo,
    probe_apple_gcc,
    probe_cloudflare_trace,
    probe_current_ip,
    probe_onetrust_geo,
    probe_openai_gate,
)
from ..probes.extras import check_via_appengine, check_via_maps_geolocation
from ..probes.google import (
    probe_google_accounts,
    probe_google_gemini,
    probe_google_home,
    probe_google_maps_coords,
    probe_google_play,
    probe_google_policies,
    probe_google_search_captcha,
    probe_googlevideo_cdn,
    probe_youtube_premium,
    probe_youtube_sw_data,
)
from .analytics import compute_batch_analytics
from .verdict import (
    build_shared_clusters,
    build_single_summary,
    compute_clean_whitelist,
    compute_counts,
    evaluate_node_probes,
    sort_nodes,
)

EventCallback = Callable[[ScanEvent], Awaitable[None] | None]

APP_ROOT = Path(__file__).resolve().parents[3]
LEGACY_STATE_FILE = APP_ROOT / ".last_state.json"


async def _emit(cb: EventCallback | None, event: ScanEvent) -> None:
    if cb is None:
        return
    res = cb(event)
    if asyncio.iscoroutine(res):
        await res


def _new_run_id(prefix: str = "run") -> str:
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{prefix}_{ts}_{uuid.uuid4().hex[:6]}"


async def _probe_node_with_client(proxy_url: str, timeout: float) -> dict[str, dict[str, Any]]:
    """单个节点独立连接池（同节点 8 探针复用连接，切节点即关闭，杜绝跨节点串线）。"""
    async with create_async_client(
        proxy=proxy_url,
        timeout=timeout,
        max_connections=12,
        max_keepalive=8,
        trust_env=False,
    ) as client:
        tasks = {
            "accounts": probe_google_accounts(client, timeout),
            "policies": probe_google_policies(client, timeout),
            "play": probe_google_play(client, timeout),
            "gemini": probe_google_gemini(client, timeout),
            "youtube_sw": probe_youtube_sw_data(client, timeout),
            "google_home": probe_google_home(client, timeout),
            "cloudflare": probe_cloudflare_trace(client, timeout),
            "openai": probe_openai_gate(client, timeout),
        }
        keys = list(tasks.keys())
        outcomes = await asyncio.gather(*(tasks[k] for k in keys), return_exceptions=True)

    raw_probes: dict[str, dict[str, Any]] = {}
    for k, out in zip(keys, outcomes, strict=True):
        if isinstance(out, asyncio.CancelledError):
            raise out
        if isinstance(out, Exception):
            raw_probes[k] = {"ok": False, "error": str(out)}
        else:
            raw_probes[k] = out
    return raw_probes


async def run_batch_scan(
    *,
    profile_path: str | None = None,
    mihomo_bin: str | None = None,
    data_dir: str | None = None,
    workers: int = 8,
    timeout: int = 9,
    include_regex: str = "",
    exclude_regex: str = "",
    ip_version: str = "ipv4",
    retry_incomplete: bool = True,
    target_nodes: list[str] | None = None,
    base_nodes_to_merge: list[NodeResult] | None = None,
    is_retry: bool = False,
    parent_run_id: str | None = None,
    job_id: str | None = None,
    cancel_event: asyncio.Event | None = None,
    on_event: EventCallback | None = None,
) -> BatchReport:
    """运行 Clash 全节点或子集并发扫描，通过 EventCallback 实时输出事件。"""
    jid = job_id or _new_run_id("batch")
    clash_dir = data_dir or find_clash_verge_dir() or find_flclash_dir()

    if not profile_path:
        profile_path, profile_name, resolved_dir = find_any_active_profile(data_dir)
        clash_dir = clash_dir or resolved_dir
        if not profile_path:
            raise RuntimeError("未自动发现 Clash Verge 或 FlClash 激活订阅，请指定或上传订阅 YAML 文件。")
    else:
        profile_path = os.path.abspath(profile_path)
        profile_name = os.path.basename(profile_path)

    mihomo = mihomo_bin or find_mihomo_binary()
    if not mihomo or not os.path.isfile(mihomo):
        raise RuntimeError("未找到 verge-mihomo / mihomo 可执行文件，请配置 MIHOMO_BIN 或手动指定路径。")

    t_start = time.time()
    workers = max(1, min(int(workers), 16))
    cancelled = False
    results_by_name: dict[str, NodeResult] = {n.node: n for n in (base_nodes_to_merge or [])}
    skipped_info = 0

    async with MihomoSandbox(
        profile_path=profile_path,
        mihomo_bin=mihomo,
        workers=workers,
        ip_version=ip_version,
        clash_dir=clash_dir,
    ) as sandbox:
        all_nodes, skipped_info = await sandbox.list_nodes(include_regex, exclude_regex)
        if target_nodes is not None:
            wanted = set(target_nodes)
            nodes = [n for n in all_nodes if n in wanted]
            # 保留手动传入但未在过滤结果中的节点名提示（若存在则跳过）
        else:
            nodes = all_nodes

        total_count = len(nodes)
        await _emit(
            on_event,
            ScanEvent(
                event="started",
                job_id=jid,
                ts=time.time(),
                data={
                    "profile_name": profile_name,
                    "total_nodes": total_count,
                    "skipped_info_nodes": skipped_info,
                    "workers": workers,
                    "is_retry": is_retry,
                },
            ),
        )

        delay_map = await sandbox.fetch_delays(timeout_ms=4000)
        await _emit(
            on_event,
            ScanEvent(
                event="delay_ready",
                job_id=jid,
                ts=time.time(),
                data={"count": len(delay_map), "delays": delay_map},
            ),
        )

        queue: asyncio.Queue[str] = asyncio.Queue()
        for n in nodes:
            queue.put_nowait(n)

        done_count = 0
        lock = asyncio.Lock()

        async def worker_loop(worker_idx: int) -> None:
            nonlocal done_count, cancelled
            proxy_url = sandbox.worker_proxy_url(worker_idx)
            while True:
                if cancel_event and cancel_event.is_set():
                    cancelled = True
                    return
                try:
                    node_name = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return

                await _emit(
                    on_event,
                    ScanEvent(
                        event="node_started",
                        job_id=jid,
                        ts=time.time(),
                        data={"node": node_name, "worker": worker_idx},
                    ),
                )

                try:
                    await sandbox.select_node(worker_idx, node_name)
                    raw_probes = await _probe_node_with_client(proxy_url, timeout=float(timeout))
                    entry = evaluate_node_probes(node_name, delay_map.get(node_name), raw_probes)
                    if retry_incomplete and entry.verdict == "INCOMPLETE" and not (cancel_event and cancel_event.is_set()):
                        raw_probes_retry = await _probe_node_with_client(
                            proxy_url,
                            timeout=float(min(timeout + 3, 18)),
                        )
                        entry = evaluate_node_probes(node_name, delay_map.get(node_name), raw_probes_retry)
                except asyncio.CancelledError:
                    cancelled = True
                    raise
                except Exception as exc:
                    entry = evaluate_node_probes(
                        node_name,
                        delay_map.get(node_name),
                        {"sandbox": {"ok": False, "error": f"沙盒切换或探测异常: {exc}"}},
                    )
                    entry = entry.model_copy(update={"reasons": [f"沙盒切换或探测异常: {exc}"]})

                async with lock:
                    results_by_name[node_name] = entry
                    done_count += 1
                    cur_done = done_count

                await _emit(
                    on_event,
                    ScanEvent(
                        event="node_done",
                        job_id=jid,
                        ts=time.time(),
                        data={
                            "done": cur_done,
                            "total": total_count,
                            "node": entry.model_dump(),
                        },
                    ),
                )
                queue.task_done()

        worker_tasks = [asyncio.create_task(worker_loop(i)) for i in range(min(workers, max(1, total_count)))]
        try:
            await asyncio.gather(*worker_tasks)
        except asyncio.CancelledError:
            cancelled = True
            for t in worker_tasks:
                t.cancel()
            await asyncio.gather(*worker_tasks, return_exceptions=True)

    elapsed_sec = round(time.time() - t_start, 1)
    sorted_nodes = sort_nodes(list(results_by_name.values()))
    counts = compute_counts(sorted_nodes)
    clean_names, whitelist_regex = compute_clean_whitelist(sorted_nodes)
    clusters = build_shared_clusters(sorted_nodes)

    report = BatchReport(
        run_id=jid,
        generated_at=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        profile_name=profile_name or "unknown",
        profile_path=profile_path,
        elapsed_seconds=elapsed_sec,
        total_tested=len(sorted_nodes),
        skipped_info_nodes=skipped_info,
        workers=workers,
        timeout=timeout,
        ip_version=ip_version,
        include_regex=include_regex,
        exclude_regex=exclude_regex,
        cancelled=cancelled,
        is_retry=is_retry,
        parent_run_id=parent_run_id,
        counts=counts,
        clean_node_names=clean_names,
        verified_whitelist_regex=whitelist_regex,
        shared_google_exit_clusters=clusters,
        nodes=sorted_nodes,
    )
    report.analytics = compute_batch_analytics(report)

    await _emit(
        on_event,
        ScanEvent(
            event="cancelled" if cancelled else "completed",
            job_id=jid,
            ts=time.time(),
            data={"report": report.model_dump()},
        ),
    )
    return report


def _compare_and_save_single_state(
    results: dict[str, dict[str, Any]],
    summary_codes: dict[str, str],
    enable_state: bool,
    state_file: Path | None = None,
) -> StateDiff:
    if not enable_state:
        return StateDiff(enabled=False, first_run=False, changes=[])

    path = state_file or LEGACY_STATE_FILE
    current_snapshot: dict[str, str | None] = {
        "常规出口": results.get("public_ip", {}).get("ip") if results.get("public_ip", {}).get("ok") else None,
        "谷歌所见出口": results.get("google_seen_ip", {}).get("ip") if results.get("google_seen_ip", {}).get("ok") else None,
        **summary_codes,
    }

    prev_snapshot: dict[str, Any] | None = None
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                prev_snapshot = loaded
        except Exception:
            prev_snapshot = None

    changes: list[StateChange] = []
    if prev_snapshot is not None:
        all_keys = list(dict.fromkeys(list(prev_snapshot.keys()) + list(current_snapshot.keys())))
        for key in all_keys:
            old_val = prev_snapshot.get(key)
            new_val = current_snapshot.get(key)
            if old_val != new_val:
                changes.append(StateChange(field=key, old=str(old_val) if old_val is not None else None, new=str(new_val) if new_val is not None else None))

    try:
        path.write_text(json.dumps(current_snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

    return StateDiff(enabled=True, first_run=prev_snapshot is None, changes=changes)


async def run_single_deep_probe(
    *,
    proxy: str | None = None,
    target_label: str = "当前出口",
    timeout: int = 25,
    appengine_url: str | None = None,
    maps_key: str | None = None,
    track_state: bool = True,
    job_id: str | None = None,
    on_event: EventCallback | None = None,
) -> SingleProbeReport:
    """运行方案 3 全套 15 项并发探针（+ 可选方案 1/2），每完成一项即推送 probe_done 事件。"""
    jid = job_id or _new_run_id("single")
    t_start = time.time()

    await _emit(
        on_event,
        ScanEvent(
            event="started",
            job_id=jid,
            ts=time.time(),
            data={"target_label": target_label, "total_probes": 15 + int(bool(appengine_url)) + int(bool(maps_key))},
        ),
    )

    results: dict[str, dict[str, Any]] = {}
    m1_res: dict[str, Any] | None = None
    m2_res: dict[str, Any] | None = None

    async with create_async_client(
        proxy=proxy,
        timeout=float(timeout),
        max_connections=24,
        max_keepalive=16,
        trust_env=proxy is None,
    ) as client:
        coroutines: dict[str, Awaitable[dict[str, Any]]] = {
            "public_ip": probe_current_ip(client, float(timeout)),
            "google_accounts": probe_google_accounts(client, float(timeout)),
            "google_play": probe_google_play(client, float(timeout)),
            "google_gemini": probe_google_gemini(client, float(timeout)),
            "youtube_sw": probe_youtube_sw_data(client, float(timeout)),
            "youtube_premium": probe_youtube_premium(client, float(timeout)),
            "googlevideo_cdn": probe_googlevideo_cdn(client, float(timeout)),
            "policies": probe_google_policies(client, float(timeout)),
            "google_maps": probe_google_maps_coords(client, float(timeout)),
            "google_home": probe_google_home(client, float(timeout)),
            "google_search": probe_google_search_captcha(client, float(timeout)),
            "apple_gcc": probe_apple_gcc(client, float(timeout)),
            "onetrust": probe_onetrust_geo(client, float(timeout)),
            "cloudflare": probe_cloudflare_trace(client, float(timeout)),
            "openai": probe_openai_gate(client, float(timeout)),
        }
        if appengine_url:
            coroutines["method1_appengine"] = check_via_appengine(client, appengine_url, float(timeout))
        if maps_key:
            coroutines["method2_maps_geolocation"] = check_via_maps_geolocation(client, maps_key, float(timeout))

        async def _wrap(name: str, coro: Awaitable[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
            try:
                return name, await coro
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                return name, {"ok": False, "error": str(exc)}

        tasks = [asyncio.create_task(_wrap(name, coro)) for name, coro in coroutines.items()]
        for fut in asyncio.as_completed(tasks):
            name, res = await fut
            if name == "method1_appengine":
                m1_res = res
            elif name == "method2_maps_geolocation":
                m2_res = res
            else:
                results[name] = res
            await _emit(
                on_event,
                ScanEvent(
                    event="probe_done",
                    job_id=jid,
                    ts=time.time(),
                    data={"probe": name, "result": res},
                ),
            )

        seen_ip = (
            (results.get("youtube_sw", {}).get("seen_ip") if results.get("youtube_sw", {}).get("ok") else None)
            or (results.get("googlevideo_cdn", {}).get("seen_ip") if results.get("googlevideo_cdn", {}).get("ok") else None)
        )
        v4_ip = results.get("public_ip", {}).get("ip") if results.get("public_ip", {}).get("ok") else None
        if seen_ip and seen_ip != v4_ip:
            results["google_seen_ip"] = await lookup_ip_geo(client, seen_ip, timeout=min(float(timeout), 12.0))
        elif seen_ip:
            results["google_seen_ip"] = results["public_ip"]
        else:
            results["google_seen_ip"] = {"ok": False, "error": "未能从谷歌响应中读取实际来源地址"}

    summary = build_single_summary(results)
    state_diff = _compare_and_save_single_state(results, summary.per_service_codes, enable_state=track_state)

    safe_proxy = redact_proxy_credentials(proxy)
    safe_label = redact_url_secrets(target_label) or target_label
    report = SingleProbeReport(
        run_id=jid,
        generated_at=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        target_label=safe_label,
        proxy_used=safe_proxy,
        elapsed_seconds=round(time.time() - t_start, 2),
        results=results,
        method1_appengine=m1_res,
        method2_maps_geolocation=m2_res,
        summary=summary,
        state_diff=state_diff,
    )
    await _emit(
        on_event,
        ScanEvent(
            event="completed",
            job_id=jid,
            ts=time.time(),
            data={"report": report.model_dump()},
        ),
    )
    return report


async def run_single_probe_via_node(
    *,
    node_name: str,
    profile_path: str | None = None,
    mihomo_bin: str | None = None,
    timeout: int = 20,
    ip_version: str = "ipv4",
    appengine_url: str | None = None,
    maps_key: str | None = None,
    job_id: str | None = None,
    on_event: EventCallback | None = None,
) -> SingleProbeReport:
    """为单个指定 Clash 节点启动单端口临时沙盒并执行 15 项深度体检（不切换桌面代理）。"""
    clash_dir = find_clash_verge_dir() or find_flclash_dir()
    if not profile_path:
        profile_path, _, resolved_dir = find_any_active_profile()
        clash_dir = clash_dir or resolved_dir
        if not profile_path:
            raise RuntimeError("未发现 Clash Verge 或 FlClash 当前激活订阅，请指定订阅 YAML。")
    mihomo = mihomo_bin or find_mihomo_binary()
    if not mihomo:
        raise RuntimeError("未找到 Mihomo 可执行文件。")

    async with MihomoSandbox(
        profile_path=profile_path,
        mihomo_bin=mihomo,
        workers=1,
        ip_version=ip_version,
        clash_dir=clash_dir,
    ) as sandbox:
        await sandbox.select_node(0, node_name)
        return await run_single_deep_probe(
            proxy=sandbox.worker_proxy_url(0),
            target_label=f"节点: {node_name}",
            timeout=timeout,
            appengine_url=appengine_url,
            maps_key=maps_key,
            track_state=False,
            job_id=job_id,
            on_event=on_event,
        )


class ManagedJob:
    """单个后台任务的事件历史与多订阅者 SSE 扇出队列。"""

    def __init__(self, job_id: str, kind: str) -> None:
        self.job_id = job_id
        self.kind = kind
        self.status: str = "running"
        self.cancel_event = asyncio.Event()
        self.task: asyncio.Task[Any] | None = None
        self.history: list[ScanEvent] = []
        self.subscribers: list[asyncio.Queue[ScanEvent | None]] = []
        self.created_at = time.time()

    async def publish(self, event: ScanEvent) -> None:
        self.history.append(event)
        if event.event == "completed":
            self.status = "completed"
        elif event.event == "cancelled":
            self.status = "cancelled"
        elif event.event == "error":
            self.status = "error"
        for q in list(self.subscribers):
            await q.put(event)
        if event.event in ("completed", "cancelled", "error"):
            for q in list(self.subscribers):
                await q.put(None)

    def subscribe(self) -> asyncio.Queue[ScanEvent | None]:
        q: asyncio.Queue[ScanEvent | None] = asyncio.Queue()
        for ev in self.history:
            q.put_nowait(ev)
        if self.status != "running":
            q.put_nowait(None)
        else:
            self.subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[ScanEvent | None]) -> None:
        if q in self.subscribers:
            self.subscribers.remove(q)


class BatchJobManager:
    """Web 控制台后台任务管理器（防止多个沙盒任务互相抢资源，支持重连回放与秒级取消）。"""

    def __init__(self) -> None:
        self.jobs: dict[str, ManagedJob] = {}
        self._active_batch_id: str | None = None

    def get_job(self, job_id: str) -> ManagedJob | None:
        return self.jobs.get(job_id)

    def active_batch_job(self) -> ManagedJob | None:
        if not self._active_batch_id:
            return None
        job = self.jobs.get(self._active_batch_id)
        if job and job.status == "running":
            return job
        self._active_batch_id = None
        return None

    def start_job(
        self,
        kind: str,
        coro_factory: Callable[[str, asyncio.Event, EventCallback], Awaitable[Any]],
        *,
        exclusive_batch: bool = False,
        cleanup_cb: Callable[[], None] | None = None,
    ) -> ManagedJob:
        if exclusive_batch and self.active_batch_job() is not None:
            raise RuntimeError("已有正在运行的批量扫描任务，请等待完成或先点击停止。")

        job_id = _new_run_id(kind)
        job = ManagedJob(job_id=job_id, kind=kind)
        self.jobs[job_id] = job
        if exclusive_batch:
            self._active_batch_id = job_id

        async def _runner() -> None:
            try:
                await coro_factory(job_id, job.cancel_event, job.publish)
            except asyncio.CancelledError:
                if job.status == "running":
                    await job.publish(
                        ScanEvent(event="cancelled", job_id=job_id, ts=time.time(), data={"message": "任务已取消"})
                    )
            except Exception as exc:
                await job.publish(
                    ScanEvent(event="error", job_id=job_id, ts=time.time(), data={"error": str(exc)})
                )
            finally:
                if self._active_batch_id == job_id:
                    self._active_batch_id = None
                if cleanup_cb:
                    try:
                        cleanup_cb()
                    except Exception:
                        pass
                # 仅保留最近 20 个任务内存缓存，避免长期运行内存增长
                if len(self.jobs) > 20:
                    finished = [k for k, v in sorted(self.jobs.items(), key=lambda kv: kv[1].created_at) if v.status != "running"]
                    for old_id in finished[: len(self.jobs) - 20]:
                        self.jobs.pop(old_id, None)

        job.task = asyncio.create_task(_runner())
        return job

    def cancel_job(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or job.status != "running":
            return False
        job.cancel_event.set()
        if job.task and not job.task.done():
            job.task.cancel()
        return True
