"""全屏键盘交互式 Obsidian 极简纯炭紧凑驾驶舱终端控制台（gip tui，基于 Textual 8）。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.events import Key
from textual.theme import Theme
from textual.widgets import ContentSwitcher, DataTable, Input, Static

from ..clash.discovery import inspect_environment
from ..engine.analytics import compute_batch_analytics, ensure_batch_analytics
from ..engine.runner import run_batch_scan, run_single_deep_probe, run_single_probe_via_node
from ..models import BatchReport, NodeResult, ScanEvent, SingleProbeReport
from ..privacy import DeterministicMasker
from ..storage.database import HistoryStore
from .theme import (
    C_ACCENT,
    C_BORDER,
    C_CLEAN,
    C_CN,
    C_DIM,
    C_ERROR,
    C_INCOMPLETE,
    C_MUTED,
    C_RESTRICTED,
    C_TEXT,
    clean_node_display_name,
    format_delay,
    format_node_display_markup,
    format_oai,
    format_region_chip,
    format_verdict_badge,
    render_latency_meter,
    render_multi_segment_bar,
)

# ── Textual 8 原生精选暗色主题注册表（彻底接管全部内置组件，杜绝浅字/丑滚条） ──

THEME_OBSIDIAN = Theme(
    name="obsidian",
    primary="#cbd5e1",
    secondary="#94a3b8",
    accent="#7dd3fc",
    foreground="#e6e9ef",
    background="#0c0e12",
    surface="#13161c",
    panel="#1d222c",
    success="#34d399",
    warning="#fbbf24",
    error="#f87171",
    dark=True,
    variables={
        "scrollbar": "#2d3544",
        "scrollbar-hover": "#4b5568",
        "scrollbar-active": "#64748b",
        "scrollbar-background": "#101319",
        "scrollbar-corner-color": "#0c0e12",
        "block-cursor-background": "#252c39",
        "block-cursor-foreground": "#f8fafc",
        "input-cursor-background": "#e6e9ef",
        "input-cursor-foreground": "#0c0e12",
    },
)

THEME_TOKYO_NIGHT = Theme(
    name="tokyo-night",
    primary="#7aa2f7",
    secondary="#9aa5ce",
    accent="#7dcfff",
    foreground="#c0caf5",
    background="#1a1b26",
    surface="#222536",
    panel="#2c3147",
    success="#9ece6a",
    warning="#e0af68",
    error="#f7768e",
    dark=True,
    variables={
        "scrollbar": "#3b4261",
        "scrollbar-hover": "#565f89",
        "scrollbar-active": "#7aa2f7",
        "scrollbar-background": "#1f2335",
        "scrollbar-corner-color": "#1a1b26",
    },
)

THEME_CATPPUCCIN = Theme(
    name="catppuccin-mocha",
    primary="#b4befe",
    secondary="#bac2de",
    accent="#89dceb",
    foreground="#cdd6f4",
    background="#1e1e2e",
    surface="#252536",
    panel="#313244",
    success="#a6e3a1",
    warning="#f9e2af",
    error="#f38ba8",
    dark=True,
    variables={
        "scrollbar": "#45475a",
        "scrollbar-hover": "#585b70",
        "scrollbar-active": "#b4befe",
        "scrollbar-background": "#1e1e2e",
        "scrollbar-corner-color": "#1e1e2e",
    },
)

THEME_CYCLE: tuple[tuple[str, str], ...] = (
    ("obsidian", "Obsidian 纯炭"),
    ("tokyo-night", "Tokyo Night"),
    ("catppuccin-mocha", "Catppuccin"),
)

THEME_ALIASES: dict[str, str] = {
    "obsidian": "obsidian",
    "dark": "obsidian",
    "tokyo": "tokyo-night",
    "tokyo-night": "tokyo-night",
    "catppuccin": "catppuccin-mocha",
    "catppuccin-mocha": "catppuccin-mocha",
    "light": "catppuccin-mocha",
}

TABS: tuple[tuple[str, str, str], ...] = (
    ("tab-batch", "1", "批量审计"),
    ("tab-clusters", "2", "共享出口"),
    ("tab-single", "3", "单出口深检"),
    ("tab-history", "4", "历史与白名单"),
)

PROBE_CN_LABELS: dict[str, str] = {
    "accounts": "谷歌登录",
    "policies": "服务条款",
    "play": "应用商店",
    "gemini": "谷歌模型",
    "youtube_sw": "影音地区",
    "google_home": "搜索首页",
    "cloudflare": "边缘追踪",
    "openai": "OpenAI",
    "sandbox": "隔离沙盒",
}


COCKPIT_CSS = """
Screen {
    background: $background;
    color: $foreground;
    layers: base;
}

* {
    scrollbar-size: 1 1;
}

/* ── 1 行极简顶栏（品牌 + 4 视图内联切换 + 状态与订阅） ── */
#top-bar {
    height: 1;
    background: $surface;
    color: $foreground;
    padding: 0 1;
    align-vertical: middle;
}

#brand {
    width: auto;
    padding: 0 2 0 0;
    color: $foreground;
}

.nav-pill {
    width: auto;
    height: 1;
    padding: 0 1;
    margin: 0 1 0 0;
    color: $secondary;
    background: transparent;
}

.nav-pill:hover {
    color: $foreground;
    background: $panel;
}

.nav-pill.-active {
    color: $background;
    background: $primary;
    text-style: bold;
}

#top-status {
    width: 1fr;
    text-align: right;
    color: $secondary;
}

/* ── 1 行高密度多段比例与延迟分位仪表条（正文 1 行 + 下细线 1 行 = 总高 2 行） ── */
#kpi-strip {
    height: 2;
    background: $background;
    color: $foreground;
    border-bottom: hkey $panel;
    padding: 0 1;
    content-align: left middle;
}

/* ── 按需滑出的 1 行极简搜索条（常态隐藏不占空间） ── */
#search-bar {
    height: 1;
    display: none;
    background: $surface;
    padding: 0 1;
    align-vertical: middle;
}

#search-bar.-open {
    display: block;
}

#search-prefix {
    width: auto;
    color: $primary;
    padding: 0 1 0 0;
}

#search-input {
    width: 1fr;
    height: 1;
    border: none;
    padding: 0;
    background: $surface;
    color: $foreground;
}

#search-input:focus {
    border: none;
}

#search-hint {
    width: auto;
    color: $secondary;
    padding: 0 0 0 2;
}

