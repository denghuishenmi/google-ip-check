import { useEffect, useMemo, useState } from "react";
import { Check, Copy, Download, FileCode2, History, RotateCcw, Save, Search } from "lucide-react";
import { api } from "../../api/client";
import type { BatchReport, EnvInfo, NodeResult, ScriptBackupEntry, ScriptPreviewResponse } from "../../api/types";
import { PageHeader } from "../../components/PageHeader";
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
  const [maxDelay, setMaxDelay] = useState<number>(400);
  const [groupName, setGroupName] = useState("💎 纯净节点");
  const [variableName, setVariableName] = useState("verifiedCleanWhitelistRegex");
  const [copied, setCopied] = useState<"regex" | "snippet" | null>(null);

  const [scriptPath, setScriptPath] = useState(env?.default_script_path ?? "");
  const [patternMode, setPatternMode] = useState<"anchor" | "variable" | "custom_regex">("variable");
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
      onNotify("请先输入本机 Script.js 绝对路径", "err");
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
      if (res.matched) {
        onNotify("已生成代码差异预览", "ok");
      }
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
      <div className="space-y-6">
        <PageHeader
          eyebrow="04 / WHITELIST & SCRIPT.JS"
          title="纯净白名单与脚本写回工作台"
          subtitle="勾选已验真纯净节点实时生成 RE2 正则，审阅代码差异后自动备份并原子写回本机 Script.js。"
        />
        <div className="swiss-card p-14 text-center text-xs text-[var(--text-muted)]">
          请先完成一次全节点批量体检，再来编排纯净节点白名单。
        </div>
      </div>
    );
  }

  const stepStage = preview?.matched ? (confirmed ? 3 : 2) : orderedSelected.length > 0 ? 1 : 0;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="04 / WHITELIST & SCRIPT.JS"
        title="纯净白名单与脚本写回工作台"
        subtitle="交互式勾选节点实时合成正则，通过代码差异预览与自动快照安全更新本机 Clash 全局脚本。"
        actions={
          <div className="hidden items-center gap-2 font-mono text-[11px] sm:flex">
            {[
              { n: 1, text: "勾选纯净节点" },
              { n: 2, text: "生成差异预览" },
              { n: 3, text: "备份原子写回" },
            ].map((s, idx) => (
              <span key={s.n} className="inline-flex items-center gap-1.5">
                {idx > 0 && <span className="text-[var(--border-strong)]">/</span>}
                <span
                  className={
                    stepStage >= s.n
                      ? "font-semibold text-[var(--text-primary)]"
                      : "text-[var(--text-muted)]"
                  }
                >
                  0{s.n} {s.text}
                </span>
              </span>
            ))}
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* 左侧节点勾选清单 */}
        <div className="swiss-card flex flex-col overflow-hidden xl:col-span-5">
          <div className="space-y-3 border-b border-[var(--border-hairline)] p-4">
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-[var(--text-primary)]">
                节点勾选
                <span className="ml-2 rounded-full bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--text-secondary)]">
                  已选 {orderedSelected.length}
                </span>
              </div>
              <button
                onClick={() => onChangeSelected(new Set())}
                className="text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              >
                清空选择
              </button>
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="筛选节点名..."
                className="swiss-input w-full py-1.5 pr-3 pl-8.5 text-xs"
              />
            </div>

            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <button
                onClick={() => onChangeSelected(new Set(allNodes.filter((n) => n.verdict === "CLEAN").map((n) => n.node)))}
                className="rounded-full border border-emerald-700/25 bg-emerald-700/[0.08] px-2.5 py-1 font-medium text-emerald-800 transition hover:bg-emerald-700/[0.14] dark:text-emerald-300"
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
                className="rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1 font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              >
                仅美/新/日/台
              </button>
              <div className="inline-flex items-center overflow-hidden rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)]">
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
                  className="px-2.5 py-1 font-medium text-[var(--text-secondary)] transition hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                >
                  纯净且 ≤
                </button>
                <input
                  type="number"
                  value={maxDelay}
                  onChange={(e) => setMaxDelay(Number(e.target.value) || 400)}
                  aria-label="最大延迟阈值(ms)"
                  className="w-12 border-l border-[var(--border-hairline)] bg-[var(--bg-surface)] px-1.5 py-0.5 text-center font-mono text-[11px] text-[var(--text-primary)] focus:outline-none"
                />
                <span className="pr-2 pl-0.5 font-mono text-[10px] text-[var(--text-muted)]">ms</span>
              </div>
            </div>
          </div>

          <div className="max-h-[580px] flex-1 divide-y divide-[var(--border-hairline)] overflow-y-auto">
            {visibleNodes.map((n) => {
              const checked = selectedNodes.has(n.node);
              return (
                <label
                  key={n.node}
                  className={`flex cursor-pointer items-center justify-between gap-2 px-4 py-2.5 text-xs transition ${
                    checked
                      ? "bg-emerald-700/[0.04] dark:bg-emerald-400/[0.06]"
                      : "hover:bg-[var(--bg-hover)]/60"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggle(n.node)}
                      className="h-3.5 w-3.5 accent-stone-800 dark:accent-stone-200"
                    />
                    <span className={`truncate ${checked ? "font-semibold text-[var(--text-primary)]" : "text-[var(--text-secondary)]"}`}>
                      {masker.node(n.node)}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                      {n.delay_ms != null ? `${n.delay_ms}ms` : "—"}
                    </span>
                    <VerdictBadge verdict={n.verdict} compact />
                  </div>
                </label>
              );
            })}
          </div>
        </div>

        {/* 右侧正则与安全写回 */}
        <div className="space-y-5 xl:col-span-7">
          <div className="swiss-card space-y-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">实时 RE2 白名单正则</h3>
              <div className="flex flex-wrap gap-1.5">
                <button
                  onClick={() => void copyText(liveRegex, "regex")}
                  disabled={!liveRegex}
                  className="swiss-btn-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  {copied === "regex" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  复制正则
                </button>
                <button
                  onClick={() => void copyText(liveSnippet, "snippet")}
                  disabled={!liveRegex}
                  className="swiss-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  {copied === "snippet" ? <Check className="h-3.5 w-3.5" /> : <FileCode2 className="h-3.5 w-3.5" />}
                  复制锚点片段
                </button>
                <button
                  onClick={downloadRegex}
                  disabled={!liveRegex}
                  className="swiss-btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs disabled:opacity-40"
                >
                  <Download className="h-3.5 w-3.5" />
                  导出 .js
                </button>
              </div>
            </div>

            <pre className="swiss-subtle max-h-28 overflow-auto p-3.5 font-mono text-[11.5px] leading-relaxed break-words whitespace-pre-wrap text-[var(--text-primary)]">
              {liveRegex ? liveRegex.replace(/\|/g, "|\u200B") : "（请在左侧至少勾选一个节点）"}
            </pre>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">目标分组注释名</span>
                <input
                  value={groupName}
                  onChange={(e) => setGroupName(e.target.value)}
                  className="swiss-input w-full px-3 py-1.5 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">脚本键名 / 常量名</span>
                <input
                  value={variableName}
                  onChange={(e) => setVariableName(e.target.value)}
                  className="swiss-input w-full px-3 py-1.5 font-mono text-xs"
                />
              </label>
            </div>
          </div>

          <div className="swiss-card space-y-4 p-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <Save className="h-4 w-4 text-[var(--text-muted)]" />
                安全写回本机 Script.js
              </div>
              <span className="font-mono text-[10px] text-[var(--text-muted)]">差异预览 · 自动备份 · 原子替换</span>
            </div>

            <div className="space-y-3">
              <label className="block space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">本机 Script.js 绝对路径</span>
                <input
                  value={scriptPath}
                  onChange={(e) => {
                    setScriptPath(e.target.value);
                    setPreview(null);
                  }}
                  placeholder="C:\Users\...\profiles\Script.js"
                  className="swiss-input w-full px-3 py-1.5 font-mono text-xs"
                />
              </label>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="space-y-1 text-xs">
                  <span className="text-[var(--text-secondary)]">定位模式</span>
                  <select
                    value={patternMode}
                    onChange={(e) => {
                      setPatternMode(e.target.value as "anchor" | "variable" | "custom_regex");
                      setPreview(null);
                    }}
                    className="swiss-input w-full px-3 py-1.5 text-xs"
                  >
                    <option value="variable">变量/键名赋值行</option>
                    <option value="anchor">成对锚点注释</option>
                    <option value="custom_regex">自定义捕获正则</option>
                  </select>
                </label>
                <div className="flex items-end">
                  <button
                    onClick={() => void handlePreview()}
                    disabled={busy}
                    className="swiss-btn-primary w-full px-3.5 py-1.5 text-xs disabled:opacity-40"
                  >
                    生成代码差异预览
                  </button>
                </div>
              </div>
            </div>

            {patternMode === "custom_regex" && (
              <input
                value={customPattern}
                onChange={(e) => setCustomPattern(e.target.value)}
                placeholder={'包含 1 个捕获组 (...)，例如：verifiedCleanWhitelistRegex:\\s*"([^"]*)"'}
                className="swiss-input w-full px-3 py-1.5 font-mono text-xs"
              />
            )}

            <div className="text-[11px] text-[var(--text-muted)]">自动备份保存在项目 data/backups/，不污染代理目录</div>

            {preview && (
              <div className="space-y-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-subtle)]/60 p-4">
                <div
                  className={`text-xs font-medium ${
                    preview.matched ? "text-emerald-800 dark:text-emerald-300" : "text-amber-800 dark:text-amber-300"
                  }`}
                >
                  {preview.message.replace("“变量匹配”", "“变量/键名赋值行”")}
                </div>
                {preview.diff_text && (
                  <div className="max-h-60 overflow-auto rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] font-mono text-[11px]">
                    {preview.diff_text.split("\n").map((line, i) => {
                      const isAdd = line.startsWith("+") && !line.startsWith("+++");
                      const isDel = line.startsWith("-") && !line.startsWith("---");
                      const cls = isAdd
                        ? "bg-emerald-700/[0.09] text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-300"
                        : isDel
                          ? "bg-rose-700/[0.09] text-rose-800 dark:bg-rose-400/15 dark:text-rose-300"
                          : "text-[var(--text-secondary)]";
                      return (
                        <div key={i} className={`flex ${cls}`}>
                          <span className="w-9 shrink-0 select-none border-r border-[var(--border-hairline)] px-2 py-0.5 text-right text-[10px] text-[var(--text-muted)]">
                            {i + 1}
                          </span>
                          <span className="px-2.5 py-0.5 whitespace-pre">{line}</span>
                        </div>
                      );
                    })}
                  </div>
                )}
                {preview.matched && preview.changed && (
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <label className="flex cursor-pointer items-center gap-2 text-xs text-[var(--text-primary)]">
                      <input
                        type="checkbox"
                        checked={confirmed}
                        onChange={(e) => setConfirmed(e.target.checked)}
                        className="accent-stone-800 dark:accent-stone-200"
                      />
                      <span>我已审阅代码差异，确认自动备份后写回</span>
                    </label>
                    <button
                      onClick={() => void handleApply()}
                      disabled={!confirmed || busy}
                      className="rounded-[9px] bg-emerald-700 px-4 py-1.5 text-xs font-medium text-white transition hover:bg-emerald-600 disabled:opacity-40"
                    >
                      确认备份并写回
                    </button>
                  </div>
                )}
              </div>
            )}

            {backups.length > 0 && (
              <div className="space-y-2 border-t border-[var(--border-hairline)] pt-4">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)]">
                  <History className="h-3.5 w-3.5" />
                  自动备份快照（可随时回滚）
                </div>
                <div className="max-h-36 space-y-1.5 overflow-y-auto">
                  {backups.map((b) => (
                    <div
                      key={b.backup_id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 px-3 py-2 text-xs"
                    >
                      <div className="min-w-0 truncate">
                        <span className="font-mono text-[11px] text-[var(--text-primary)]">{b.created_at}</span>
                        <span className="ml-2 text-[11px] text-[var(--text-muted)]">{b.filename}</span>
                      </div>
                      <button
                        onClick={() => void handleRollback(b.backup_id)}
                        disabled={busy}
                        className="swiss-btn-secondary inline-flex shrink-0 items-center gap-1 px-2.5 py-1 text-[11px]"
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
        </div>
      </div>
    </div>
  );
}
