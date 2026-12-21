import { useState } from "react";
import type { HistoryTrendPoint, Verdict } from "../api/types";

/** 瑞士风双轨超细健康度环形仪表（纯 SVG，零外部依赖） */
export function HealthRing({
  rate,
  cleanCount,
  totalCount,
  size = 112,
}: {
  rate: number;
  cleanCount: number;
  totalCount: number;
  size?: number;
}) {
  const stroke = 7;
  const r = (size - stroke) / 2;
  const circ = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, rate));
  const offset = circ - (clamped / 100) * circ;
  const ringColor =
    clamped >= 25
      ? "stroke-emerald-600 dark:stroke-emerald-400"
      : clamped > 0
        ? "stroke-amber-600 dark:stroke-amber-400"
        : "stroke-rose-600 dark:stroke-rose-400";

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          strokeWidth={stroke}
          className="stroke-[var(--bg-subtle)]"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
          className={`transition-[stroke-dashoffset] duration-700 ease-out ${ringColor}`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="font-mono text-xl font-semibold tracking-tight tabular-nums text-[var(--text-primary)]">
          {totalCount > 0 ? `${clamped.toFixed(clamped >= 10 || clamped === 0 ? 0 : 1)}%` : "—"}
        </span>
        <span className="mt-0.5 text-[10px] font-medium text-[var(--text-muted)]">
          {cleanCount}/{totalCount} 纯净
        </span>
      </div>
    </div>
  );
}

const SEG_COLORS: Record<Verdict, string> = {
  CLEAN: "bg-emerald-600 dark:bg-emerald-400",
  PARTIAL_CN: "bg-rose-600 dark:bg-rose-400",
  RESTRICTED: "bg-orange-500 dark:bg-orange-400",
  INCOMPLETE: "bg-amber-500 dark:bg-amber-400",
  SPLIT: "bg-violet-600 dark:bg-violet-400",
  ERROR: "bg-stone-300 dark:bg-stone-600",
};

/** 交互式多段状态分布比例条 */
export function StackedDistributionBar({
  counts,
  total,
  activeKey,
  onSelect,
}: {
  counts: Record<Verdict, number>;
  total: number;
  activeKey?: Verdict | "ALL";
  onSelect?: (key: Verdict) => void;
}) {
  const order: Array<{ key: Verdict; label: string }> = [
    { key: "CLEAN", label: "全线真纯净" },
    { key: "PARTIAL_CN", label: "已送中(CN)" },
    { key: "RESTRICTED", label: "地区/AI受限" },
    { key: "INCOMPLETE", label: "偶发超时" },
    { key: "SPLIT", label: "多线分裂" },
    { key: "ERROR", label: "不可用" },
  ];

  if (total <= 0) {
    return <div className="h-2.5 w-full rounded-full bg-[var(--bg-subtle)]" />;
  }

  return (
    <div className="flex h-2.5 w-full gap-[2px] overflow-hidden rounded-full bg-[var(--bg-subtle)] p-[1px]">
      {order.map((seg) => {
        const val = counts[seg.key] ?? 0;
        if (val <= 0) return null;
        const pct = (val / total) * 100;
        const dimmed = activeKey && activeKey !== "ALL" && activeKey !== seg.key;
        return (
          <button
            key={seg.key}
            type="button"
            onClick={() => onSelect?.(seg.key)}
            title={`${seg.label}: ${val} 个 (${pct.toFixed(1)}%)`}
            style={{ width: `${pct}%` }}
            className={`h-full first:rounded-l-full last:rounded-r-full transition-opacity duration-200 ${SEG_COLORS[seg.key]} ${
              dimmed ? "opacity-30 hover:opacity-75" : "opacity-95 hover:opacity-100"
            }`}
          />
        );
      })}
    </div>
  );
}

/** 迷你延迟指示条 */
export function LatencyBar({ delayMs }: { delayMs: number | null }) {
  if (delayMs == null) {
    return <span className="font-mono text-[11px] text-[var(--text-muted)]">超时</span>;
  }
  const pct = Math.min(100, Math.max(8, Math.round((delayMs / 900) * 100)));
  const barCls =
    delayMs < 180
      ? "bg-emerald-600 dark:bg-emerald-400"
      : delayMs <= 360
        ? "bg-amber-500 dark:bg-amber-400"
        : "bg-rose-500 dark:bg-rose-400";
  const textCls =
    delayMs < 180
      ? "text-emerald-700 dark:text-emerald-400"
      : delayMs <= 360
        ? "text-amber-700 dark:text-amber-300"
        : "text-rose-700 dark:text-rose-400";

  return (
    <div className="inline-flex items-center gap-1.5">
      <div className="h-1.5 w-9 overflow-hidden rounded-full bg-[var(--border-hairline)]">
        <div className={`h-full rounded-full ${barCls}`} style={{ width: `${pct}%` }} />
      </div>
      <span className={`font-mono text-xs font-medium tabular-nums ${textCls}`}>{delayMs}ms</span>
    </div>
  );
}

