import { Check, ExternalLink, Radar, X } from "lucide-react";
import type { NodeResult } from "../api/types";
import type { ClientMasker } from "../utils/mask";
import { VerdictBadge } from "./VerdictBadge";

const PROBE_LABELS: Record<string, string> = {
  accounts: "谷歌登录系统",
  policies: "服务条款版本",
  play: "谷歌应用商店",
  gemini: "谷歌大模型 Gemini",
  youtube_sw: "影音服务 sw.js_data",
  google_home: "谷歌搜索首页",
  cloudflare: "Cloudflare 追踪",
  openai: "OpenAI 门禁",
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

export function NodeDrawer({
  node,
  masker,
  inWhitelist,
  onClose,
  onToggleWhitelist,
  onDeepProbeNode,
}: NodeDrawerProps) {
  if (!node) return null;

  const probeEntries = Object.entries(node.probes);

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-950/40 backdrop-blur-[1px]" onClick={onClose}>
      <aside
        className="flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div className="min-w-0">
            <div className="mb-1.5 flex items-center gap-2">
              <VerdictBadge verdict={node.verdict} />
              {node.delay_ms != null && (
                <span className="font-mono text-xs text-slate-500 tabular-nums dark:text-slate-400">
                  {node.delay_ms} ms
                </span>
              )}
            </div>
            <h3 className="truncate text-base font-semibold text-slate-900 dark:text-slate-100" title={masker.node(node.node)}>
              {masker.node(node.node)}
            </h3>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => onDeepProbeNode(node.node)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
            >
              <Radar className="h-3.5 w-3.5" />
              用此节点跑 15 项深度体检
            </button>
            <button
              onClick={() => onToggleWhitelist(node.node)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                inWhitelist
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "border-slate-300 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              }`}
            >
              <Check className="h-3.5 w-3.5" />
              {inWhitelist ? "已在白名单（点击移出）" : "加入白名单"}
            </button>
          </div>

          <section className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs dark:border-slate-800 dark:bg-slate-950/50">
            <div className="flex justify-between gap-2">
              <span className="text-slate-500">谷歌所见出口</span>
              <span className="font-mono font-medium">{masker.ip(node.google_seen_ip)}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-slate-500">Cloudflare 出口</span>
              <span className="font-mono font-medium">
                {masker.ip(node.cf_ip)} ({node.cf_loc ?? "-"})
              </span>
            </div>
            {node.reasons.length > 0 && (
              <div className="pt-1 text-slate-700 dark:text-slate-300">
                <span className="text-slate-500">判定原因：</span>
                {masker.text(node.reasons.join("；"))}
              </div>
            )}
            {node.info_notes.length > 0 && (
              <div className="text-sky-700 dark:text-sky-300">
                <span className="text-slate-500">参考提示：</span>
                {masker.text(node.info_notes.join("；"))}
              </div>
            )}
          </section>

          <section>
            <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">探针原始明细与耗时</h4>
            <div className="space-y-2">
              {probeEntries.map(([key, outcome]) => (
                <div key={key} className="rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-800 dark:text-slate-100">{PROBE_LABELS[key] ?? key}</span>
                    <div className="flex items-center gap-2">
                      {outcome.latency_ms != null && (
                        <span className="font-mono text-[11px] text-slate-400 tabular-nums">{outcome.latency_ms}ms</span>
                      )}
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          outcome.ok
                            ? "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300"
                            : "bg-rose-500/12 text-rose-700 dark:text-rose-300"
                        }`}
                      >
                        {outcome.ok ? "OK" : "FAIL"}
                      </span>
                    </div>
                  </div>
                  {outcome.error && <div className="mt-1 text-rose-600 dark:text-rose-400">{masker.text(outcome.error)}</div>}
                  <pre className="mt-1.5 max-h-28 overflow-auto rounded bg-slate-100 p-1.5 font-mono text-[10.5px] text-slate-600 dark:bg-slate-950 dark:text-slate-300">
                    {masker.text(JSON.stringify(outcome.raw, null, 2))}
                  </pre>
                </div>
              ))}
            </div>
          </section>
        </div>

        <div className="border-t border-slate-200 px-5 py-3 text-[11px] text-slate-400 dark:border-slate-800">
          <span className="inline-flex items-center gap-1">
            <ExternalLink className="h-3 w-3" />
            深度体检将在临时隔离单端口沙盒运行，不影响当前系统代理。
          </span>
        </div>
      </aside>
    </div>
  );
}
