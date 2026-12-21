"""聚合统计模块与 /api/history/trends 趋势接口测试。"""

from pathlib import Path

from fastapi.testclient import TestClient

from google_ip_check.engine.analytics import build_history_trends, compute_batch_analytics
from google_ip_check.engine.verdict import build_shared_clusters, compute_clean_whitelist, compute_counts, evaluate_node_probes
from google_ip_check.models import BatchReport
from google_ip_check.server.app import create_app


def _make_report(run_id: str, ts: str, delays: tuple[int, int]) -> BatchReport:
    raw_us = {
        "accounts": {"ok": True, "region_code": "US"},
        "policies": {"ok": True, "country_code": "US"},
        "play": {"ok": True, "country_code": "US"},
        "gemini": {"ok": True, "country_code": "US", "available": True},
        "youtube_sw": {"ok": True, "region_code": "US", "seen_ip": "2001:db8:1::1", "has_google_cn": False},
        "google_home": {"ok": True, "country_code": "US", "has_google_cn": False},
        "cloudflare": {"ok": True, "country_code": "US", "ip": "203.0.113.10"},
        "openai": {"ok": True, "available": True, "status": 200},
    }
    raw_cn = {
        "accounts": {"ok": True, "region_code": "CN"},
        "policies": {"ok": True, "country_code": "CN"},
        "play": {"ok": True, "country_code": "JP"},
        "gemini": {"ok": True, "country_code": "JP", "available": True},
        "youtube_sw": {"ok": True, "region_code": "JP", "seen_ip": "2001:db8:2::1", "has_google_cn": False},
        "google_home": {"ok": True, "country_code": "JP", "has_google_cn": False},
        "cloudflare": {"ok": True, "country_code": "JP", "ip": "198.51.100.20"},
        "openai": {"ok": True, "available": True, "status": 200},
    }
    n1 = evaluate_node_probes("美国A01", delays[0], raw_us)
    n2 = evaluate_node_probes("日本A01", delays[1], raw_cn)
    nodes = [n1, n2]
    clean_names, rx = compute_clean_whitelist(nodes)
    rep = BatchReport(
        run_id=run_id,
        generated_at=ts,
        profile_name="demo.yaml",
        elapsed_seconds=12.5,
        total_tested=2,
        counts=compute_counts(nodes),
        clean_node_names=clean_names,
        verified_whitelist_regex=rx,
        shared_google_exit_clusters=build_shared_clusters(nodes),
        nodes=nodes,
    )
    rep.analytics = compute_batch_analytics(rep)
    return rep


def test_compute_batch_analytics_and_trends(tmp_path: Path):
    r1 = _make_report("run_1", "2026-12-20 10:00:00", (120, 300))
    r2 = _make_report("run_2", "2026-12-21 10:00:00", (150, 420))
    assert r1.analytics is not None
    assert r1.analytics.clean_rate == 50.0
    assert r1.analytics.cn_rate == 50.0
    assert r1.analytics.latency.min_ms == 120
    assert r1.analytics.latency.median_ms == 210
    assert len(r1.analytics.top_regions) == 2

    trends = build_history_trends([r2, r1])
    assert [t.run_id for t in trends] == ["run_1", "run_2"]
    assert trends[0].clean_rate == 50.0

    app = create_app(db_path=tmp_path / "t.db", allowed_hosts={"testserver"}, bootstrap_token="tok_t")
    app.state.store.save_batch(r1)
    app.state.store.save_batch(r2)
    client = TestClient(app)
    client.get("/?token=tok_t", follow_redirects=False)

    res = client.get("/api/history/trends?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 2
    assert data[0]["run_id"] == "run_1"
    assert data[1]["median_delay_ms"] == 285


def test_static_js_mime_type_override(tmp_path: Path):
    """确保 Windows 注册表异常环境下静态 ES 模块脚本仍返回 application/javascript。"""
    import google_ip_check.server.app as app_mod

    static_root = app_mod._resolve_static_dir()
    if static_root is None:
        return
    js_files = list((static_root / "assets").glob("*.js"))
    if not js_files:
        return
    app = create_app(db_path=tmp_path / "m.db", allowed_hosts={"testserver"})
    client = TestClient(app)
    resp = client.get(f"/assets/{js_files[0].name}")
    assert resp.status_code == 200
    assert "javascript" in resp.headers.get("content-type", "").lower()
