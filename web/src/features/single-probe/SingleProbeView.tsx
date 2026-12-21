import { useState } from "react";
import { AlertTriangle, CheckCircle2, Compass, ExternalLink, Play, Radar, SlidersHorizontal } from "lucide-react";
import type { BatchReport, SingleProbeReport } from "../../api/types";
import { PageHeader } from "../../components/PageHeader";
import type { ClientMasker } from "../../utils/mask";

interface SingleProbeViewProps {
  batchReport: BatchReport | null;
  report: SingleProbeReport | null;
  liveProbes: Record<string, Record<string, unknown>>;
  probing: boolean;
  initialNodeName: string;
  masker: ClientMasker;
  onStartProbe: (params: {
    mode: "local" | "proxy" | "clash_node";
    proxy: string;
    node_name: string;
    appengine_url: string;
    maps_key: string;
  }) => void;
}

const GOOGLE_CORE_PROBES: Array<{ key: string; label: string; sub: string }> = [
  { key: "google_accounts", label: "谷歌登录系统", sub: "accounts.google.com" },
  { key: "policies", label: "服务条款版本", sub: "policies.google.com" },
  { key: "google_play", label: "谷歌应用商店", sub: "play.google.com" },
  { key: "google_gemini", label: "谷歌大模型 Gemini", sub: "gemini.google.com" },
  { key: "youtube_sw", label: "影音服务地区", sub: "youtube.com/sw.js_data" },
  { key: "youtube_premium", label: "影音会员可用性", sub: "youtubei/v1/browse" },
  { key: "googlevideo_cdn", label: "视频边缘机房", sub: "redirector.googlevideo.com" },
  { key: "google_home", label: "谷歌搜索首页", sub: "www.google.com" },
  { key: "google_search", label: "搜索人机风控", sub: "www.google.com/search" },
];

const BENCHMARK_PROBES: Array<{ key: string; label: string; sub: string }> = [
  { key: "openai", label: "OpenAI 地区门禁", sub: "ios.chat.openai.com" },
  { key: "cloudflare", label: "Cloudflare 追踪", sub: "cdn-cgi/trace" },
  { key: "apple_gcc", label: "苹果全球探针", sub: "gspe1-ssl.ls.apple.com" },
  { key: "onetrust", label: "OneTrust 合规库", sub: "geolocation.onetrust.com" },
  { key: "google_maps", label: "谷歌地图坐标", sub: "google.com/maps" },
  { key: "public_ip", label: "常规参考出口", sub: "ipify + 三级归属库" },
];

