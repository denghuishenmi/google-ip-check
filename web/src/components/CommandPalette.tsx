import { useEffect, useState } from "react";
import { Command, Copy, History, Layers, ListChecks, Radar, Search, Shield, ShieldOff, X } from "lucide-react";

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

  useEffect(() => {
    if (open) setQuery("");
  }, [open]);

  if (!open) return null;

  const actions = [
    { id: "batch", label: "切换到：批量体检台", icon: ListChecks, run: () => onNavigate("batch") },
    { id: "clusters", label: "切换到：共享谷歌出口聚类", icon: Layers, run: () => onNavigate("clusters") },
    { id: "whitelist", label: "切换到：白名单 & Script.js 工作台", icon: Command, run: () => onNavigate("whitelist") },
    { id: "single", label: "切换到：单出口深度体检", icon: Radar, run: () => onNavigate("single") },
    { id: "history", label: "切换到：历史批次与漂移对比", icon: History, run: () => onNavigate("history") },
    {
      id: "mask",
      label: masked ? "关闭脱敏模式（显示真实 IP 与节点名）" : "开启一键脱敏模式（安全截图/分享）",
      icon: masked ? ShieldOff : Shield,
      run: onToggleMask,
    },
    {
      id: "copy",
      label: `复制当前纯净节点白名单正则（${cleanCount} 个节点）`,
      icon: Copy,
      run: onCopyCleanRegex,
    },
  ].filter((a) => a.label.toLowerCase().includes(query.trim().toLowerCase()));

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-slate-950/50 p-4 pt-[15vh] backdrop-blur-xs" onClick={onClose}>
      <div
        className="w-full max-w-lg overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-slate-200 px-3 py-2.5 dark:border-slate-800">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="输入命令或视图名称..."
            className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400"
          />
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="max-h-72 overflow-y-auto p-1.5">
          {actions.map((a) => {
            const Icon = a.icon;
            return (
              <button
                key={a.id}
                onClick={() => {
                  a.run();
                  onClose();
                }}
                className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <Icon className="h-4 w-4 text-slate-400" />
                <span>{a.label}</span>
              </button>
            );
          })}
          {actions.length === 0 && <div className="px-3 py-6 text-center text-xs text-slate-400">无匹配命令</div>}
        </div>
      </div>
    </div>
  );
}
