"""gip 命令行主程序：web / batch / probe / diff / export（Rich + JSON 双模）。"""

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
from pathlib import Path

from rich.console import Console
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

from ..engine.diff import diff_batch_reports
from ..engine.runner import run_batch_scan, run_single_deep_probe
from ..models import BatchReport, ScanEvent, SingleProbeReport
from ..privacy import DeterministicMasker
from ..storage.database import HistoryStore
from ..storage.exporters import render_html_report, render_markdown_report, save_batch_exports

console = Console()

VERDICT_STYLE = {
    "CLEAN": "bold green",
    "INCOMPLETE": "bold yellow",
    "SPLIT": "bold magenta",
    "PARTIAL_CN": "bold red",
    "RESTRICTED": "bold dark_orange",
    "ERROR": "dim",
}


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


def render_batch_rich(report: BatchReport, saved_paths: dict[str, str] | None = None) -> None:
    c = report.counts
    header = (
        f"订阅: [bold]{report.profile_name}[/bold]  |  "
        f"总计: [bold]{report.total_tested}[/bold]  |  耗时: [bold]{report.elapsed_seconds}s[/bold]\n"
        f"[green]全线真纯净: {c.CLEAN}[/green]  ·  "
        f"[red]已送中(CN): {c.PARTIAL_CN}[/red]  ·  "
        f"[dark_orange]地区/AI受限: {c.RESTRICTED}[/dark_orange]  ·  "
        f"[magenta]超时/分裂: {c.INCOMPLETE_OR_SPLIT}[/magenta]  ·  "
        f"[dim]不可用: {c.ERROR}[/dim]"
    )
    console.print(Panel(header, title="Clash 全节点谷歌 & OpenAI 纯净度体检汇总", border_style="cyan"))

    table = Table(show_header=True, header_style="bold cyan", expand=True)
    table.add_column("评级", no_wrap=True)
    table.add_column("节点名称", overflow="fold")
    table.add_column("延迟", justify="right", no_wrap=True)
    table.add_column("CF", justify="center", no_wrap=True)
    table.add_column("登录", justify="center", no_wrap=True)
    table.add_column("条款", justify="center", no_wrap=True)
    table.add_column("商店", justify="center", no_wrap=True)
    table.add_column("Gemini", justify="center", no_wrap=True)
    table.add_column("影音", justify="center", no_wrap=True)
    table.add_column("首页", justify="center", no_wrap=True)
    table.add_column("OAI", justify="center", no_wrap=True)
    table.add_column("诊断说明", overflow="fold")

    for x in report.nodes:
        style = VERDICT_STYLE.get(x.verdict, "")
        delay = f"{x.delay_ms}ms" if x.delay_ms is not None else "超时"
        oai = "[green]OK[/green]" if x.openai_available else ("[red]NO[/red]" if x.openai_available is False else "-")
        diag = "；".join(x.reasons + x.info_notes)
        table.add_row(
            f"[{style}]{x.verdict_label}[/{style}]",
            x.node,
            delay,
            x.cf_loc or "-",
            x.accounts or "-",
            x.policies or "-",
            x.play or "-",
            x.gemini or "-",
            x.youtube or "-",
            x.home or "-",
            oai,
            diag,
        )
    console.print(table)

    if report.shared_google_exit_clusters:
        cl_table = Table(title="共享谷歌出口聚合检测（机场后端共享落地）", show_header=True, header_style="bold yellow")
        cl_table.add_column("簇ID", no_wrap=True)
        cl_table.add_column("共享出口 IP", no_wrap=True)
        cl_table.add_column("节点数", justify="right", no_wrap=True)
        cl_table.add_column("评级分布")
        cl_table.add_column("示例节点")
        for cl in report.shared_google_exit_clusters:
            sample = "、".join(cl.nodes[:5])
            if cl.count > 5:
                sample += f" 等 {cl.count} 个"
            verdict_str = " / ".join(f"{k}:{v}" for k, v in cl.verdicts.items())
            cl_table.add_row(cl.cluster_id, cl.google_seen_ip, str(cl.count), verdict_str, sample)
        console.print(cl_table)

    if report.verified_whitelist_regex:
        console.print(
            Panel(
                report.verified_whitelist_regex,
                title=f"可直接复用的白名单正则（共 {len(report.clean_node_names)} 个纯净节点）",
                border_style="green",
            )
        )

    if saved_paths:
        paths_text = "\n".join(f"{k.upper():4s}: {v}" for k, v in saved_paths.items())
        console.print(Panel(paths_text, title="已自动导出报告文件", border_style="dim"))