/* ── 主内容切换区 ── */
#views {
    height: 1fr;
    background: $background;
    padding: 0 1;
}

.split-row {
    height: 1fr;
    width: 1fr;
}

/* ── 驾驶舱圆角细框面板 + 原生边框嵌题 ── */
.cockpit-panel {
    height: 1fr;
    background: $surface;
    border: round $panel;
    border-title-color: $secondary;
    border-title-style: bold;
    border-subtitle-color: $secondary;
    padding: 0 1;
}

.cockpit-panel:focus,
.cockpit-panel:focus-within {
    border: round $primary 55%;
    border-title-color: $foreground;
}

#node-table {
    width: 60%;
    margin: 0 1 0 0;
    padding: 0;
}

#detail-pane {
    width: 40%;
    padding: 1 1 0 1;
}

#cluster-table,
#history-table {
    width: 52%;
    margin: 0 1 0 0;
    padding: 0;
}

#cluster-detail,
#history-detail {
    width: 48%;
    padding: 1 1 0 1;
}

#single-left {
    width: 42%;
    margin: 0 1 0 0;
    padding: 1 1 0 1;
}

#single-right {
    width: 58%;
    padding: 1 1 0 1;
}

/* ── DataTable 高可读纯炭风格定制 ── */
DataTable {
    background: $surface;
    color: $foreground;
}

DataTable > .datatable--header {
    background: $panel;
    color: $secondary;
    text-style: bold;
}

DataTable > .datatable--cursor {
    background: $panel;
    color: $foreground;
    text-style: bold;
}

DataTable > .datatable--hover {
    background: $panel 60%;
}

DataTable > .datatable--even-row {
    background: $surface;
}

DataTable > .datatable--odd-row {
    background: $background 35%;
}

