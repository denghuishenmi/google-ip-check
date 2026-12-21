"""跨批次历史漂移对比算法。"""

from __future__ import annotations

from ..models import BatchDiffReport, BatchReport, NodeDiffEntry, NodeResult


def _regions(n: NodeResult) -> dict[str, str | None]:
    return {
        "accounts": n.accounts,
        "policies": n.policies,
        "play": n.play,
        "gemini": n.gemini,
        "youtube": n.youtube,
        "home": n.home,
        "cf": n.cf_loc,
    }


def diff_batch_reports(base: BatchReport, target: BatchReport) -> BatchDiffReport:
    base_map = {n.node: n for n in base.nodes}
    target_map = {n.node: n for n in target.nodes}

    regressed_to_cn: list[NodeDiffEntry] = []
    became_clean: list[NodeDiffEntry] = []
    restricted_changes: list[NodeDiffEntry] = []
    region_changed: list[NodeDiffEntry] = []
    delay_changes: list[NodeDiffEntry] = []
    added: list[NodeDiffEntry] = []
    removed: list[NodeDiffEntry] = []

    for name, curr in target_map.items():
        if name not in base_map:
            added.append(
                NodeDiffEntry(
                    node=name,
                    new_verdict=curr.verdict,
                    new_regions=_regions(curr),
                    new_delay_ms=curr.delay_ms,
                    detail=f"新增节点（当前评级: {curr.verdict_label}）",
                )
            )
            continue

        prev = base_map[name]
        entry = NodeDiffEntry(
            node=name,
            old_verdict=prev.verdict,
            new_verdict=curr.verdict,
            old_regions=_regions(prev),
            new_regions=_regions(curr),
            old_delay_ms=prev.delay_ms,
            new_delay_ms=curr.delay_ms,
        )

        if prev.verdict != "PARTIAL_CN" and curr.verdict == "PARTIAL_CN":
            regressed_to_cn.append(
                entry.model_copy(update={"detail": f"高危：{prev.verdict_label} → {curr.verdict_label}"})
            )
        elif prev.verdict != "CLEAN" and curr.verdict == "CLEAN":
            became_clean.append(
                entry.model_copy(update={"detail": f"恢复：{prev.verdict_label} → {curr.verdict_label}"})
            )
        elif prev.verdict != curr.verdict:
            restricted_changes.append(
                entry.model_copy(update={"detail": f"评级变动：{prev.verdict_label} → {curr.verdict_label}"})
            )

        prev_reg = _regions(prev)
        curr_reg = _regions(curr)
        changed_cols = [
            f"{k}: {prev_reg[k] or '-'}→{curr_reg[k] or '-'}"
            for k in ("accounts", "policies", "gemini", "youtube")
            if prev_reg[k] != curr_reg[k]
        ]
        if changed_cols:
            region_changed.append(entry.model_copy(update={"detail": "；".join(changed_cols)}))

        if prev.delay_ms is not None and curr.delay_ms is not None:
            delta = curr.delay_ms - prev.delay_ms
            if abs(delta) >= 120 and (
                (prev.delay_ms > 0 and curr.delay_ms / prev.delay_ms >= 1.8)
                or (curr.delay_ms > 0 and prev.delay_ms / curr.delay_ms >= 1.8)
            ):
                sign = "+" if delta > 0 else ""
                delay_changes.append(
                    entry.model_copy(update={"detail": f"延迟波动：{prev.delay_ms}ms → {curr.delay_ms}ms ({sign}{delta}ms)"})
                )

    for name, prev in base_map.items():
        if name not in target_map:
            removed.append(
                NodeDiffEntry(
                    node=name,
                    old_verdict=prev.verdict,
                    old_regions=_regions(prev),
                    old_delay_ms=prev.delay_ms,
                    detail=f"节点已下线/被过滤（原评级: {prev.verdict_label}）",
                )
            )

    return BatchDiffReport(
        base_run_id=base.run_id,
        target_run_id=target.run_id,
        base_at=base.generated_at,
        target_at=target.generated_at,
        base_profile=base.profile_name,
        target_profile=target.profile_name,
        regressed_to_cn=regressed_to_cn,
        became_clean=became_clean,
        restricted_changes=restricted_changes,
        region_changed=region_changed,
        delay_changes=delay_changes,
        added=added,
        removed=removed,
    )
