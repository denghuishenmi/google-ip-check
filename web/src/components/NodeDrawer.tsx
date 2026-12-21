import { useState } from "react";
import { Check, ChevronDown, ChevronRight, ExternalLink, Radar, X } from "lucide-react";
import type { NodeResult } from "../api/types";
import type { ClientMasker } from "../utils/mask";
import { LatencyBar } from "./Charts";
import { RegionChip, VerdictBadge } from "./VerdictBadge";

const PROBE_LABELS: Record<string, string> = {
  accounts: "谷歌登录系统",
  policies: "服务条款版本",
  play: "谷歌应用商店",
  gemini: "谷歌大模型 Gemini",
  youtube_sw: "影音服务地区",
  google_home: "谷歌搜索首页",
  cloudflare: "Cloudflare 追踪",
  openai: "OpenAI 地区门禁",
  sandbox: "隔离沙盒",
};

interface NodeDrawerProps {
  node: NodeResult | null;
  masker: ClientMasker;
  inWhitelist: boolean;
  onClose: () => void;
  onToggleWhitelist: (nodeName: string) => void;
  onDeepProbeNode: (nodeName: string) => void;
}

function summarizeRawOutcome(key: string, raw: Record<string, unknown>, masker: ClientMasker): string {
  if (!raw || Object.keys(raw).length === 0) return "—";
  if (key === "accounts") return `region = ${String(raw.region_code ?? "-")}`;
  if (key === "policies") return `${String(raw.country_version ?? "-")} (${String(raw.country_code ?? "-")})`;
  if (key === "play") return `${String(raw.region_name ?? "-")} (${String(raw.country_code ?? "-")})`;
  if (key === "gemini") return `${String(raw.country_code ?? raw.region_code3 ?? "-")} · ${raw.available ? "可用" : "受限"}`;
  if (key === "youtube_sw") {
    const ip = raw.seen_ip ? ` · ${masker.ip(String(raw.seen_ip))}` : "";
    return `${String(raw.region_code ?? "-")}${raw.has_google_cn ? " [google.cn]" : ""}${ip}`;
  }
  if (key === "google_home") return `${String(raw.footer_country ?? "-")} (${String(raw.country_code ?? "-")})`;
  if (key === "cloudflare") return `${String(raw.country_code ?? "-")} · ${String(raw.colo ?? "-")} · ${masker.ip(String(raw.ip ?? ""))}`;
  if (key === "openai") return `${raw.available ? "可用" : "受限"} (HTTP ${String(raw.status ?? "-")})`;
  return masker.text(JSON.stringify(raw));
}

