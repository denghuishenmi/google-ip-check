import { useEffect, useState } from "react";
import { Download, GitCompareArrows, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type { BatchDiffReport, BatchSummaryRow } from "../../api/types";
import type { ClientMasker } from "../../utils/mask";

interface HistoryViewProps {
  batches: BatchSummaryRow[];
  activeRunId: string | null;
  masker: ClientMasker;
  onLoadBatch: (runId: string) => void;
  onDeleteBatch: (runId: string) => void;
  onExportRun: (runId: string, format: "html" | "md" | "json") => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
}

export function HistoryView({
  batches,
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
    <div className="space-y-4">
      {/* 跨批次对比器 */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center gap-2.5">
          <GitCompareArrows className="h-4 w-4 text-sky-600" />
          <span className="text-sm font-semibold">跨批次漂移对比</span>
          <select
            value={baseId}
            onChange={(e) => setBaseId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">选择基线批次</option>
            {batches.map((b) => (
              <option key={b.run_id} value={b.run_id}>
                {b.generated_at} · {b.profile_name} (纯净 {b.counts.CLEAN})
              </option>
            ))}
          </select>
          <span className="text-xs text-slate-400">→</span>
          <select
            value={targetId}
            onChange={(e) => setTargetId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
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
            className="rounded-lg bg-sky-600 px-3 py-1 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-40"
          >
            对比漂移
          </button>
        </div>

        {diff && (
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
            {[
              { title: "高危回归：新送中(CN)", items: diff.regressed_to_cn, cls: "border-rose-500/30 bg-rose-500/5 text-rose-700 dark:text-rose-300" },
              { title: "恢复全线真纯净", items: diff.became_clean, cls: "border-emerald-500/30 bg-emerald-500/5 text-emerald-700 dark:text-emerald-300" },
              { title: "核心地区变化", items: diff.region_changed, cls: "border-violet-500/30 bg-violet-500/5 text-violet-700 dark:text-violet-300" },
              { title: "延迟显著波动", items: diff.delay_changes, cls: "border-amber-500/30 bg-amber-500/5 text-amber-700 dark:text-amber-300" },
              { title: "新增节点", items: diff.added, cls: "border-sky-500/30 bg-sky-500/5 text-sky-700 dark:text-sky-300" },
              { title: "下线/过滤节点", items: diff.removed, cls: "border-slate-300 bg-slate-50 text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300" },
            ]
              .filter((g) => g.items.length > 0)
              .map((g) => (
                <div key={g.title} className={`rounded-lg border p-3 ${g.cls}`}>
                  <div className="mb-1.5 text-xs font-semibold">
                    {g.title} ({g.items.length})
                  </div>
                  <div className="max-h-40 space-y-1 overflow-y-auto text-[11px]">
                    {g.items.map((item) => (
                      <div key={item.node} className="flex justify-between gap-2">
                        <span className="truncate font-medium">{masker.node(item.node)}</span>
                        <span className="shrink-0 opacity-85">{masker.text(item.detail)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>

      {/* 历史批次表 */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold dark:border-slate-800">
          历史扫描快照（SQLite 本地持久化，共 {batches.length} 条）
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/80">
              <tr className="border-b border-slate-200 dark:border-slate-700">
                <th className="px-4 py-2 font-semibold">时间</th>
                <th className="px-4 py-2 font-semibold">订阅</th>
                <th className="px-4 py-2 font-semibold">总数</th>
                <th className="px-4 py-2 font-semibold text-emerald-600">纯净</th>
                <th className="px-4 py-2 font-semibold text-rose-600">送中</th>
                <th className="px-4 py-2 font-semibold text-orange-600">受限</th>
                <th className="px-4 py-2 font-semibold">耗时</th>
                <th className="px-4 py-2 text-right font-semibold">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {batches.map((b) => (
                <tr key={b.run_id} className={b.run_id === activeRunId ? "bg-sky-500/5" : "hover:bg-slate-50 dark:hover:bg-slate-800/40"}>
                  <td className="px-4 py-2.5 font-mono tabular-nums whitespace-nowrap">{b.generated_at}</td>
                  <td className="px-4 py-2.5">
                    {b.profile_name}
                    {b.is_retry && <span className="ml-1.5 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-700 dark:text-amber-300">重测</span>}
                    {b.cancelled && <span className="ml-1.5 rounded bg-slate-200 px-1.5 py-0.5 text-[10px] text-slate-600 dark:bg-slate-700 dark:text-slate-300">中断</span>}
                  </td>
                  <td className="px-4 py-2.5 font-mono tabular-nums">{b.total_tested}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold tabular-nums text-emerald-600">{b.counts.CLEAN}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold tabular-nums text-rose-600">{b.counts.PARTIAL_CN}</td>
                  <td className="px-4 py-2.5 font-mono tabular-nums text-orange-600">{b.counts.RESTRICTED}</td>
                  <td className="px-4 py-2.5 font-mono tabular-nums text-slate-500">{b.elapsed_seconds}s</td>
                  <td className="px-4 py-2.5 text-right whitespace-nowrap">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        onClick={() => onLoadBatch(b.run_id)}
                        className="rounded border border-slate-200 px-2 py-0.5 hover:bg-white dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        加载
                      </button>
                      <button
                        onClick={() => onExportRun(b.run_id, "html")}
                        className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 hover:bg-white dark:border-slate-700 dark:hover:bg-slate-800"
                        title="导出静态 HTML（跟随顶部脱敏开关）"
                      >
                        <Download className="h-3 w-3" />
                        HTML
                      </button>
                      <button
                        onClick={() => onDeleteBatch(b.run_id)}
                        className="rounded p-1 text-slate-400 hover:bg-rose-500/10 hover:text-rose-600"
                        title="删除记录"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {batches.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-slate-400">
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
