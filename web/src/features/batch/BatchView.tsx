import { useMemo, useState } from "react";
import {
  type ColumnDef,
  type SortingState,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpDown,
  Columns3,
  Copy,
  Download,
  Play,
  RotateCcw,
  Search,
  SlidersHorizontal,
  Sparkles,
  Square,
  Upload,
} from "lucide-react";
import type { BatchReport, EnvInfo, NodeResult, Verdict } from "../../api/types";
import { HealthRing, LatencyBar, StackedDistributionBar } from "../../components/Charts";
import { PageHeader } from "../../components/PageHeader";
import { RegionChip, VERDICT_ACCENT_BAR, VerdictBadge } from "../../components/VerdictBadge";
import type { ClientMasker } from "../../utils/mask";

interface BatchScanParams {
  profile_path: string;
  upload_id: string | null;
  workers: number;
  timeout: number;
  include_regex: string;
  exclude_regex: string;
  ip_version: "ipv4" | "dual" | "ipv6" | "ipv4-prefer" | "ipv6-prefer";
  retry_incomplete: boolean;
  export_reports: boolean;
}

interface BatchViewProps {
  env: EnvInfo | null;
  report: BatchReport | null;
  liveNodes: NodeResult[];
  flashedNode: string | null;
  scanning: boolean;
  progress: { done: number; total: number; currentNode: string; profileName: string };
  diffBadge: { regressedToCn: number; becameClean: number } | null;
  masker: ClientMasker;
  onStartScan: (params: BatchScanParams) => void;
  onCancelScan: () => void;
  onRetryIncomplete: () => void;
  onUploadYaml: (file: File) => Promise<{ upload_id: string; filename: string }>;
  onSelectNode: (node: NodeResult) => void;
  onExport: (format: "html" | "md" | "json") => void;
  onJumpToDiff: () => void;
  onCopyCleanRegex?: () => void;
}

const EMPTY_NODES: NodeResult[] = [];

const VERDICT_PILLS: Array<{ key: Verdict; label: string; dot: string; activeCls: string }> = [
  { key: "CLEAN", label: "真纯净", dot: "bg-emerald-600 dark:bg-emerald-400", activeCls: "border-emerald-700/40 bg-emerald-700/[0.08] text-emerald-800 dark:text-emerald-300" },
  { key: "PARTIAL_CN", label: "已送中", dot: "bg-rose-600 dark:bg-rose-400", activeCls: "border-rose-700/40 bg-rose-700/[0.08] text-rose-800 dark:text-rose-300" },
  { key: "RESTRICTED", label: "受限", dot: "bg-orange-500 dark:bg-orange-400", activeCls: "border-orange-700/40 bg-orange-700/[0.08] text-orange-800 dark:text-orange-300" },
  { key: "INCOMPLETE", label: "超时", dot: "bg-amber-500 dark:bg-amber-400", activeCls: "border-amber-700/40 bg-amber-700/[0.08] text-amber-800 dark:text-amber-300" },
  { key: "SPLIT", label: "分裂", dot: "bg-violet-600 dark:bg-violet-400", activeCls: "border-violet-700/40 bg-violet-700/[0.08] text-violet-800 dark:text-violet-300" },
  { key: "ERROR", label: "不可用", dot: "bg-stone-400 dark:bg-stone-500", activeCls: "border-stone-500/40 bg-stone-500/[0.1] text-stone-700 dark:text-stone-300" },
];