def _geo_line(info: dict) -> str:
    loc_parts: list[str] = []
    for val in (info.get("country"), info.get("region"), info.get("city")):
        if val and val not in loc_parts:
            loc_parts.append(str(val))
    loc = " / ".join(loc_parts) if loc_parts else "未知地区"
    cc = f" ({info['country_code']})" if info.get("country_code") else ""
    org = info.get("asn") or info.get("isp")
    return f"{loc}{cc}" + (f" | {org}" if org else "")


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


def render_single_rich(report: SingleProbeReport) -> None:
    r = report.results
    ip_info = r.get("public_ip", {})
    seen_info = r.get("google_seen_ip", {})

    exit_lines = []
    if ip_info.get("ok"):
        exit_lines.append(f"常规参考出口: [bold]{ip_info['ip']}[/bold] [{_attr_tags(ip_info)}]\n归属/网络: {_geo_line(ip_info)}")
    else:
        exit_lines.append(f"常规参考出口: [red]获取失败 ({ip_info.get('error')})[/red]")
    if seen_info.get("ok"):
        same = ip_info.get("ok") and seen_info.get("ip") == ip_info.get("ip")
        exit_lines.append(
            f"谷歌所见出口: [bold]{seen_info['ip']}[/bold]"
            + ("（与常规参考一致）" if same else f" [{_attr_tags(seen_info)}]\n所见归属: {_geo_line(seen_info)}")
        )
    console.print(Panel("\n".join(exit_lines), title=f"单出口深度体检：{report.target_label}（{report.elapsed_seconds}s）", border_style="cyan"))

    g_table = Table(title="谷歌全系业务线与跨大厂基准", show_header=True, header_style="bold cyan", expand=True)
    g_table.add_column("项目", no_wrap=True)
    g_table.add_column("状态", no_wrap=True)
    g_table.add_column("判定详情")
    g_table.add_column("耗时", justify="right", no_wrap=True)

    def _row(label: str, item: dict, detail: str) -> None:
        ok_txt = "[green]OK[/green]" if item.get("ok") else "[red]FAIL[/red]"
        lat = f"{item['latency_ms']}ms" if item.get("latency_ms") is not None else "-"
        g_table.add_row(label, ok_txt, detail if item.get("ok") else str(item.get("error")), lat)

    acc = r.get("google_accounts", {})
    _row("谷歌登录系统", acc, str(acc.get("region_code")) + (" [red](高危:CN)[/red]" if acc.get("region_code") == "CN" else ""))
    pol = r.get("policies", {})
    _row("服务条款", pol, f"{pol.get('country_version')} ({pol.get('country_code') or '-'})")
    play = r.get("google_play", {})
    _row("谷歌应用商店", play, f"{play.get('region_name')} ({play.get('country_code') or '-'})")
    gem = r.get("google_gemini", {})
    _row("谷歌大模型", gem, f"{gem.get('country_code') or gem.get('region_code3')} | {'可用' if gem.get('available') else '[red]受限[/red]'}")
    yt = r.get("youtube_sw", {})
    yp = r.get("youtube_premium", {})
    prem = "支持" if yp.get("ok") and yp.get("premium_available") else ("不支持" if yp.get("ok") else "未知")
    _row("影音服务", yt, f"{yt.get('region_code')} | 会员: {prem}" + (" [red][google.cn][/red]" if yt.get("has_google_cn") else ""))
    cdn = r.get("googlevideo_cdn", {})
    _row("视频边缘机房", cdn, f"{cdn.get('node')} ({cdn.get('iata') or '-'} {cdn.get('location') or ''})")
    gh = r.get("google_home", {})
    gs = r.get("google_search", {})
    cap = "触发验证(/sorry)" if gs.get("ok") and gs.get("captcha") else ("正常" if gs.get("ok") else "未知")
    _row("搜索首页/风控", gh, f"{gh.get('footer_country') or '-'} | {cap}")
    gm = r.get("google_maps", {})
    _row("谷歌地图坐标", gm, f"{gm.get('lat')}, {gm.get('lng')}  {gm.get('maps_url')}")
    ap = r.get("apple_gcc", {})
    _row("苹果国家探针", ap, str(ap.get("country_code")))
    cf = r.get("cloudflare", {})
    _row("Cloudflare", cf, f"{cf.get('country_code')} | {cf.get('colo')} {cf.get('colo_location') or ''} | {cf.get('ip')}")
    ot = r.get("onetrust", {})
    _row("OneTrust", ot, f"{ot.get('country_code')} / {ot.get('state_name') or '-'}")
    oai = r.get("openai", {})
    _row("OpenAI 门禁", oai, f"{'可用' if oai.get('available') else '[red]受限[/red]'} (HTTP {oai.get('status')})")
    console.print(g_table)

    if report.method1_appengine:
        m1 = report.method1_appengine
        text = json.dumps(m1.get("data"), ensure_ascii=False, indent=2) if m1.get("ok") else f"失败: {m1.get('error')}"
        console.print(Panel(text, title="方案 1：App Engine 回显", border_style="blue"))
    if report.method2_maps_geolocation:
        m2 = report.method2_maps_geolocation
        text = f"lat={m2.get('lat')}, lng={m2.get('lng')}, accuracy={m2.get('accuracy_meters')}m\n{m2.get('maps_url')}" if m2.get("ok") else f"失败: {m2.get('error')}"
        console.print(Panel(text, title="方案 2：Maps Geolocation", border_style="blue"))

    s = report.summary
    warn_txt = "\n".join(f"- {w}" for w in s.warnings) if s.warnings else "未发现明显送中、受限或风控异常。"
    diff_txt = ""
    if report.state_diff.enabled:
        if report.state_diff.first_run:
            diff_txt = "\n\n历史对比：已记录本次快照。"
        elif report.state_diff.changes:
            diff_txt = "\n\n历史变动：\n" + "\n".join(f"  - {c.field}: {c.old} → {c.new}" for c in report.state_diff.changes)
        else:
            diff_txt = "\n\n历史对比：与上次完全一致。"
    console.print(Panel(f"一致性: {'一致 (' + s.unique_codes[0] + ')' if s.consistent and s.unique_codes else ', '.join(s.unique_codes)}\n{warn_txt}{diff_txt}", title="综合结论", border_style="yellow" if s.warnings else "green"))


