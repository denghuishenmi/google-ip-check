import { useEffect, useState } from "react";
import { Copy, FileCode2, History, Layers, ListChecks, Radar, Search, Shield, ShieldOff, X } from "lucide-react";

export type TabKey = "batch" | "clusters" | "whitelist" | "single" | "history";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (tab: TabKey) => void;
  masked: boolean;
  onToggleMask: () => void;
  onCopyCleanRegex: () => void;
  cleanCount: number;
}

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  masked,
  onToggleMask,
  onCopyCleanRegex,
  cleanCount,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);

  const actions = [
    { id: "batch", label: "批量体检台", hint: "视图", icon: ListChecks, run: () => onNavigate("batch") },
    { id: "single", label: "单出口 15 项深检", hint: "视图", icon: Radar, run: () => onNavigate("single") },
    { id: "clusters", label: "共享谷歌出口聚类", hint: "视图", icon: Layers, run: () => onNavigate("clusters") },
    { id: "whitelist", label: "白名单与 Script.js 工作台", hint: "视图", icon: FileCode2, run: () => onNavigate("whitelist") },
    { id: "history", label: "历史批次与趋势对比", hint: "视图", icon: History, run: () => onNavigate("history") },
    {
      id: "mask",
      label: masked ? "关闭隐私脱敏模式" : "开启一键隐私脱敏（安全截图/分享）",
      hint: "开关",
      icon: masked ? ShieldOff : Shield,
      run: onToggleMask,
    },
    {
      id: "copy",
      label: `复制当前纯净白名单正则（已选 ${cleanCount} 个节点）`,
      hint: "动作",
      icon: Copy,
      run: onCopyCleanRegex,
    },
  ].filter((a) => a.label.toLowerCase().includes(query.trim().toLowerCase()));

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIdx(0);
    }
  }, [open]);

  useEffect(() => {
    setActiveIdx(0);
  }, [query]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIdx((i) => (actions.length ? (i + 1) % actions.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIdx((i) => (actions.length ? (i - 1 + actions.length) % actions.length : 0));
      } else if (e.key === "Enter" && actions[activeIdx]) {
        e.preventDefault();
        actions[activeIdx].run();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, actions, activeIdx, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 p-4 pt-[14vh] backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="animate-fade-up w-full max-w-lg overflow-hidden rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-[var(--shadow-float)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 border-b border-[var(--border-hairline)] px-4 py-3">
          <Search className="h-4 w-4 text-[var(--text-muted)]" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="输入视图名称或快捷命令..."
            className="w-full bg-transparent text-sm text-[var(--text-primary)] outline-none placeholder:text-[var(--text-muted)]"
          />
          <button
            onClick={onClose}
            className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-hover)]"
            aria-label="关闭命令面板"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {actions.map((a, idx) => {
            const Icon = a.icon;
            const active = idx === activeIdx;
            return (
              <button
                key={a.id}
                onMouseEnter={() => setActiveIdx(idx)}
                onClick={() => {
                  a.run();
                  onClose();
                }}
                className={`flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left text-[13px] transition ${
                  active
                    ? "bg-[var(--bg-subtle)] font-medium text-[var(--text-primary)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 text-[var(--text-muted)]" />
                  <span>{a.label}</span>
                </span>
                <span className="rounded bg-[var(--bg-canvas)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                  {a.hint}
                </span>
              </button>
            );
          })}
          {actions.length === 0 && (
            <div className="px-4 py-8 text-center text-xs text-[var(--text-muted)]">未找到匹配命令</div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 px-4 py-2 font-mono text-[10px] text-[var(--text-muted)]">
          <span>↑↓ 选择 · Enter 执行</span>
          <span>Esc 关闭</span>
        </div>
      </div>
    </div>
  );
}