export function BatchView({
  env,
  report,
  liveNodes,
  flashedNode,
  scanning,
  progress,
  diffBadge,
  masker,
  onStartScan,
  onCancelScan,
  onRetryIncomplete,
  onUploadYaml,
  onSelectNode,
  onExport,
  onJumpToDiff,
  onCopyCleanRegex,
}: BatchViewProps) {
  const [profilePath, setProfilePath] = useState(env?.active_profile_path ?? "");
  const [uploaded, setUploaded] = useState<{ upload_id: string; filename: string } | null>(null);
  const [workers, setWorkers] = useState(8);
  const [timeout, setTimeoutVal] = useState(9);
  const [ipVersion, setIpVersion] = useState<BatchScanParams["ip_version"]>("ipv4");
  const [includeRe, setIncludeRe] = useState("");
  const [excludeRe, setExcludeRe] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [verdictFilter, setVerdictFilter] = useState<Verdict | "ALL">("ALL");
  const [searchText, setSearchText] = useState("");
  const [sorting, setSorting] = useState<SortingState>([]);
  const [showColMenu, setShowColMenu] = useState(false);
  // 默认收纳次要列，保证常规宽屏下整表零横向挤压、一眼扫清核心列
  const [columnVisibility, setColumnVisibility] = useState<Record<string, boolean>>({
    home: false,
    google_seen_ip: false,
  });

  const nodesSource = scanning ? liveNodes : (report?.nodes ?? EMPTY_NODES);

  const counts = useMemo(() => {
    const out: Record<Verdict, number> = {
      CLEAN: 0,
      PARTIAL_CN: 0,
      RESTRICTED: 0,
      INCOMPLETE: 0,
      SPLIT: 0,
      ERROR: 0,
    };
    for (const n of nodesSource) out[n.verdict] = (out[n.verdict] ?? 0) + 1;
    return out;
  }, [nodesSource]);

  // 实时兼容计算（扫描中用流式计算，完成后优先采用后端 analytics 聚合）
  const liveStats = useMemo(() => {
    const total = nodesSource.length;
    if (!scanning && report?.analytics) {
      return {
        cleanRate: report.analytics.clean_rate,
        cnRate: report.analytics.cn_rate,
        availableRate: report.analytics.available_rate,
        uniqueExits: report.analytics.unique_google_exits,
        clusterCount: report.analytics.shared_cluster_count,
        topRegions: report.analytics.top_regions,
        minMs: report.analytics.latency.min_ms,
        medianMs: report.analytics.latency.median_ms,
        p95Ms: report.analytics.latency.p95_ms,
      };
    }
    const delays = nodesSource
      .map((n) => n.delay_ms)
      .filter((d): d is number => d != null)
      .sort((a, b) => a - b);
    const exits = new Set(nodesSource.map((n) => n.google_seen_ip).filter(Boolean));
    return {
      cleanRate: total > 0 ? Math.round((counts.CLEAN / total) * 1000) / 10 : 0,
      cnRate: total > 0 ? Math.round((counts.PARTIAL_CN / total) * 1000) / 10 : 0,
      availableRate: total > 0 ? Math.round(((total - counts.ERROR) / total) * 1000) / 10 : 0,
      uniqueExits: exits.size,
      clusterCount: report?.shared_google_exit_clusters.length ?? 0,
      topRegions: [],
      minMs: delays[0] ?? null,
      medianMs: delays.length ? delays[Math.floor(delays.length / 2)] : null,
      p95Ms: delays.length ? delays[Math.min(delays.length - 1, Math.floor(delays.length * 0.95))] : null,
    };
  }, [scanning, report, nodesSource, counts]);

  const filteredData = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return nodesSource.filter((n) => {
      if (verdictFilter !== "ALL" && n.verdict !== verdictFilter) return false;
      if (q) {
        const hay = [
          n.node,
          masker.node(n.node),
          n.cf_loc ?? "",
          n.accounts ?? "",
          n.gemini ?? "",
          n.youtube ?? "",
          n.play ?? "",
          n.google_seen_ip ?? "",
          ...n.reasons,
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [nodesSource, verdictFilter, searchText, masker]);

  const columns = useMemo<ColumnDef<NodeResult>[]>(
    () => [
      {
        accessorKey: "verdict",
        header: "评级",
        cell: ({ row }) => <VerdictBadge verdict={row.original.verdict} compact />,
      },
      {
        accessorKey: "node",
        header: "节点名称",
        cell: ({ row }) => (
          <div className="max-w-[185px] truncate font-medium text-[var(--text-primary)]" title={masker.node(row.original.node)}>
            {masker.node(row.original.node)}
          </div>
        ),
      },
      {
        accessorKey: "delay_ms",
        header: "延迟",
        cell: ({ row }) => <LatencyBar delayMs={row.original.delay_ms} />,
      },
      { accessorKey: "cf_loc", header: "CF", cell: ({ row }) => <RegionChip code={row.original.cf_loc} highlightRestricted={false} subtle /> },
      { accessorKey: "accounts", header: "登录", cell: ({ row }) => <RegionChip code={row.original.accounts} /> },
      { accessorKey: "policies", header: "条款", cell: ({ row }) => <RegionChip code={row.original.policies} /> },
      { accessorKey: "play", header: "商店", cell: ({ row }) => <RegionChip code={row.original.play} /> },
      { accessorKey: "gemini", header: "Gemini", cell: ({ row }) => <RegionChip code={row.original.gemini} /> },
      { accessorKey: "youtube", header: "影音", cell: ({ row }) => <RegionChip code={row.original.youtube} /> },
      { accessorKey: "home", header: "首页", cell: ({ row }) => <RegionChip code={row.original.home} /> },
      {
        accessorKey: "openai_available",
        header: "OAI",
        cell: ({ row }) => {
          const v = row.original.openai_available;
          if (v === true) return <span className="font-mono text-[11px] font-semibold text-emerald-700 dark:text-emerald-400">OK</span>;
          if (v === false) return <span className="font-mono text-[11px] font-semibold text-rose-700 dark:text-rose-400">NO</span>;
          return <span className="font-mono text-[11px] text-[var(--text-muted)]">·</span>;
        },
      },
      {
        accessorKey: "google_seen_ip",
        header: "谷歌所见出口",
        cell: ({ row }) => <span className="font-mono text-[11px] tabular-nums text-[var(--text-secondary)]">{masker.ip(row.original.google_seen_ip)}</span>,
      },
      {
        id: "reasons",
        header: "诊断摘要",
        enableSorting: false,
        cell: ({ row }) => {
          const txt = [...row.original.reasons, ...row.original.info_notes].join("；");
          return (
            <div className="max-w-[175px] truncate text-xs text-[var(--text-secondary)]" title={masker.text(txt)}>
              {masker.text(txt)}
            </div>
          );
        },
      },
    ],
    [masker],
  );

  const coreRowModel = useMemo(() => getCoreRowModel<NodeResult>(), []);
  const sortedRowModel = useMemo(() => getSortedRowModel<NodeResult>(), []);

  const table = useReactTable({
    data: filteredData,
    columns,
    state: { sorting, columnVisibility },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setColumnVisibility,
    getCoreRowModel: coreRowModel,
    getSortedRowModel: sortedRowModel,
    autoResetPageIndex: false,
    autoResetExpanded: false,
  });

  const handleFileChange = async (file?: File) => {
    if (!file) return;
    const res = await onUploadYaml(file);
    setUploaded(res);
  };

  const retryCount = counts.INCOMPLETE + counts.SPLIT + counts.ERROR;
  const pct = progress.total > 0 ? Math.min(100, Math.round((progress.done / progress.total) * 100)) : 0;
  const cleanNodes = useMemo(
    () =>
      nodesSource
        .filter((n) => n.verdict === "CLEAN")
        .sort((a, b) => (a.delay_ms ?? 999999) - (b.delay_ms ?? 999999)),
    [nodesSource],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="01 / BATCH AUDIT"
        title="全节点纯净度批量体检"
        subtitle="在隔离多端口 Mihomo 沙盒中并发核验谷歌全系 6 条业务线与 OpenAI 门禁，全程不打断本机代理。"
        actions={
          !scanning ? (
            <>
              {report && retryCount > 0 && (
                <button
                  onClick={onRetryIncomplete}
                  className="swiss-btn-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs text-amber-800 dark:text-amber-300"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  重测超时/失败 ({retryCount})
                </button>
              )}
              <button
                onClick={() =>
                  onStartScan({
                    profile_path: uploaded ? "" : profilePath || env?.active_profile_path || "",
                    upload_id: uploaded?.upload_id ?? null,
                    workers,
                    timeout,
                    include_regex: includeRe,
                    exclude_regex: excludeRe,
                    ip_version: ipVersion,
                    retry_incomplete: true,
                    export_reports: true,
                  })
                }
                className="swiss-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                开始全节点体检
              </button>
            </>
          ) : (
            <button
              onClick={onCancelScan}
              className="inline-flex items-center gap-1.5 rounded-[9px] bg-rose-700 px-4 py-2 text-xs font-medium text-white transition hover:bg-rose-600"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              停止扫描
            </button>
          )
        }
      />

      {env && env.warnings.length > 0 && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-600/25 bg-amber-500/[0.08] px-4 py-3 text-xs text-amber-900 dark:text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{env.warnings.join(" ")}</span>
        </div>
      )}

      {/* 订阅选择与高级参数条 */}
      <div className="swiss-card p-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="min-w-[220px] flex-1">
            <select
              value={uploaded ? "__upload__" : profilePath || env?.active_profile_path || ""}
              onChange={(e) => {
                if (e.target.value !== "__upload__") {
                  setUploaded(null);
                  setProfilePath(e.target.value);
                }
              }}
              className="swiss-input w-full px-3 py-2 text-xs font-medium"
            >
              {uploaded && <option value="__upload__">已上传订阅：{uploaded.filename}</option>}
              {(env?.available_profiles ?? []).map((p) => (
                <option key={p.path} value={p.path}>
                  {p.is_active === "true" ? "● 当前激活 · " : ""}
                  {p.name}
                </option>
              ))}
              {(env?.available_profiles?.length ?? 0) === 0 && !uploaded && <option value="">未发现本地订阅（请上传 YAML）</option>}
            </select>
          </div>

          <label className="swiss-btn-secondary inline-flex cursor-pointer items-center gap-1.5 px-3 py-2 text-xs">
            <Upload className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            上传 YAML
            <input type="file" accept=".yaml,.yml" className="hidden" onChange={(e) => void handleFileChange(e.target.files?.[0])} />
          </label>

          <button
            onClick={() => setShowAdvanced((v) => !v)}
            className={`swiss-btn-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs ${
              showAdvanced ? "border-[var(--border-strong)] bg-[var(--bg-subtle)]" : ""
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            {showAdvanced ? "收起参数" : "扫描参数"}
          </button>
        </div>

        {showAdvanced && (
          <div className="mt-4 grid grid-cols-1 gap-3.5 border-t border-[var(--border-hairline)] pt-4 sm:grid-cols-2 lg:grid-cols-5">
            <label className="space-y-1.5 text-xs">
              <div className="flex justify-between text-[var(--text-secondary)]">
                <span>并发端口</span>
                <span className="font-mono font-semibold text-[var(--text-primary)]">{workers} 路</span>
              </div>
              <input
                type="range"
                min={1}
                max={16}
                value={workers}
                onChange={(e) => setWorkers(Number(e.target.value))}
                className="w-full accent-stone-800 dark:accent-stone-200"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="text-[var(--text-secondary)]">单项限时（秒）</span>
              <input
                type="number"
                min={3}
                max={30}
                value={timeout}
                onChange={(e) => setTimeoutVal(Number(e.target.value))}
                className="swiss-input w-full px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="text-[var(--text-secondary)]">出站协议版本</span>
              <select
                value={ipVersion}
                onChange={(e) => setIpVersion(e.target.value as BatchScanParams["ip_version"])}
                className="swiss-input w-full px-2.5 py-1.5 text-xs"
              >
                <option value="ipv4">仅 IPv4（推荐）</option>
                <option value="dual">双栈 Dual</option>
                <option value="ipv4-prefer">IPv4 优先</option>
                <option value="ipv6-prefer">IPv6 优先</option>
                <option value="ipv6">仅 IPv6</option>
              </select>
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="text-[var(--text-secondary)]">仅保留节点（正则）</span>
              <input
                value={includeRe}
                onChange={(e) => setIncludeRe(e.target.value)}
                placeholder="如 美国|新加坡|日本"
                className="swiss-input w-full px-2.5 py-1.5 text-xs"
              />
            </label>
            <label className="space-y-1.5 text-xs">
              <span className="text-[var(--text-secondary)]">排除节点（正则）</span>
              <input
                value={excludeRe}
                onChange={(e) => setExcludeRe(e.target.value)}
                placeholder="如 免费|下载专用"
                className="swiss-input w-full px-2.5 py-1.5 text-xs"
              />
            </label>
          </div>
        )}

        {scanning && (
          <div className="mt-4 space-y-2 border-t border-[var(--border-hairline)] pt-4">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="inline-flex min-w-0 items-center gap-2 text-[var(--text-secondary)]">
                <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-blue-600 dark:bg-blue-400" />
                <span className="truncate">
                  正在并发检测：{progress.currentNode ? masker.node(progress.currentNode) : "启动隔离 Mihomo 沙盒..."}
                </span>
              </span>
              <span className="shrink-0 font-mono text-xs font-semibold tabular-nums text-[var(--text-primary)]">
                {progress.done} / {progress.total || "?"} · {pct}%
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
              <div
                className="h-full rounded-full bg-[var(--accent-primary)] transition-all duration-300"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )}
      </div>

      {/* 非对称三栏瑞士风全景仪表区 */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* 左卡：纯净健康度环形仪 */}
        <div className="swiss-card flex items-center gap-5 p-5 lg:col-span-4">
          <HealthRing rate={liveStats.cleanRate} cleanCount={counts.CLEAN} totalCount={nodesSource.length} />
          <div className="min-w-0 flex-1 space-y-2.5">
            <div>
              <div className="text-[11px] font-medium text-[var(--text-muted)]">全线真纯净节点</div>
              <div className="mt-0.5 flex items-baseline gap-2">
                <span className="font-mono text-3xl font-semibold tracking-tight tabular-nums text-emerald-700 dark:text-emerald-400">
                  {counts.CLEAN}
                </span>
                <span className="text-xs text-[var(--text-muted)]">/ {nodesSource.length} 个</span>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 border-t border-[var(--border-hairline)] pt-2.5 text-[11px]">
              <div>
                <div className="text-[var(--text-muted)]">已送中率</div>
                <div className="font-mono font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                  {liveStats.cnRate}%
                </div>
              </div>
              <div>
                <div className="text-[var(--text-muted)]">节点连通率</div>
                <div className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                  {liveStats.availableRate}%
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* 中卡：全量状态比例条 + 交互状态胶囊 + Top 地区 */}
        <div className="swiss-card flex flex-col justify-between gap-3.5 p-5 lg:col-span-5">
          <div className="space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[var(--text-primary)]">状态分布构成</span>
              {verdictFilter !== "ALL" && (
                <button
                  onClick={() => setVerdictFilter("ALL")}
                  className="text-[11px] text-blue-700 hover:underline dark:text-blue-400"
                >
                  清除筛选
                </button>
              )}
            </div>
            <StackedDistributionBar
              counts={counts}
              total={nodesSource.length}
              activeKey={verdictFilter}
              onSelect={(k) => setVerdictFilter(verdictFilter === k ? "ALL" : k)}
            />
            <div className="flex flex-wrap gap-1.5 pt-0.5">
              {VERDICT_PILLS.map((p) => {
                const active = verdictFilter === p.key;
                const val = counts[p.key];
                return (
                  <button
                    key={p.key}
                    onClick={() => setVerdictFilter(active ? "ALL" : p.key)}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                      active
                        ? p.activeCls
                        : val === 0
                          ? "border-[var(--border-hairline)] bg-[var(--bg-subtle)]/35 text-[var(--text-muted)] opacity-55 hover:opacity-90"
                          : "border-[var(--border-hairline)] bg-[var(--bg-subtle)]/55 text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                    }`}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${p.dot}`} />
                    <span>{p.label}</span>
                    <span className="font-mono font-semibold tabular-nums">{val}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {liveStats.topRegions.length > 0 && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[var(--border-hairline)] pt-2.5 text-[11px]">
              <span className="text-[var(--text-muted)]">地区概览</span>
              {liveStats.topRegions.slice(0, 6).map((r) => (
                <button
                  key={r.code}
                  type="button"
                  onClick={() => setSearchText(r.code)}
                  className="inline-flex items-center gap-1 font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  title={`点击按 ${r.code} 筛选：共 ${r.total} 个，纯净 ${r.clean} 个`}
                >
                  <span className="font-semibold text-[var(--text-primary)]">{r.code}</span>
                  <span className="text-[var(--text-muted)]">{r.total}</span>
                  {r.clean > 0 && <span className="text-emerald-700 dark:text-emerald-400">({r.clean}净)</span>}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* 右卡：延迟分位标尺 + 出口/漂移速览 */}
        <div className="swiss-card flex flex-col justify-between gap-3 p-5 lg:col-span-3">
          <div>
            <div className="text-xs font-medium text-[var(--text-primary)]">延迟分位与出口概览</div>
            <div className="mt-3 grid grid-cols-3 gap-2">
              {[
                { label: "最快", val: liveStats.minMs },
                { label: "中位 p50", val: liveStats.medianMs },
                { label: "p95", val: liveStats.p95Ms },
              ].map((m) => (
                <div key={m.label} className="swiss-subtle px-2.5 py-2">
                  <div className="text-[10px] text-[var(--text-muted)]">{m.label}</div>
                  <div className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-[var(--text-primary)]">
                    {m.val != null ? `${m.val}` : "—"}
                    {m.val != null && <span className="ml-0.5 text-[10px] font-normal text-[var(--text-muted)]">ms</span>}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-2 border-t border-[var(--border-hairline)] pt-2.5 text-[11px]">
            <div className="flex items-center justify-between text-[var(--text-secondary)]">
              <span>独立谷歌出口 / 共享簇</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {liveStats.uniqueExits} / {liveStats.clusterCount}
              </span>
            </div>
            <div className="flex items-center justify-between text-[var(--text-secondary)]">
              <span>有效连通 / 总测节点</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {nodesSource.length - counts.ERROR} / {nodesSource.length}
              </span>
            </div>
            {diffBadge && (diffBadge.regressedToCn > 0 || diffBadge.becameClean > 0) && (
              <button
                onClick={onJumpToDiff}
                className="flex w-full items-center justify-between rounded-lg bg-[var(--bg-subtle)] px-2.5 py-1.5 text-[11px] transition hover:bg-[var(--bg-hover)]"
              >
                <span className="flex items-center gap-2">
                  {diffBadge.regressedToCn > 0 && (
                    <span className="font-semibold text-rose-700 dark:text-rose-400">新送中 {diffBadge.regressedToCn}</span>
                  )}
                  {diffBadge.becameClean > 0 && (
                    <span className="font-semibold text-emerald-700 dark:text-emerald-400">转纯净 {diffBadge.becameClean}</span>
                  )}
                </span>
                <ArrowRight className="h-3 w-3 text-[var(--text-muted)]" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* 全线真纯净置顶精选条带 */}
      {cleanNodes.length > 0 && (
        <div className="rounded-[14px] border border-emerald-700/20 bg-emerald-700/[0.035] px-4 py-3.5 shadow-[var(--shadow-card)] dark:border-emerald-400/20 dark:bg-emerald-400/[0.045]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2">
              <Sparkles className="h-3.5 w-3.5 text-emerald-700 dark:text-emerald-400" />
              <span className="text-xs font-semibold text-emerald-900 dark:text-emerald-300">
                全线真纯净精选（共 {cleanNodes.length} 个 · 按延迟升序）
              </span>
            </div>
            {onCopyCleanRegex && (
              <button
                type="button"
                onClick={onCopyCleanRegex}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-700/25 bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-emerald-800 transition hover:bg-emerald-700/[0.08] dark:border-emerald-400/25 dark:text-emerald-300"
              >
                <Copy className="h-3 w-3" />
                复制白名单正则
              </button>
            )}
          </div>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {cleanNodes.slice(0, 8).map((n) => (
              <button
                key={n.node}
                type="button"
                onClick={() => onSelectNode(n)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-700/15 bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] text-[var(--text-primary)] transition hover:border-emerald-700/35 hover:shadow-xs dark:border-emerald-400/15 dark:hover:border-emerald-400/35"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-600 dark:bg-emerald-400" />
                <span className="max-w-[180px] truncate font-medium">{masker.node(n.node)}</span>
                {n.accounts && (
                  <span className="rounded bg-emerald-700/[0.08] px-1 py-[0.5px] font-mono text-[10px] font-semibold text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300">
                    {n.accounts}
                  </span>
                )}
                {n.delay_ms != null && (
                  <span className="font-mono text-[10px] tabular-nums text-[var(--text-muted)]">{n.delay_ms}ms</span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* 高呼吸感审计矩阵表 */}
      <div className="swiss-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder="搜索节点名、地区码、出口 IP..."
                className="swiss-input w-56 py-1.5 pr-3 pl-8.5 text-xs"
              />
            </div>
            <span className="font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
              显示 {filteredData.length} / {nodesSource.length}
            </span>
          </div>

          <div className="relative flex items-center gap-1.5">
            <button
              onClick={() => setShowColMenu((v) => !v)}
              className="swiss-btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs"
            >
              <Columns3 className="h-3.5 w-3.5 text-[var(--text-muted)]" />
              显示列
            </button>
            {showColMenu && (
              <div className="absolute top-10 right-24 z-20 w-40 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] p-2 shadow-[var(--shadow-float)]">
                {table
                  .getAllLeafColumns()
                  .filter((c) => c.id !== "node" && c.id !== "verdict")
                  .map((col) => (
                    <label
                      key={col.id}
                      className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                    >
                      <input
                        type="checkbox"
                        checked={col.getIsVisible()}
                        onChange={col.getToggleVisibilityHandler()}
                        className="accent-stone-800 dark:accent-stone-200"
                      />
                      <span>{String(col.columnDef.header)}</span>
                    </label>
                  ))}
              </div>
            )}
            {report && (
              <>
                <button
                  onClick={() => onExport("html")}
                  className="swiss-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 text-xs"
                >
                  <Download className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                  HTML
                </button>
                <button
                  onClick={() => onExport("md")}
                  className="swiss-btn-secondary px-2.5 py-1.5 text-xs"
                >
                  MD
                </button>
              </>
            )}
          </div>
        </div>

        <div className="max-h-[60vh] overflow-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/95 backdrop-blur">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((header, hIdx) => {
                    const isCenter = ["cf_loc", "accounts", "policies", "play", "gemini", "youtube", "home", "openai_available"].includes(header.column.id);
                    const padCls =
                      hIdx === 0
                        ? "pl-3.5 pr-2"
                        : hIdx === hg.headers.length - 1
                          ? "pl-2 pr-3.5"
                          : isCenter
                            ? "px-1.5"
                            : "px-2.5";
                    return (
                      <th
                        key={header.id}
                        className={`${padCls} py-2.5 font-mono text-[11px] font-semibold tracking-wide whitespace-nowrap text-[var(--text-muted)] ${
                          isCenter ? "text-center" : ""
                        }`}
                      >
                        {header.column.getCanSort() ? (
                          <button
                            className="inline-flex items-center gap-1 hover:text-[var(--text-primary)]"
                            onClick={header.column.getToggleSortingHandler()}
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            <ArrowUpDown className="h-3 w-3 opacity-45" />
                          </button>
                        ) : (
                          flexRender(header.column.columnDef.header, header.getContext())
                        )}
                      </th>
                    );
                  })}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)]">
              {table.getRowModel().rows.map((row) => (
                <tr
                  key={row.original.node}
                  onClick={() => onSelectNode(row.original)}
                  className={`group relative cursor-pointer transition-colors hover:bg-[var(--bg-hover)]/70 ${
                    flashedNode === row.original.node ? "animate-row-flash" : ""
                  }`}
                >
                  {row.getVisibleCells().map((cell, cellIdx, allCells) => {
                    const isCenter = ["cf_loc", "accounts", "policies", "play", "gemini", "youtube", "home", "openai_available"].includes(cell.column.id);
                    const padCls =
                      cellIdx === 0
                        ? "pl-3.5 pr-2"
                        : cellIdx === allCells.length - 1
                          ? "pl-2 pr-3.5"
                          : isCenter
                            ? "px-1.5"
                            : "px-2.5";
                    return (
                      <td
                        key={cell.id}
                        className={`relative ${padCls} py-2.5 whitespace-nowrap ${isCenter ? "text-center" : ""}`}
                      >
                        {cellIdx === 0 && (
                          <span
                            className={`absolute top-1.5 bottom-1.5 left-0 w-[3px] rounded-r-full ${VERDICT_ACCENT_BAR[row.original.verdict]}`}
                          />
                        )}
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    );
                  })}
                </tr>
              ))}
              {table.getRowModel().rows.length === 0 && (
                <tr>
                  <td colSpan={columns.length} className="px-6 py-16 text-center text-xs text-[var(--text-muted)]">
                    {scanning
                      ? "正在并发探测首批节点，结果将实时流式呈现..."
                      : nodesSource.length === 0
                        ? "当前暂无扫描记录，点击右上角「开始全节点体检」启动隔离并发扫描。"
                        : "当前筛选条件下没有匹配的节点。"}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {report && !scanning && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 px-4 py-2.5 font-mono text-[11px] text-[var(--text-muted)]">
            <span>
              批次 {report.run_id} · 订阅 {report.profile_name} · 耗时 {report.elapsed_seconds}s
              {report.cancelled ? "（已中断）" : ""}
            </span>
            <span>点击任意节点行打开详情抽屉与单节点深检</span>
          </div>
        )}
      </div>
    </div>
  );
}
