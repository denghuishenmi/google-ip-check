import { useEffect, useMemo, useRef, useState } from "react";
import { Command, History, Layers, ListChecks, Moon, Radar, Shield, ShieldCheck, Sun } from "lucide-react";
import { api, subscribeScanEvents } from "./api/client";
import type { BatchReport, BatchSummaryRow, EnvInfo, NodeResult, SingleProbeReport } from "./api/types";
import { CommandPalette, type TabKey } from "./components/CommandPalette";
import { NodeDrawer } from "./components/NodeDrawer";
import { BatchView } from "./features/batch/BatchView";
import { ClustersView } from "./features/clusters/ClustersView";
import { HistoryView } from "./features/history/HistoryView";
import { SingleProbeView } from "./features/single-probe/SingleProbeView";
import { WhitelistView } from "./features/whitelist/WhitelistView";
import { buildWhitelistRegex, ClientMasker } from "./utils/mask";

const TABS: Array<{ key: TabKey; label: string; icon: typeof ListChecks }> = [
  { key: "batch", label: "批量体检台", icon: ListChecks },
  { key: "clusters", label: "共享出口", icon: Layers },
  { key: "whitelist", label: "白名单 & Script.js", icon: Command },
  { key: "single", label: "单出口深检", icon: Radar },
  { key: "history", label: "历史对比", icon: History },
];

