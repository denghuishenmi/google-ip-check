import { useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, MapPin, Play, Radar } from "lucide-react";
import type { BatchReport, SingleProbeReport } from "../../api/types";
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

const PROBE_TITLES: Record<string, string> = {
  public_ip: "常规参考出口",
  google_accounts: "谷歌登录系统",
  policies: "服务条款版本",
  google_play: "谷歌应用商店",
  google_gemini: "谷歌大模型 Gemini",
  youtube_sw: "影音服务地区",
  youtube_premium: "影音会员可用性",
  googlevideo_cdn: "视频边缘机房",
  google_home: "谷歌搜索首页",
  google_search: "搜索人机验证",
  google_maps: "谷歌地图坐标",
  apple_gcc: "苹果全球探针",
  cloudflare: "Cloudflare 追踪",
  onetrust: "OneTrust 合规库",
  openai: "OpenAI 地区门禁",
};

function summarizeProbe(key: string, data: Record<string, unknown>, masker: ClientMasker): string {
  if (!data.ok) return masker.text(String(data.error ?? "失败"));
  switch (key) {
    case "public_ip":
      return `${masker.ip(String(data.ip ?? ""))} · ${String(data.country ?? "")} ${String(data.city ?? "")}`.trim();
    case "google_accounts":
      return String(data.region_code ?? "-");
    case "policies":
      return `${String(data.country_version ?? "-")} (${String(data.country_code ?? "-")})`;
    case "google_play":
      return `${String(data.region_name ?? "-")} (${String(data.country_code ?? "-")})`;
    case "google_gemini":
      return `${String(data.country_code ?? data.region_code3 ?? "-")} · ${data.available ? "可用" : "受限"}`;
    case "youtube_sw":
      return `${String(data.region_code ?? "-")}${data.has_google_cn ? " [google.cn]" : ""}`;
    case "youtube_premium":
      return data.premium_available ? "支持会员" : "不支持/受限";
    case "googlevideo_cdn":
      return `${String(data.iata ?? "-")} ${String(data.location ?? "")} (${String(data.node ?? "")})`.trim();
    case "google_home":
      return `${String(data.footer_country ?? "-")} (${String(data.country_code ?? "-")})${data.has_google_cn ? " [google.cn]" : ""}`;
    case "google_search":
      return data.captcha ? "已触发人机验证 (/sorry)" : "正常无验证";
    case "google_maps":
      return masker.coord(data.lat as number | undefined, data.lng as number | undefined);
    case "apple_gcc":
      return String(data.country_code ?? "-");
    case "cloudflare":
      return `${String(data.country_code ?? "-")} · ${String(data.colo ?? "-")} · ${masker.ip(String(data.ip ?? ""))}`;
    case "onetrust":
      return `${String(data.country_code ?? "-")} / ${String(data.state_name ?? "-")}`;
    case "openai":
      return `${data.available ? "可用" : "受限"} (HTTP ${String(data.status ?? "-")})`;
    default:
      return JSON.stringify(data);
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

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-950">
            {[
              { key: "local" as const, label: "本机当前出口" },
              { key: "proxy" as const, label: "指定代理 URL" },
              { key: "clash_node" as const, label: "指定 Clash 节点" },
            ].map((item) => (
              <button
                key={item.key}
                onClick={() => setMode(item.key)}
                className={`rounded-md px-3 py-1 font-medium transition ${
                  mode === item.key
                    ? "bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white"
                    : "text-slate-500 hover:text-slate-700 dark:text-slate-400"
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
              className="min-w-[220px] flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
            />
          )}

          {mode === "clash_node" && (
            <select
              value={nodeName}
              onChange={(e) => setNodeName(e.target.value)}
              className="min-w-[220px] flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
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
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            方案 1/2 增强
          </button>

          <button
            disabled={probing || (mode === "clash_node" && !nodeName)}
            onClick={() => onStartProbe({ mode, proxy, node_name: nodeName, appengine_url: appengineUrl, maps_key: mapsKey })}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-40"
          >
            {probing ? <Radar className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
            {probing ? "并发探测中..." : "开始 15 项深度体检"}
          </button>
        </div>

        {showExtras && (
          <div className="mt-3 grid grid-cols-1 gap-3 border-t border-slate-100 pt-3 sm:grid-cols-2 dark:border-slate-800">
            <label className="text-xs">
              <span className="text-slate-500">方案 1：App Engine 回显 URL（仅当次内存使用，不落盘）</span>
              <input
                value={appengineUrl}
                onChange={(e) => setAppengineUrl(e.target.value)}
                placeholder="https://your-project.appspot.com"
                className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
            <label className="text-xs">
              <span className="text-slate-500">方案 2：Maps Geolocation API Key（仅当次内存使用，不落盘）</span>
              <input
                type="password"
                value={mapsKey}
                onChange={(e) => setMapsKey(e.target.value)}
                placeholder="AIza..."
                className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </label>
          </div>
        )}
      </div>

      {/* 出口双栈对照 + 离线坐标卡片 */}
      {(publicIp || seenIp || lat != null) && (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-[11px] font-medium text-slate-500">常规参考出口</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular-nums">{masker.ip(publicIp?.ip as string | undefined)}</div>
            <div className="mt-1 text-xs text-slate-500">
              {publicIp?.ok ? `${String(publicIp.country ?? "")} ${String(publicIp.city ?? "")} · ${masker.org(publicIp.asn as string | undefined)}` : String(publicIp?.error ?? "-")}
            </div>
            {Boolean(publicIp?.ok) && (
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                {Boolean(publicIp.is_hosting) && <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-medium text-amber-700 dark:text-amber-300">机房托管</span>}
                {Boolean(publicIp.is_proxy) && <span className="rounded bg-rose-500/15 px-1.5 py-0.5 font-medium text-rose-700 dark:text-rose-300">代理出口</span>}
                {Boolean(publicIp.is_mobile) && <span className="rounded bg-sky-500/15 px-1.5 py-0.5 font-medium text-sky-700 dark:text-sky-300">移动蜂窝</span>}
                {!publicIp.is_hosting && !publicIp.is_proxy && !publicIp.is_mobile && "is_hosting" in publicIp && (
                  <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-medium text-emerald-700 dark:text-emerald-300">常规宽带</span>
                )}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-[11px] font-medium text-slate-500">谷歌实际所见出口</div>
            <div className="mt-1 font-mono text-lg font-semibold tabular-nums">{masker.ip(seenIp?.ip as string | undefined)}</div>
            <div className="mt-1 text-xs text-slate-500">
              {seenIp?.ok
                ? seenIp.ip === publicIp?.ip
                  ? "与常规参考出口一致"
                  : `${String(seenIp.country ?? "")} ${String(seenIp.city ?? "")} · 双栈/分流差异`
                : "等待探针完成..."}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
              <MapPin className="h-3.5 w-3.5 text-sky-600" />
              离线坐标卡片（不加载在线瓦片防泄密）
            </div>
            <div className="mt-1 font-mono text-base font-semibold tabular-nums">{masker.coord(lat, lng)}</div>
            {lat != null && lng != null && !report?.proxy_used && (
              <a
                href={`https://www.google.com/maps?q=${lat},${lng}`}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-sky-600 hover:underline dark:text-sky-400"
              >
                打开 Google Maps 核验
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </div>
      )}

      {/* 综合警告与历史快照 */}
      {report && !probing && (
        <div
          className={`rounded-xl border p-4 text-xs ${
            report.summary.warnings.length
              ? "border-amber-500/30 bg-amber-500/8 text-amber-900 dark:text-amber-200"
              : "border-emerald-500/30 bg-emerald-500/8 text-emerald-900 dark:text-emerald-200"
          }`}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            {report.summary.warnings.length ? <AlertTriangle className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />}
            <span>
              {report.target_label} · 耗时 {report.elapsed_seconds}s · 谷歌判定：
              {report.summary.consistent && report.summary.unique_codes[0]
                ? `全线一致 (${report.summary.unique_codes[0]})`
                : report.summary.unique_codes.join(" / ") || "样本不足"}
            </span>
          </div>
          {report.summary.warnings.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {report.summary.warnings.map((w, i) => (
                <li key={i}>{masker.text(w)}</li>
              ))}
            </ul>
          )}
          {report.state_diff.enabled && report.state_diff.changes.length > 0 && (
            <div className="mt-2 border-t border-current/15 pt-2">
              <div className="font-medium">较上次快照漂移：</div>
              {report.state_diff.changes.map((c, i) => (
                <div key={i} className="font-mono">
                  {c.field}: {masker.text(c.old)} → {masker.text(c.new)}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 15 项探针流式点亮网格 */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
        {Object.entries(PROBE_TITLES).map(([key, label]) => {
          const item = activeResults[key];
          const ok = Boolean(item?.ok);
          const latMs = typeof item?.latency_ms === "number" ? `${item.latency_ms}ms` : null;
          return (
            <div
              key={key}
              className="rounded-xl border border-slate-200 bg-white p-3 transition dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-600 dark:text-slate-300">{label}</span>
                <div className="flex items-center gap-1.5">
                  {latMs && <span className="font-mono text-[10px] text-slate-400 tabular-nums">{latMs}</span>}
                  {!item ? (
                    <span className="h-2 w-2 rounded-full bg-slate-300 dark:bg-slate-700" />
                  ) : ok ? (
                    <span className="rounded bg-emerald-500/12 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700 dark:text-emerald-300">OK</span>
                  ) : (
                    <span className="rounded bg-rose-500/12 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700 dark:text-rose-300">FAIL</span>
                  )}
                </div>
              </div>
              <div className="mt-1.5 truncate font-mono text-xs text-slate-900 dark:text-slate-100" title={item ? summarizeProbe(key, item, masker) : ""}>
                {item ? summarizeProbe(key, item, masker) : probing ? "探测中..." : "待检测"}
              </div>
            </div>
          );
        })}
      </div>

      {/* 方案 1 / 方案 2 附加卡片 */}
      {(report?.method1_appengine || report?.method2_maps_geolocation) && (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {report.method1_appengine && (
            <div className="rounded-xl border border-sky-500/30 bg-white p-4 dark:bg-slate-900">
              <div className="mb-2 text-xs font-semibold text-sky-600 dark:text-sky-400">方案 1：App Engine 回显结果</div>
              <pre className="max-h-40 overflow-auto rounded bg-slate-50 p-2 font-mono text-[11px] dark:bg-slate-950">
                {masker.text(JSON.stringify(report.method1_appengine, null, 2))}
              </pre>
            </div>
          )}
          {report.method2_maps_geolocation && (
            <div className="rounded-xl border border-sky-500/30 bg-white p-4 dark:bg-slate-900">
              <div className="mb-2 text-xs font-semibold text-sky-600 dark:text-sky-400">方案 2：Maps Geolocation 结果</div>
              <pre className="max-h-40 overflow-auto rounded bg-slate-50 p-2 font-mono text-[11px] dark:bg-slate-950">
                {masker.text(JSON.stringify(report.method2_maps_geolocation, null, 2))}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
