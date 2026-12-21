import { CheckCircle2, Layers, Ban } from "lucide-react";
import type { BatchReport, NodeResult } from "../../api/types";
import type { ClientMasker } from "../../utils/mask";

interface ClustersViewProps {
  report: BatchReport | null;
  masker: ClientMasker;
  onSelectNode: (node: NodeResult) => void;
  onKeepBestPerCluster: (keepNodes: string[]) => void;
  onExcludeClusterNodes: (excludeNodes: string[]) => void;
}

const VERDICT_BAR_COLOR: Record<string, string> = {
  CLEAN: "bg-emerald-500",
  PARTIAL_CN: "bg-rose-500",
  RESTRICTED: "bg-orange-500",
  INCOMPLETE: "bg-amber-400",
  SPLIT: "bg-violet-500",
  ERROR: "bg-slate-400",
};

export function ClustersView({
  report,
  masker,
  onSelectNode,
  onKeepBestPerCluster,
  onExcludeClusterNodes,
}: ClustersViewProps) {
  if (!report) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-400 dark:border-slate-700 dark:bg-slate-900">
        请先运行一次 Clash 全节点批量体检，或从历史批次加载报告。
      </div>
    );
  }

  const nodeMap = new Map(report.nodes.map((n) => [n.node, n]));
  const clusters = report.shared_google_exit_clusters;

  const handleDedupAll = () => {
    const keep: string[] = [];
    const clusteredSet = new Set<string>();
    for (const cl of clusters) {
      for (const name of cl.nodes) clusteredSet.add(name);
      const cleanCandidates = cl.nodes
        .map((name) => nodeMap.get(name))
        .filter((x): x is NodeResult => !!x && x.verdict === "CLEAN")
        .sort((a, b) => (a.delay_ms ?? 999999) - (b.delay_ms ?? 999999));
      if (cleanCandidates[0]) keep.push(cleanCandidates[0].node);
    }
    for (const n of report.nodes) {
      if (n.verdict === "CLEAN" && !clusteredSet.has(n.node)) keep.push(n.node);
    }
    onKeepBestPerCluster(keep);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-2.5">
          <Layers className="h-5 w-5 text-sky-600 dark:text-sky-400" />
          <div>
            <h2 className="text-sm font-semibold">共享谷歌出口聚合检测</h2>
            <p className="text-xs text-slate-500">
              识别机场后端共享同一落地 IP 的节点簇（共发现 {clusters.length} 个共享出口簇）。
            </p>
          </div>
        </div>
        {clusters.length > 0 && (
          <button
            onClick={handleDedupAll}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            一键去重优选（每共享出口仅保留最低延迟纯净节点）
          </button>
        )}
      </div>

      {clusters.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">
          本次扫描未检测到多个节点共享同一谷歌出口 IP。
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {clusters.map((cl) => (
            <div
              key={cl.cluster_id}
              className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {cl.cluster_id}
                    </span>
                    <span className="font-mono text-sm font-semibold">{masker.ip(cl.google_seen_ip)}</span>
                  </div>
                  <div className="mt-1 text-xs text-slate-500">共 {cl.count} 个节点共享该谷歌出口</div>
                </div>
                <button
                  onClick={() => onExcludeClusterNodes(cl.nodes)}
                  className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2.5 py-1 text-[11px] font-medium text-rose-600 hover:bg-rose-500/10 dark:text-rose-400"
                >
                  <Ban className="h-3 w-3" />
                  整簇移出白名单
                </button>
              </div>

              <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                {Object.entries(cl.verdicts).map(([verdict, cnt]) => (
                  <div
                    key={verdict}
                    className={VERDICT_BAR_COLOR[verdict] ?? "bg-slate-400"}
                    style={{ width: `${(cnt / cl.count) * 100}%` }}
                    title={`${verdict}: ${cnt}`}
                  />
                ))}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {cl.nodes.map((name) => {
                  const node = nodeMap.get(name);
                  const dot = node ? VERDICT_BAR_COLOR[node.verdict] : "bg-slate-400";
                  return (
                    <button
                      key={name}
                      onClick={() => node && onSelectNode(node)}
                      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] hover:border-sky-400 dark:border-slate-700 dark:bg-slate-950"
                    >
                      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
                      <span className="max-w-[200px] truncate">{masker.node(name)}</span>
                      {node?.delay_ms != null && (
                        <span className="font-mono text-[10px] text-slate-400">{node.delay_ms}ms</span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
