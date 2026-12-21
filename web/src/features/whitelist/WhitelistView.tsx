import { useEffect, useMemo, useState } from "react";
import { Check, Copy, Download, FileCode2, History, RotateCcw, Save, Search } from "lucide-react";
import { api } from "../../api/client";
import type { BatchReport, EnvInfo, NodeResult, ScriptBackupEntry, ScriptPreviewResponse } from "../../api/types";
import { VerdictBadge } from "../../components/VerdictBadge";
import { buildAnchorSnippet, buildWhitelistRegex, type ClientMasker } from "../../utils/mask";

const EMPTY_NODES: NodeResult[] = [];

interface WhitelistViewProps {
  env: EnvInfo | null;
  report: BatchReport | null;
  selectedNodes: Set<string>;
  onChangeSelected: (next: Set<string>) => void;
  masker: ClientMasker;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
}

export function WhitelistView({
  env,
  report,
  selectedNodes,
  onChangeSelected,
  masker,
  onNotify,
}: WhitelistViewProps) {
  const [search, setSearch] = useState("");
  const [maxDelay, setMaxDelay] = useState<number>(300);
  const [groupName, setGroupName] = useState("💎 纯净节点");
  const [variableName, setVariableName] = useState("GOOGLE_CLEAN_REGEX");
  const [copied, setCopied] = useState<"regex" | "snippet" | null>(null);

  const [showWriter, setShowWriter] = useState(true);
  const [scriptPath, setScriptPath] = useState(env?.default_script_path ?? "");
  const [patternMode, setPatternMode] = useState<"anchor" | "variable" | "custom_regex">("anchor");
  const [customPattern, setCustomPattern] = useState("");
  const [preview, setPreview] = useState<ScriptPreviewResponse | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [backups, setBackups] = useState<ScriptBackupEntry[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!scriptPath && env?.default_script_path) setScriptPath(env.default_script_path);
  }, [env, scriptPath]);

  useEffect(() => {
    api.listBackups().then(setBackups).catch(() => {});
  }, []);

  const allNodes = report?.nodes ?? EMPTY_NODES;
  const visibleNodes = useMemo(() => {
    const q = search.trim().toLowerCase();
    return allNodes.filter((n) => !q || n.node.toLowerCase().includes(q) || masker.node(n.node).toLowerCase().includes(q));
  }, [allNodes, search, masker]);

  const orderedSelected = useMemo(
    () => allNodes.filter((n) => selectedNodes.has(n.node)).map((n) => n.node),
    [allNodes, selectedNodes],
  );

  const liveRegex = useMemo(() => buildWhitelistRegex(orderedSelected), [orderedSelected]);
  const liveSnippet = useMemo(() => buildAnchorSnippet(liveRegex, variableName, groupName), [liveRegex, variableName, groupName]);

  const copyText = async (text: string, which: "regex" | "snippet") => {
    await navigator.clipboard.writeText(text);
    setCopied(which);
    setTimeout(() => setCopied(null), 1600);
    onNotify(which === "regex" ? "已复制 RE2 白名单正则" : "已复制带锚点 Script.js 片段");
  };

  const downloadRegex = () => {
    const blob = new Blob([liveSnippet], { type: "text/javascript;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "google_clean_whitelist.js";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const toggle = (name: string) => {
    const next = new Set(selectedNodes);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    onChangeSelected(next);
    setConfirmed(false);
  };

  const handlePreview = async () => {
    if (!scriptPath.trim()) {
      onNotify("请先输入本机 Script.js 路径", "err");
      return;
    }
    setBusy(true);
    setConfirmed(false);
    try {
      const res = await api.previewScript({
        target_path: scriptPath.trim(),
        regex: liveRegex,
        pattern_mode: patternMode,
        variable_name: variableName,
        custom_pattern: customPattern,
        group_name: groupName,
      });
      setPreview(res);
      onNotify(res.matched ? "已生成 Unified Diff 预览" : res.message, res.matched ? "ok" : "err");
    } catch (e) {
      onNotify(e instanceof Error ? e.message : "预览失败", "err");
    } finally {
      setBusy(false);
    }
  };

  const handleApply = async () => {
    if (!preview || !preview.matched || !confirmed) return;
    setBusy(true);
    try {
      const res = await api.applyScript({
        target_path: preview.target_path,
        regex: liveRegex,
        pattern_mode: patternMode,
        variable_name: variableName,
        custom_pattern: customPattern,
        group_name: groupName,
        expected_sha256: preview.base_sha256,
      });
      onNotify(res.message, res.ok ? "ok" : "err");
      setPreview(null);
      setConfirmed(false);
      setBackups(await api.listBackups());
    } catch (e) {
      onNotify(e instanceof Error ? e.message : "写回失败", "err");
    } finally {
      setBusy(false);
    }
  };

  const handleRollback = async (backupId: string) => {
    setBusy(true);
    try {
      const res = await api.rollbackScript(backupId, scriptPath || undefined);
      onNotify(res.message, "ok");
      setPreview(null);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : "回滚失败", "err");
    } finally {
      setBusy(false);
    }
  };

  if (!report) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-400 dark:border-slate-700 dark:bg-slate-900">
        请先完成一次 Clash 全节点批量体检，再来编排白名单与更新 Script.js。
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      {/* 左侧交互式勾选 */}
      <div className="flex flex-col rounded-xl border border-slate-200 bg-white xl:col-span-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="space-y-2.5 border-b border-slate-200 p-3.5 dark:border-slate-800">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">节点勾选（已选 {orderedSelected.length}）</h2>
            <button onClick={() => onChangeSelected(new Set())} className="text-xs text-slate-400 hover:text-slate-600">
              清空
            </button>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="搜索节点名..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pr-3 pl-8 text-xs outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            <button
              onClick={() => onChangeSelected(new Set(allNodes.filter((n) => n.verdict === "CLEAN").map((n) => n.node)))}
              className="rounded-md bg-emerald-500/12 px-2 py-1 font-medium text-emerald-700 dark:text-emerald-300"
            >
              全选真纯净
            </button>
            <button
              onClick={() =>
                onChangeSelected(
                  new Set(
                    allNodes
                      .filter((n) => n.verdict === "CLEAN" && ["US", "SG", "JP", "TW"].includes(n.accounts ?? ""))
                      .map((n) => n.node),
                  ),
                )
              }
              className="rounded-md bg-sky-500/12 px-2 py-1 font-medium text-sky-700 dark:text-sky-300"
            >
              仅 US/SG/JP/TW
            </button>
            <button
              onClick={() =>
                onChangeSelected(
                  new Set(
                    allNodes
                      .filter((n) => n.verdict === "CLEAN" && n.delay_ms != null && n.delay_ms <= maxDelay)
                      .map((n) => n.node),
                  ),
                )
              }
              className="rounded-md bg-slate-100 px-2 py-1 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              延迟 ≤ {maxDelay}ms
            </button>
            <input
              type="number"
              value={maxDelay}
              onChange={(e) => setMaxDelay(Number(e.target.value) || 300)}
              className="w-16 rounded border border-slate-200 bg-transparent px-1.5 py-0.5 font-mono text-[11px] dark:border-slate-700"
            />
          </div>
        </div>

        <div className="max-h-[540px] flex-1 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/70">
          {visibleNodes.map((n) => {
            const checked = selectedNodes.has(n.node);
            return (
              <label
                key={n.node}
                className="flex cursor-pointer items-center justify-between gap-2 px-3.5 py-2 text-xs hover:bg-slate-50 dark:hover:bg-slate-800/50"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <input type="checkbox" checked={checked} onChange={() => toggle(n.node)} className="accent-sky-600" />
                  <span className="truncate font-medium">{masker.node(n.node)}</span>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className="font-mono text-[11px] text-slate-400 tabular-nums">
                    {n.delay_ms != null ? `${n.delay_ms}ms` : "-"}
                  </span>
                  <VerdictBadge verdict={n.verdict} compact />
                </div>
              </label>
            );
          })}
        </div>
      </div>

      {/* 右侧正则 + Script.js Diff 预览与备份写回 */}
      <div className="space-y-4 xl:col-span-7">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">实时 RE2 白名单正则</h3>
            <div className="flex gap-1.5">
              <button
                onClick={() => void copyText(liveRegex, "regex")}
                disabled={!liveRegex}
                className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-40"
              >
                {copied === "regex" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                复制正则
              </button>
              <button
                onClick={() => void copyText(liveSnippet, "snippet")}
                disabled={!liveRegex}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                {copied === "snippet" ? <Check className="h-3.5 w-3.5" /> : <FileCode2 className="h-3.5 w-3.5" />}
                复制锚点代码段
              </button>
              <button
                onClick={downloadRegex}
                disabled={!liveRegex}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" />
                下载 .js
              </button>
            </div>
          </div>
          <pre className="max-h-28 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] break-all whitespace-pre-wrap dark:border-slate-800 dark:bg-slate-950">
            {liveRegex || "（请先勾选至少一个节点）"}
          </pre>
          <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <label className="text-xs">
              <span className="text-slate-500">分组名称注释</span>
              <input
                value={groupName}
                onChange={(e) => setGroupName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
            <label className="text-xs">
              <span className="text-slate-500">JS 常量名</span>
              <input
                value={variableName}
                onChange={(e) => setVariableName(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <button
            onClick={() => setShowWriter((v) => !v)}
            className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-semibold"
          >
            <span className="inline-flex items-center gap-2">
              <Save className="h-4 w-4 text-sky-600" />
              安全写回本机 Script.js（Diff 预览 + 自动备份 + 原子替换）
            </span>
            <span className="text-xs font-normal text-slate-400">{showWriter ? "收起" : "展开"}</span>
          </button>

          {showWriter && (
            <div className="space-y-3 border-t border-slate-200 p-4 dark:border-slate-800">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <label className="text-xs sm:col-span-2">
                  <span className="text-slate-500">目标 Script.js 绝对路径</span>
                  <input
                    value={scriptPath}
                    onChange={(e) => {
                      setScriptPath(e.target.value);
                      setPreview(null);
                    }}
                    placeholder="C:\Users\...\profiles\Script.js"
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
                <label className="text-xs">
                  <span className="text-slate-500">定位模式</span>
                  <select
                    value={patternMode}
                    onChange={(e) => {
                      setPatternMode(e.target.value as "anchor" | "variable" | "custom_regex");
                      setPreview(null);
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="anchor">成对锚点注释（推荐）</option>
                    <option value="variable">变量名赋值行</option>
                    <option value="custom_regex">自定义捕获正则</option>
                  </select>
                </label>
              </div>

              {patternMode === "custom_regex" && (
                <input
                  value={customPattern}
                  onChange={(e) => setCustomPattern(e.target.value)}
                  placeholder="包含 1 个捕获组 (...)，例如：filter:\s*'([^']*)'"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              )}

              <div className="flex flex-wrap items-center gap-2">
                <button
                  onClick={() => void handlePreview()}
                  disabled={busy}
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
                >
                  生成 Diff 预览
                </button>
                <span className="text-[11px] text-slate-400">备份自动存至项目 data/backups/，不污染 Clash 目录。</span>
              </div>

              {preview && (
                <div className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                  <div className={`text-xs font-medium ${preview.matched ? "text-emerald-700 dark:text-emerald-400" : "text-amber-700 dark:text-amber-300"}`}>
                    {preview.message}
                  </div>
                  {preview.diff_text && (
                    <pre className="max-h-56 overflow-auto rounded border border-slate-200 bg-white p-2 font-mono text-[11px] dark:border-slate-800 dark:bg-slate-900">
                      {preview.diff_text.split("\n").map((line, i) => {
                        const cls = line.startsWith("+") && !line.startsWith("+++")
                          ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                          : line.startsWith("-") && !line.startsWith("---")
                            ? "bg-rose-500/15 text-rose-700 dark:text-rose-300"
                            : "text-slate-500";
                        return (
                          <div key={i} className={cls}>
                            {line}
                          </div>
                        );
                      })}
                    </pre>
                  )}
                  {preview.matched && preview.changed && (
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      <label className="flex cursor-pointer items-center gap-2 text-xs">
                        <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} className="accent-sky-600" />
                        <span>我已核对 Diff，确认先自动备份再原子写回</span>
                      </label>
                      <button
                        onClick={() => void handleApply()}
                        disabled={!confirmed || busy}
                        className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
                      >
                        确认备份并写回
                      </button>
                    </div>
                  )}
                </div>
              )}

              {backups.length > 0 && (
                <div className="space-y-1.5 border-t border-slate-200 pt-3 dark:border-slate-800">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 dark:text-slate-300">
                    <History className="h-3.5 w-3.5" />
                    自动备份历史（可一键回滚）
                  </div>
                  <div className="max-h-36 space-y-1 overflow-y-auto">
                    {backups.map((b) => (
                      <div key={b.backup_id} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs dark:bg-slate-950">
                        <div className="min-w-0 truncate">
                          <span className="font-mono text-[11px]">{b.created_at}</span>
                          <span className="ml-2 text-slate-400">{b.filename}</span>
                        </div>
                        <button
                          onClick={() => void handleRollback(b.backup_id)}
                          disabled={busy}
                          className="inline-flex shrink-0 items-center gap-1 rounded border border-slate-300 px-2 py-0.5 text-[11px] hover:bg-white dark:border-slate-700 dark:hover:bg-slate-800"
                        >
                          <RotateCcw className="h-3 w-3" />
                          回滚
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