function summarizeProbe(
  key: string,
  data: Record<string, unknown>,
  masker: ClientMasker,
  primaryRegion?: string | null,
): { main: string; tone?: "ok" | "warn" | "bad"; note?: string } {
  if (!data.ok) return { main: masker.text(String(data.error ?? "探测失败")), tone: "bad" };
  const isDiverged = (code: string) => Boolean(primaryRegion && code && code !== "-" && code !== primaryRegion);
  switch (key) {
    case "public_ip":
      return { main: `${masker.ip(String(data.ip ?? ""))} · ${String(data.country ?? "")} ${String(data.city ?? "")}`.trim() };
    case "google_accounts": {
      const code = String(data.region_code ?? "-");
      const div = isDiverged(code);
      return {
        main: code,
        tone: code === "CN" ? "bad" : ["HK", "IR", "RU"].includes(code) || div ? "warn" : "ok",
        note: div ? "偏离主归属" : undefined,
      };
    }
    case "policies": {
      const code = String(data.country_code ?? "-");
      const div = isDiverged(code);
      return {
        main: `${String(data.country_version ?? "-")} (${code})`,
        tone: code === "CN" ? "bad" : div ? "warn" : "ok",
        note: div ? "偏离主归属" : undefined,
      };
    }
    case "google_play": {
      const code = String(data.country_code ?? "-");
      const div = isDiverged(code);
      return {
        main: `${String(data.region_name ?? "-")} (${code})`,
        tone: code === "CN" ? "bad" : div ? "warn" : "ok",
        note: div ? "偏离主归属" : undefined,
      };
    }
    case "google_gemini": {
      const code = String(data.country_code ?? data.region_code3 ?? "-");
      const div = isDiverged(code);
      return {
        main: `${code} · ${data.available ? "可用" : "受限"}`,
        tone: !data.available ? "bad" : div ? "warn" : "ok",
        note: div ? "偏离主归属" : undefined,
      };
    }
    case "youtube_sw": {
      const code = String(data.region_code ?? "-");
      const div = isDiverged(code);
      return {
        main: `${code}${data.has_google_cn ? " [google.cn]" : ""}`,
        tone: data.has_google_cn || code === "CN" ? "bad" : div || code === "HK" ? "warn" : "ok",
        note: div ? "分流偏离" : undefined,
      };
    }
    case "youtube_premium":
      return { main: data.premium_available ? "支持会员" : "不支持 / 受限", tone: data.premium_available ? "ok" : "warn" };
    case "googlevideo_cdn": {
      const loc = String(data.location ?? "");
      const iata = String(data.iata ?? "-");
      const isHkOrCn = iata === "HKG" || loc.includes("香港") || loc.includes("中国");
      return {
        main: `${iata} ${loc}`.trim() || String(data.node ?? "-"),
        tone: primaryRegion && primaryRegion !== "HK" && isHkOrCn ? "warn" : undefined,
      };
    }
    case "google_home": {
      const code = String(data.country_code ?? "-");
      const div = isDiverged(code);
      return {
        main: `${String(data.footer_country ?? "-")} (${code})${data.has_google_cn ? " [google.cn]" : ""}`,
        tone: data.has_google_cn || code === "CN" ? "bad" : div ? "warn" : "ok",
      };
    }
    case "google_search":
      return { main: data.captcha ? "触发人机验证 (/sorry)" : "正常无验证", tone: data.captcha ? "warn" : "ok" };
    case "google_maps":
      return { main: masker.coord(data.lat as number | undefined, data.lng as number | undefined) };
    case "apple_gcc":
      return { main: String(data.country_code ?? "-") };
    case "cloudflare":
      return { main: `${String(data.country_code ?? "-")} · ${String(data.colo ?? "-")} · ${masker.ip(String(data.ip ?? ""))}` };
    case "onetrust":
      return { main: `${String(data.country_code ?? "-")}${data.state_name ? ` / ${String(data.state_name)}` : ""}` };
    case "openai":
      return {
        main: `${data.available ? "可用" : "受限"} (HTTP ${String(data.status ?? "-")})`,
        tone: data.available ? "ok" : "bad",
      };
    default:
      return { main: JSON.stringify(data) };
  }
}

