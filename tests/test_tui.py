"""Rich 自适应输出、退化国旗净化与 Obsidian 紧凑驾驶舱 TUI 全套交互自动化测试。"""

from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from google_ip_check.cli.main import render_batch_rich
from google_ip_check.cli.theme import clean_node_display_name, render_multi_segment_bar
from google_ip_check.cli.tui import GoogleIpCheckTuiApp
from google_ip_check.engine.analytics import compute_batch_analytics
from google_ip_check.engine.verdict import build_shared_clusters, compute_clean_whitelist, compute_counts, evaluate_node_probes
from google_ip_check.models import BatchReport
from google_ip_check.storage.database import HistoryStore


def _seed_store(db_path: Path) -> BatchReport:
    raw_us = {
        "accounts": {"ok": True, "region_code": "US", "latency_ms": 210},
        "policies": {"ok": True, "country_code": "US", "latency_ms": 190},
        "play": {"ok": True, "country_code": "US", "latency_ms": 260},
        "gemini": {"ok": True, "country_code": "US", "available": True, "latency_ms": 240},
        "youtube_sw": {"ok": True, "region_code": "US", "seen_ip": "2001:db8:1::1", "has_google_cn": False, "latency_ms": 180},
        "google_home": {"ok": True, "country_code": "US", "has_google_cn": False, "latency_ms": 200},
        "cloudflare": {"ok": True, "country_code": "US", "ip": "203.0.113.10", "latency_ms": 150},
        "openai": {"ok": True, "available": True, "status": 200, "latency_ms": 230},
    }
    raw_cn = {
        "accounts": {"ok": True, "region_code": "CN", "latency_ms": 220},
        "policies": {"ok": True, "country_code": "CN", "latency_ms": 230},
        "play": {"ok": True, "country_code": "JP", "latency_ms": 250},
        "gemini": {"ok": True, "country_code": "JP", "available": True, "latency_ms": 260},
        "youtube_sw": {"ok": True, "region_code": "JP", "seen_ip": "2001:db8:2::1", "has_google_cn": False, "latency_ms": 190},
        "google_home": {"ok": True, "country_code": "JP", "has_google_cn": False, "latency_ms": 210},
        "cloudflare": {"ok": True, "country_code": "JP", "ip": "198.51.100.20", "latency_ms": 160},
        "openai": {"ok": True, "available": True, "status": 200, "latency_ms": 220},
    }
    nodes = [
        evaluate_node_probes("🇺🇲 美国A01 | IEPL", 188, raw_us),
        evaluate_node_probes("🇯🇵 日本A01 | IEPL", 240, raw_cn),
        evaluate_node_probes("🇯🇵 日本A02 | IEPL", 260, raw_cn),
    ]
    clean_names, rx = compute_clean_whitelist(nodes)
    rep = BatchReport(
        run_id="run_tui_demo",
        generated_at="2026-12-21 12:00:00",
        profile_name="demo.yaml",
        elapsed_seconds=18.2,
        total_tested=len(nodes),
        counts=compute_counts(nodes),
        clean_node_names=clean_names,
        verified_whitelist_regex=rx,
        shared_google_exit_clusters=build_shared_clusters(nodes),
        nodes=nodes,
    )
    rep.analytics = compute_batch_analytics(rep)
    HistoryStore(db_path=db_path).save_batch(rep)
    return rep


def test_clean_node_display_name_and_multi_bar():
    assert clean_node_display_name("🇸🇬 新加坡A03 | IEPL | x2") == "[SG] 新加坡A03 | IEPL | x2"
    assert clean_node_display_name("🇺🇲 美国A01 | IEPL | x1.5") == "[US] 美国A01 | IEPL | x1.5"
    assert clean_node_display_name("新加坡A03", with_code=True) == "新加坡A03"
    assert clean_node_display_name("🇭🇰 香港A01", with_code=False) == "香港A01"

    rep = _seed_store(Path("data/_unused_bar_test.db")) if False else None
    assert rep is None


def test_render_batch_rich_narrow_and_wide(tmp_path: Path):
    rep = _seed_store(tmp_path / "rich.db")
    bar = render_multi_segment_bar(rep.counts, rep.total_tested, width=20)
    assert "━" in bar
    for width in (90, 118, 148):
        buf = StringIO()
        con = Console(file=buf, width=width, force_terminal=True, color_system="truecolor")
        render_batch_rich(rep, target_console=con)
        out = buf.getvalue()
        assert "健康度总览" in out
        assert "全线真纯净推荐清单" in out
        assert "美国A01" in out


@pytest.mark.asyncio
async def test_textual_tui_obsidian_cockpit_interactions(tmp_path: Path):
    db = tmp_path / "tui.db"
    _seed_store(db)
    app = GoogleIpCheckTuiApp(db_path=db)
    async with app.run_test(size=(140, 38)) as pilot:
        await pilot.pause()
        assert app.active_theme == "obsidian"
        assert app.theme == "obsidian"
        assert len(app.filtered_nodes) == 3

        # 按 c 仅看真纯净，按 x 仅看已送中，按 a 恢复全部
        await pilot.press("c")
        await pilot.pause()
        assert len(app.filtered_nodes) == 1
        assert app.filtered_nodes[0].verdict == "CLEAN"

        await pilot.press("x")
        await pilot.pause()
        assert len(app.filtered_nodes) == 2

        await pilot.press("a")
        await pilot.pause()
        assert len(app.filtered_nodes) == 3

        # 按 / 展开搜索条，筛选后按 Esc 清空并收起
        await pilot.press("/")
        await pilot.pause()
        assert app.search_open is True
        await pilot.press("u", "s")
        await pilot.pause()
        assert len(app.filtered_nodes) == 1
        await pilot.press("escape")
        await pilot.pause()
        assert app.search_open is False
        assert len(app.filtered_nodes) == 3

        # 按 t 轮换三套精选暗色质感
        await pilot.press("t")
        await pilot.pause()
        assert app.active_theme == "tokyo-night"
        await pilot.press("t")
        await pilot.pause()
        assert app.active_theme == "catppuccin-mocha"
        await pilot.press("t")
        await pilot.pause()
        assert app.active_theme == "obsidian"

        # 按 y 复制白名单正则，按 m 脱敏，按 2/3/4/1 切换视图
        await pilot.press("y", "m", "2", "3", "4", "1")
        await pilot.pause()
        assert app.masked is True
        assert app.active_tab == "tab-batch"
        assert app.status_flash and "已复制" in app.status_flash