/** 跨批次纯净率与送中率纯 SVG 瑞士风折线面积图 */
export function TrendAreaChart({ points }: { points: HistoryTrendPoint[] }) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <div className="flex h-44 items-center justify-center rounded-xl border border-dashed border-[var(--border-hairline)] text-xs text-[var(--text-muted)]">
        运行至少 1 次批量体检后，此处将自动绘制纯净率与送中率历史走势。
      </div>
    );
  }

  const width = 920;
  const height = 196;
  const padL = 42;
  const padR = 32;
  const padT = 16;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const getX = (i: number) => {
    if (points.length === 1) return padL + plotW / 2;
    const inset = points.length === 2 ? 36 : 12;
    const span = Math.max(1, plotW - inset * 2);
    return padL + inset + (i / (points.length - 1)) * span;
  };
  const getY = (pct: number) => padT + plotH - (Math.max(0, Math.min(100, pct)) / 100) * plotH;

  // 若多个批次落在同一分钟内，自动启用精确到秒的刻度标签，避免 X 轴重名
  const minuteLabels = points.map((p) => p.generated_at.slice(5, 16));
  const hasDuplicateMinute = new Set(minuteLabels).size < minuteLabels.length;
  const formatTick = (ts: string) => (hasDuplicateMinute ? ts.slice(5, 19) : ts.slice(5, 16));

  const cleanCoords = points.map((p, i) => ({ x: getX(i), y: getY(p.clean_rate) }));
  const cnCoords = points.map((p, i) => ({ x: getX(i), y: getY(p.cn_rate) }));

  const toLine = (coords: Array<{ x: number; y: number }>) =>
    coords.map((c, i) => `${i === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ");

  const toArea = (coords: Array<{ x: number; y: number }>) => {
    if (coords.length === 0) return "";
    const base = padT + plotH;
    return `${toLine(coords)} L ${coords[coords.length - 1].x.toFixed(1)} ${base} L ${coords[0].x.toFixed(1)} ${base} Z`;
  };

  const activePoint = hoverIdx != null ? points[hoverIdx] : points[points.length - 1];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5 text-[var(--text-secondary)]">
            <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
            纯净率
          </span>
          <span className="inline-flex items-center gap-1.5 text-[var(--text-secondary)]">
            <span className="h-2 w-2 rounded-full bg-rose-600 dark:bg-rose-400" />
            送中率 (CN)
          </span>
        </div>
        {activePoint && (
          <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] tabular-nums text-[var(--text-secondary)]">
            <span>{formatTick(activePoint.generated_at)}</span>
            <span className="text-emerald-700 dark:text-emerald-400">
              纯净 {activePoint.clean}/{activePoint.total_tested} ({activePoint.clean_rate.toFixed(1)}%)
            </span>
            <span className="text-rose-700 dark:text-rose-400">
              送中 {activePoint.partial_cn} ({activePoint.cn_rate.toFixed(1)}%)
            </span>
            {activePoint.median_delay_ms != null && <span>中位 {activePoint.median_delay_ms}ms</span>}
          </div>
        )}
      </div>

      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid meet" className="h-48 w-full min-w-[460px] select-none">
          <defs>
            <linearGradient id="gipCleanGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#16a34a" stopOpacity="0.18" />
              <stop offset="100%" stopColor="#16a34a" stopOpacity="0.01" />
            </linearGradient>
            <linearGradient id="gipCnGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#e11d48" stopOpacity="0.13" />
              <stop offset="100%" stopColor="#e11d48" stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {[0, 25, 50, 75, 100].map((tick) => {
            const y = getY(tick);
            return (
              <g key={tick}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="currentColor"
                  strokeDasharray={tick === 0 ? undefined : "3 4"}
                  className="text-[var(--border-hairline)]"
                />
                <text
                  x={padL - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-[var(--text-muted)] font-mono text-[10px]"
                >
                  {tick}%
                </text>
              </g>
            );
          })}

          {points.length > 1 && (
            <>
              <path d={toArea(cnCoords)} fill="url(#gipCnGrad)" />
              <path d={toArea(cleanCoords)} fill="url(#gipCleanGrad)" />
              <path
                d={toLine(cnCoords)}
                fill="none"
                strokeWidth={1.8}
                className="stroke-rose-600/80 dark:stroke-rose-400/80"
              />
              <path
                d={toLine(cleanCoords)}
                fill="none"
                strokeWidth={2.2}
                className="stroke-emerald-600 dark:stroke-emerald-400"
              />
            </>
          )}

          {points.map((pt, i) => {
            const cx = cleanCoords[i].x;
            const isHover = hoverIdx === i || (hoverIdx == null && i === points.length - 1);
            const showLabel =
              points.length <= 7 || i === 0 || i === points.length - 1 || i % Math.ceil(points.length / 6) === 0;
            return (
              <g
                key={pt.run_id}
                onMouseEnter={() => setHoverIdx(i)}
                onMouseLeave={() => setHoverIdx(null)}
                className="cursor-pointer"
              >
                <rect x={cx - 16} y={padT} width={32} height={plotH} fill="transparent" />
                {isHover && (
                  <line
                    x1={cx}
                    y1={padT}
                    x2={cx}
                    y2={padT + plotH}
                    stroke="currentColor"
                    strokeDasharray="2 3"
                    className="text-[var(--border-strong)]"
                  />
                )}
                <circle
                  cx={cx}
                  cy={cnCoords[i].y}
                  r={isHover ? 4 : 2.8}
                  className="fill-rose-600 stroke-[var(--bg-surface)] stroke-2 dark:fill-rose-400"
                />
                <circle
                  cx={cx}
                  cy={cleanCoords[i].y}
                  r={isHover ? 4.5 : 3.2}
                  className="fill-emerald-600 stroke-[var(--bg-surface)] stroke-2 dark:fill-emerald-400"
                />
                {showLabel && (
                  <text
                    x={cx}
                    y={height - 8}
                    textAnchor="middle"
                    className="fill-[var(--text-muted)] font-mono text-[10px]"
                  >
                    {formatTick(pt.generated_at)}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