def _cmd_web(args: argparse.Namespace) -> int:
    import uvicorn

    from ..server.app import create_app

    port = _pick_listen_port(args.port)
    token = secrets.token_urlsafe(32)
    app = create_app(bootstrap_token=token)
    launch_url = f"http://127.0.0.1:{port}/?token={token}"

    console.print(
        Panel(
            f"控制台已启动（仅限本机回环监听，已开启 Host/Origin/Cookie 防护）\n"
            f"打开链接: [bold cyan]{launch_url}[/bold cyan]\n"
            f"按 Ctrl+C 停止服务。",
            title="google-ip-check Web 控制台",
            border_style="green",
        )
    )

    if not args.no_browser:
        def _open() -> None:
            time.sleep(0.8)
            webbrowser.open(launch_url)

        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0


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

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task_id = progress.add_task("启动隔离 Mihomo 沙盒...", total=1)

        async def _on_event(ev: ScanEvent) -> None:
            if ev.event == "started":
                total = int(ev.data.get("total_nodes") or 1)
                progress.update(
                    task_id,
                    total=max(1, total),
                    description=f"扫描 {ev.data.get('profile_name')} ({ev.data.get('workers')}路并发)",
                )
            elif ev.event == "node_done":
                node_name = ev.data.get("node", {}).get("node", "")
                progress.update(task_id, completed=int(ev.data.get("done", 0)), description=f"已完成: {node_name[:28]}")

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
    report = asyncio.run(
        run_single_deep_probe(
            proxy=args.proxy,
            target_label=f"代理: {args.proxy}" if args.proxy else "当前出口",
            timeout=args.timeout,
            appengine_url=args.appengine_url,
            maps_key=args.maps_key,
            track_state=not args.as_json and not args.no_state,
        )
    )
    store.save_single(report)
    if args.as_json:
        # 兼容旧版 --json 结构
        payload = {
            "method3_no_key_probe": {**report.results, "summary": report.summary.model_dump(), "state_diff": report.state_diff.model_dump()},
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
            console.print("[yellow]历史批次不足 2 条，无法对比。[/yellow]")
            return 1
        target_id = target_id or batches[0].run_id
        base_id = base_id or batches[1].run_id
    base_rep = store.get_batch(base_id)
    target_rep = store.get_batch(target_id)
    if not base_rep or not target_rep:
        console.print("[red]未找到指定的批次记录。[/red]")
        return 1
    diff = diff_batch_reports(base_rep, target_rep)
    if args.as_json:
        print(diff.model_dump_json(indent=2))
        return 0
    console.print(Panel(f"基线: {diff.base_run_id} ({diff.base_at})\n目标: {diff.target_run_id} ({diff.target_at})", title="跨批次漂移对比", border_style="cyan"))
    for label, style, rows in (
        ("高危回归：新送中(CN)", "bold red", diff.regressed_to_cn),
        ("恢复全线真纯净", "bold green", diff.became_clean),
        ("其他评级变动", "yellow", diff.restricted_changes),
        ("核心地区变化", "magenta", diff.region_changed),
        ("延迟显著波动", "blue", diff.delay_changes),
        ("新增节点", "cyan", diff.added),
        ("下线/过滤节点", "dim", diff.removed),
    ):
        if not rows:
            continue
        t = Table(title=f"{label} ({len(rows)})", show_header=True)
        t.add_column("节点")
        t.add_column("说明")
        for r in rows:
            t.add_row(r.node, f"[{style}]{r.detail}[/{style}]")
        console.print(t)
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    store = HistoryStore()
    report = store.get_latest_batch() if args.run_id == "latest" else store.get_batch(args.run_id)
    if not report:
        console.print(f"[red]未找到批次: {args.run_id}[/red]")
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
    console.print(f"[green]已导出至:[/green] {out_file.resolve()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gip", description="google-ip-check 谷歌出口与 Clash 全节点检测控制台")
    sub = parser.add_subparsers(dest="command")

    p_web = sub.add_parser("web", help="启动本地安全 Web 控制台")
    p_web.add_argument("--port", type=int, default=18765, help="监听端口（冲突自动切换，默认 18765）")
    p_web.add_argument("--no-browser", action="store_true", help="仅打印链接，不自动打开浏览器")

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
        if cmd == "batch":
            return _cmd_batch(args)
        if cmd == "probe":
            return _cmd_probe(args)
        if cmd == "diff":
            return _cmd_diff(args)
        if cmd == "export":
            return _cmd_export(args)
    except KeyboardInterrupt:
        console.print("\n[yellow]已中断。[/yellow]")
        return 130
    except Exception as exc:
        print(f"执行失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
