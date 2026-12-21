import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { api, subscribeScanEvents } from "./api/client";
import type {
  BatchReport,
  BatchSummaryRow,
  EnvInfo,
  HistoryTrendPoint,
  NodeResult,
  SingleProbeReport,
} from "./api/types";
import { CommandPalette, type TabKey } from "./components/CommandPalette";
import { NodeDrawer } from "./components/NodeDrawer";
import { Sidebar } from "./components/Sidebar";
import { BatchView } from "./features/batch/BatchView";
import { ClustersView } from "./features/clusters/ClustersView";
import { HistoryView } from "./features/history/HistoryView";
import { SingleProbeView } from "./features/single-probe/SingleProbeView";
import { WhitelistView } from "./features/whitelist/WhitelistView";
import { buildWhitelistRegex, ClientMasker } from "./utils/mask";

export function App() {
  const [tab, setTab] = useState<TabKey>("batch");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  // 默认温润浅色瑞士编辑风，若用户曾手动切换暗色则记忆偏好
  const [dark, setDark] = useState(() => localStorage.getItem("gip_theme") === "dark");
  const [masked, setMasked] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [toast, setToast] = useState<{ msg: string; tone: "ok" | "err" } | null>(null);

  const [env, setEnv] = useState<EnvInfo | null>(null);
  const [batches, setBatches] = useState<BatchSummaryRow[]>([]);
  const [trends, setTrends] = useState<HistoryTrendPoint[]>([]);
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
    setTimeout(() => setToast((cur) => (cur?.msg === msg ? null : cur)), 3400);
  };

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("gip_theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [tab]);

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
      const [list, trendRows] = await Promise.all([
        api.listBatches(50),
        api.getTrends(20).catch(() => []),
      ]);
      setBatches(list);
      setTrends(trendRows);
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
          notify(ev.event === "completed" ? "批量体检完成，结果已自动入库" : "已停止扫描并保存已完成部分");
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
      notify("已发送中断信号，正在清理隔离沙盒...");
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
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)] lg:flex">
      <Sidebar
        tab={tab}
        onSelectTab={setTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
        mobileOpen={mobileMenuOpen}
        onToggleMobile={setMobileMenuOpen}
        dark={dark}
        onToggleDark={() => setDark((v) => !v)}
        masked={masked}
        onToggleMask={() => setMasked((v) => !v)}
        onOpenPalette={() => setPaletteOpen(true)}
        env={env}
        badges={{
          cleanCount: report?.counts.CLEAN ?? 0,
          clusterCount: report?.shared_google_exit_clusters.length ?? 0,
          whitelistCount: selectedNodes.size,
          regressedToCn: diffBadge?.regressedToCn ?? 0,
        }}
        scanning={scanning}
      />

      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-[1360px] px-4 py-6 sm:px-6 lg:px-9 lg:py-8">
          <div key={tab} className="animate-fade-up">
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
                onCopyCleanRegex={() => void handleCopyCleanRegex()}
              />
            )}
            {tab === "clusters" && (
              <ClustersView
                report={report}
                selectedNodes={selectedNodes}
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
                trends={trends}
                activeRunId={report?.run_id ?? null}
                masker={masker}
                onLoadBatch={async (runId) => {
                  const rep = await api.getBatch(runId);
                  applyBatchReport(rep);
                  setTab("batch");
                  notify(`已加载历史批次 ${runId}`);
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
          </div>
        </div>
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
          className={`fixed right-5 bottom-5 z-50 inline-flex items-center gap-2 rounded-xl border px-4 py-2.5 text-xs font-medium shadow-[var(--shadow-float)] animate-fade-up ${
            toast.tone === "err"
              ? "border-rose-600/30 bg-rose-700 text-white"
              : "border-[var(--border-strong)] bg-[var(--accent-primary)] text-[var(--accent-primary-fg)]"
          }`}
        >
          {toast.tone === "err" ? <AlertCircle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
          <span>{toast.msg}</span>
        </div>
      )}
    </div>
  );
}

export default App;