/* ── 清晰高对比单行快捷键底栏 ── */
#shortcut-bar {
    height: 1;
    background: $surface;
    color: $secondary;
    padding: 0 1;
    content-align: left middle;
}
"""


class NavPill(Static):
    """可鼠标点击亦可数字键切换的 1 行内联视图标签。"""

    def __init__(self, tab_id: str, key_num: str, label: str) -> None:
        super().__init__(f"{key_num} {label}", id=f"nav-{tab_id}", classes="nav-pill")
        self.tab_id = tab_id

    def on_click(self) -> None:
        app = self.app
        if isinstance(app, GoogleIpCheckTuiApp):
            app.action_switch_tab(self.tab_id)


def _copy_text_os_fallback(text: str) -> bool:
    """在 Windows 下同步写入系统剪贴板，兜底不支持 OSC 52 的终端。"""
    if os.name != "nt":
        return False
    try:
        proc = subprocess.run(
            ["clip"],
            input=text.encode("utf-16"),
            capture_output=True,
            timeout=2,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _section_title(label: str) -> Text:
    return Text.from_markup(f"[{C_MUTED}]── {label} ──[/{C_MUTED}]")


def _kv_grid(rows: list[tuple[str, str]], *, key_width: int = 10) -> Table:
    """两列悬挂缩进键值对网格，彻底消除长 IPv6 / 长诊断文本折行顶格问题。"""
    grid = Table.grid(padding=(0, 1), expand=True)
    grid.add_column(width=key_width, no_wrap=True)
    grid.add_column(overflow="fold", ratio=1)
    for k, v in rows:
        grid.add_row(f"[{C_MUTED}]{k}[/{C_MUTED}]", v)
    return grid


def _bullet_grid(items: list[str], *, dot_color: str) -> Table:
    """带精准悬挂缩进的圆点列表网格。"""
    grid = Table.grid(padding=(0, 1), expand=True)
    grid.add_column(width=2, no_wrap=True)
    grid.add_column(overflow="fold", ratio=1)
    for text in items:
        grid.add_row(f"[{dot_color}]·[/{dot_color}]", f"[{C_TEXT}]{text}[/{C_TEXT}]")
    return grid


class GoogleIpCheckTuiApp(App[int]):
    """Obsidian 极简纯炭全屏紧凑驾驶舱终端控制台。"""

    CSS = COCKPIT_CSS
    TITLE = "google-ip-check · 终端审计驾驶舱"

    BINDINGS = [
        Binding("1", "switch_tab('tab-batch')", "批量审计", show=False),
        Binding("2", "switch_tab('tab-clusters')", "共享出口", show=False),
        Binding("3", "switch_tab('tab-single')", "单出口深检", show=False),
        Binding("4", "switch_tab('tab-history')", "历史与白名单", show=False),
        Binding("a", "filter_verdict('ALL')", "全部", show=False),
        Binding("c", "filter_verdict('CLEAN')", "仅纯净", show=False),
        Binding("x", "filter_verdict('PARTIAL_CN')", "仅送中", show=False),
        Binding("/", "open_search", "搜索", show=False),
        Binding("escape", "close_search", "关闭搜索", show=False),
        Binding("s", "cycle_profile", "切换订阅", show=False),
        Binding("r", "run_batch", "启动批量扫描", show=False),
        Binding("p", "run_single", "本机深检", show=False),
        Binding("y", "copy_whitelist", "复制白名单正则", show=False),
        Binding("m", "toggle_mask", "脱敏", show=False),
        Binding("t", "cycle_theme", "切换主题", show=False),
        Binding("q", "quit", "退出", show=False),
    ]

    def __init__(
        self,
        *,
        db_path: Path | None = None,
        initial_theme: str = "obsidian",
        masked: bool = False,
    ) -> None:
        super().__init__()
        self.store = HistoryStore(db_path=db_path)
        self.active_theme = THEME_ALIASES.get(initial_theme.lower(), "obsidian")
        self.dark_mode = True
        self.active_tab = "tab-batch"
        self.masked = masked
        self.verdict_filter = "ALL"
        self.search_query = ""
        self.search_open = False
        self.scanning = False
        self.status_flash: str | None = None

        self.report: BatchReport | None = None
        self.single_report: SingleProbeReport | None = None
        self.filtered_nodes: list[NodeResult] = []
        self.selected_node: NodeResult | None = None

        self.env = inspect_environment()
        self.available_profiles = list(self.env.available_profiles)
        self.selected_profile_idx = 0
        for idx, item in enumerate(self.available_profiles):
            if item.get("is_active") == "true":
                self.selected_profile_idx = idx
                break

    def compose(self) -> ComposeResult:
        with Horizontal(id="top-bar"):
            yield Static(f"[bold {C_TEXT}]◆ google-ip-check[/bold {C_TEXT}]", id="brand")
            for tab_id, num, label in TABS:
                yield NavPill(tab_id, num, label)
            yield Static("", id="top-status")

        yield Static("", id="kpi-strip")

        with Horizontal(id="search-bar"):
            yield Static(" / ", id="search-prefix")
            yield Input(placeholder="筛选节点名、国家码或出口 IP...", id="search-input")
            yield Static("Esc 收起", id="search-hint")

        with ContentSwitcher(initial="tab-batch", id="views"):
            with Horizontal(id="tab-batch", classes="split-row"):
                yield DataTable(id="node-table", cursor_type="row", classes="cockpit-panel")
                with VerticalScroll(id="detail-pane", classes="cockpit-panel"):
                    yield Static("选择左侧节点查看诊断仪表板。", id="detail-content")

            with Horizontal(id="tab-clusters", classes="split-row"):
                yield DataTable(id="cluster-table", cursor_type="row", classes="cockpit-panel")
                with VerticalScroll(id="cluster-detail", classes="cockpit-panel"):
                    yield Static("选择左侧共享出口簇查看成员明细。", id="cluster-content")

            with Horizontal(id="tab-single", classes="split-row"):
                with VerticalScroll(id="single-left", classes="cockpit-panel"):
                    yield Static("按 [bold]p[/bold] 执行本机 15 项深度体检，或在批量表按 [bold]Enter[/bold] 深检单个节点。", id="single-left-content")
                with VerticalScroll(id="single-right", classes="cockpit-panel"):
                    yield Static("", id="single-right-content")

            with Horizontal(id="tab-history", classes="split-row"):
                yield DataTable(id="history-table", cursor_type="row", classes="cockpit-panel")
                with VerticalScroll(id="history-detail", classes="cockpit-panel"):
                    yield Static("", id="history-content")

        yield Static("", id="shortcut-bar")

    def on_mount(self) -> None:
        self.register_theme(THEME_OBSIDIAN)
        self.register_theme(THEME_TOKYO_NIGHT)
        self.register_theme(THEME_CATPPUCCIN)
        self.theme = self.active_theme

        self._init_panels_and_tables()
        self._load_initial_data()
        self._update_nav_pills()
        self._render_shortcut_bar()
        self.query_one("#node-table", DataTable).focus()

    def _init_panels_and_tables(self) -> None:
        nt = self.query_one("#node-table", DataTable)
        nt.border_title = "节点审计矩阵"
        nt.border_subtitle = "Enter 单节点深检 · / 搜索"
        nt.add_columns("评级", "节点名称", "延迟", "登录", "条款", "商店", "模型", "影音", "OAI")

        dp = self.query_one("#detail-pane", VerticalScroll)
        dp.border_title = "节点诊断仪表板"
        dp.border_subtitle = "Enter 深检 · y 复制正则"

        ct = self.query_one("#cluster-table", DataTable)
        ct.border_title = "共享谷歌出口聚类"
        ct.add_columns("簇", "谷歌共享出口", "节点", "状态分布")

        cd = self.query_one("#cluster-detail", VerticalScroll)
        cd.border_title = "簇成员与归因分析"

        sl = self.query_one("#single-left", VerticalScroll)
        sl.border_title = "出口档案与综合结论"
        sl.border_subtitle = "p 重测本机"

        sr = self.query_one("#single-right", VerticalScroll)
        sr.border_title = "15 项探针实测与耗时"

        ht = self.query_one("#history-table", DataTable)
        ht.border_title = "历史扫描快照"
        ht.border_subtitle = "Enter 加载批次"
        ht.add_columns("时间", "订阅", "纯净率", "纯净/总", "送中", "中位")

        hd = self.query_one("#history-detail", VerticalScroll)
        hd.border_title = "当前纯净白名单与 RE2 正则"
        hd.border_subtitle = "y 一键复制"

    # ── 工具方法 ──
    def _masker(self) -> DeterministicMasker | None:
        if not self.masked:
            return None
        settings = self.store.get_settings()
        return DeterministicMasker(settings.mask_keywords)

    def _mask_node_plain(self, name: str) -> str:
        m = self._masker()
        raw = m.mask_node_name(name) if m else name
        return clean_node_display_name(raw, with_code=True)

    def _mask_node_markup(self, name: str, *, max_len: int | None = None) -> str:
        m = self._masker()
        raw = m.mask_node_name(name) if m else name
        return format_node_display_markup(raw, max_len=max_len)

    def _mask_ip(self, ip: str | None) -> str:
        if not ip:
            return "—"
        m = self._masker()
        return m.mask_ip(ip) if m else ip

    def _current_target_profile(self) -> tuple[str | None, str]:
        if self.available_profiles:
            item = self.available_profiles[self.selected_profile_idx % len(self.available_profiles)]
            return item.get("path"), item.get("name") or "订阅"
        if self.report:
            return self.report.profile_path, self.report.profile_name
        return self.env.active_profile_path, self.env.active_profile_name or "未发现订阅"

    def _theme_display_name(self) -> str:
        for tid, label in THEME_CYCLE:
            if tid == self.active_theme:
                return label
        return self.active_theme

    def _flash_status(self, message: str) -> None:
        self.status_flash = message
        self._render_header_and_kpi()
        self.set_timer(2.8, self._clear_flash_status)

    def _clear_flash_status(self) -> None:
        self.status_flash = None
        self._render_header_and_kpi()

    # ── 数据加载与全量渲染 ──
    def _load_initial_data(self) -> None:
        self.report = self.store.get_latest_batch()
        singles = self.store.list_singles(limit=1)
        self.single_report = singles[0] if singles else None
        self._refresh_all_views()

    def _refresh_all_views(self) -> None:
        self._render_header_and_kpi()
        self._render_batch_table()
        self._render_clusters()
        self._render_single()
        self._render_history()

    def _update_nav_pills(self) -> None:
        for tab_id, _, _ in TABS:
            pill = self.query_one(f"#nav-{tab_id}", NavPill)
            pill.set_class(tab_id == self.active_tab, "-active")

    def _render_shortcut_bar(self) -> None:
        items = [
            ("1-4", "切页"),
            ("a/c/x", "筛选"),
            ("/", "搜索"),
            ("Enter", "深检"),
            ("s", "切订阅"),
            ("r", "扫描"),
            ("p", "本机深检"),
            ("y", "复制正则"),
            ("m", "脱敏"),
            ("t", "主题"),
            ("q", "退出"),
        ]
        bar = "  ".join(f"[bold {C_TEXT}]{k}[/bold {C_TEXT}] [{C_MUTED}]{v}[/{C_MUTED}]" for k, v in items)
        self.query_one("#shortcut-bar", Static).update(bar)

    def _render_header_and_kpi(self) -> None:
        _, target_name = self._current_target_profile()
        short_prof = target_name if len(target_name) <= 24 else target_name[:23] + "…"
        mask_tag = f"[bold {C_CLEAN}]脱敏[/bold {C_CLEAN}]" if self.masked else f"[{C_MUTED}]明文[/{C_MUTED}]"

        if self.status_flash:
            state_txt = f"[bold {C_CLEAN}]{self.status_flash}[/bold {C_CLEAN}]"
        elif self.scanning:
            state_txt = f"[bold {C_ACCENT}]● 扫描中[/bold {C_ACCENT}]"
        else:
            state_txt = f"[{C_CLEAN}]● 就绪[/{C_CLEAN}]"

        self.query_one("#top-status", Static).update(
            f"{state_txt}  [{C_DIM}]│[/{C_DIM}]  [{C_TEXT}]{short_prof}[/{C_TEXT}]  "
            f"[{C_DIM}]│[/{C_DIM}]  [{C_MUTED}]{self._theme_display_name()}[/{C_MUTED}]  "
            f"[{C_DIM}]│[/{C_DIM}]  {mask_tag}"
        )

        if not self.report:
            self.query_one("#kpi-strip", Static).update(
                f"[{C_MUTED}]尚无本地批次快照 · 按 [bold {C_TEXT}]s[/bold {C_TEXT}] 选定订阅后按 "
                f"[bold {C_TEXT}]r[/bold {C_TEXT}] 启动并发体检，或按 [bold {C_TEXT}]p[/bold {C_TEXT}] 运行单出口深检[/{C_MUTED}]"
            )
            return

        ensure_batch_analytics(self.report)
        an = self.report.analytics or compute_batch_analytics(self.report)
        c = self.report.counts
        multi_bar = render_multi_segment_bar(c, self.report.total_tested, width=22)

        parts = [
            f"[{C_MUTED}]纯净[/{C_MUTED}] {multi_bar} [bold {C_CLEAN}]{an.clean_rate:4.1f}%[/bold {C_CLEAN}]",
            (
                f"[{C_CLEAN}]●净 {c.CLEAN}[/{C_CLEAN}]  "
                f"[{C_CN}]●中 {c.PARTIAL_CN}[/{C_CN}]  "
                f"[{C_RESTRICTED}]●限 {c.RESTRICTED}[/{C_RESTRICTED}]  "
                f"[{C_ERROR}]●断 {c.ERROR}[/{C_ERROR}]"
            ),
            f"[{C_MUTED}]最快[/{C_MUTED}] {format_delay(an.latency.min_ms)}  [{C_MUTED}]p50[/{C_MUTED}] {format_delay(an.latency.median_ms)}  [{C_MUTED}]p95[/{C_MUTED}] {format_delay(an.latency.p95_ms)}",
        ]
        if an.top_regions:
            reg_str = " ".join(
                f"[{C_TEXT}]{r.code}[/{C_TEXT}][{C_MUTED}]{r.total}[/{C_MUTED}]"
                + (f"[{C_CLEAN}]({r.clean})[/{C_CLEAN}]" if r.clean else "")
                for r in an.top_regions[:4]
            )
            parts.append(reg_str)

        sep = f"  [{C_DIM}]│[/{C_DIM}]  "
        self.query_one("#kpi-strip", Static).update(sep.join(parts))

    def _render_batch_table(self) -> None:
        nt = self.query_one("#node-table", DataTable)
        nt.clear()
        nodes = self.report.nodes if self.report else []
        q = self.search_query.strip().lower()
        filtered: list[NodeResult] = []
        for n in nodes:
            if self.verdict_filter != "ALL" and n.verdict != self.verdict_filter:
                continue
            if q:
                clean_name = clean_node_display_name(n.node, with_code=True)
                hay = f"{n.node} {clean_name} {n.cf_loc or ''} {n.accounts or ''} {n.gemini or ''} {n.google_seen_ip or ''}".lower()
                if q not in hay:
                    continue
            filtered.append(n)
        self.filtered_nodes = filtered

        for n in filtered:
            nt.add_row(
                format_verdict_badge(n.verdict, compact=True),
                self._mask_node_markup(n.node, max_len=24),
                format_delay(n.delay_ms),
                format_region_chip(n.accounts),
                format_region_chip(n.policies),
                format_region_chip(n.play),
                format_region_chip(n.gemini),
                format_region_chip(n.youtube),
                format_oai(n.openai_available),
                key=n.node,
            )

        filter_label = {"ALL": "全部", "CLEAN": "仅纯净", "PARTIAL_CN": "仅送中"}.get(self.verdict_filter, self.verdict_filter)
        q_note = f" · 搜「{self.search_query.strip()}」" if self.search_query.strip() else ""
        nt.border_title = f"节点审计矩阵 ({len(filtered)}/{len(nodes)} · {filter_label}{q_note})"

        if filtered:
            self._render_node_detail(filtered[0])
        else:
            self.selected_node = None
            self.query_one("#detail-content", Static).update(
                f"[{C_MUTED}]当前筛选条件下无匹配节点。按 [bold {C_TEXT}]a[/bold {C_TEXT}] 显示全部，或按 [bold {C_TEXT}]Esc[/bold {C_TEXT}] 清空搜索。[/{C_MUTED}]"
            )

    def _render_node_detail(self, node: NodeResult) -> None:
        self.selected_node = node
        delay_tier = (
            f"[{C_CLEAN}]极速[/{C_CLEAN}]"
            if node.delay_ms is not None and node.delay_ms < 180
            else (
                f"[{C_INCOMPLETE}]常规[/{C_INCOMPLETE}]"
                if node.delay_ms is not None and node.delay_ms <= 360
                else (f"[{C_CN}]偏高[/{C_CN}]" if node.delay_ms is not None else f"[{C_DIM}]无响应[/{C_DIM}]")
            )
        )
        gip = node.google_seen_ip
        proto_tag = f" [{C_MUTED}](IPv6)[/{C_MUTED}]" if gip and ":" in gip else (f" [{C_MUTED}](IPv4)[/{C_MUTED}]" if gip else "")

        blocks: list[RenderableType] = [
            Text.from_markup(f"{format_verdict_badge(node.verdict)}   {format_delay(node.delay_ms)}  {delay_tier}"),
            Text.from_markup(f"[bold {C_TEXT}]{self._mask_node_plain(node.node)}[/bold {C_TEXT}]"),
            Text(""),
            _section_title("谷歌与基准 8 线矩阵"),
        ]

        # 精确 4 列 × 2 行网格（Rich 原生按真实终端列宽对齐，绝无锯齿错位）
        matrix = Table.grid(padding=(0, 2), expand=True)
        for _ in range(4):
            matrix.add_column(ratio=1, no_wrap=True)
        matrix.add_row(
            f"[{C_MUTED}]登录[/{C_MUTED}] {format_region_chip(node.accounts)}",
            f"[{C_MUTED}]条款[/{C_MUTED}] {format_region_chip(node.policies)}",
            f"[{C_MUTED}]商店[/{C_MUTED}] {format_region_chip(node.play)}",
            f"[{C_MUTED}]首页[/{C_MUTED}] {format_region_chip(node.home)}",
        )
        matrix.add_row(
            f"[{C_MUTED}]模型[/{C_MUTED}] {format_region_chip(node.gemini)}",
            f"[{C_MUTED}]影音[/{C_MUTED}] {format_region_chip(node.youtube)}",
            f"[{C_MUTED}]边缘[/{C_MUTED}] {format_region_chip(node.cf_loc, highlight_restricted=False)}",
            f"[{C_MUTED}]AI[/{C_MUTED}]   {format_oai(node.openai_available)}",
        )
        blocks.extend([matrix, Text(""), _section_title("出口归属与判定依据")])

        exit_rows: list[tuple[str, str]] = [
            ("谷歌出口", f"[{C_TEXT}]{self._mask_ip(gip)}[/{C_TEXT}]{proto_tag}"),
            ("边缘出口", f"[{C_TEXT}]{self._mask_ip(node.cf_ip)}[/{C_TEXT}] [{C_MUTED}]({node.cf_loc or '-'})[/{C_MUTED}]"),
            ("诊断结论", f"[{C_TEXT}]{'；'.join(node.reasons) or '—'}[/{C_TEXT}]"),
        ]
        if node.info_notes:
            exit_rows.append(("补充参考", f"[{C_ACCENT}]{'；'.join(node.info_notes)}[/{C_ACCENT}]"))
        blocks.append(_kv_grid(exit_rows, key_width=9))

        if node.probes:
            max_lat = max([p.latency_ms or 0 for p in node.probes.values()] + [600])
            blocks.extend([Text(""), _section_title("探针实测耗时分布")])
            ptable = Table.grid(padding=(0, 1), expand=True)
            ptable.add_column(width=10, no_wrap=True)
            ptable.add_column(width=4, no_wrap=True)
            ptable.add_column(justify="right", no_wrap=True, ratio=1)
            for k, p in node.probes.items():
                label = PROBE_CN_LABELS.get(k, k)
                st = f"[{C_CLEAN}]OK[/{C_CLEAN}]" if p.ok else f"[{C_CN}]ERR[/{C_CN}]"
                meter = render_latency_meter(p.latency_ms, max_ms=max_lat, width=10)
                ptable.add_row(f"[{C_TEXT}]{label}[/{C_TEXT}]", st, meter)
            blocks.append(ptable)

        self.query_one("#detail-content", Static).update(Group(*blocks))

    def _render_clusters(self) -> None:
        ct = self.query_one("#cluster-table", DataTable)
        ct.clear()
        clusters = self.report.shared_google_exit_clusters if self.report else []
        ct.border_title = f"共享谷歌出口聚类 ({len(clusters)} 簇)"
        for cl in clusters:
            cn_all = cl.verdicts.get("PARTIAL_CN", 0) == cl.count
            clean_all = cl.verdicts.get("CLEAN", 0) == cl.count
            v_col = C_CLEAN if clean_all else (C_CN if cn_all else C_INCOMPLETE)
            v_str = " ".join(f"{k}:{v}" for k, v in cl.verdicts.items())
            ct.add_row(
                f"[{C_MUTED}]{cl.cluster_id}[/{C_MUTED}]",
                f"[{C_TEXT}]{self._mask_ip(cl.google_seen_ip)}[/{C_TEXT}]",
                f"[bold {C_TEXT}]{cl.count}[/bold {C_TEXT}]",
                f"[{v_col}]{v_str}[/{v_col}]",
                key=cl.cluster_id,
            )
        if clusters:
            self._render_cluster_detail(clusters[0].cluster_id)
        else:
            self.query_one("#cluster-content", Static).update(f"[{C_MUTED}]当前批次未检测到多个节点共享同一谷歌出口。[/{C_MUTED}]")

    def _render_cluster_detail(self, cluster_id: str) -> None:
        if not self.report:
            return
        cl = next((x for x in self.report.shared_google_exit_clusters if x.cluster_id == cluster_id), None)
        if not cl:
            return
        node_map = {n.node: n for n in self.report.nodes}
        cn_all = cl.verdicts.get("PARTIAL_CN", 0) == cl.count
        clean_all = cl.verdicts.get("CLEAN", 0) == cl.count
        tag = (
            f"[bold {C_CLEAN}]● 全簇真纯净（可主备互换）[/bold {C_CLEAN}]"
            if clean_all
            else (f"[bold {C_CN}]● 全簇已送中（建议整簇避开）[/bold {C_CN}]" if cn_all else f"[bold {C_INCOMPLETE}]● 混合状态簇[/bold {C_INCOMPLETE}]")
        )
        ordered = sorted(
            cl.nodes,
            key=lambda name: (node_map[name].delay_ms if name in node_map and node_map[name].delay_ms is not None else 999999),
        )
        member_grid = Table.grid(padding=(0, 1), expand=True)
        member_grid.add_column(width=8, no_wrap=True)
        member_grid.add_column(overflow="ellipsis", no_wrap=True, ratio=1)
        member_grid.add_column(justify="right", width=7, no_wrap=True)
        for name in ordered:
            nd = node_map.get(name)
            badge = format_verdict_badge(nd.verdict, compact=True) if nd else ""
            delay = format_delay(nd.delay_ms) if nd else ""
            member_grid.add_row(badge, self._mask_node_markup(name), delay)

        blocks: list[RenderableType] = [
            Text.from_markup(tag),
            Text.from_markup(f"[bold {C_TEXT}]{cl.cluster_id}[/bold {C_TEXT}]  [{C_MUTED}]·  共享落地出口[/{C_MUTED}]"),
            Text.from_markup(f"[{C_ACCENT}]{self._mask_ip(cl.google_seen_ip)}[/{C_ACCENT}]"),
            Text(""),
            _section_title(f"成员列表（按延迟升序 · 共 {cl.count} 个）"),
            member_grid,
        ]
        self.query_one("#cluster-content", Static).update(Group(*blocks))

    def _render_single(self) -> None:
        if not self.single_report:
            self.query_one("#single-left-content", Static).update(
                f"[{C_MUTED}]暂无单出口深检快照。\n\n按 [bold {C_TEXT}]p[/bold {C_TEXT}] 立即执行本机当前出口 15 项深度体检，\n"
                f"或在「1 批量审计」表格中选中节点按 [bold {C_TEXT}]Enter[/bold {C_TEXT}] 单独深检。[/{C_MUTED}]"
            )
            self.query_one("#single-right-content", Static).update("")
            return

        rep = self.single_report
        r = rep.results
        ip_info = r.get("public_ip", {})
        seen_info = r.get("google_seen_ip", {})
        maps_info = r.get("google_maps", {})
        s = rep.summary

        if s.consistent and s.unique_codes:
            cons = f"[bold {C_CLEAN}]● 全线高度一致 ({s.unique_codes[0]})[/bold {C_CLEAN}]"
        elif s.youtube_split_only and s.core_codes:
            yt_c = s.per_service_codes.get("影音服务", "-")
            cons = f"[bold {C_CLEAN}]● 核心全线一致 ({s.core_codes[0]})[/bold {C_CLEAN}]  [{C_ACCENT}]· 影音独立分流 ({yt_c})[/{C_ACCENT}]"
        else:
            cons = f"[bold {C_INCOMPLETE}]● 存在归属分裂 ({', '.join(s.unique_codes) or '样本不足'})[/bold {C_INCOMPLETE}]"

        same_exit = bool(ip_info.get("ok") and seen_info.get("ok") and ip_info.get("ip") == seen_info.get("ip"))
        if same_exit:
            seen_tag = f"[{C_CLEAN}]一致[/{C_CLEAN}]"
        elif s.youtube_split_only:
            seen_tag = f"[{C_ACCENT}]影音独立分流[/{C_ACCENT}]"
        elif ":" in str(seen_info.get("ip") or ""):
            seen_tag = f"[{C_INCOMPLETE}]IPv6 双栈差异[/{C_INCOMPLETE}]"
        else:
            seen_tag = f"[{C_INCOMPLETE}]出口分流差异[/{C_INCOMPLETE}]"

        def _geo_brief(info: dict[str, Any]) -> str:
            if not info.get("ok"):
                return f"[{C_MUTED}]未获取[/{C_MUTED}]"
            loc = " / ".join(str(x) for x in (info.get("country"), info.get("city")) if x)
            org = info.get("asn") or info.get("isp") or ""
            return f"[{C_MUTED}]{loc} · {org}[/{C_MUTED}]" if org else f"[{C_MUTED}]{loc}[/{C_MUTED}]"

        left_blocks: list[RenderableType] = [
            Text.from_markup(f"[bold {C_TEXT}]{rep.target_label}[/bold {C_TEXT}]  [{C_MUTED}]{rep.generated_at[5:19]} · {rep.elapsed_seconds}s[/{C_MUTED}]"),
            Text.from_markup(cons),
            Text(""),
            _section_title("常规参考出口"),
            _kv_grid(
                [
                    ("出口地址", f"[bold {C_TEXT}]{self._mask_ip(ip_info.get('ip'))}[/bold {C_TEXT}]"),
                    ("归属信息", _geo_brief(ip_info)),
                ],
                key_width=9,
            ),
            Text(""),
            _section_title("谷歌影音所见出口（YouTube 采样）"),
            _kv_grid(
                [
                    ("出口地址", f"[bold {C_TEXT}]{self._mask_ip(seen_info.get('ip'))}[/bold {C_TEXT}]  {seen_tag}"),
                    ("归属信息", _geo_brief(seen_info)),
                ],
                key_width=9,
            ),
        ]
        if maps_info.get("ok") and maps_info.get("lat") is not None:
            left_blocks.extend(
                [
                    Text(""),
                    _section_title("离线定位坐标"),
                    _kv_grid([("经纬度", f"[{C_TEXT}]{maps_info.get('lat')}, {maps_info.get('lng')}[/{C_TEXT}]")], key_width=9),
                ]
            )
        if s.info_notes:
            left_blocks.extend([Text(""), Text.from_markup(f"[{C_ACCENT}]分流说明：[/{C_ACCENT}]"), _bullet_grid(s.info_notes, dot_color=C_ACCENT)])
        if s.warnings:
            left_blocks.extend([Text(""), Text.from_markup(f"[{C_INCOMPLETE}]风险提示：[/{C_INCOMPLETE}]"), _bullet_grid(s.warnings, dot_color=C_INCOMPLETE)])
        if not s.warnings and not s.info_notes:
            left_blocks.extend([Text(""), Text.from_markup(f"[{C_CLEAN}]未发现明显送中、受限或人机验证异常。[/{C_CLEAN}]")])

        self.query_one("#single-left-content", Static).update(Group(*left_blocks))

        # 右栏：严格等宽对齐的 15 项探针表格（谷歌核心 9 项 + 跨大厂与坐标基准 6 项）
        def _build_probe_grid(items_spec: list[tuple[str, str, str]]) -> Table:
            grid = Table.grid(padding=(0, 1), expand=True)
            grid.add_column(width=10, no_wrap=True)
            grid.add_column(width=4, no_wrap=True)
            grid.add_column(overflow="ellipsis", no_wrap=True, ratio=1)
            grid.add_column(justify="right", width=16, no_wrap=True)
            for title, key, val_markup in items_spec:
                item = r.get(key, {})
                ok = bool(item.get("ok"))
                st = f"[{C_CLEAN}]OK[/{C_CLEAN}]" if ok else f"[{C_CN}]ERR[/{C_CN}]"
                val = val_markup if ok else f"[{C_CN}]{str(item.get('error', '失败'))[:18]}[/{C_CN}]"
                meter = render_latency_meter(item.get("latency_ms"), max_ms=3500, width=8)
                grid.add_row(f"[{C_TEXT}]{title}[/{C_TEXT}]", st, val, meter)
            return grid

        acc = r.get("google_accounts", {})
        pol = r.get("policies", {})
        play = r.get("google_play", {})
        gem = r.get("google_gemini", {})
        yt = r.get("youtube_sw", {})
        yp = r.get("youtube_premium", {})
        cdn = r.get("googlevideo_cdn", {})
        gh = r.get("google_home", {})
        gs = r.get("google_search", {})
        oai = r.get("openai", {})
        cf = r.get("cloudflare", {})
        ap = r.get("apple_gcc", {})
        ot = r.get("onetrust", {})

        core_specs = [
            ("登录系统", "google_accounts", format_region_chip(acc.get("region_code"))),
            ("服务条款", "policies", format_region_chip(pol.get("country_code"))),
            ("应用商店", "google_play", format_region_chip(play.get("country_code"))),
            (
                "谷歌模型",
                "google_gemini",
                f"{format_region_chip(gem.get('country_code'))} "
                + (f"[{C_CLEAN}]可用[/{C_CLEAN}]" if gem.get("available") else f"[{C_CN}]受限[/{C_CN}]"),
            ),
            ("影音地区", "youtube_sw", format_region_chip(yt.get("region_code"))),
            (
                "影音会员",
                "youtube_premium",
                f"[{C_CLEAN}]支持[/{C_CLEAN}]" if yp.get("premium_available") else f"[{C_INCOMPLETE}]受限[/{C_INCOMPLETE}]",
            ),
            ("视频机房", "googlevideo_cdn", f"[{C_TEXT}]{cdn.get('iata') or '-'}[/{C_TEXT}] [{C_MUTED}]{str(cdn.get('location') or '')[:8]}[/{C_MUTED}]"),
            ("搜索首页", "google_home", f"[{C_TEXT}]{str(gh.get('footer_country') or '-')[:12]}[/{C_TEXT}]"),
            (
                "搜索风控",
                "google_search",
                f"[{C_INCOMPLETE}]触发验证[/{C_INCOMPLETE}]" if gs.get("captcha") else f"[{C_CLEAN}]正常无验证[/{C_CLEAN}]",
            ),
        ]
        bench_specs = [
            ("OpenAI", "openai", f"{format_oai(oai.get('available'))} [{C_MUTED}]({oai.get('status') or '-'})[/{C_MUTED}]"),
            (
                "边缘追踪",
                "cloudflare",
                f"{format_region_chip(cf.get('country_code'), highlight_restricted=False)} [{C_MUTED}]{cf.get('colo') or '-'}[/{C_MUTED}]",
            ),
            ("苹果探针", "apple_gcc", format_region_chip(ap.get("country_code"), highlight_restricted=False)),
            (
                "OneTrust",
                "onetrust",
                f"{format_region_chip(ot.get('country_code'), highlight_restricted=False)} [{C_MUTED}]{str(ot.get('state_name') or '')[:10]}[/{C_MUTED}]",
            ),
            ("谷歌地图", "google_maps", f"[{C_MUTED}]{maps_info.get('lat', '-')}, {maps_info.get('lng', '-')}[/{C_MUTED}]"),
            ("常规出口", "public_ip", f"[{C_MUTED}]{self._mask_ip(ip_info.get('ip'))}[/{C_MUTED}]"),
        ]

        right_blocks: list[RenderableType] = [
            _section_title("01 / 谷歌核心业务线（9 项）"),
            _build_probe_grid(core_specs),
            Text(""),
            _section_title("02 / 跨大厂与独立基准（6 项）"),
            _build_probe_grid(bench_specs),
        ]
        self.query_one("#single-right-content", Static).update(Group(*right_blocks))

    def _render_history(self) -> None:
        ht = self.query_one("#history-table", DataTable)
        ht.clear()
        rows = self.store.list_batches(limit=30)
        ht.border_title = f"历史扫描快照 ({len(rows)} 条)"
        for row in rows:
            ht.add_row(
                f"[{C_MUTED}]{row.generated_at[5:19]}[/{C_MUTED}]",
                f"[{C_TEXT}]{row.profile_name[:18]}[/{C_TEXT}]",
                f"[{C_CLEAN}]{row.clean_rate:4.1f}%[/{C_CLEAN}]",
                f"[{C_TEXT}]{row.counts.CLEAN}/{row.total_tested}[/{C_TEXT}]",
                f"[{C_CN}]{row.counts.PARTIAL_CN}[/{C_CN}]",
                format_delay(row.median_delay_ms),
                key=row.run_id,
            )

        blocks: list[RenderableType] = []
        if self.report and self.report.clean_node_names:
            clean_nodes = sorted(
                [n for n in self.report.nodes if n.verdict == "CLEAN"],
                key=lambda x: x.delay_ms if x.delay_ms is not None else 999999,
            )
            blocks.append(Text.from_markup(f"[bold {C_CLEAN}]● 全线真纯净精选（共 {len(clean_nodes)} 个 · 按延迟升序）[/bold {C_CLEAN}]"))
            blocks.append(Text(""))

            # 精确三列对齐网格：节点名 + 地区码 + 右对齐延迟
            cgrid = Table.grid(padding=(0, 1), expand=True)
            cgrid.add_column(width=2, no_wrap=True)
            cgrid.add_column(overflow="ellipsis", no_wrap=True, ratio=1)
            cgrid.add_column(width=4, justify="center", no_wrap=True)
            cgrid.add_column(width=7, justify="right", no_wrap=True)
            for nd in clean_nodes:
                cgrid.add_row(
                    f"[{C_CLEAN}]●[/{C_CLEAN}]",
                    self._mask_node_markup(nd.node),
                    format_region_chip(nd.accounts),
                    format_delay(nd.delay_ms),
                )
            blocks.extend(
                [
                    cgrid,
                    Text(""),
                    _section_title("RE2 白名单正则（含原节点名 · 按 y 一键复制）"),
                    Text.from_markup(f"[{C_ACCENT}]{self.report.verified_whitelist_regex}[/{C_ACCENT}]", overflow="fold"),
                ]
            )
        else:
            blocks.append(Text.from_markup(f"[{C_MUTED}]当前批次无全线真纯净节点。[/{C_MUTED}]"))

        self.query_one("#history-content", Static).update(Group(*blocks))

    # ── 交互事件与快捷键 ──
    def on_key(self, event: Key) -> None:
        if event.key == "escape" and self.search_open:
            self.action_close_search()
            event.stop()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self.search_query = event.value
            self._render_batch_table()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "search-input":
            self.query_one("#node-table", DataTable).focus()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if not event.row_key or event.row_key.value is None:
            return
        key = str(event.row_key.value)
        if event.data_table.id == "node-table":
            nd = next((x for x in self.filtered_nodes if x.node == key), None)
            if nd:
                self._render_node_detail(nd)
        elif event.data_table.id == "cluster-table":
            self._render_cluster_detail(key)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if not event.row_key or not event.row_key.value:
            return
        key = str(event.row_key.value)
        if event.data_table.id == "history-table":
            rep = self.store.get_batch(key)
            if rep:
                self.report = rep
                self._refresh_all_views()
                self.action_switch_tab("tab-batch")
                self._flash_status(f"已加载 {rep.run_id}")
        elif event.data_table.id == "node-table":
            self._start_single_node_probe(key)

    def action_switch_tab(self, tab_id: str) -> None:
        self.active_tab = tab_id
        self.query_one("#views", ContentSwitcher).current = tab_id
        self._update_nav_pills()
        if tab_id == "tab-batch":
            self.query_one("#node-table", DataTable).focus()
        elif tab_id == "tab-clusters":
            self.query_one("#cluster-table", DataTable).focus()
        elif tab_id == "tab-history":
            self.query_one("#history-table", DataTable).focus()

    def action_filter_verdict(self, verdict: str) -> None:
        self.verdict_filter = verdict
        self._render_batch_table()

    def action_open_search(self) -> None:
        self.action_switch_tab("tab-batch")
        self.search_open = True
        self.query_one("#search-bar", Horizontal).add_class("-open")
        self.query_one("#search-input", Input).focus()

    def action_close_search(self) -> None:
        if not self.search_open and not self.search_query:
            return
        inp = self.query_one("#search-input", Input)
        if inp.value:
            inp.value = ""
            self.search_query = ""
            self._render_batch_table()
        self.search_open = False
        self.query_one("#search-bar", Horizontal).remove_class("-open")
        self.query_one("#node-table", DataTable).focus()

    def action_cycle_profile(self) -> None:
        if not self.available_profiles:
            self.env = inspect_environment()
            self.available_profiles = list(self.env.available_profiles)
        if not self.available_profiles:
            self._flash_status("未发现本地订阅")
            return
        self.selected_profile_idx = (self.selected_profile_idx + 1) % len(self.available_profiles)
        _, name = self._current_target_profile()
        self._flash_status(f"已选订阅: {name[:18]}")

    def action_copy_whitelist(self) -> None:
        if not self.report or not self.report.verified_whitelist_regex:
            self._flash_status("当前批次无纯净白名单")
            return
        rx = self.report.verified_whitelist_regex
        self.copy_to_clipboard(rx)
        _copy_text_os_fallback(rx)
        self._flash_status(f"✓ 已复制 {len(self.report.clean_node_names)} 个纯净正则")

    def action_toggle_mask(self) -> None:
        self.masked = not self.masked
        self._refresh_all_views()

    def action_cycle_theme(self) -> None:
        ids = [t[0] for t in THEME_CYCLE]
        cur_idx = ids.index(self.active_theme) if self.active_theme in ids else 0
        self.active_theme = ids[(cur_idx + 1) % len(ids)]
        self.theme = self.active_theme
        self._render_header_and_kpi()

    def action_run_batch(self) -> None:
        if self.scanning:
            self._flash_status("扫描进行中")
            return
        profile_path, prof_name = self._current_target_profile()
        self.scanning = True
        self._render_header_and_kpi()
        self.notify(f"已启动并发体检：{prof_name}")
        self.run_worker(self._worker_batch_scan(profile_path), exclusive=True)

    async def _worker_batch_scan(self, profile_path: str | None) -> None:
        try:
            async def _on_event(ev: ScanEvent) -> None:
                if ev.event == "node_done":
                    done = int(ev.data.get("done", 0))
                    total = max(1, int(ev.data.get("total", 1)))
                    pct = (done / total) * 100.0
                    self.query_one("#kpi-strip", Static).update(
                        f"[bold {C_ACCENT}]● 隔离沙盒并发扫描中[/bold {C_ACCENT}]  "
                        f"[{C_CLEAN}]{'━' * round(pct / 5)}[/{C_CLEAN}][{C_BORDER}]{'─' * (20 - round(pct / 5))}[/{C_BORDER}]  "
                        f"[{C_TEXT}]{done}/{total} ({pct:.0f}%)[/{C_TEXT}]"
                    )

            rep = await run_batch_scan(profile_path=profile_path, on_event=_on_event)
            self.store.save_batch(rep)
            self.report = rep
            self._flash_status(f"✓ 扫描完成 {rep.counts.CLEAN}净/{rep.counts.PARTIAL_CN}中")
        except Exception as exc:
            self.notify(f"批量扫描失败: {exc}", severity="error")
        finally:
            self.scanning = False
            self._refresh_all_views()

    def action_run_single(self) -> None:
        self.action_switch_tab("tab-single")
        self._flash_status("正在深检本机出口...")
        self.run_worker(self._worker_single_probe(), exclusive=False)

    def _start_single_node_probe(self, node_name: str) -> None:
        self.action_switch_tab("tab-single")
        self._flash_status(f"深检节点 {clean_node_display_name(node_name)[:14]}...")
        profile_path = (self.report.profile_path if self.report else None) or self._current_target_profile()[0]
        self.run_worker(self._worker_single_node_probe(node_name, profile_path), exclusive=False)

    async def _worker_single_probe(self) -> None:
        try:
            rep = await run_single_deep_probe(target_label="本机当前出口")
            self.store.save_single(rep)
            self.single_report = rep
            self._render_single()
            self._flash_status("✓ 本机深检完成")
        except Exception as exc:
            self.notify(f"单出口深检失败: {exc}", severity="error")

    async def _worker_single_node_probe(self, node_name: str, profile_path: str | None) -> None:
        try:
            rep = await run_single_probe_via_node(node_name=node_name, profile_path=profile_path)
            self.store.save_single(rep)
            self.single_report = rep
            self._render_single()
            self._flash_status("✓ 单节点深检完成")
        except Exception as exc:
            self.notify(f"单节点深检失败: {exc}", severity="error")


def run_tui_app(*, theme: str = "obsidian", masked: bool = False, db_path: Path | None = None) -> int:
    app = GoogleIpCheckTuiApp(db_path=db_path, initial_theme=theme, masked=masked)
    res: Any = app.run()
    return int(res) if isinstance(res, int) else 0
