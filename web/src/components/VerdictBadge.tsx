import type { Verdict } from "../api/types";
import { VERDICT_META } from "../api/types";

const STYLES: Record<Verdict, string> = {
  CLEAN:
    "bg-emerald-700/[0.08] text-emerald-800 border-emerald-700/20 dark:bg-emerald-400/[0.12] dark:text-emerald-300 dark:border-emerald-400/25",
  PARTIAL_CN:
    "bg-rose-700/[0.08] text-rose-800 border-rose-700/20 dark:bg-rose-400/[0.12] dark:text-rose-300 dark:border-rose-400/25",
  RESTRICTED:
    "bg-orange-700/[0.08] text-orange-800 border-orange-700/20 dark:bg-orange-400/[0.12] dark:text-orange-300 dark:border-orange-400/25",
  INCOMPLETE:
    "bg-amber-700/[0.08] text-amber-800 border-amber-700/20 dark:bg-amber-400/[0.12] dark:text-amber-300 dark:border-amber-400/25",
  SPLIT:
    "bg-violet-700/[0.08] text-violet-800 border-violet-700/20 dark:bg-violet-400/[0.12] dark:text-violet-300 dark:border-violet-400/25",
  ERROR:
    "bg-stone-500/[0.09] text-stone-600 border-stone-500/20 dark:bg-stone-400/[0.12] dark:text-stone-400 dark:border-stone-500/25",
};

const DOT_STYLES: Record<Verdict, string> = {
  CLEAN: "bg-emerald-600 dark:bg-emerald-400",
  PARTIAL_CN: "bg-rose-600 dark:bg-rose-400",
  RESTRICTED: "bg-orange-600 dark:bg-orange-400",
  INCOMPLETE: "bg-amber-600 dark:bg-amber-400",
  SPLIT: "bg-violet-600 dark:bg-violet-400",
  ERROR: "bg-stone-400 dark:bg-stone-500",
};

export const VERDICT_ACCENT_BAR: Record<Verdict, string> = {
  CLEAN: "bg-emerald-600 dark:bg-emerald-400",
  PARTIAL_CN: "bg-rose-600 dark:bg-rose-400",
  RESTRICTED: "bg-orange-500 dark:bg-orange-400",
  INCOMPLETE: "bg-amber-500 dark:bg-amber-400",
  SPLIT: "bg-violet-600 dark:bg-violet-400",
  ERROR: "bg-stone-300 dark:bg-stone-600",
};

export function VerdictBadge({ verdict, compact = false }: { verdict: Verdict; compact?: boolean }) {
  const label = VERDICT_META[verdict]?.label ?? verdict;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium whitespace-nowrap ${
        compact ? "px-2 py-[2px] text-[11px]" : "px-2.5 py-0.5 text-xs"
      } ${STYLES[verdict]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${DOT_STYLES[verdict]}`} />
      {label}
    </span>
  );
}

export function RegionChip({
  code,
  highlightRestricted = true,
  subtle = false,
}: {
  code: string | null | undefined;
  highlightRestricted?: boolean;
  subtle?: boolean;
}) {
  if (!code) {
    return <span className="font-mono text-[11px] text-[var(--text-muted)]">·</span>;
  }
  const upper = code.toUpperCase();
  const isCN = upper === "CN";
  const isRestr = ["HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"].includes(upper);

  if (highlightRestricted && isCN) {
    return (
      <span className="inline-flex items-center justify-center rounded-md bg-rose-700/[0.1] px-1.5 py-[1px] font-mono text-[11px] font-semibold text-rose-700 tabular-nums dark:bg-rose-400/15 dark:text-rose-300">
        {upper}
      </span>
    );
  }
  if (highlightRestricted && isRestr) {
    return (
      <span className="inline-flex items-center justify-center rounded-md bg-orange-700/[0.09] px-1.5 py-[1px] font-mono text-[11px] font-medium text-orange-700 tabular-nums dark:bg-orange-400/15 dark:text-orange-300">
        {upper}
      </span>
    );
  }
  return (
    <span
      className={`inline-flex items-center justify-center rounded-md px-1.5 py-[1px] font-mono text-[11px] font-medium tabular-nums ${
        subtle
          ? "text-[var(--text-secondary)]"
          : "bg-[var(--bg-subtle)] text-[var(--text-primary)]"
      }`}
    >
      {upper}
    </span>
  );
}
