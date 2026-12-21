import { useEffect, useState } from "react";
import { Download, GitCompareArrows, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type { BatchDiffReport, BatchSummaryRow, HistoryTrendPoint } from "../../api/types";
import { TrendAreaChart } from "../../components/Charts";
import { PageHeader } from "../../components/PageHeader";
import type { ClientMasker } from "../../utils/mask";

interface HistoryViewProps {
  batches: BatchSummaryRow[];
  trends: HistoryTrendPoint[];
  activeRunId: string | null;
  masker: ClientMasker;
  onLoadBatch: (runId: string) => void;
  onDeleteBatch: (runId: string) => void;
  onExportRun: (runId: string, format: "html" | "md" | "json") => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
}

export function HistoryView({
  batches,
  trends,
  activeRunId,
  masker,
  onLoadBatch,
  onDeleteBatch,
  onExportRun,
  onNotify,
}: HistoryViewProps) {
  const [baseId, setBaseId] = useState(batches[1]?.run_id ?? "");
  const [targetId, setTargetId] = useState(batches[0]?.run_id ?? "");
  const [diff, setDiff] = useState<BatchDiffReport | null>(null);

  useEffect(() => {
    if (!targetId && batches[0]) setTargetId(batches[0].run_id);
    if (!baseId && batches[1]) setBaseId(batches[1].run_id);
  }, [batches, baseId, targetId]);

  const handleCompare = async () => {
    if (!baseId || !targetId) return;
    try {
      const res = await api.diffBatches(baseId, targetId);
      setDiff(res);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : "对比失败", "err");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="05 / HISTORY & DRIFT"
        title="历史批次趋势与漂移对比"
        subtitle="基于本地 SQLite 持久化快照，持续追踪订阅纯净率波动与高危「纯净 → 送中」回归告警。"
      />

      {/* 跨批次纯净率与送中率趋势图 */}
      <div className="swiss-card p-5">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">纯净率与送中率历史走势</h2>
            <p className="text-xs text-[var(--text-muted)]">悬停数据点可查看对应批次的精确比例与中位延迟</p>
          </div>
          <span className="font-mono text-[11px] text-[var(--text-muted)]">最近 {trends.length} 个批次</span>
        </div>
        <TrendAreaChart points={trends} />
      </div>

      {/* 跨批次漂移对比器 */}
      <div className="swiss-card space-y-4 p-5">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <GitCompareArrows className="h-4 w-4 text-[var(--text-muted)]" />
            <span>跨批次漂移对比</span>
          </div>
          <select
            value={baseId}
            onChange={(e) => setBaseId(e.target.value)}
            className="swiss-input px-3 py-1.5 text-xs"
          >
            <option value="">选择基线批次</option>
            {batches.map((b) => (
              <option key={b.run_id} value={b.run_id}>
                {b.generated_at} · {b.profile_name} (纯净 {b.counts.CLEAN})
              </option>
            ))}
          </select>
          <span className="font-mono text-xs text-[var(--text-muted)]">→</span>
          <select
            value={targetId}
            onChange={(e) => setTargetId(e.target.value)}
            className="swiss-input px-3 py-1.5 text-xs"
          >
            <option value="">选择目标批次</option>
            {batches.map((b) => (
              <option key={b.run_id} value={b.run_id}>
                {b.generated_at} · {b.profile_name} (纯净 {b.counts.CLEAN})
              </option>
            ))}
          </select>
          <button
            disabled={!baseId || !targetId || baseId === targetId}
            onClick={() => void handleCompare()}
            className="swiss-btn-primary px-3.5 py-1.5 text-xs disabled:opacity-40"
          >
            开始对比
          </button>
        </div>

        {diff && (
          <div className="grid grid-cols-1 items-start gap-3 border-t border-[var(--border-hairline)] pt-4 md:grid-cols-2">
            {[
              { key: "regressed", title: "高危回归：新送中(CN)", items: diff.regressed_to_cn, cls: "border-rose-700/25 bg-rose-700/[0.05] text-rose-800 dark:text-rose-300" },
              { key: "clean", title: "恢复全线真纯净", items: diff.became_clean, cls: "border-emerald-700/25 bg-emerald-700/[0.05] text-emerald-800 dark:text-emerald-300" },
              { key: "region", title: "核心地区变化", items: diff.region_changed, cls: "border-violet-700/25 bg-violet-700/[0.05] text-violet-800 dark:text-violet-300" },
              { key: "delay", title: "延迟显著波动", items: diff.delay_changes, cls: "border-amber-600/25 bg-amber-600/[0.05] text-amber-800 dark:text-amber-300" },
              { key: "added", title: "新增节点", items: diff.added, cls: "border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 text-[var(--text-primary)]" },
              { key: "removed", title: "下线 / 过滤节点", items: diff.removed, cls: "border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]" },
            ]
              .filter((g) => g.items.length > 0)
              .map((g) => (
                <div key={g.title} className={`rounded-xl border p-3.5 ${g.cls}`}>
                  <div className="mb-2 text-xs font-semibold">
                    {g.title} ({g.items.length})
                  </div>
                  <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1 text-[11px]">
                    {g.items.map((item) => {
                      const formattedDetail = masker.text(item.detail).replace(/\s*→\s*/g, " → ");
                      if (g.key === "added") {
                        const badgeMap: Array<{ match: RegExp; text: string; cls: string }> = [
                          { match: /CLEAN|真纯净/, text: "真纯净", cls: "bg-emerald-700/12 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300" },
                          { match: /PARTIAL_CN|送中/, text: "已送中", cls: "bg-rose-700/12 text-rose-800 dark:bg-rose-400/15 dark:text-rose-300" },
                          { match: /RESTRICTED|受限/, text: "已受限", cls: "bg-orange-600/12 text-orange-800 dark:bg-orange-400/15 dark:text-orange-300" },
                          { match: /INCOMPLETE|超时/, text: "超时", cls: "bg-amber-600/12 text-amber-800 dark:bg-amber-400/15 dark:text-amber-300" },
                          { match: /SPLIT|分裂/, text: "分裂", cls: "bg-violet-700/12 text-violet-800 dark:bg-violet-400/15 dark:text-violet-300" },
                          { match: /ERROR|不可用/, text: "不可用", cls: "bg-stone-500/12 text-[var(--text-muted)]" },
                        ];
                        const badge = badgeMap.find((b) => b.match.test(item.detail)) ?? null;
                        return (
                          <div key={item.node} className="flex items-center justify-between gap-2">
                            <span className="truncate font-medium text-[var(--text-primary)]">{masker.node(item.node)}</span>
                            {badge ? (
                              <span className={`shrink-0 rounded-full px-2 py-[1px] font-mono text-[10px] font-semibold ${badge.cls}`}>
                                {badge.text}
                              </span>
                            ) : (
                              <span className="shrink-0 font-mono text-[var(--text-muted)]">{formattedDetail}</span>
                            )}
                          </div>
                        );
                      }
                      return (
                        <div key={item.node} className="flex justify-between gap-2">
                          <span className="truncate font-medium">{masker.node(item.node)}</span>
                          <span className="shrink-0 font-mono opacity-85">{formattedDetail}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>

      {/* 历史快照表 */}
      <div className="swiss-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-5 py-3.5">
          <span className="text-sm font-semibold text-[var(--text-primary)]">历史扫描快照</span>
          <span className="font-mono text-[11px] text-[var(--text-muted)]">SQLite 本地存储 · 共 {batches.length} 条</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/80">
              <tr className="font-mono text-[11px] text-[var(--text-muted)]">
                <th className="px-5 py-2.5 font-semibold">时间</th>
                <th className="px-4 py-2.5 font-semibold">订阅</th>
                <th className="px-4 py-2.5 font-semibold">健康度</th>
                <th className="px-4 py-2.5 font-semibold text-emerald-700 dark:text-emerald-400">纯净</th>
                <th className="px-4 py-2.5 font-semibold text-rose-700 dark:text-rose-400">送中</th>
                <th className="px-4 py-2.5 font-semibold">中位延迟</th>
                <th className="px-4 py-2.5 font-semibold">耗时</th>
                <th className="px-5 py-2.5 text-right font-semibold">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)]">
              {batches.map((b) => {
                const rate = b.clean_rate ?? (b.total_tested > 0 ? Math.round((b.counts.CLEAN / b.total_tested) * 1000) / 10 : 0);
                const active = b.run_id === activeRunId;
                return (
                  <tr
                    key={b.run_id}
                    className={`transition ${
                      active ? "bg-[var(--bg-subtle)]/80" : "hover:bg-[var(--bg-hover)]/60"
                    }`}
                  >
                    <td className="px-5 py-3 font-mono tabular-nums whitespace-nowrap text-[var(--text-primary)]">
                      {b.generated_at}
                    </td>
                    <td className="px-4 py-3 text-[var(--text-primary)]">
                      <span className="font-medium">{b.profile_name}</span>
                      {b.is_retry && (
                        <span className="ml-1.5 rounded-md bg-amber-600/12 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:text-amber-300">
                          重测
                        </span>
                      )}
                      {b.cancelled && (
                        <span className="ml-1.5 rounded-md bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[10px] text-[var(--text-muted)]">
                          中断
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                          <div className="h-full rounded-full bg-emerald-600 dark:bg-emerald-400" style={{ width: `${Math.min(100, rate)}%` }} />
                        </div>
                        <span className="font-mono text-[11px] tabular-nums text-[var(--text-secondary)]">{rate.toFixed(1)}%</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                      {b.counts.CLEAN}
                      <span className="font-normal text-[var(--text-muted)]">/{b.total_tested}</span>
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                      {b.counts.PARTIAL_CN}
                    </td>
                    <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-secondary)]">
                      {b.median_delay_ms != null ? `${b.median_delay_ms}ms` : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono tabular-nums text-[var(--text-muted)]">{b.elapsed_seconds.toFixed(1)}s</td>
                    <td className="px-5 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => onLoadBatch(b.run_id)}
                          className="swiss-btn-secondary px-2.5 py-1 text-[11px]"
                        >
                          {active ? "当前" : "加载"}
                        </button>
                        <button
                          onClick={() => onExportRun(b.run_id, "html")}
                          className="swiss-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-[11px]"
                          title="导出静态 HTML（跟随左侧脱敏开关）"
                        >
                          <Download className="h-3 w-3" />
                          HTML
                        </button>
                        <button
                          onClick={() => onDeleteBatch(b.run_id)}
                          className="rounded-lg p-1.5 text-[var(--text-muted)] transition hover:bg-rose-600/10 hover:text-rose-700 dark:hover:text-rose-400"
                          title="删除记录"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {batches.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-5 py-14 text-center text-xs text-[var(--text-muted)]">
                    暂无历史批次记录。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
