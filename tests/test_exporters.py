"""多格式导出安全单测（验证 HTML 转义防 XSS 与脱敏输出）。"""

from google_ip_check.engine.verdict import (
    build_shared_clusters,
    compute_clean_whitelist,
    compute_counts,
    evaluate_node_probes,
)
from google_ip_check.models import BatchReport
from google_ip_check.storage.exporters import render_html_report, render_markdown_report


def test_html_and_markdown_export_escapes_xss_and_includes_play_and_clusters():
    evil_name = '<script>alert("xss")</script> 美国 | 01'
    raw = {
        "accounts": {"ok": True, "region_code": "US"},
        "policies": {"ok": True, "country_code": "US"},
        "play": {"ok": True, "country_code": "JP"},
        "gemini": {"ok": True, "country_code": "US", "available": True},
        "youtube_sw": {"ok": True, "region_code": "US", "seen_ip": "198.51.100.5", "has_google_cn": False},
        "google_home": {"ok": True, "country_code": "US", "has_google_cn": False},
        "cloudflare": {"ok": True, "country_code": "US", "ip": "198.51.100.5"},
        "openai": {"ok": True, "available": True, "status": 200},
    }
    n1 = evaluate_node_probes(evil_name, 95, raw)
    n2 = evaluate_node_probes("美国-02", 105, raw)
    nodes = [n1, n2]
    clean_names, rx = compute_clean_whitelist(nodes)
    report = BatchReport(
        run_id="r_xss",
        generated_at="2026-12-19 20:00:00",
        profile_name="sub.yaml",
        total_tested=2,
        counts=compute_counts(nodes),
        clean_node_names=clean_names,
        verified_whitelist_regex=rx,
        shared_google_exit_clusters=build_shared_clusters(nodes),
        nodes=nodes,
    )

    html_out = render_html_report(report)
    assert '<script>alert("xss")</script>' not in html_out
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_out
    assert "Content-Security-Policy" in html_out
    assert "共享谷歌出口聚合检测" in html_out
    assert "JP" in html_out

    masked_html = render_html_report(report, masked=True)
    assert "198.51.100.5" not in masked_html

    md_out = render_markdown_report(report)
    assert "商店" in md_out
    assert "共享谷歌出口聚合检测" in md_out
    assert "CL-01" in md_out