export function SingleProbeView({
  batchReport,
  report,
  liveProbes,
  probing,
  initialNodeName,
  masker,
  onStartProbe,
}: SingleProbeViewProps) {
  const [mode, setMode] = useState<"local" | "proxy" | "clash_node">(initialNodeName ? "clash_node" : "local");
  const [proxy, setProxy] = useState("");
  const [nodeName, setNodeName] = useState(initialNodeName || batchReport?.nodes[0]?.node || "");
  const [showExtras, setShowExtras] = useState(false);
  const [appengineUrl, setAppengineUrl] = useState("");
  const [mapsKey, setMapsKey] = useState("");

  const activeResults = probing ? liveProbes : report?.results ?? {};
  const publicIp = activeResults.public_ip;
  const seenIp = activeResults.google_seen_ip;
  const mapsData = activeResults.google_maps;
  const lat = typeof mapsData?.lat === "number" ? mapsData.lat : null;
  const lng = typeof mapsData?.lng === "number" ? mapsData.lng : null;

  // 计算核心业务线主归属（众数），用于在分裂状态下精准高亮偏离项
  const primaryRegion = (() => {
    const votes = new Map<string, number>();
    for (const k of ["google_accounts", "policies", "google_play", "google_gemini", "youtube_sw"]) {
      const d = activeResults[k];
      if (!d?.ok) continue;
      const code = String(d.region_code ?? d.country_code ?? "").toUpperCase();
      if (code && code.length === 2) votes.set(code, (votes.get(code) ?? 0) + 1);
    }
    let best: string | null = null;
    let max = 0;
    for (const [code, cnt] of votes) {
      if (cnt > max) {
        max = cnt;
        best = code;
      }
    }
    return votes.size > 1 ? best : null;
  })();

  const renderProbeCard = (itemMeta: { key: string; label: string; sub: string }) => {
    const item = activeResults[itemMeta.key];
    const ok = Boolean(item?.ok);
    const latMs = typeof item?.latency_ms === "number" ? item.latency_ms : null;
    const summary = item ? summarizeProbe(itemMeta.key, item, masker, primaryRegion) : null;
    const valColor =
      summary?.tone === "bad"
        ? "text-rose-700 dark:text-rose-400"
        : summary?.tone === "warn"
          ? "text-amber-700 dark:text-amber-300"
          : summary?.tone === "ok"
            ? "text-emerald-800 dark:text-emerald-300"
            : "text-[var(--text-primary)]";
    const latPct = latMs != null ? Math.min(100, Math.max(8, Math.round((latMs / 2500) * 100))) : 0;

    return (
      <div
        key={itemMeta.key}
        className="swiss-card flex flex-col justify-between gap-2.5 p-4 transition hover:border-[var(--border-strong)]"
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-xs font-medium text-[var(--text-primary)]">{itemMeta.label}</div>
            <div className="truncate font-mono text-[10px] text-[var(--text-muted)]">{itemMeta.sub}</div>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            {latMs != null && (
              <span className="font-mono text-[10px] tabular-nums text-[var(--text-muted)]">{latMs}ms</span>
            )}
            {!item ? (
              <span className={`h-2 w-2 rounded-full ${probing ? "animate-pulse bg-blue-500" : "bg-[var(--border-strong)]"}`} />
            ) : ok ? (
              <span className="rounded-md bg-emerald-700/[0.09] px-1.5 py-[1px] font-mono text-[10px] font-semibold text-emerald-700 dark:bg-emerald-400/15 dark:text-emerald-300">
                OK
              </span>
            ) : (
              <span className="rounded-md bg-rose-700/[0.1] px-1.5 py-[1px] font-mono text-[10px] font-semibold text-rose-700 dark:bg-rose-400/15 dark:text-rose-300">
                FAIL
              </span>
            )}
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div
              className={`truncate font-mono text-[13px] font-semibold tabular-nums ${summary ? valColor : "text-[var(--text-muted)]"}`}
              title={summary?.main ?? ""}
            >
              {summary ? summary.main : probing ? "并发探测中..." : "待检测"}
            </div>
            {summary?.note && (
              <span className="shrink-0 rounded bg-amber-600/12 px-1.5 py-[1px] text-[10px] font-medium text-amber-800 dark:bg-amber-400/15 dark:text-amber-300">
                {summary.note}
              </span>
            )}
          </div>
          <div className="h-[3px] w-full overflow-hidden rounded-full bg-[var(--border-hairline)]">
            {latMs != null && (
              <div
                className={`h-full rounded-full ${
                  summary?.tone === "bad"
                    ? "bg-rose-600/75 dark:bg-rose-400/75"
                    : summary?.tone === "warn"
                      ? "bg-amber-500/80 dark:bg-amber-400/80"
                      : "bg-[var(--text-secondary)]/55"
                }`}
                style={{ width: `${latPct}%` }}
              />
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="02 / SINGLE EXIT DEEP PROBE"
        title="单出口 15 项深度体检"
        subtitle="并发核验谷歌全系 9 条核心信号与 6 项跨大厂基准，自动识别双栈出口差异、账号级局部送中与搜索人机风控。"
        actions={
          <button
            disabled={probing || (mode === "clash_node" && !nodeName)}
            onClick={() => onStartProbe({ mode, proxy, node_name: nodeName, appengine_url: appengineUrl, maps_key: mapsKey })}
            className="swiss-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs disabled:opacity-45"
          >
            {probing ? <Radar className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
            {probing ? "并发探测中..." : "开始 15 项深检"}
          </button>
        }
      />

      {/* 目标选择器 */}
      <div className="swiss-card p-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex rounded-[10px] border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5 text-xs">
            {[
              { key: "local" as const, label: "本机当前出口" },
              { key: "proxy" as const, label: "指定代理 URL" },
              { key: "clash_node" as const, label: "指定 Clash 节点" },
            ].map((item) => (
              <button
                key={item.key}
                onClick={() => setMode(item.key)}
                className={`rounded-lg px-3 py-1.5 font-medium transition ${
                  mode === item.key
                    ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-[var(--shadow-card)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          {mode === "proxy" && (
            <input
              value={proxy}
              onChange={(e) => setProxy(e.target.value)}
              placeholder="http://127.0.0.1:7890"
              className="swiss-input min-w-[220px] flex-1 px-3 py-1.5 font-mono text-xs"
            />
          )}

          {mode === "clash_node" && (
            <select
              value={nodeName}
              onChange={(e) => setNodeName(e.target.value)}
              className="swiss-input min-w-[240px] flex-1 px-3 py-1.5 text-xs"
            >
              {(batchReport?.nodes ?? []).map((n) => (
                <option key={n.node} value={n.node}>
                  {masker.node(n.node)}
                </option>
              ))}
              {!batchReport && <option value="">请先运行批量扫描获取节点列表</option>}
            </select>
          )}

          <button
            onClick={() => setShowExtras((v) => !v)}
            className="swiss-btn-secondary ml-auto inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            方案 1 / 2 增强
          </button>
        </div>

        {showExtras && (
          <div className="mt-4 grid grid-cols-1 gap-3 border-t border-[var(--border-hairline)] pt-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs">
              <span className="text-[var(--text-secondary)]">方案 1：App Engine 回显 URL（仅当次内存使用，绝不落盘）</span>
              <input
                value={appengineUrl}
                onChange={(e) => setAppengineUrl(e.target.value)}
                placeholder="https://your-project.appspot.com"
                className="swiss-input w-full px-3 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-[var(--text-secondary)]">方案 2：Maps Geolocation API Key（仅当次内存使用，绝不落盘）</span>
              <input
                type="password"
                value={mapsKey}
                onChange={(e) => setMapsKey(e.target.value)}
                placeholder="AIza..."
                className="swiss-input w-full px-3 py-1.5 font-mono text-xs"
              />
            </label>
          </div>
        )}
      </div>

      {/* 综合结论横幅 */}
      {report && !probing && (
        <div
          className={`rounded-2xl border p-5 text-xs ${
            report.summary.warnings.length
              ? "border-amber-600/25 bg-amber-500/[0.06] text-amber-950 dark:border-amber-400/25 dark:bg-amber-400/[0.08] dark:text-amber-200"
              : "border-emerald-700/25 bg-emerald-700/[0.06] text-emerald-950 dark:border-emerald-400/25 dark:bg-emerald-400/[0.08] dark:text-emerald-200"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              {report.summary.warnings.length ? <AlertTriangle className="h-4 w-4 shrink-0" /> : <CheckCircle2 className="h-4 w-4 shrink-0" />}
              <span>
                {report.target_label} · 谷歌一致性判定：
                {report.summary.consistent && report.summary.unique_codes[0]
                  ? `全线高度一致 (${report.summary.unique_codes[0]})`
                  : report.summary.youtube_split_only && report.summary.core_codes?.[0]
                    ? `核心全线一致 (${report.summary.core_codes[0]}) · 影音独立分流 (${report.summary.per_service_codes["影音服务"] ?? "-"})`
                    : report.summary.unique_codes.join(" / ") || "有效样本不足"}
              </span>
            </div>
            <span className="font-mono text-[11px] opacity-75">
              {report.generated_at} · 耗时 {report.elapsed_seconds}s
            </span>
          </div>

          {(report.summary.info_notes?.length ?? 0) > 0 && (
            <ul className="mt-2.5 list-disc space-y-1 pl-5 leading-relaxed opacity-90">
              {report.summary.info_notes?.map((note, i) => (
                <li key={i}>{masker.text(note)}</li>
              ))}
            </ul>
          )}

          {report.summary.warnings.length > 0 && (
            <ul className="mt-2.5 list-disc space-y-1 pl-5 leading-relaxed opacity-90">
              {report.summary.warnings.map((w, i) => (
                <li key={i}>{masker.text(w)}</li>
              ))}
            </ul>
          )}

          {report.state_diff.enabled && report.state_diff.changes.length > 0 && (
            <div className="mt-3 border-t border-current/15 pt-2.5">
              <div className="mb-1 font-medium">较上次快照发生漂移：</div>
              <div className="flex flex-wrap gap-2">
                {report.state_diff.changes.map((c, i) => {
                  const oldTxt = c.old == null || c.old === "" ? "—" : masker.text(String(c.old));
                  const newTxt = c.new == null || c.new === "" ? "—" : masker.text(String(c.new));
                  return (
                    <span key={i} className="rounded-md bg-black/[0.05] px-2 py-0.5 font-mono text-[11px] dark:bg-white/[0.08]">
                      {c.field}: {oldTxt} → {newTxt}
                    </span>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 三栏出口档案与离线坐标 */}
      {(publicIp || seenIp || lat != null) && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="swiss-card space-y-2 p-5">
            <div className="font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-[var(--text-muted)]">
              常规参考出口
            </div>
            <div className="font-mono text-lg font-semibold tracking-tight tabular-nums text-[var(--text-primary)]">
              {masker.ip(publicIp?.ip as string | undefined)}
            </div>
            <div className="text-xs leading-relaxed text-[var(--text-secondary)]">
              {publicIp?.ok
                ? `${String(publicIp.country ?? "")} ${String(publicIp.city ?? "")} · ${masker.org(publicIp.asn as string | undefined)}`
                : String(publicIp?.error ?? "—")}
            </div>
            {Boolean(publicIp?.ok) && (
              <div className="flex flex-wrap gap-1.5 pt-1 text-[10px]">
                {Boolean(publicIp.is_hosting) && (
                  <span className="rounded-md bg-amber-600/12 px-2 py-0.5 font-medium text-amber-800 dark:text-amber-300">机房托管</span>
                )}
                {Boolean(publicIp.is_proxy) && (
                  <span className="rounded-md bg-rose-600/12 px-2 py-0.5 font-medium text-rose-800 dark:text-rose-300">代理出口</span>
                )}
                {Boolean(publicIp.is_mobile) && (
                  <span className="rounded-md bg-blue-600/12 px-2 py-0.5 font-medium text-blue-800 dark:text-blue-300">移动蜂窝</span>
                )}
                {!publicIp.is_hosting && !publicIp.is_proxy && !publicIp.is_mobile && "is_hosting" in publicIp && (
                  <span className="rounded-md bg-emerald-700/10 px-2 py-0.5 font-medium text-emerald-800 dark:text-emerald-300">常规宽带</span>
                )}
              </div>
            )}
          </div>

          <div className="swiss-card space-y-2 p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-[var(--text-muted)]">
                谷歌影音所见出口 · YOUTUBE 采样
              </span>
              {Boolean(seenIp?.ok && publicIp?.ok && seenIp.ip !== publicIp.ip) &&
                (report?.summary.youtube_split_only ? (
                  <span className="rounded-md bg-blue-600/10 px-1.5 py-0.5 font-mono text-[10px] font-medium text-blue-700 dark:bg-blue-400/15 dark:text-blue-300">
                    影音独立分流
                  </span>
                ) : String(seenIp?.ip ?? "").includes(":") ? (
                  <span className="rounded-md bg-amber-600/12 px-1.5 py-0.5 font-mono text-[10px] font-medium text-amber-800 dark:text-amber-300">
                    IPv6 双栈差异
                  </span>
                ) : (
                  <span className="rounded-md bg-amber-600/12 px-1.5 py-0.5 font-mono text-[10px] font-medium text-amber-800 dark:text-amber-300">
                    出口分流差异
                  </span>
                ))}
            </div>
            <div className="truncate font-mono text-lg font-semibold tracking-tight tabular-nums text-[var(--text-primary)]" title={masker.ip(seenIp?.ip as string | undefined)}>
              {masker.ip(seenIp?.ip as string | undefined)}
            </div>
            <div className="text-xs leading-relaxed text-[var(--text-secondary)]">
              {seenIp?.ok
                ? seenIp.ip === publicIp?.ip
                  ? "与常规参考出口完全一致"
                  : `${String(seenIp.country ?? "")} ${String(seenIp.city ?? "")} · ${masker.org(seenIp.asn as string | undefined)}`
                : "等待探针返回..."}
            </div>
          </div>

          <div className="swiss-card flex flex-col justify-between space-y-2 p-5">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-[var(--text-muted)]">
                  <Compass className="h-3.5 w-3.5" />
                  离线定位坐标
                </span>
                <span className="rounded-md bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]">
                  无在线瓦片
                </span>
              </div>
              <div className="font-mono text-lg font-semibold tracking-tight tabular-nums text-[var(--text-primary)]">
                {masker.coord(lat, lng)}
              </div>
              <div className="text-xs leading-relaxed text-[var(--text-secondary)]">
                {lat != null && lng != null
                  ? "谷歌地图视角反演解析，不外发在线瓦片请求"
                  : "等待谷歌地图探针返回坐标..."}
              </div>
            </div>
            {lat != null && lng != null && !report?.proxy_used && (
              <div className="pt-1">
                <a
                  href={`https://www.google.com/maps?q=${lat},${lng}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline dark:text-blue-400"
                >
                  在 Google Maps 中核验
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            )}
          </div>
        </div>
      )}

      {/* 分区一：谷歌核心 9 条信号 */}
      <section className="space-y-3">
        <div className="flex items-baseline justify-between">
          <h2 className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">谷歌核心业务线判定</h2>
          <span className="font-mono text-[11px] text-[var(--text-muted)]">9 项并发核验</span>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {GOOGLE_CORE_PROBES.map(renderProbeCard)}
        </div>
      </section>

      {/* 分区二：跨大厂与人工智能独立基准 */}
      <section className="space-y-3">
        <div className="flex items-baseline justify-between">
          <h2 className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">跨大厂与人工智能独立基准</h2>
          <span className="font-mono text-[11px] text-[var(--text-muted)]">验证是否为谷歌单独偏移</span>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {BENCHMARK_PROBES.map(renderProbeCard)}
        </div>
      </section>

      {/* 方案 1 / 方案 2 附加结果 */}
      {(report?.method1_appengine || report?.method2_maps_geolocation) && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {report.method1_appengine && (
            <div className="swiss-card p-5">
              <div className="mb-2.5 text-xs font-semibold text-[var(--text-primary)]">方案 1：App Engine 回显结果</div>
              <pre className="swiss-subtle max-h-44 overflow-auto p-3 font-mono text-[11px] text-[var(--text-secondary)]">
                {masker.text(JSON.stringify(report.method1_appengine, null, 2))}
              </pre>
            </div>
          )}
          {report.method2_maps_geolocation && (
            <div className="swiss-card p-5">
              <div className="mb-2.5 text-xs font-semibold text-[var(--text-primary)]">方案 2：Maps Geolocation 结果</div>
              <pre className="swiss-subtle max-h-44 overflow-auto p-3 font-mono text-[11px] text-[var(--text-secondary)]">
                {masker.text(JSON.stringify(report.method2_maps_geolocation, null, 2))}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