export function App() {
  const [tab, setTab] = useState<TabKey>("batch");
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem("gip_theme");
    if (saved) return saved === "dark";
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  });
  const [masked, setMasked] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [toast, setToast] = useState<{ msg: string; tone: "ok" | "err" } | null>(null);

  const [env, setEnv] = useState<EnvInfo | null>(null);
  const [batches, setBatches] = useState<BatchSummaryRow[]>([]);
  const [report, setReport] = useState<BatchReport | null>(null);
  const [diffBadge, setDiffBadge] = useState<{ regressedToCn: number; becameClean: number } | null>(null);
  const [selectedNodes, setSelectedNodes] = useState<Set<string>>(new Set());
  const [drawerNode, setDrawerNode] = useState<NodeResult | null>(null);

  // 批量 SSE 状态
  const [scanning, setScanning] = useState(false);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [liveNodes, setLiveNodes] = useState<NodeResult[]>([]);
  const [flashedNode, setFlashedNode] = useState<string | null>(null);
  const [progress, setProgress] = useState({ done: 0, total: 0, currentNode: "", profileName: "" });
  const batchUnsubRef = useRef<(() => void) | null>(null);

  // 单出口深检状态
  const [singleReport, setSingleReport] = useState<SingleProbeReport | null>(null);
  const [singleProbing, setSingleProbing] = useState(false);
  const [liveProbes, setLiveProbes] = useState<Record<string, Record<string, unknown>>>({});
  const [probeNodeInit, setProbeNodeInit] = useState("");
  const singleUnsubRef = useRef<(() => void) | null>(null);

  const masker = useMemo(() => new ClientMasker(masked), [masked]);

  const notify = (msg: string, tone: "ok" | "err" = "ok") => {
    setToast({ msg, tone });
    setTimeout(() => setToast((cur) => (cur?.msg === msg ? null : cur)), 3200);
  };

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("gip_theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const refreshHistoryAndDiff = async () => {
    try {
      const list = await api.listBatches(50);
      setBatches(list);
      if (list.length >= 2) {
        const d = await api.diffBatches(list[1].run_id, list[0].run_id);
        setDiffBadge({ regressedToCn: d.regressed_to_cn.length, becameClean: d.became_clean.length });
      } else {
        setDiffBadge(null);
      }
      return list;
    } catch {
      return [];
    }
  };

  const applyBatchReport = (rep: BatchReport) => {
    setReport(rep);
    setSelectedNodes(new Set(rep.clean_node_names));
  };

  const attachBatchStream = (jobId: string) => {
    batchUnsubRef.current?.();
    setActiveJobId(jobId);
    setScanning(true);
    batchUnsubRef.current = subscribeScanEvents(
      jobId,
      (ev) => {
        if (ev.event === "started") {
          setLiveNodes([]);
          setProgress({
            done: 0,
            total: Number(ev.data.total_nodes ?? 0),
            currentNode: "",
            profileName: String(ev.data.profile_name ?? ""),
          });
        } else if (ev.event === "node_started") {
          setProgress((p) => ({ ...p, currentNode: String(ev.data.node ?? "") }));
        } else if (ev.event === "node_done") {
          const nd = ev.data.node as NodeResult;
          setLiveNodes((prev) => {
            const idx = prev.findIndex((x) => x.node === nd.node);
            if (idx >= 0) {
              const copy = [...prev];
              copy[idx] = nd;
              return copy;
            }
            return [...prev, nd];
          });
          setFlashedNode(nd.node);
          setProgress((p) => ({ ...p, done: Number(ev.data.done ?? p.done + 1), total: Number(ev.data.total ?? p.total) }));
        } else if (ev.event === "completed" || ev.event === "cancelled") {
          const rep = ev.data.report as BatchReport | undefined;
          if (rep) applyBatchReport(rep);
          setScanning(false);
          setActiveJobId(null);
          notify(ev.event === "completed" ? "批量体检完成，结果已入库" : "已停止扫描并保存已完成部分");
          void refreshHistoryAndDiff();
        } else if (ev.event === "error") {
          setScanning(false);
          setActiveJobId(null);
          notify(`扫描失败: ${String(ev.data.error ?? "未知错误")}`, "err");
        }
      },
      () => setScanning(false),
    );
  };

  useEffect(() => {
    void (async () => {
      try {
        const [envRes, list, singles, active] = await Promise.all([
          api.getEnv(),
          refreshHistoryAndDiff(),
          api.listSingles(1).catch(() => []),
          api.getActiveScan().catch(() => ({ job_id: null, kind: null })),
        ]);
        setEnv(envRes);
        if (list[0]) {
          const latest = await api.getBatch(list[0].run_id);
          applyBatchReport(latest);
        }
        if (singles[0]) setSingleReport(singles[0]);
        if (active.job_id) attachBatchStream(active.job_id);
      } catch (e) {
        notify(e instanceof Error ? e.message : "初始化连接失败，请确认使用终端令牌链接打开", "err");
      }
    })();
    return () => {
      batchUnsubRef.current?.();
      singleUnsubRef.current?.();
    };
  }, []);

  const handleStartBatch = async (params: Record<string, unknown>) => {
    try {
      const { job_id } = await api.startBatch(params);
      attachBatchStream(job_id);
    } catch (e) {
      notify(e instanceof Error ? e.message : "启动扫描失败", "err");
    }
  };

  const handleCancelBatch = async () => {
    if (!activeJobId) return;
    try {
      await api.cancelScan(activeJobId);
      notify("已发送中断信号，正在清理 Mihomo 沙盒...");
    } catch (e) {
      notify(e instanceof Error ? e.message : "中断失败", "err");
    }
  };

  const handleRetryIncomplete = async () => {
    if (!report) return;
    try {
      const { job_id } = await api.startRetry({
        parent_run_id: report.run_id,
        preset: "incomplete_or_error",
        workers: 6,
        timeout: 12,
        ip_version: report.ip_version,
      });
      attachBatchStream(job_id);
    } catch (e) {
      notify(e instanceof Error ? e.message : "重测启动失败", "err");
    }
  };

  const handleStartSingle = async (params: {
    mode: "local" | "proxy" | "clash_node";
    proxy: string;
    node_name: string;
    appengine_url: string;
    maps_key: string;
  }) => {
    singleUnsubRef.current?.();
    setSingleProbing(true);
    setLiveProbes({});
    try {
      const { job_id } = await api.startSingle({
        ...params,
        profile_path: report?.profile_path ?? env?.active_profile_path ?? null,
        ip_version: report?.ip_version ?? "ipv4",
      });
      singleUnsubRef.current = subscribeScanEvents(
        job_id,
        (ev) => {
          if (ev.event === "probe_done") {
            const pName = String(ev.data.probe ?? "");
            const pRes = (ev.data.result ?? {}) as Record<string, unknown>;
            setLiveProbes((prev) => ({ ...prev, [pName]: pRes }));
          } else if (ev.event === "completed") {
            const rep = ev.data.report as SingleProbeReport;
            setSingleReport(rep);
            setSingleProbing(false);
            notify("单出口 15 项深度体检完成");
          } else if (ev.event === "error") {
            setSingleProbing(false);
            notify(`深度体检失败: ${String(ev.data.error ?? "未知错误")}`, "err");
          }
        },
        () => setSingleProbing(false),
      );
    } catch (e) {
      setSingleProbing(false);
      notify(e instanceof Error ? e.message : "启动失败", "err");
    }
  };

  const handleCopyCleanRegex = async () => {
    const ordered = (report?.nodes ?? []).filter((n) => selectedNodes.has(n.node)).map((n) => n.node);
    const rx = buildWhitelistRegex(ordered);
    if (!rx) {
      notify("当前没有已勾选节点可复制", "err");
      return;
    }
    await navigator.clipboard.writeText(rx);
    notify(`已复制 ${ordered.length} 个节点的白名单正则`);
  };

  const handleDeepProbeFromDrawer = (nodeName: string) => {
    setDrawerNode(null);
    setProbeNodeInit(nodeName);
    setTab("single");
    void handleStartSingle({
      mode: "clash_node",
      proxy: "",
      node_name: nodeName,
      appengine_url: "",
      maps_key: "",
    });
  };

  const handleExport = async (runId: string, format: "html" | "md" | "json") => {
    try {
      await api.downloadExport(runId, format, masked);
      notify(`已导出 ${format.toUpperCase()}${masked ? "（脱敏版）" : ""}`);
    } catch (e) {
      notify(e instanceof Error ? e.message : "导出失败", "err");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* 顶部导航栏 */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur dark:border-slate-800/80 dark:bg-slate-900/90">
        <div className="mx-auto flex max-w-[1520px] items-center justify-between gap-3 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-600 text-white shadow-xs">
              <Radar className="h-4.5 w-4.5" />
            </div>
            <div className="hidden sm:block">
              <div className="text-sm font-bold leading-tight tracking-tight">google-ip-check</div>
              <div className="text-[10px] text-slate-400">Clash 纯净度与谷歌出口审计台</div>
            </div>
          </div>

          <nav className="flex items-center gap-1 overflow-x-auto">
            {TABS.map((item) => {
              const Icon = item.icon;
              const active = tab === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => setTab(item.key)}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                      : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              onClick={() => setMasked((v) => !v)}
              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                masked
                  ? "border-emerald-500/40 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300"
                  : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
              title="一键脱敏：遮蔽真实 IP 与节点名前缀，便于截图/分享"
            >
              {masked ? <ShieldCheck className="h-3.5 w-3.5" /> : <Shield className="h-3.5 w-3.5" />}
              <span className="hidden md:inline">{masked ? "已脱敏" : "脱敏"}</span>
            </button>

            <button
              onClick={() => setPaletteOpen(true)}
              className="hidden items-center gap-1 rounded-lg border border-slate-200 px-2 py-1.5 text-xs text-slate-500 hover:bg-slate-50 md:inline-flex dark:border-slate-700 dark:hover:bg-slate-800"
              title="命令面板 (Ctrl+K)"
            >
              <Command className="h-3.5 w-3.5" />
              <span className="font-mono text-[10px]">Ctrl+K</span>
            </button>

            <button
              onClick={() => setDark((v) => !v)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              title="切换深浅主题"
            >
              {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
      </header>

      {/* 主内容 */}
      <main className="mx-auto max-w-[1520px] px-4 py-4">
        {tab === "batch" && (
          <BatchView
            env={env}
            report={report}
            liveNodes={liveNodes}
            flashedNode={flashedNode}
            scanning={scanning}
            progress={progress}
            diffBadge={diffBadge}
            masker={masker}
            onStartScan={(p) => void handleStartBatch({ ...p })}
            onCancelScan={() => void handleCancelBatch()}
            onRetryIncomplete={() => void handleRetryIncomplete()}
            onUploadYaml={(f) => api.uploadProfile(f)}
            onSelectNode={setDrawerNode}
            onExport={(fmt) => report && void handleExport(report.run_id, fmt)}
            onJumpToDiff={() => setTab("history")}
          />
        )}
        {tab === "clusters" && (
          <ClustersView
            report={report}
            masker={masker}
            onSelectNode={setDrawerNode}
            onKeepBestPerCluster={(keep) => {
              setSelectedNodes(new Set(keep));
              setTab("whitelist");
              notify(`已完成去重优选，已勾选 ${keep.length} 个最优节点`);
            }}
            onExcludeClusterNodes={(ex) => {
              const next = new Set(selectedNodes);
              for (const n of ex) next.delete(n);
              setSelectedNodes(next);
              notify(`已将 ${ex.length} 个共享出口节点移出白名单`);
            }}
          />
        )}
        {tab === "whitelist" && (
          <WhitelistView
            env={env}
            report={report}
            selectedNodes={selectedNodes}
            onChangeSelected={setSelectedNodes}
            masker={masker}
            onNotify={notify}
          />
        )}
        {tab === "single" && (
          <SingleProbeView
            batchReport={report}
            report={singleReport}
            liveProbes={liveProbes}
            probing={singleProbing}
            initialNodeName={probeNodeInit}
            masker={masker}
            onStartProbe={(p) => void handleStartSingle(p)}
          />
        )}
        {tab === "history" && (
          <HistoryView
            batches={batches}
            activeRunId={report?.run_id ?? null}
            masker={masker}
            onLoadBatch={async (runId) => {
              const rep = await api.getBatch(runId);
              applyBatchReport(rep);
              setTab("batch");
              notify(`已加载批次 ${runId}`);
            }}
            onDeleteBatch={async (runId) => {
              await api.deleteBatch(runId);
              await refreshHistoryAndDiff();
              if (report?.run_id === runId) setReport(null);
              notify("已删除历史批次");
            }}
            onExportRun={(runId, fmt) => void handleExport(runId, fmt)}
            onNotify={notify}
          />
        )}
      </main>

      <NodeDrawer
        node={drawerNode}
        masker={masker}
        inWhitelist={drawerNode ? selectedNodes.has(drawerNode.node) : false}
        onClose={() => setDrawerNode(null)}
        onToggleWhitelist={(name) => {
          const next = new Set(selectedNodes);
          if (next.has(name)) next.delete(name);
          else next.add(name);
          setSelectedNodes(next);
        }}
        onDeepProbeNode={handleDeepProbeFromDrawer}
      />

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={setTab}
        masked={masked}
        onToggleMask={() => setMasked((v) => !v)}
        onCopyCleanRegex={() => void handleCopyCleanRegex()}
        cleanCount={selectedNodes.size}
      />

      {toast && (
        <div
          className={`fixed right-4 bottom-4 z-50 rounded-lg border px-3.5 py-2 text-xs font-medium shadow-lg ${
            toast.tone === "err"
              ? "border-rose-500/40 bg-rose-600 text-white"
              : "border-slate-700 bg-slate-900 text-white dark:border-slate-300 dark:bg-white dark:text-slate-900"
          }`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  );
}

export default App;
