import type { Verdict } from "../api/types";
import { VERDICT_META } from "../api/types";

const STYLES: Record<Verdict, string> = {
  CLEAN:
    "bg-emerald-500/12 text-emerald-700 border-emerald-500/25 dark:bg-emerald-400/15 dark:text-emerald-300 dark:border-emerald-400/25",
  PARTIAL_CN:
    "bg-rose-500/12 text-rose-700 border-rose-500/25 dark:bg-rose-400/15 dark:text-rose-300 dark:border-rose-400/25",
  RESTRICTED:
    "bg-orange-500/12 text-orange-700 border-orange-500/25 dark:bg-orange-400/15 dark:text-orange-300 dark:border-orange-400/25",
  INCOMPLETE:
    "bg-amber-500/12 text-amber-700 border-amber-500/25 dark:bg-amber-400/15 dark:text-amber-300 dark:border-amber-400/25",
  SPLIT:
    "bg-violet-500/12 text-violet-700 border-violet-500/25 dark:bg-violet-400/15 dark:text-violet-300 dark:border-violet-400/25",
  ERROR:
    "bg-slate-500/12 text-slate-600 border-slate-500/25 dark:bg-slate-400/15 dark:text-slate-300 dark:border-slate-400/25",
};

const DOT_STYLES: Record<Verdict, string> = {
  CLEAN: "bg-emerald-500",
  PARTIAL_CN: "bg-rose-500",
  RESTRICTED: "bg-orange-500",
  INCOMPLETE: "bg-amber-500",
  SPLIT: "bg-violet-500",
  ERROR: "bg-slate-400",
};

export function VerdictBadge({ verdict, compact = false }: { verdict: Verdict; compact?: boolean }) {
  const label = VERDICT_META[verdict]?.label ?? verdict;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium whitespace-nowrap ${
        compact ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-0.5 text-xs"
      } ${STYLES[verdict]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${DOT_STYLES[verdict]}`} />
      {label}
    </span>
  );
}

export function RegionChip({ code, highlightRestricted = true }: { code: string | null | undefined; highlightRestricted?: boolean }) {
  if (!code) return <span className="text-slate-400 dark:text-slate-500">-</span>;
  const upper = code.toUpperCase();
  const isCN = upper === "CN";
  const isRestr = ["HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"].includes(upper);
  let cls = "text-slate-700 dark:text-slate-200";
  if (highlightRestricted && isCN) cls = "text-rose-600 dark:text-rose-400 font-semibold";
  else if (highlightRestricted && isRestr) cls = "text-orange-600 dark:text-orange-400 font-medium";
  return <span className={`font-mono text-xs tabular-nums ${cls}`}>{upper}</span>;
}
