"""批量报告聚合统计与跨批次趋势序列计算（纯函数，Web / Rich / Textual 三端复用）。"""

from __future__ import annotations

from ..models import BatchAnalytics, BatchReport, HistoryTrendPoint, LatencyStats, NodeResult, RegionStat


def _percentile(sorted_vals: list[int], pct: float) -> int | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = (len(sorted_vals) - 1) * pct
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return round(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac)


def _node_region_code(node: NodeResult) -> str:
    for code in (node.cf_loc, node.accounts, node.gemini, node.youtube, node.policies, node.play):
        if code and code.strip():
            return code.strip().upper()
    return "UNK"


def compute_batch_analytics(report: BatchReport) -> BatchAnalytics:
    """根据 BatchReport 的节点列表计算健康率、送中率、地区分布与延迟分位。"""
    nodes = report.nodes
    total = report.total_tested or len(nodes)
    counts = report.counts

    if total > 0:
        clean_rate = round((counts.CLEAN / total) * 100, 1)
        cn_rate = round((counts.PARTIAL_CN / total) * 100, 1)
        available_rate = round(((total - counts.ERROR) / total) * 100, 1)
    else:
        clean_rate = 0.0
        cn_rate = 0.0
        available_rate = 0.0

    delays: list[int] = []
    fast = medium = slow = timeout = 0
    seen_google_ips: set[str] = set()
    region_buckets: dict[str, dict[str, object]] = {}

    for n in nodes:
        if n.google_seen_ip:
            seen_google_ips.add(n.google_seen_ip)

        if n.delay_ms is None:
            timeout += 1
        else:
            d = int(n.delay_ms)
            delays.append(d)
            if d < 180:
                fast += 1
            elif d <= 350:
                medium += 1
            else:
                slow += 1

        rc = _node_region_code(n)
        if rc == "UNK" and n.verdict == "ERROR":
            continue
        bucket = region_buckets.setdefault(
            rc,
            {"total": 0, "clean": 0, "partial_cn": 0, "delays": []},
        )
        bucket["total"] = int(bucket["total"]) + 1
        if n.verdict == "CLEAN":
            bucket["clean"] = int(bucket["clean"]) + 1
        elif n.verdict == "PARTIAL_CN":
            bucket["partial_cn"] = int(bucket["partial_cn"]) + 1
        if n.delay_ms is not None:
            cast_delays = bucket["delays"]
            if isinstance(cast_delays, list):
                cast_delays.append(int(n.delay_ms))

    delays.sort()
    latency = LatencyStats(
        min_ms=delays[0] if delays else None,
        median_ms=_percentile(delays, 0.5),
        p95_ms=_percentile(delays, 0.95),
        avg_ms=round(sum(delays) / len(delays)) if delays else None,
        fast_count=fast,
        medium_count=medium,
        slow_count=slow,
        timeout_count=timeout,
    )

    top_regions: list[RegionStat] = []
    for rc, b in sorted(
        region_buckets.items(),
        key=lambda kv: (-int(kv[1]["clean"]), -int(kv[1]["total"]), kv[0]),
    )[:8]:
        r_delays = b["delays"] if isinstance(b["delays"], list) else []
        top_regions.append(
            RegionStat(
                code=rc,
                total=int(b["total"]),
                clean=int(b["clean"]),
                partial_cn=int(b["partial_cn"]),
                avg_delay_ms=round(sum(r_delays) / len(r_delays)) if r_delays else None,
            )
        )

    return BatchAnalytics(
        clean_rate=clean_rate,
        cn_rate=cn_rate,
        available_rate=available_rate,
        unique_google_exits=len(seen_google_ips),
        shared_cluster_count=len(report.shared_google_exit_clusters),
        top_regions=top_regions,
        latency=latency,
    )


def ensure_batch_analytics(report: BatchReport) -> BatchReport:
    """若旧历史记录缺少 analytics 字段，则现场补算并挂载。"""
    if report.analytics is None:
        report.analytics = compute_batch_analytics(report)
    return report


def build_history_trends(reports: list[BatchReport]) -> list[HistoryTrendPoint]:
    """将多条批次报告转换为按时间正序排列的趋势折线序列。"""
    ordered = sorted(reports, key=lambda r: (r.generated_at, r.run_id))
    points: list[HistoryTrendPoint] = []
    for rep in ordered:
        ensure_batch_analytics(rep)
        an = rep.analytics or compute_batch_analytics(rep)
        points.append(
            HistoryTrendPoint(
                run_id=rep.run_id,
                generated_at=rep.generated_at,
                profile_name=rep.profile_name,
                total_tested=rep.total_tested,
                clean=rep.counts.CLEAN,
                partial_cn=rep.counts.PARTIAL_CN,
                restricted=rep.counts.RESTRICTED,
                clean_rate=an.clean_rate,
                cn_rate=an.cn_rate,
                median_delay_ms=an.latency.median_ms,
                elapsed_seconds=rep.elapsed_seconds,
            )
        )
    return points
