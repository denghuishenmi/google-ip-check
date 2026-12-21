"""gip 命令行主程序：tui / web / batch / probe / diff / export（瑞士真彩 Rich + Textual 双模）。"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from collections import deque
from pathlib import Path

from rich.columns import Columns
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table
from rich.text import Text

from ..engine.analytics import compute_batch_analytics, ensure_batch_analytics
from ..engine.diff import diff_batch_reports
from ..engine.runner import run_batch_scan, run_single_deep_probe
from ..models import BatchReport, NodeResult, ScanEvent, SingleProbeReport
from ..privacy import DeterministicMasker, redact_proxy_credentials
from ..storage.database import HistoryStore
from ..storage.exporters import render_html_report, render_markdown_report, save_batch_exports
from .theme import (
    C_ACCENT,
    C_BORDER,
    C_CLEAN,
    C_CN,
    C_ERROR,
    C_INCOMPLETE,
    C_MUTED,
    C_RESTRICTED,
    C_SPLIT,
    PANEL_BOX,
    TABLE_BOX,
    clean_node_display_name,
    format_compact_google_line,
    format_delay,
    format_node_display_markup,
    format_oai,
    format_region_chip,
    format_verdict_badge,
    render_latency_meter,
    render_ratio_bar,
)

console = Console()


def _pick_listen_port(preferred: int) -> int:
    if preferred == 0:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", preferred))
            return preferred
    except OSError:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


def render_batch_rich(
    report: BatchReport,
    saved_paths: dict[str, str] | None = None,
    *,
    target_console: Console | None = None,
) -> None:
    """以瑞士编辑风真彩卡片 + 终端宽度自适应零折行表格渲染批量体检报告。"""
    con = target_console or console
    ensure_batch_analytics(report)
    an = report.analytics or compute_batch_analytics(report)
    c = report.counts
    width = con.width or 120

    # 1. 顶部并排双栏汇总卡片
    left_summary = (
        f"[bold]{report.profile_name}[/bold]  [{C_MUTED}]· {report.generated_at} · {report.elapsed_seconds}s[/{C_MUTED}]\n\n"
        f"纯净率  {render_ratio_bar(an.clean_rate, width=22, fill_color=C_CLEAN)}  [bold {C_CLEAN}]{an.clean_rate:5.1f}%[/bold {C_CLEAN}]  ({c.CLEAN}/{report.total_tested})\n"
        f"送中率  {render_ratio_bar(an.cn_rate, width=22, fill_color=C_CN)}  [bold {C_CN}]{an.cn_rate:5.1f}%[/bold {C_CN}]  ({c.PARTIAL_CN}/{report.total_tested})\n\n"
        f"[{C_CLEAN}]● 纯净 {c.CLEAN}[/{C_CLEAN}]   "
        f"[{C_CN}]● 送中 {c.PARTIAL_CN}[/{C_CN}]   "
        f"[{C_RESTRICTED}]● 受限 {c.RESTRICTED}[/{C_RESTRICTED}]   "
        f"[{C_INCOMPLETE}]● 超时 {c.INCOMPLETE}[/{C_INCOMPLETE}]   "
        f"[{C_SPLIT}]● 分裂 {c.SPLIT}[/{C_SPLIT}]   "
        f"[{C_ERROR}]● 不可用 {c.ERROR}[/{C_ERROR}]"
    )

    lat = an.latency
    reg_line = (
        "  ".join(
            f"[bold]{r.code}[/bold] [{C_MUTED}]{r.total}[/{C_MUTED}]"
            + (f"[{C_CLEAN}]({r.clean}净)[/{C_CLEAN}]" if r.clean else "")
            for r in an.top_regions[:5]
        )
        or f"[{C_MUTED}]暂无地区数据[/{C_MUTED}]"
    )
    right_summary = (
        f"[bold]延迟分位与出口概览[/bold]\n\n"
        f"最快 {format_delay(lat.min_ms)}   ·   "
        f"中位 p50 {format_delay(lat.median_ms)}   ·   "
        f"p95 {format_delay(lat.p95_ms)}\n"
        f"独立谷歌出口 [bold]{an.unique_google_exits}[/bold] 个   ·   "
        f"共享出口簇 [bold]{an.shared_cluster_count}[/bold] 个   ·   "
        f"连通率 [bold]{an.available_rate:.1f}%[/bold]\n\n"
        f"[{C_MUTED}]地区分布[/{C_MUTED}]  {reg_line}"
    )

    left_panel = Panel(left_summary, title="01 / 健康度总览", title_align="left", box=PANEL_BOX, border_style=C_BORDER, padding=(1, 2))
    right_panel = Panel(right_summary, title="02 / 延迟与地理分布", title_align="left", box=PANEL_BOX, border_style=C_BORDER, padding=(1, 2))
    if width >= 106:
        con.print(Columns([left_panel, right_panel], equal=True, expand=True))
    else:
        con.print(left_panel)
        con.print(right_panel)

    # 2. 置顶翡翠精选卡：全线真纯净节点与可复制正则
    clean_rows = [n for n in report.nodes if n.verdict == "CLEAN"]
    if clean_rows:
        clean_lines = []
        for n in clean_rows:
            gip = n.google_seen_ip or "-"
            clean_lines.append(
                f"  [{C_CLEAN}]●[/{C_CLEAN}] [bold]{clean_node_display_name(n.node)}[/bold]   {format_delay(n.delay_ms)}   "
                f"[{C_MUTED}]归属[/{C_MUTED}] {format_region_chip(n.accounts)}   "
                f"[{C_MUTED}]谷歌出口[/{C_MUTED}] [{C_MUTED}]{gip}[/{C_MUTED}]"
            )
        clean_body = "\n".join(clean_lines)
        if report.verified_whitelist_regex:
            clean_body += f"\n\n[{C_MUTED}]RE2 白名单正则（可直接贴入 Script.js）：[/{C_MUTED}]\n[{C_ACCENT}]{report.verified_whitelist_regex}[/{C_ACCENT}]"
        con.print(
            Panel(
                clean_body,
                title=f"全线真纯净推荐清单（共 {len(clean_rows)} 个）",
                title_align="left",
                box=PANEL_BOX,
                border_style=C_CLEAN,
                padding=(1, 2),
            )
        )

    # 3. 终端宽度自适应三档全量审计矩阵（杜绝列挤压成省略号与硬折行）
    wide_mode = width >= 134
    medium_mode = 104 <= width < 134
    table = Table(
        title=f"全量节点审计矩阵（共 {len(report.nodes)} 个）",
        title_justify="left",
        title_style="bold",
        box=TABLE_BOX,
        border_style=C_BORDER,
        header_style=f"bold {C_MUTED}",
        expand=True,
        pad_edge=False,
    )
    table.add_column("评级", no_wrap=True, min_width=6)
    table.add_column("节点名称", no_wrap=True, overflow="ellipsis", min_width=14, max_width=28 if wide_mode else 24, ratio=2)
    table.add_column("延迟", justify="right", no_wrap=True, min_width=6)
    if wide_mode:
        table.add_column("CF", justify="center", no_wrap=True, min_width=4)
        table.add_column("登录", justify="center", no_wrap=True, min_width=4)
        table.add_column("条款", justify="center", no_wrap=True, min_width=4)
        table.add_column("商店", justify="center", no_wrap=True, min_width=4)
        table.add_column("Gemini", justify="center", no_wrap=True, min_width=6)
        table.add_column("影音", justify="center", no_wrap=True, min_width=4)
        table.add_column("OAI", justify="center", no_wrap=True, min_width=4)
        table.add_column("诊断摘要", overflow="ellipsis", no_wrap=True, min_width=16, max_width=34, ratio=2)
    elif medium_mode:
        table.add_column("谷歌 5 线（登/款/店/模/影）", no_wrap=True, min_width=29)
        table.add_column("OAI", justify="center", no_wrap=True, min_width=4)
        table.add_column("诊断摘要", overflow="ellipsis", no_wrap=True, min_width=12, max_width=28, ratio=2)
    else:
        table.add_column("谷歌 5 线", no_wrap=True, min_width=29)
        table.add_column("OAI", justify="center", no_wrap=True, min_width=4)

    for x in report.nodes:
        diag = "；".join(x.reasons + x.info_notes) or "—"
        disp_node = format_node_display_markup(x.node)
        if wide_mode:
            table.add_row(
                format_verdict_badge(x.verdict, compact=True),
                disp_node,
                format_delay(x.delay_ms),
                format_region_chip(x.cf_loc, highlight_restricted=False),
                format_region_chip(x.accounts),
                format_region_chip(x.policies),
                format_region_chip(x.play),
                format_region_chip(x.gemini),
                format_region_chip(x.youtube),
                format_oai(x.openai_available),
                f"[{C_MUTED}]{diag}[/{C_MUTED}]",
            )
        elif medium_mode:
            table.add_row(
                format_verdict_badge(x.verdict, compact=True),
                disp_node,
                format_delay(x.delay_ms),
                format_compact_google_line(x),
                format_oai(x.openai_available),
                f"[{C_MUTED}]{diag}[/{C_MUTED}]",
            )
        else:
            table.add_row(
                format_verdict_badge(x.verdict, compact=True),
                disp_node,
                format_delay(x.delay_ms),
                format_compact_google_line(x),
                format_oai(x.openai_available),
            )
    con.print(table)

    # 4. 共享谷歌出口聚类表
    if report.shared_google_exit_clusters:
        cl_table = Table(
            title=f"共享谷歌出口聚类（共 {len(report.shared_google_exit_clusters)} 簇）",
            title_justify="left",
            title_style="bold",
            box=TABLE_BOX,
            border_style=C_BORDER,
            header_style=f"bold {C_MUTED}",
            expand=True,
            pad_edge=False,
        )
        cl_table.add_column("簇", no_wrap=True, min_width=4)
        cl_table.add_column("谷歌共享出口", no_wrap=True, overflow="ellipsis", min_width=18, max_width=24 if width < 104 else 40)
        cl_table.add_column("节点数", justify="right", no_wrap=True, min_width=6)
        cl_table.add_column("状态分布", no_wrap=True, min_width=12)
        if width >= 100:
            cl_table.add_column("成员示例", overflow="ellipsis", no_wrap=True, min_width=18, ratio=2)
        for cl in report.shared_google_exit_clusters:
            sample = "、".join(cl.nodes[:4]) + (f" 等 {cl.count} 个" if cl.count > 4 else "")
            verdict_str = "  ".join(f"{k}:{v}" for k, v in cl.verdicts.items())
            cn_all = cl.verdicts.get("PARTIAL_CN", 0) == cl.count
            clean_all = cl.verdicts.get("CLEAN", 0) == cl.count
            v_color = C_CLEAN if clean_all else (C_CN if cn_all else C_INCOMPLETE)
            row_cells = [
                f"[{C_MUTED}]{cl.cluster_id}[/{C_MUTED}]",
                f"[bold]{cl.google_seen_ip}[/bold]",
                str(cl.count),
                f"[{v_color}]{verdict_str}[/{v_color}]",
            ]
            if width >= 100:
                row_cells.append(f"[{C_MUTED}]{sample}[/{C_MUTED}]")
            cl_table.add_row(*row_cells)
        con.print(cl_table)

    if saved_paths:
        paths_text = "   ·   ".join(f"[bold]{k.upper()}[/bold]: [{C_MUTED}]{v}[/{C_MUTED}]" for k, v in saved_paths.items())
        con.print(Panel(paths_text, title="导出报告", title_align="left", box=PANEL_BOX, border_style=C_BORDER, padding=(0, 2)))


def _geo_line(info: dict) -> str:
    loc_parts: list[str] = []
    for val in (info.get("country"), info.get("region"), info.get("city")):
        if val and val not in loc_parts:
            loc_parts.append(str(val))
    loc = " / ".join(loc_parts) if loc_parts else "未知地区"
    cc = f" ({info['country_code']})" if info.get("country_code") else ""
    org = info.get("asn") or info.get("isp")
    return f"{loc}{cc}" + (f"  ·  {org}" if org else "")


def _attr_tags(info: dict) -> str:
    if "is_hosting" not in info:
        return "属性未知"
    tags = []
    if info.get("is_hosting"):
        tags.append("机房托管")
    if info.get("is_proxy"):
        tags.append("代理出口")
    if info.get("is_mobile"):
        tags.append("移动蜂窝")
    return " / ".join(tags) if tags else "常规宽带"


def render_single_rich(report: SingleProbeReport, *, target_console: Console | None = None) -> None:
    """以瑞士编辑风双栏出口对照 + 分区耗时条渲染单出口 15 项深度体检报告。"""
    con = target_console or console
    r = report.results
    ip_info = r.get("public_ip", {})
    seen_info = r.get("google_seen_ip", {})
    s = report.summary

    # 1. 双栏出口对照卡片
    if ip_info.get("ok"):
        left_exit = (
            f"[bold]{ip_info['ip']}[/bold]   [{C_MUTED}][{_attr_tags(ip_info)}][/{C_MUTED}]\n"
            f"[{C_MUTED}]{_geo_line(ip_info)}[/{C_MUTED}]"
        )
    else:
        left_exit = f"[{C_CN}]获取失败：{ip_info.get('error')}[/{C_CN}]"

    if seen_info.get("ok"):
        same = ip_info.get("ok") and seen_info.get("ip") == ip_info.get("ip")
        if same:
            diff_badge = f"   [{C_CLEAN}]与常规出口一致[/{C_CLEAN}]"
        elif s.youtube_split_only:
            diff_badge = f"   [{C_ACCENT}]影音独立分流[/{C_ACCENT}]"
        elif ":" in str(seen_info.get("ip") or ""):
            diff_badge = f"   [{C_INCOMPLETE}]IPv6 双栈差异[/{C_INCOMPLETE}]"
        else:
            diff_badge = f"   [{C_INCOMPLETE}]出口分流差异[/{C_INCOMPLETE}]"
        right_exit = (
            f"[bold]{seen_info['ip']}[/bold]{diff_badge}"
            + ("" if same else f"\n[{C_MUTED}]{_geo_line(seen_info)}[/{C_MUTED}]")
        )
    else:
        right_exit = f"[{C_MUTED}]未能读取影音回显出口[/{C_MUTED}]"

    p1 = Panel(left_exit, title="常规参考出口", title_align="left", box=PANEL_BOX, border_style=C_BORDER, padding=(0, 2))
    p2 = Panel(right_exit, title="谷歌影音所见出口（YouTube 采样）", title_align="left", box=PANEL_BOX, border_style=C_BORDER, padding=(0, 2))
    if (con.width or 120) >= 100:
        con.print(Columns([p1, p2], equal=True, expand=True))
    else:
        con.print(p1)
        con.print(p2)

    # 2. 分区探针表（谷歌核心业务线 + 跨大厂独立基准）
    def _build_probe_table(title: str, rows: list[tuple[str, dict, str]]) -> Table:
        t = Table(
            title=title,
            title_justify="left",
            title_style="bold",
            box=TABLE_BOX,
            border_style=C_BORDER,
            header_style=f"bold {C_MUTED}",
            expand=True,
            pad_edge=False,
        )
        t.add_column("探测项目", no_wrap=True, width=16)
        t.add_column("状态", no_wrap=True, width=6)
        t.add_column("判定结果", overflow="ellipsis")
        t.add_column("耗时分布", justify="right", no_wrap=True)
        for label, item, detail in rows:
            ok = bool(item.get("ok"))
            ok_txt = f"[bold {C_CLEAN}]● OK[/bold {C_CLEAN}]" if ok else f"[bold {C_CN}]● ERR[/bold {C_CN}]"
            val_txt = detail if ok else f"[{C_CN}]{item.get('error', '失败')}[/{C_CN}]"
            t.add_row(label, ok_txt, val_txt, render_latency_meter(item.get("latency_ms")))
        return t

    acc = r.get("google_accounts", {})
    pol = r.get("policies", {})
    play = r.get("google_play", {})
    gem = r.get("google_gemini", {})
    yt = r.get("youtube_sw", {})
    yp = r.get("youtube_premium", {})
    cdn = r.get("googlevideo_cdn", {})
    gh = r.get("google_home", {})
    gs = r.get("google_search", {})
    gm = r.get("google_maps", {})
    ap = r.get("apple_gcc", {})
    cf = r.get("cloudflare", {})
    ot = r.get("onetrust", {})
    oai = r.get("openai", {})

    prem = f"[{C_CLEAN}]支持[/{C_CLEAN}]" if yp.get("ok") and yp.get("premium_available") else (f"[{C_INCOMPLETE}]不支持[/{C_INCOMPLETE}]" if yp.get("ok") else "未知")
    cap = f"[{C_INCOMPLETE}]触发验证(/sorry)[/{C_INCOMPLETE}]" if gs.get("ok") and gs.get("captcha") else (f"[{C_CLEAN}]正常无验证[/{C_CLEAN}]" if gs.get("ok") else "未知")

    core_rows = [
        ("谷歌登录系统", acc, format_region_chip(acc.get("region_code")) + (f" [{C_CN}]高危：已判中国[/{C_CN}]" if acc.get("region_code") == "CN" else "")),
        ("服务条款版本", pol, f"{pol.get('country_version')} ({format_region_chip(pol.get('country_code'))})"),
        ("谷歌应用商店", play, f"{play.get('region_name')} ({format_region_chip(play.get('country_code'))})"),
        ("谷歌大模型", gem, f"{format_region_chip(gem.get('country_code') or gem.get('region_code3'))}  ·  {'[green]可用[/green]' if gem.get('available') else f'[{C_CN}]受限[/{C_CN}]'}"),
        ("影音服务地区", yt, f"{format_region_chip(yt.get('region_code'))}  ·  会员: {prem}" + (f" [{C_CN}][google.cn][/{C_CN}]" if yt.get("has_google_cn") else "")),
        ("视频边缘机房", cdn, f"{cdn.get('node')}  [{C_MUTED}]{cdn.get('iata') or '-'} {cdn.get('location') or ''}[/{C_MUTED}]"),
        ("搜索首页风控", gh, f"{gh.get('footer_country') or '-'}  ·  {cap}"),
        ("谷歌地图坐标", gm, f"{gm.get('lat')}, {gm.get('lng')}  [{C_MUTED}]{gm.get('maps_url') or ''}[/{C_MUTED}]"),
    ]
    bench_rows = [
        ("OpenAI 门禁", oai, f"{format_oai(oai.get('available'))}  [{C_MUTED}](HTTP {oai.get('status')})[/{C_MUTED}]"),
        ("Cloudflare", cf, f"{format_region_chip(cf.get('country_code'), highlight_restricted=False)}  ·  {cf.get('colo')} {cf.get('colo_location') or ''}  ·  {cf.get('ip')}"),
        ("苹果国家探针", ap, format_region_chip(ap.get("country_code"), highlight_restricted=False)),
        ("OneTrust 合规", ot, f"{format_region_chip(ot.get('country_code'), highlight_restricted=False)} / {ot.get('state_name') or '-'}"),
    ]

    con.print(_build_probe_table(f"01 / 谷歌核心业务线（{report.target_label} · {report.elapsed_seconds}s）", core_rows))
    con.print(_build_probe_table("02 / 跨大厂与人工智能独立基准", bench_rows))

    if report.method1_appengine:
        m1 = report.method1_appengine
        text = json.dumps(m1.get("data"), ensure_ascii=False, indent=2) if m1.get("ok") else f"失败: {m1.get('error')}"
        con.print(Panel(text, title="方案 1：App Engine 回显", title_align="left", box=PANEL_BOX, border_style=C_ACCENT))
    if report.method2_maps_geolocation:
        m2 = report.method2_maps_geolocation
        text = f"lat={m2.get('lat')}, lng={m2.get('lng')}, accuracy={m2.get('accuracy_meters')}m\n{m2.get('maps_url')}" if m2.get("ok") else f"失败: {m2.get('error')}"
        con.print(Panel(text, title="方案 2：Maps Geolocation", title_align="left", box=PANEL_BOX, border_style=C_ACCENT))

    if s.consistent and s.unique_codes:
        cons_txt = f"[bold {C_CLEAN}]全线高度一致 ({s.unique_codes[0]})[/bold {C_CLEAN}]"
    elif s.youtube_split_only and s.core_codes:
        yt_c = s.per_service_codes.get("影音服务", "-")
        cons_txt = f"[bold {C_CLEAN}]核心全线一致 ({s.core_codes[0]})[/bold {C_CLEAN}]  [{C_ACCENT}]· 影音独立分流 ({yt_c})[/{C_ACCENT}]"
    else:
        cons_txt = f"[bold {C_INCOMPLETE}]存在分裂 ({', '.join(s.unique_codes) or '样本不足'})[/bold {C_INCOMPLETE}]"
    summary_blocks: list = [Text.from_markup(f"一致性判定：{cons_txt}")]
    if s.info_notes:
        info_grid = Table.grid(padding=(0, 1))
        info_grid.add_column(width=2, no_wrap=True)
        info_grid.add_column(overflow="fold")
        for note in s.info_notes:
            info_grid.add_row(f"[{C_ACCENT}]·[/{C_ACCENT}]", note)
        summary_blocks.append(info_grid)
    if s.warnings:
        warn_grid = Table.grid(padding=(0, 1))
        warn_grid.add_column(width=2, no_wrap=True)
        warn_grid.add_column(overflow="fold")
        for w in s.warnings:
            warn_grid.add_row(f"[{C_INCOMPLETE}]·[/{C_INCOMPLETE}]", w)
        summary_blocks.append(warn_grid)
    elif not s.info_notes:
        summary_blocks.append(Text.from_markup(f"  [{C_CLEAN}]未发现明显送中、受限或人机验证异常。[/{C_CLEAN}]"))

    if report.state_diff.enabled:
        if report.state_diff.first_run:
            summary_blocks.append(Text.from_markup(f"\n[{C_MUTED}]历史对比：已记录本次检测快照。[/{C_MUTED}]"))
        elif report.state_diff.changes:
            summary_blocks.append(Text.from_markup("\n[bold]较上次快照变动：[/bold]"))
            diff_grid = Table.grid(padding=(0, 1))
            diff_grid.add_column(width=2, no_wrap=True)
            diff_grid.add_column(overflow="fold")
            for c in report.state_diff.changes:
                old_v = "—" if c.old in (None, "") else str(c.old)
                new_v = "—" if c.new in (None, "") else str(c.new)
                diff_grid.add_row(f"[{C_MUTED}]·[/{C_MUTED}]", f"{c.field}: {old_v} → {new_v}")
            summary_blocks.append(diff_grid)
        else:
            summary_blocks.append(Text.from_markup(f"\n[{C_MUTED}]历史对比：与上次检测状态完全一致，无归属漂移。[/{C_MUTED}]"))

    con.print(
        Panel(
            Group(*summary_blocks),
            title="综合体检结论",
            title_align="left",
            box=PANEL_BOX,
            border_style=C_INCOMPLETE if s.warnings else C_CLEAN,
            padding=(1, 2),
        )
    )


def _cmd_web(args: argparse.Namespace) -> int:
    import uvicorn

    from ..server.app import create_app

    port = _pick_listen_port(args.port)
    token = secrets.token_urlsafe(32)
    app = create_app(bootstrap_token=token)
    launch_url = f"http://127.0.0.1:{port}/?token={token}"

    console.print(
        Panel(
            f"[{C_CLEAN}]●[/{C_CLEAN}] 本地安全服务已就绪（仅监听 127.0.0.1 · 已启用 Host/Origin/Cookie 防护）\n"
            f"[{C_MUTED}]提示：按 Ctrl+C 优雅停止服务。[/{C_MUTED}]",
            title="google-ip-check · 瑞士编辑风网页控制台",
            title_align="left",
            box=PANEL_BOX,
            border_style=C_CLEAN,
            padding=(0, 2),
        )
    )
    console.print(f"访问链接：[bold {C_ACCENT}]{launch_url}[/bold {C_ACCENT}]", soft_wrap=True)

    if not args.no_browser:
        def _open() -> None:
            time.sleep(0.8)
            webbrowser.open(launch_url)

        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0


def _cmd_tui(args: argparse.Namespace) -> int:
    from .tui import run_tui_app

    return run_tui_app(theme=args.theme, masked=args.masked)


def _cmd_batch(args: argparse.Namespace) -> int:
    store = HistoryStore()
    quiet = args.as_json
    if quiet:
        report = asyncio.run(
            run_batch_scan(
                profile_path=args.profile,
                mihomo_bin=args.mihomo_bin,
                data_dir=args.data_dir,
                workers=args.workers,
                timeout=args.timeout,
                include_regex=args.include,
                exclude_regex=args.exclude,
                ip_version=args.ip_version,
            )
        )
        store.save_batch(report)
        if not args.no_export:
            save_batch_exports(report, Path(args.output_dir) if args.output_dir else None)
        print(report.model_dump_json(indent=2))
        return 0

    # Rich Live 双层瑞士风实时扫描看板
    progress = Progress(
        SpinnerColumn(style=C_ACCENT),
        TextColumn("[bold]{task.description}[/bold]"),
        BarColumn(complete_style=C_CLEAN, finished_style=C_CLEAN, pulse_style=C_ACCENT),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        expand=True,
    )
    task_id = progress.add_task("启动隔离 Mihomo 沙盒...", total=1)
    live_counts = {"CLEAN": 0, "PARTIAL_CN": 0, "RESTRICTED": 0, "INCOMPLETE": 0, "SPLIT": 0, "ERROR": 0}
    recent_rows: deque[tuple[str, str, str, str]] = deque(maxlen=6)
    meta = {"profile": "正在识别订阅...", "workers": args.workers}

    def _build_live_view() -> Panel:
        stats_line = Text.from_markup(
            f"[{C_MUTED}]订阅[/{C_MUTED}] [bold]{meta['profile']}[/bold] ({meta['workers']}路)   │   "
            f"[{C_CLEAN}]● 纯净 {live_counts['CLEAN']}[/{C_CLEAN}]   "
            f"[{C_CN}]● 送中 {live_counts['PARTIAL_CN']}[/{C_CN}]   "
            f"[{C_RESTRICTED}]● 受限 {live_counts['RESTRICTED']}[/{C_RESTRICTED}]   "
            f"[{C_INCOMPLETE}]● 超时 {live_counts['INCOMPLETE'] + live_counts['SPLIT']}[/{C_INCOMPLETE}]   "
            f"[{C_ERROR}]● 不可用 {live_counts['ERROR']}[/{C_ERROR}]"
        )
        feed = Table(box=None, show_header=False, expand=True, pad_edge=False)
        feed.add_column("v", no_wrap=True, width=10)
        feed.add_column("n", no_wrap=True, overflow="ellipsis", max_width=28)
        feed.add_column("d", justify="right", no_wrap=True, width=8)
        feed.add_column("g", no_wrap=True)
        for v_txt, n_txt, d_txt, g_txt in recent_rows:
            feed.add_row(v_txt, n_txt, d_txt, g_txt)
        return Panel(
            Group(stats_line, Text(""), progress, Text(""), feed),
            title="实时并发扫描看板（隔离多端口沙盒）",
            title_align="left",
            box=PANEL_BOX,
            border_style=C_BORDER,
            padding=(1, 2),
        )

    with Live(_build_live_view(), console=console, refresh_per_second=10, transient=True) as live:
        async def _on_event(ev: ScanEvent) -> None:
            if ev.event == "started":
                total = int(ev.data.get("total_nodes") or 1)
                meta["profile"] = str(ev.data.get("profile_name") or "订阅")
                meta["workers"] = int(ev.data.get("workers") or args.workers)
                progress.update(task_id, total=max(1, total), description="并发探测中")
            elif ev.event == "node_done":
                raw_nd = ev.data.get("node") or {}
                nd = NodeResult.model_validate(raw_nd)
                live_counts[nd.verdict] = live_counts.get(nd.verdict, 0) + 1
                recent_rows.append(
                    (
                        format_verdict_badge(nd.verdict, compact=True),
                        nd.node,
                        format_delay(nd.delay_ms),
                        format_compact_google_line(nd),
                    )
                )
                progress.update(task_id, completed=int(ev.data.get("done", 0)), description=f"最近完成: {nd.node[:22]}")
            live.update(_build_live_view())

        report = asyncio.run(
            run_batch_scan(
                profile_path=args.profile,
                mihomo_bin=args.mihomo_bin,
                data_dir=args.data_dir,
                workers=args.workers,
                timeout=args.timeout,
                include_regex=args.include,
                exclude_regex=args.exclude,
                ip_version=args.ip_version,
                on_event=_on_event,
            )
        )

    store.save_batch(report)
    saved = None
    if not args.no_export:
        saved = save_batch_exports(report, Path(args.output_dir) if args.output_dir else None)
    render_batch_rich(report, saved_paths=saved)
    return 0


def _cmd_probe(args: argparse.Namespace) -> int:
    store = HistoryStore()
    safe_proxy = redact_proxy_credentials(args.proxy)
    report = asyncio.run(
        run_single_deep_probe(
            proxy=args.proxy,
            target_label=f"代理: {safe_proxy}" if safe_proxy else "当前出口",
            timeout=args.timeout,
            appengine_url=args.appengine_url,
            maps_key=args.maps_key,
            track_state=not args.as_json and not args.no_state,
        )
    )
    store.save_single(report)
    if args.as_json:
        payload = {
            "method3_no_key_probe": {
                **report.results,
                "summary": report.summary.model_dump(),
                "state_diff": report.state_diff.model_dump(),
            },
        }
        if report.method1_appengine is not None:
            payload["method1_appengine"] = report.method1_appengine
        if report.method2_maps_geolocation is not None:
            payload["method2_maps_geolocation"] = report.method2_maps_geolocation
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        render_single_rich(report)
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    store = HistoryStore()
    batches = store.list_batches(limit=20)
    base_id = args.base
    target_id = args.target
    if not base_id or not target_id:
        if len(batches) < 2:
            console.print(f"[{C_INCOMPLETE}]历史批次不足 2 条，无法对比。[/{C_INCOMPLETE}]")
            return 1
        target_id = target_id or batches[0].run_id
        base_id = base_id or batches[1].run_id
    base_rep = store.get_batch(base_id)
    target_rep = store.get_batch(target_id)
    if not base_rep or not target_rep:
        console.print(f"[{C_CN}]未找到指定的批次记录。[/{C_CN}]")
        return 1
    diff = diff_batch_reports(base_rep, target_rep)
    if args.as_json:
        print(diff.model_dump_json(indent=2))
        return 0
    console.print(
        Panel(
            f"基线批次：[bold]{diff.base_run_id}[/bold]  [{C_MUTED}]({diff.base_at})[/{C_MUTED}]\n"
            f"目标批次：[bold]{diff.target_run_id}[/bold]  [{C_MUTED}]({diff.target_at})[/{C_MUTED}]",
            title="跨批次漂移对比",
            title_align="left",
            box=PANEL_BOX,
            border_style=C_BORDER,
            padding=(1, 2),
        )
    )
    any_rows = False
    for label, color, rows in (
        ("高危回归：新送中(CN)", C_CN, diff.regressed_to_cn),
        ("恢复全线真纯净", C_CLEAN, diff.became_clean),
        ("其他评级变动", C_INCOMPLETE, diff.restricted_changes),
        ("核心地区变化", C_SPLIT, diff.region_changed),
        ("延迟显著波动", C_ACCENT, diff.delay_changes),
        ("新增节点", C_ACCENT, diff.added),
        ("下线/过滤节点", C_MUTED, diff.removed),
    ):
        if not rows:
            continue
        any_rows = True
        t = Table(
            title=f"{label} ({len(rows)})",
            title_justify="left",
            title_style=f"bold {color}",
            box=TABLE_BOX,
            border_style=C_BORDER,
            header_style=f"bold {C_MUTED}",
            expand=True,
            pad_edge=False,
        )
        t.add_column("节点名称", no_wrap=True)
        t.add_column("变动说明")
        for r in rows:
            t.add_row(r.node, f"[{color}]{r.detail}[/{color}]")
        console.print(t)
    if not any_rows:
        console.print(Panel(f"[{C_CLEAN}]两个批次之间所有节点评级与核心归属完全一致，无明显漂移。[/{C_CLEAN}]", box=PANEL_BOX, border_style=C_CLEAN))
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    store = HistoryStore()
    report = store.get_latest_batch() if args.run_id == "latest" else store.get_batch(args.run_id)
    if not report:
        console.print(f"[{C_CN}]未找到批次: {args.run_id}[/{C_CN}]")
        return 1
    settings = store.get_settings()
    if args.format == "html":
        text = render_html_report(report, masked=args.masked, mask_keywords=settings.mask_keywords)
    elif args.format == "md":
        text = render_markdown_report(report, masked=args.masked, mask_keywords=settings.mask_keywords)
    else:
        obj = DeterministicMasker(settings.mask_keywords).mask_batch_report(report) if args.masked else report
        text = obj.model_dump_json(indent=2)
    out_dir = Path(args.output_dir) if args.output_dir else Path("reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_masked" if args.masked else ""
    out_file = out_dir / f"{report.run_id}{suffix}.{args.format}"
    out_file.write_text(text, encoding="utf-8")
    console.print(f"[{C_CLEAN}]已导出至：[/{C_CLEAN}] {out_file.resolve()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gip", description="google-ip-check 谷歌出口与 Clash 全节点检测控制台")
    sub = parser.add_subparsers(dest="command")

    p_web = sub.add_parser("web", help="启动本地安全 Web 控制台")
    p_web.add_argument("--port", type=int, default=18765, help="监听端口（冲突自动切换，默认 18765）")
    p_web.add_argument("--no-browser", action="store_true", help="仅打印链接，不自动打开浏览器")

    p_tui = sub.add_parser("tui", help="启动全屏键盘交互式终端驾驶舱（Textual）")
    p_tui.add_argument(
        "--theme",
        choices=["obsidian", "tokyo-night", "catppuccin", "dark", "light"],
        default="obsidian",
        help="初始主题（默认极简纯炭 obsidian，运行中按 t 切换 3 套精选暗色质感）",
    )
    p_tui.add_argument("--masked", action="store_true", help="启动时即开启隐私脱敏模式")

    p_batch = sub.add_parser("batch", help="并发批量检测 Clash 全部节点")
    p_batch.add_argument("--profile", default=None)
    p_batch.add_argument("--mihomo-bin", default=None)
    p_batch.add_argument("--data-dir", default=None)
    p_batch.add_argument("--workers", type=int, default=8)
    p_batch.add_argument("--timeout", type=int, default=9)
    p_batch.add_argument("--include", default="")
    p_batch.add_argument("--exclude", default="")
    p_batch.add_argument("--ip-version", choices=["ipv4", "dual", "ipv6", "ipv4-prefer", "ipv6-prefer"], default="ipv4")
    p_batch.add_argument("--no-export", action="store_true")
    p_batch.add_argument("--output-dir", default=None)
    p_batch.add_argument("--json", action="store_true", dest="as_json")

    p_probe = sub.add_parser("probe", help="运行单出口深度体检（方案 3 + 可选 1/2）")
    p_probe.add_argument("--proxy", default=os.environ.get("CHECK_PROXY", "").strip() or None)
    p_probe.add_argument("--appengine-url", default=os.environ.get("APPENGINE_CHECK_URL", "").strip() or None)
    p_probe.add_argument("--maps-key", default=os.environ.get("GOOGLE_MAPS_API_KEY", "").strip() or None)
    p_probe.add_argument("--timeout", type=int, default=25)
    p_probe.add_argument("--no-state", action="store_true")
    p_probe.add_argument("--json", action="store_true", dest="as_json")

    p_diff = sub.add_parser("diff", help="对比两次历史批量体检结果")
    p_diff.add_argument("base", nargs="?", default=None)
    p_diff.add_argument("target", nargs="?", default=None)
    p_diff.add_argument("--json", action="store_true", dest="as_json")

    p_exp = sub.add_parser("export", help="从历史记录导出 HTML / Markdown / JSON 报告")
    p_exp.add_argument("run_id", help="批次 ID 或 latest")
    p_exp.add_argument("--format", choices=["html", "md", "json"], default="html")
    p_exp.add_argument("--masked", action="store_true", help="导出脱敏分享版")
    p_exp.add_argument("--output-dir", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or "probe"
    if args.command is None:
        args = parser.parse_args(["probe"])
    try:
        if cmd == "web":
            return _cmd_web(args)
        if cmd == "tui":
            return _cmd_tui(args)
        if cmd == "batch":
            return _cmd_batch(args)
        if cmd == "probe":
            return _cmd_probe(args)
        if cmd == "diff":
            return _cmd_diff(args)
        if cmd == "export":
            return _cmd_export(args)
    except KeyboardInterrupt:
        console.print(f"\n[{C_INCOMPLETE}]已中断。[/{C_INCOMPLETE}]")
        return 130
    except Exception as exc:
        print(f"执行失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
