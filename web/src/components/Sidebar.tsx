import {
  ChevronLeft,
  ChevronRight,
  Command,
  FileCode2,
  History,
  Layers,
  ListChecks,
  Menu,
  Moon,
  Radar,
  Shield,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import type { EnvInfo } from "../api/types";
import type { TabKey } from "./CommandPalette";

interface SidebarProps {
  tab: TabKey;
  onSelectTab: (tab: TabKey) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onToggleMobile: (open: boolean) => void;
  dark: boolean;
  onToggleDark: () => void;
  masked: boolean;
  onToggleMask: () => void;
  onOpenPalette: () => void;
  env: EnvInfo | null;
  badges: {
    cleanCount: number;
    clusterCount: number;
    whitelistCount: number;
    regressedToCn: number;
  };
  scanning: boolean;
}

const NAV_ITEMS: Array<{
  key: TabKey;
  label: string;
  shortLabel: string;
  icon: typeof ListChecks;
  section: "audit" | "manage";
}> = [
  { key: "batch", label: "批量体检台", shortLabel: "批量", icon: ListChecks, section: "audit" },
  { key: "single", label: "单出口深检", shortLabel: "深检", icon: Radar, section: "audit" },
  { key: "clusters", label: "共享出口聚类", shortLabel: "聚类", icon: Layers, section: "audit" },
  { key: "whitelist", label: "白名单与脚本", shortLabel: "脚本", icon: FileCode2, section: "manage" },
  { key: "history", label: "历史与趋势", shortLabel: "历史", icon: History, section: "manage" },
];

function BrandMark() {
  return (
    <svg viewBox="0 0 28 28" className="h-7 w-7 shrink-0" aria-hidden="true">
      <rect x="1" y="1" width="26" height="26" rx="7" className="fill-[var(--accent-primary)]" />
      <circle cx="14" cy="14" r="7.2" fill="none" strokeWidth="1.5" className="stroke-[var(--accent-primary-fg)]/45" />
      <circle cx="14" cy="14" r="3.4" fill="none" strokeWidth="1.6" className="stroke-[var(--accent-primary-fg)]" />
      <circle cx="14" cy="14" r="1.2" className="fill-emerald-400" />
      <line x1="14" y1="4.8" x2="14" y2="7.8" strokeWidth="1.4" strokeLinecap="round" className="stroke-[var(--accent-primary-fg)]/75" />
    </svg>
  );
}

export function Sidebar({
  tab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onToggleMobile,
  dark,
  onToggleDark,
  masked,
  onToggleMask,
  onOpenPalette,
  env,
  badges,
  scanning,
}: SidebarProps) {
  const renderBadge = (key: TabKey) => {
    if (key === "batch" && badges.cleanCount > 0) {
      return (
        <span className="rounded-full bg-emerald-700/[0.1] px-1.5 py-[1px] font-mono text-[10px] font-semibold text-emerald-700 tabular-nums dark:bg-emerald-400/15 dark:text-emerald-300">
          {badges.cleanCount}
        </span>
      );
    }
    if (key === "clusters" && badges.clusterCount > 0) {
      return (
        <span className="rounded-full bg-[var(--bg-subtle)] px-1.5 py-[1px] font-mono text-[10px] text-[var(--text-secondary)] tabular-nums">
          {badges.clusterCount}
        </span>
      );
    }
    if (key === "whitelist" && badges.whitelistCount > 0) {
      return (
        <span className="rounded-full bg-[var(--bg-subtle)] px-1.5 py-[1px] font-mono text-[10px] text-[var(--text-secondary)] tabular-nums">
          {badges.whitelistCount}
        </span>
      );
    }
    if (key === "history" && badges.regressedToCn > 0) {
      return (
        <span className="rounded-full bg-rose-700/[0.12] px-1.5 py-[1px] font-mono text-[10px] font-semibold text-rose-700 tabular-nums dark:bg-rose-400/15 dark:text-rose-300">
          -{badges.regressedToCn}
        </span>
      );
    }
    return null;
  };

  const navContent = (isCompact: boolean) => (
    <div className="flex h-full flex-col justify-between">
      <div>
        {/* 品牌头部 */}
        <div className={`flex items-center ${isCompact ? "justify-center px-2" : "justify-between px-4"} h-14 border-b border-[var(--border-hairline)]`}>
          {isCompact ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="group inline-flex items-center justify-center rounded-lg p-1 transition hover:bg-[var(--bg-hover)]"
              title="点击展开侧边栏"
              aria-label="展开侧边栏"
            >
              <BrandMark />
            </button>
          ) : (
            <div className="flex min-w-0 items-center gap-2.5">
              <BrandMark />
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-[13px] font-semibold tracking-tight text-[var(--text-primary)]">
                    google-ip-check
                  </span>
                  <span className="rounded bg-[var(--bg-subtle)] px-1 py-[1px] font-mono text-[9px] font-medium text-[var(--text-muted)]">
                    v2.0
                  </span>
                </div>
                <div className="truncate text-[10px] text-[var(--text-muted)]">谷歌出口与纯净度审计</div>
              </div>
            </div>
          )}
        </div>

        {/* 快捷搜索触发条 */}
        {!isCompact && (
          <div className="px-3 pt-3 pb-1">
            <button
              onClick={onOpenPalette}
              className="flex w-full items-center justify-between rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-muted)] transition hover:border-[var(--border-strong)] hover:text-[var(--text-secondary)]"
            >
              <span className="inline-flex items-center gap-1.5">
                <Command className="h-3.5 w-3.5" />
                <span>快速跳转...</span>
              </span>
              <kbd className="rounded bg-[var(--bg-subtle)] px-1.5 py-[1px] font-mono text-[10px]">Ctrl K</kbd>
            </button>
          </div>
        )}

        {/* 主导航分组 */}
        <nav className="space-y-4 px-2.5 py-3">
          {(["audit", "manage"] as const).map((sec) => (
            <div key={sec} className="space-y-0.5">
              {!isCompact && (
                <div className="px-2.5 pb-1 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-[var(--text-muted)]">
                  {sec === "audit" ? "探测审计" : "配置与留痕"}
                </div>
              )}
              {NAV_ITEMS.filter((i) => i.section === sec).map((item) => {
                const Icon = item.icon;
                const active = tab === item.key;
                return (
                  <button
                    key={item.key}
                    onClick={() => {
                      onSelectTab(item.key);
                      onToggleMobile(false);
                    }}
                    title={isCompact ? item.label : undefined}
                    className={`group relative flex w-full items-center ${
                      isCompact ? "justify-center px-2 py-2.5" : "justify-between px-2.5 py-2"
                    } rounded-lg text-[13px] transition ${
                      active
                        ? "bg-[var(--bg-surface)] font-semibold text-[var(--text-primary)] shadow-[var(--shadow-card)] ring-1 ring-[var(--border-hairline)]"
                        : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <Icon
                        className={`h-4 w-4 shrink-0 ${
                          active ? "text-[var(--text-primary)]" : "text-[var(--text-muted)] group-hover:text-[var(--text-secondary)]"
                        }`}
                      />
                      {!isCompact && <span className="truncate">{item.label}</span>}
                    </span>
                    {!isCompact && renderBadge(item.key)}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
      </div>

      {/* 底部环境与工具栏 */}
      <div className="space-y-2.5 border-t border-[var(--border-hairline)] p-3">
        {!isCompact && env && (
          <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2 text-[11px]">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-medium text-[var(--text-primary)]">
                <span
                  className={`h-2 w-2 rounded-full ${
                    scanning
                      ? "animate-pulse bg-blue-600 dark:bg-blue-400"
                      : env.ready_for_batch
                        ? "bg-emerald-600 dark:bg-emerald-400"
                        : "bg-amber-500"
                  }`}
                />
                {scanning ? "沙盒并发扫描中" : env.ready_for_batch ? "本地内核就绪" : "等待配置订阅"}
              </span>
            </div>
            <div className="mt-1 truncate font-mono text-[10px] text-[var(--text-muted)]" title={env.active_profile_name ?? ""}>
              {env.active_profile_name ?? "未检测到激活订阅"}
            </div>
          </div>
        )}

        <div className={`flex ${isCompact ? "flex-col items-center gap-1.5" : "items-center justify-between gap-1.5"}`}>
          <button
            type="button"
            onClick={onToggleMask}
            className={`inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border text-xs font-medium transition ${
              isCompact ? "w-8 px-0" : "flex-1 px-2.5"
            } ${
              masked
                ? "border-emerald-700/30 bg-emerald-700/[0.09] text-emerald-800 dark:border-emerald-400/30 dark:bg-emerald-400/15 dark:text-emerald-300"
                : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
            }`}
            title="一键脱敏：遮蔽真实 IP 与节点名前缀，便于安全截图分享"
          >
            {masked ? <ShieldCheck className="h-3.5 w-3.5" /> : <Shield className="h-3.5 w-3.5" />}
            {!isCompact && <span>{masked ? "已脱敏" : "脱敏"}</span>}
          </button>

          <button
            type="button"
            onClick={onToggleDark}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] transition hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            title={dark ? "切换到浅色纸感模式" : "切换到柔和暗色模式"}
          >
            {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* 移动端紧凑顶栏 */}
      <div className="sticky top-0 z-30 flex h-13 items-center justify-between border-b border-[var(--border-hairline)] bg-[var(--bg-sidebar)]/95 px-4 backdrop-blur lg:hidden">
        <div className="flex items-center gap-2.5">
          <button
            onClick={() => onToggleMobile(true)}
            className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-1.5 text-[var(--text-primary)]"
            aria-label="打开导航菜单"
          >
            <Menu className="h-4 w-4" />
          </button>
          <BrandMark />
          <span className="text-sm font-semibold tracking-tight">google-ip-check</span>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            onClick={onToggleMask}
            className={`rounded-lg border p-1.5 ${
              masked
                ? "border-emerald-700/30 bg-emerald-700/10 text-emerald-700 dark:text-emerald-300"
                : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
            }`}
            title="脱敏切换"
          >
            {masked ? <ShieldCheck className="h-4 w-4" /> : <Shield className="h-4 w-4" />}
          </button>
          <button
            onClick={onToggleDark}
            className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-1.5 text-[var(--text-secondary)]"
            title="切换深浅主题"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* 移动端抽屉 */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" onClick={() => onToggleMobile(false)}>
          <div className="absolute inset-0 bg-black/30 backdrop-blur-[1px]" />
          <aside
            className="relative z-10 h-full w-64 border-r border-[var(--border-hairline)] bg-[var(--bg-sidebar)] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => onToggleMobile(false)}
              className="absolute top-3.5 right-3 rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-hover)]"
            >
              <X className="h-4 w-4" />
            </button>
            {navContent(false)}
          </aside>
        </div>
      )}

      {/* 桌面固定左侧边栏 */}
      <aside
        className={`relative z-30 hidden shrink-0 border-r border-[var(--border-hairline)] bg-[var(--bg-sidebar)] transition-[width] duration-200 lg:sticky lg:top-0 lg:block lg:h-screen ${
          collapsed ? "w-[68px]" : "w-[236px]"
        }`}
      >
        {/* 边栏右缘常驻收起/展开切换圆钮（始终位于顶部，避免收起后迷路或被挤出视口） */}
        <button
          type="button"
          onClick={onToggleCollapse}
          className="absolute top-4 -right-3 z-30 flex h-6 w-6 items-center justify-center rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-secondary)] shadow-[var(--shadow-card)] transition hover:border-[var(--text-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          title={collapsed ? "展开侧边栏" : "收起侧边栏"}
          aria-label={collapsed ? "展开侧边栏" : "收起侧边栏"}
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
        </button>
        {navContent(collapsed)}
      </aside>
    </>
  );
}