export function NodeDrawer({
  node,
  masker,
  inWhitelist,
  onClose,
  onToggleWhitelist,
  onDeepProbeNode,
}: NodeDrawerProps) {
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(new Set());

  if (!node) return null;

  const probeEntries = Object.entries(node.probes);
  const maxLatency = Math.max(
    1,
    ...probeEntries.map(([, o]) => (typeof o.latency_ms === "number" ? o.latency_ms : 0)),
  );

  const toggleRaw = (key: string) => {
    setExpandedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const allExpanded = probeEntries.length > 0 && expandedKeys.size >= probeEntries.length;
  const toggleAllRaw = () => {
    if (allExpanded) setExpandedKeys(new Set());
    else setExpandedKeys(new Set(probeEntries.map(([k]) => k)));
  };

  const ipTag = (ip: string | null | undefined) => {
    if (!ip) return null;
    return ip.includes(":") ? "IPv6" : "IPv4";
  };

  const matrixCells: Array<{ label: string; code: string | null | undefined; highlight?: boolean; custom?: string }> = [
    { label: "登录", code: node.accounts },
    { label: "条款", code: node.policies },
    { label: "商店", code: node.play },
    { label: "Gemini", code: node.gemini },
    { label: "影音", code: node.youtube },
    { label: "首页", code: node.home },
    { label: "CF 出口", code: node.cf_loc, highlight: false },
    {
      label: "OpenAI",
      code: null,
      custom: node.openai_available === true ? "OK" : node.openai_available === false ? "NO" : "—",
    },
  ];

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-black/25 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <aside
        className="animate-drawer-in flex h-full w-full max-w-[460px] flex-col border-l border-[var(--border-hairline)] bg-[var(--bg-surface)] shadow-[var(--shadow-float)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* 抽屉固定顶栏与快捷动作区（彻底隔离滚动区，避免粘性露边） */}
        <div className="shrink-0 space-y-3.5 border-b border-[var(--border-hairline)] bg-[var(--bg-surface)] px-6 py-5">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2.5">
                <VerdictBadge verdict={node.verdict} />
                <LatencyBar delayMs={node.delay_ms} />
              </div>
              <h3
                className="truncate text-[17px] font-semibold tracking-tight text-[var(--text-primary)]"
                title={masker.node(node.node)}
              >
                {masker.node(node.node)}
              </h3>
            </div>
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-[var(--text-muted)] transition hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
              aria-label="关闭详情"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => onDeepProbeNode(node.node)}
              className="swiss-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
            >
              <Radar className="h-3.5 w-3.5" />
              运行 15 项单节点深检
            </button>
            <button
              onClick={() => onToggleWhitelist(node.node)}
              className={`inline-flex items-center gap-1.5 rounded-[9px] border px-3.5 py-2 text-xs font-medium transition ${
                inWhitelist
                  ? "border-emerald-700/30 bg-emerald-700/[0.08] text-emerald-800 dark:border-emerald-400/30 dark:bg-emerald-400/15 dark:text-emerald-300"
                  : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              <Check className="h-3.5 w-3.5" />
              {inWhitelist ? "已在白名单（点击移出）" : "加入纯净白名单"}
            </button>
          </div>
        </div>

        {/* 主内容独立滚动区 */}
        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-6 py-5">

          {/* 8 项核心业务线速览矩阵 */}
          <section className="space-y-2.5">
            <div className="font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-[var(--text-muted)]">
              业务线归属矩阵
            </div>
            <div className="grid grid-cols-4 gap-2">
              {matrixCells.map((cell) => (
                <div key={cell.label} className="swiss-subtle flex flex-col items-center justify-center gap-1 px-2 py-2.5 text-center">
                  <span className="text-[10px] text-[var(--text-muted)]">{cell.label}</span>
                  {cell.custom ? (
                    <span
                      className={`font-mono text-xs font-semibold ${
                        cell.custom === "OK"
                          ? "text-emerald-700 dark:text-emerald-400"
                          : cell.custom === "NO"
                            ? "text-rose-700 dark:text-rose-400"
                            : "text-[var(--text-muted)]"
                      }`}
                    >
                      {cell.custom}
                    </span>
                  ) : (
                    <RegionChip code={cell.code} highlightRestricted={cell.highlight !== false} />
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* 出口地址与诊断理由 */}
          <section className="swiss-subtle space-y-2.5 p-4 text-xs">
            <div className="flex items-start justify-between gap-3">
              <span className="inline-flex shrink-0 items-center gap-1.5 text-[var(--text-muted)]">
                谷歌实际所见出口
                {ipTag(node.google_seen_ip) && (
                  <span className="rounded bg-[var(--bg-surface)] px-1.5 py-[1px] font-mono text-[9.5px] font-medium text-[var(--text-secondary)] ring-1 ring-[var(--border-hairline)]">
                    {ipTag(node.google_seen_ip)}
                  </span>
                )}
              </span>
              <span className="break-all text-right font-mono font-medium text-[var(--text-primary)]">
                {masker.ip(node.google_seen_ip)}
              </span>
            </div>
            <div className="flex items-start justify-between gap-3">
              <span className="inline-flex shrink-0 items-center gap-1.5 text-[var(--text-muted)]">
                Cloudflare 出口
                {ipTag(node.cf_ip) && (
                  <span className="rounded bg-[var(--bg-surface)] px-1.5 py-[1px] font-mono text-[9.5px] font-medium text-[var(--text-secondary)] ring-1 ring-[var(--border-hairline)]">
                    {ipTag(node.cf_ip)}
                  </span>
                )}
              </span>
              <span className="break-all text-right font-mono font-medium text-[var(--text-primary)]">
                {masker.ip(node.cf_ip)} ({node.cf_loc ?? "-"})
              </span>
            </div>
            {node.reasons.length > 0 && (
              <div className="border-t border-[var(--border-hairline)] pt-2.5 leading-relaxed text-[var(--text-primary)]">
                <span className="text-[var(--text-muted)]">判定依据：</span>
                {masker.text(node.reasons.join("；"))}
              </div>
            )}
            {node.info_notes.length > 0 && (
              <div className="leading-relaxed text-blue-700 dark:text-blue-400">
                <span className="text-[var(--text-muted)]">补充参考：</span>
                {masker.text(node.info_notes.join("；"))}
              </div>
            )}
          </section>

          {/* 探针耗时与折叠式原始明细 */}
          <section className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h4 className="font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-[var(--text-muted)]">
                各探针耗时与响应摘要
              </h4>
              <button
                type="button"
                onClick={toggleAllRaw}
                className="text-[11px] font-medium text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
              >
                {allExpanded ? "全部折叠 JSON" : "全部展开 JSON"}
              </button>
            </div>
            <div className="divide-y divide-[var(--border-hairline)] overflow-hidden rounded-xl border border-[var(--border-hairline)]">
              {probeEntries.map(([key, outcome]) => {
                const isOpen = expandedKeys.has(key);
                const latPct =
                  outcome.latency_ms != null ? Math.max(6, Math.round((outcome.latency_ms / maxLatency) * 100)) : 0;
                return (
                  <div key={key} className="bg-[var(--bg-surface)]">
                    <button
                      type="button"
                      onClick={() => toggleRaw(key)}
                      className="flex w-full flex-col gap-1.5 px-3.5 py-2.5 text-left transition hover:bg-[var(--bg-hover)]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-primary)]">
                          {isOpen ? (
                            <ChevronDown className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                          ) : (
                            <ChevronRight className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                          )}
                          {PROBE_LABELS[key] ?? key}
                        </span>
                        <div className="flex items-center gap-2">
                          {outcome.latency_ms != null && (
                            <span className="font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                              {outcome.latency_ms}ms
                            </span>
                          )}
                          <span
                            className={`rounded-md px-1.5 py-[1px] font-mono text-[10px] font-semibold ${
                              outcome.ok
                                ? "bg-emerald-700/[0.09] text-emerald-700 dark:bg-emerald-400/15 dark:text-emerald-300"
                                : "bg-rose-700/[0.1] text-rose-700 dark:bg-rose-400/15 dark:text-rose-300"
                            }`}
                          >
                            {outcome.ok ? "OK" : "FAIL"}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center justify-between gap-3 pl-5">
                        <span className="truncate font-mono text-[11px] text-[var(--text-secondary)]">
                          {outcome.error
                            ? masker.text(outcome.error)
                            : summarizeRawOutcome(key, outcome.raw, masker)}
                        </span>
                        {outcome.latency_ms != null && (
                          <div className="h-1 w-14 shrink-0 overflow-hidden rounded-full bg-[var(--border-hairline)]">
                            <div
                              className="h-full rounded-full bg-[var(--text-secondary)]/70"
                              style={{ width: `${latPct}%` }}
                            />
                          </div>
                        )}
                      </div>
                    </button>
                    {isOpen && (
                      <div className="border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3.5 py-2.5">
                        <pre className="max-h-40 overflow-auto font-mono text-[10.5px] leading-relaxed text-[var(--text-secondary)]">
                          {masker.text(JSON.stringify(outcome.raw, null, 2))}
                        </pre>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        </div>

        <div className="border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 px-6 py-3 text-[11px] text-[var(--text-muted)]">
          <span className="inline-flex items-center gap-1.5">
            <ExternalLink className="h-3 w-3" />
            单节点深度体检在独立临时沙盒运行，不中断当前桌面代理。
          </span>
        </div>
      </aside>
    </div>
  );
}
