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
  ArrowUpDown,
  Columns3,
  Download,
  Play,
  RotateCcw,
  Search,
  Square,
  Upload,
} from "lucide-react";
import type { BatchReport, EnvInfo, NodeResult, Verdict } from "../../api/types";
import { RegionChip, VerdictBadge } from "../../components/VerdictBadge";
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
}

const EMPTY_NODES: NodeResult[] = [];

const VERDICT_FILTERS: Array<{ key: Verdict | "ALL"; label: string }> = [
  { key: "ALL", label: "全部" },
  { key: "CLEAN", label: "纯净" },
  { key: "PARTIAL_CN", label: "送中(CN)" },
  { key: "RESTRICTED", label: "受限" },
  { key: "INCOMPLETE", label: "超时" },
  { key: "SPLIT", label: "分裂" },
  { key: "ERROR", label: "不可用" },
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
  const [columnVisibility, setColumnVisibility] = useState<Record<string, boolean>>({
    home: false,
    google_seen_ip: true,
  });

  const nodesSource = scanning ? liveNodes : (report?.nodes ?? EMPTY_NODES);

  const counts = useMemo(() => {
    const out = { CLEAN: 0, PARTIAL_CN: 0, RESTRICTED: 0, INCOMPLETE: 0, SPLIT: 0, ERROR: 0 };
    for (const n of nodesSource) out[n.verdict] = (out[n.verdict] ?? 0) + 1;
    return out;
  }, [nodesSource]);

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
          <div className="max-w-[260px] truncate font-medium text-slate-900 dark:text-slate-100" title={masker.node(row.original.node)}>
            {masker.node(row.original.node)}
          </div>
        ),
      },
      {
        accessorKey: "delay_ms",
        header: "延迟",
        cell: ({ row }) => {
          const d = row.original.delay_ms;
          if (d == null) return <span className="font-mono text-xs text-slate-400">超时</span>;
          const color = d < 180 ? "text-emerald-600 dark:text-emerald-400" : d < 350 ? "text-amber-600 dark:text-amber-400" : "text-rose-600 dark:text-rose-400";
          return <span className={`font-mono text-xs tabular-nums ${color}`}>{d}ms</span>;
        },
      },
      { accessorKey: "cf_loc", header: "CF", cell: ({ row }) => <RegionChip code={row.original.cf_loc} highlightRestricted={false} /> },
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
          if (v === true) return <span className="font-mono text-xs font-semibold text-emerald-600 dark:text-emerald-400">OK</span>;
          if (v === false) return <span className="font-mono text-xs font-semibold text-rose-600 dark:text-rose-400">NO</span>;
          return <span className="text-slate-400">-</span>;
        },
      },
      {
        accessorKey: "google_seen_ip",
        header: "谷歌所见出口",
        cell: ({ row }) => <span className="font-mono text-xs text-slate-600 tabular-nums dark:text-slate-300">{masker.ip(row.original.google_seen_ip)}</span>,
      },
      {
        id: "reasons",
        header: "诊断说明",
        enableSorting: false,
        cell: ({ row }) => {
          const txt = [...row.original.reasons, ...row.original.info_notes].join("；");
          return (
            <div className="max-w-[260px] truncate text-xs text-slate-500 dark:text-slate-400" title={masker.text(txt)}>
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

  return (
    <div className="space-y-4">
      {env && env.warnings.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{env.warnings.join(" ")}</span>
        </div>
      )}

      {/* 紧凑扫描控制栏 */}
      <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="min-w-[200px] flex-1">
            <select
              value={uploaded ? "__upload__" : profilePath || env?.active_profile_path || ""}
              onChange={(e) => {
                if (e.target.value !== "__upload__") {
                  setUploaded(null);
                  setProfilePath(e.target.value);
                }
              }}
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-950"
            >
              {uploaded && <option value="__upload__">已上传: {uploaded.filename}</option>}
              {(env?.available_profiles ?? []).map((p) => (
                <option key={p.path} value={p.path}>
                  {p.is_active === "true" ? "● [当前激活] " : ""}
                  {p.name}
                </option>
              ))}
              {(env?.available_profiles?.length ?? 0) === 0 && !uploaded && <option value="">未发现本地订阅（请上传 YAML）</option>}
            </select>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
            <Upload className="h-3.5 w-3.5" />
            上传 YAML
            <input type="file" accept=".yaml,.yml" className="hidden" onChange={(e) => void handleFileChange(e.target.files?.[0])} />
          </label>

          <button
            onClick={() => setShowAdvanced((v) => !v)}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {showAdvanced ? "收起参数" : "扫描参数"}
          </button>

          {!scanning ? (
            <>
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
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-sky-500"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                开始全节点体检
              </button>
              {report && retryCount > 0 && (
                <button
                  onClick={onRetryIncomplete}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-700 hover:bg-amber-500/20 dark:text-amber-300"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  重测超时/失败 ({retryCount})
                </button>
              )}
            </>
          ) : (
            <button
              onClick={onCancelScan}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              停止扫描
            </button>
          )}
        </div>

        {showAdvanced && (
          <div className="mt-3 grid grid-cols-1 gap-3 border-t border-slate-100 pt-3 sm:grid-cols-2 lg:grid-cols-5 dark:border-slate-800">
            <label className="space-y-1 text-xs">
              <span className="text-slate-500">并发工作端口: {workers}</span>
              <input
                type="range"
                min={1}
                max={16}
                value={workers}
                onChange={(e) => setWorkers(Number(e.target.value))}
                className="w-full accent-sky-600"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-500">单项超时 (秒)</span>
              <input
                type="number"
                min={3}
                max={30}
                value={timeout}
                onChange={(e) => setTimeoutVal(Number(e.target.value))}
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-500">协议版本</span>
              <select
                value={ipVersion}
                onChange={(e) => setIpVersion(e.target.value as BatchScanParams["ip_version"])}
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="ipv4">仅 IPv4（推荐）</option>
                <option value="dual">双栈 Dual</option>
                <option value="ipv4-prefer">IPv4 优先</option>
                <option value="ipv6-prefer">IPv6 优先</option>
                <option value="ipv6">仅 IPv6</option>
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-500">仅保留 (正则)</span>
              <input
                value={includeRe}
                onChange={(e) => setIncludeRe(e.target.value)}
                placeholder="如 美国|新加坡|日本"
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-slate-500">排除 (正则)</span>
              <input
                value={excludeRe}
                onChange={(e) => setExcludeRe(e.target.value)}
                placeholder="如 免费|下载专用"
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
          </div>
        )}

        {scanning && (
          <div className="mt-3 space-y-1.5 border-t border-slate-100 pt-3 dark:border-slate-800">
            <div className="flex items-center justify-between text-xs">
              <span className="truncate text-slate-600 dark:text-slate-300">
                正在检测：{progress.currentNode ? masker.node(progress.currentNode) : "启动隔离 Mihomo 沙盒..."}
              </span>
              <span className="font-mono font-medium tabular-nums text-sky-600 dark:text-sky-400">
                {progress.done}/{progress.total || "?"} ({pct}%)
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div className="h-full rounded-full bg-sky-500 transition-all duration-300" style={{ width: `${pct}%` }} />
            </div>
          </div>
        )}
      </div>

      {/* KPI 卡片行（点击即可联动筛选） */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { key: "CLEAN" as const, label: "全线真纯净", value: counts.CLEAN, cls: "text-emerald-600 dark:text-emerald-400" },
          { key: "PARTIAL_CN" as const, label: "已送中(CN)", value: counts.PARTIAL_CN, cls: "text-rose-600 dark:text-rose-400" },
          { key: "RESTRICTED" as const, label: "地区/AI受限", value: counts.RESTRICTED, cls: "text-orange-600 dark:text-orange-400" },
          { key: "INCOMPLETE" as const, label: "偶发超时", value: counts.INCOMPLETE, cls: "text-amber-600 dark:text-amber-400" },
          { key: "SPLIT" as const, label: "多线分裂", value: counts.SPLIT, cls: "text-violet-600 dark:text-violet-400" },
          { key: "ERROR" as const, label: "不可用", value: counts.ERROR, cls: "text-slate-500 dark:text-slate-400" },
        ].map((card) => {
          const active = verdictFilter === card.key;
          return (
            <button
              key={card.key}
              onClick={() => setVerdictFilter(active ? "ALL" : card.key)}
              className={`rounded-xl border px-3.5 py-2.5 text-left transition ${
                active
                  ? "border-sky-500 bg-sky-500/5 ring-1 ring-sky-500/30"
                  : "border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700"
              }`}
            >
              <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">{card.label}</div>
              <div className={`mt-1 text-2xl font-bold tabular-nums ${card.cls}`}>{card.value}</div>
            </button>
          );
        })}
      </div>

      {/* 漂移提醒 */}
      {diffBadge && (diffBadge.regressedToCn > 0 || diffBadge.becameClean > 0) && (
        <button
          onClick={onJumpToDiff}
          className="flex w-full items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:bg-slate-800/70"
        >
          <span className="flex flex-wrap items-center gap-3">
            <span className="font-medium text-slate-600 dark:text-slate-300">较上一批次漂移：</span>
            {diffBadge.regressedToCn > 0 && (
              <span className="rounded-full bg-rose-500/12 px-2 py-0.5 font-semibold text-rose-600 dark:text-rose-400">
                新送中 {diffBadge.regressedToCn}
              </span>
            )}
            {diffBadge.becameClean > 0 && (
              <span className="rounded-full bg-emerald-500/12 px-2 py-0.5 font-semibold text-emerald-600 dark:text-emerald-400">
                恢复纯净 {diffBadge.becameClean}
              </span>
            )}
          </span>
          <span className="text-sky-600 dark:text-sky-400">查看对比 →</span>
        </button>
      )}

      {/* 工具条 + 高密度审计矩阵 */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
          <div className="flex flex-wrap items-center gap-1.5">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder="筛选节点 / 地区 / IP..."
                className="w-48 rounded-lg border border-slate-200 bg-slate-50 py-1 pr-2.5 pl-8 text-xs outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="flex flex-wrap gap-1">
              {VERDICT_FILTERS.map((f) => (
                <button
                  key={f.key}
                  onClick={() => setVerdictFilter(f.key)}
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition ${
                    verdictFilter === f.key
                      ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          <div className="relative flex items-center gap-1.5">
            <button
              onClick={() => setShowColMenu((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Columns3 className="h-3.5 w-3.5" />列
            </button>
            {showColMenu && (
              <div className="absolute top-9 right-20 z-20 w-36 rounded-lg border border-slate-200 bg-white p-2 shadow-lg dark:border-slate-700 dark:bg-slate-900">
                {table
                  .getAllLeafColumns()
                  .filter((c) => c.id !== "node" && c.id !== "verdict")
                  .map((col) => (
                    <label key={col.id} className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 text-xs hover:bg-slate-50 dark:hover:bg-slate-800">
                      <input type="checkbox" checked={col.getIsVisible()} onChange={col.getToggleVisibilityHandler()} />
                      <span>{String(col.columnDef.header)}</span>
                    </label>
                  ))}
              </div>
            )}
            {report && (
              <>
                <button
                  onClick={() => onExport("html")}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" />
                  HTML
                </button>
                <button
                  onClick={() => onExport("md")}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  MD
                </button>
              </>
            )}
          </div>
        </div>

        <div className="max-h-[60vh] overflow-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 bg-slate-50/95 backdrop-blur dark:bg-slate-800/95">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id} className="border-b border-slate-200 dark:border-slate-700">
                  {hg.headers.map((header) => {
                    const stickyLeft = header.column.id === "node" ? "sticky left-0 z-10 bg-slate-50 dark:bg-slate-800" : "";
                    return (
                      <th
                        key={header.id}
                        className={`px-3 py-2 font-semibold whitespace-nowrap text-slate-600 dark:text-slate-300 ${stickyLeft}`}
                      >
                        {header.column.getCanSort() ? (
                          <button
                            className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-white"
                            onClick={header.column.getToggleSortingHandler()}
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            <ArrowUpDown className="h-3 w-3 opacity-50" />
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
            <tbody>
              {table.getRowModel().rows.map((row) => (
                <tr
                  key={row.original.node}
                  onClick={() => onSelectNode(row.original)}
                  className={`group cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 dark:border-slate-800/70 dark:hover:bg-slate-800/50 ${
                    flashedNode === row.original.node ? "animate-row-flash" : ""
                  }`}
                >
                  {row.getVisibleCells().map((cell) => {
                    const stickyLeft =
                      cell.column.id === "node" ? "sticky left-0 bg-white group-hover:bg-slate-50 dark:bg-slate-900" : "";
                    return (
                      <td key={cell.id} className={`px-3 py-2 whitespace-nowrap ${stickyLeft}`}>
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    );
                  })}
                </tr>
              ))}
              {table.getRowModel().rows.length === 0 && (
                <tr>
                  <td colSpan={columns.length} className="px-4 py-14 text-center text-slate-400">
                    {scanning
                      ? "正在并发探测首个节点，请稍候..."
                      : nodesSource.length === 0
                        ? "尚无扫描结果，点击上方“开始全节点体检”即可启动隔离并发扫描。"
                        : "当前筛选条件下无匹配节点。"}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {report && !scanning && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-3.5 py-2 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
            <span>
              批次：{report.run_id} · 订阅：{report.profile_name} · 耗时：{report.elapsed_seconds}s
              {report.cancelled ? "（已提前中断）" : ""}
            </span>
            <span>点击任意行可展开探针 raw 明细并联动单节点深度体检</span>
          </div>
        )}
      </div>
    </div>
  );
}
