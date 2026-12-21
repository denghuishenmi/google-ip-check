import { Ban, CheckCircle2, Layers } from "lucide-react";
import type { BatchReport, NodeResult } from "../../api/types";
import { PageHeader } from "../../components/PageHeader";
import type { ClientMasker } from "../../utils/mask";

interface ClustersViewProps {
  report: BatchReport | null;
  selectedNodes: Set<string>;
  masker: ClientMasker;
  onSelectNode: (node: NodeResult) => void;
  onKeepBestPerCluster: (keepNodes: string[]) => void;
  onExcludeClusterNodes: (excludeNodes: string[]) => void;
}

const VERDICT_BAR_COLOR: Record<string, string> = {
  CLEAN: "bg-emerald-600 dark:bg-emerald-400",
  PARTIAL_CN: "bg-rose-600 dark:bg-rose-400",
  RESTRICTED: "bg-orange-500 dark:bg-orange-400",
  INCOMPLETE: "bg-amber-500 dark:bg-amber-400",
  SPLIT: "bg-violet-600 dark:bg-violet-400",
  ERROR: "bg-stone-300 dark:bg-stone-600",
};

export function ClustersView({
  report,
  selectedNodes,
  masker,
  onSelectNode,
  onKeepBestPerCluster,
  onExcludeClusterNodes,
}: ClustersViewProps) {
  if (!report) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="03 / SHARED EXIT CLUSTERS"
          title="共享谷歌出口聚类分析"
          subtitle="识别机场在服务端将多个节点统一导向同一落地地址的聚合簇，定位集中送中风险。"
        />
        <div className="swiss-card flex flex-col items-center justify-center gap-2 p-14 text-center">
          <Layers className="h-7 w-7 text-[var(--text-muted)]" />
          <div className="text-sm font-medium text-[var(--text-primary)]">尚无批次数据</div>
          <p className="text-xs text-[var(--text-muted)]">请先在批量体检台运行一次扫描，或从历史趋势中加载快照。</p>
        </div>
      </div>
    );
  }

  const nodeMap = new Map(report.nodes.map((n) => [n.node, n]));
  const clusters = report.shared_google_exit_clusters;
  const totalClusteredNodes = clusters.reduce((acc, c) => acc + c.count, 0);
  const cnClusters = clusters.filter((c) => (c.verdicts.PARTIAL_CN ?? 0) > 0).length;
  const cleanClusters = clusters.filter((c) => (c.verdicts.CLEAN ?? 0) === c.count).length;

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
    <div className="space-y-6">
      <PageHeader
        eyebrow="03 / SHARED EXIT CLUSTERS"
        title="共享谷歌出口聚类分析"
        subtitle="自动归并共享同一谷歌所见出口地址的节点簇，快速看清机场后端共享落地的送中范围并一键去重优选。"
        actions={
          clusters.length > 0 ? (
            <div className="flex items-center gap-2.5">
              <span className="hidden text-[11px] text-[var(--text-muted)] sm:inline">每簇仅留最快纯净节点</span>
              <button
                onClick={handleDedupAll}
                className="swiss-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                一键去重优选
              </button>
            </div>
          ) : undefined
        }
      />

      {/* 顶部三栏汇总统计 */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="swiss-card p-5">
          <div className="text-[11px] font-medium text-[var(--text-muted)]">检出共享出口簇</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold tabular-nums text-[var(--text-primary)]">{clusters.length}</span>
            <span className="text-xs text-[var(--text-muted)]">涉及 {totalClusteredNodes} / {report.total_tested} 个节点</span>
          </div>
        </div>
        <div className="swiss-card p-5">
          <div className="text-[11px] font-medium text-[var(--text-muted)]">含送中风险的共享簇</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold tabular-nums text-rose-700 dark:text-rose-400">{cnClusters}</span>
            <span className="text-xs text-[var(--text-muted)]">建议整簇避开谷歌登录</span>
          </div>
        </div>
        <div className="swiss-card p-5">
          <div className="text-[11px] font-medium text-[var(--text-muted)]">全纯净共享出口簇</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">{cleanClusters}</span>
            <span className="text-xs text-[var(--text-muted)]">可作为纯净池主备互换</span>
          </div>
        </div>
      </div>

      {clusters.length === 0 ? (
        <div className="swiss-card p-12 text-center text-xs text-[var(--text-muted)]">
          本次扫描未检测到多个节点共享同一谷歌出口地址。
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {clusters.map((cl) => {
            const isAllCn = (cl.verdicts.PARTIAL_CN ?? 0) === cl.count;
            const isAllClean = (cl.verdicts.CLEAN ?? 0) === cl.count;
            const statusTag = isAllClean
              ? { text: "全簇纯净", cls: "bg-emerald-700/[0.09] text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300" }
              : isAllCn
                ? { text: "全簇已送中", cls: "bg-rose-700/[0.09] text-rose-800 dark:bg-rose-400/15 dark:text-rose-300" }
                : { text: "混合状态", cls: "bg-amber-600/[0.1] text-amber-800 dark:bg-amber-400/15 dark:text-amber-300" };

            const sortedMemberNames = [...cl.nodes].sort((a, b) => {
              const na = nodeMap.get(a)?.delay_ms ?? 999999;
              const nb = nodeMap.get(b)?.delay_ms ?? 999999;
              return na - nb;
            });

            const inWhitelistCount = cl.nodes.filter((name) => selectedNodes.has(name)).length;

            return (
              <div key={cl.cluster_id} className="swiss-card flex flex-col gap-4 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--text-secondary)]">
                        {cl.cluster_id}
                      </span>
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${statusTag.cls}`}>
                        {statusTag.text}
                      </span>
                      <span className="font-mono text-[11px] text-[var(--text-muted)]">{cl.count} 个节点共享</span>
                    </div>
                    <div
                      className="truncate font-mono text-sm font-semibold text-[var(--text-primary)]"
                      title={masker.ip(cl.google_seen_ip)}
                    >
                      {masker.ip(cl.google_seen_ip)}
                    </div>
                  </div>

                  {inWhitelistCount > 0 ? (
                    <button
                      onClick={() => onExcludeClusterNodes(cl.nodes)}
                      className="swiss-btn-secondary inline-flex shrink-0 items-center gap-1 px-2.5 py-1.5 text-[11px] text-rose-700 hover:border-rose-500/40 dark:text-rose-400"
                    >
                      <Ban className="h-3 w-3" />
                      移出白名单 ({inWhitelistCount})
                    </button>
                  ) : isAllCn ? (
                    <span className="inline-flex shrink-0 items-center rounded-lg border border-rose-700/20 bg-rose-700/[0.06] px-2.5 py-1.5 text-[11px] font-medium text-rose-700 dark:border-rose-400/20 dark:bg-rose-400/10 dark:text-rose-300">
                      已自动排除
                    </span>
                  ) : (
                    <span className="inline-flex shrink-0 items-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1.5 text-[11px] text-[var(--text-muted)]">
                      未入选白名单
                    </span>
                  )}
                </div>

                {/* 簇内评级分布比例条 */}
                <div className="flex h-2 w-full gap-[2px] overflow-hidden rounded-full bg-[var(--bg-subtle)] p-[1px]">
                  {Object.entries(cl.verdicts).map(([verdict, cnt]) => (
                    <div
                      key={verdict}
                      className={`h-full first:rounded-l-full last:rounded-r-full ${VERDICT_BAR_COLOR[verdict] ?? "bg-stone-400"}`}
                      style={{ width: `${(cnt / cl.count) * 100}%` }}
                      title={`${verdict}: ${cnt}`}
                    />
                  ))}
                </div>

                {/* 按延迟升序的成员芯片 */}
                <div className="flex flex-wrap gap-1.5">
                  {sortedMemberNames.map((name) => {
                    const node = nodeMap.get(name);
                    const dot = node ? VERDICT_BAR_COLOR[node.verdict] : "bg-stone-400";
                    return (
                      <button
                        key={name}
                        onClick={() => node && onSelectNode(node)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 px-2.5 py-1 text-[11px] text-[var(--text-primary)] transition hover:border-[var(--border-strong)] hover:bg-[var(--bg-surface)]"
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
                        <span className="max-w-[190px] truncate">{masker.node(name)}</span>
                        {node?.delay_ms != null && (
                          <span className="font-mono text-[10px] tabular-nums text-[var(--text-muted)]">{node.delay_ms}ms</span>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
