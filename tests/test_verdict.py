"""统一评级规则、共享出口聚类与 IPv6 多出口轮换单测。"""

from google_ip_check.engine.verdict import (
    build_shared_clusters,
    build_single_summary,
    evaluate_node_probes,
)


def _base_raw(**overrides):
    data = {
        "accounts": {"ok": True, "region_code": "US", "latency_ms": 120},
        "policies": {"ok": True, "country_code": "US", "latency_ms": 150},
        "play": {"ok": True, "country_code": "US", "latency_ms": 160},
        "gemini": {"ok": True, "country_code": "US", "available": True, "latency_ms": 180},
        "youtube_sw": {"ok": True, "region_code": "US", "seen_ip": "203.0.113.1", "has_google_cn": False, "latency_ms": 90},
        "google_home": {"ok": True, "country_code": "US", "has_google_cn": False, "latency_ms": 100},
        "cloudflare": {"ok": True, "country_code": "US", "ip": "203.0.113.1", "latency_ms": 80},
        "openai": {"ok": True, "available": True, "status": 200, "latency_ms": 110},
    }
    data.update(overrides)
    return data


def test_clean_with_non_blocking_play_diff():
    res = evaluate_node_probes("US-01", 100, _base_raw(play={"ok": True, "country_code": "SG"}))
    assert res.verdict == "CLEAN"
    assert any("商店参考地区=SG" in note for note in res.info_notes)
    assert res.probes["accounts"].latency_ms == 120


def test_play_or_home_cn_triggers_partial_cn():
    res_play = evaluate_node_probes("US-02", 120, _base_raw(play={"ok": True, "country_code": "CN"}))
    assert res_play.verdict == "PARTIAL_CN"
    assert "应用商店=CN" in res_play.reasons

    res_home = evaluate_node_probes("US-03", 120, _base_raw(google_home={"ok": True, "country_code": "CN", "has_google_cn": False}))
    assert res_home.verdict == "PARTIAL_CN"
    assert "搜索首页=CN" in res_home.reasons


def test_home_restricted_triggers_restricted():
    res = evaluate_node_probes("US-04", 120, _base_raw(google_home={"ok": True, "country_code": "HK", "has_google_cn": False}))
    assert res.verdict == "RESTRICTED"
    assert "搜索首页=HK" in res.reasons


def test_split_and_incomplete_and_error():
    split = evaluate_node_probes("MIX-01", 100, _base_raw(policies={"ok": True, "country_code": "JP"}))
    assert split.verdict == "SPLIT"

    inc = evaluate_node_probes("INC-01", 100, _base_raw(gemini={"ok": False, "error": "timeout"}))
    assert inc.verdict == "INCOMPLETE"

    err = evaluate_node_probes(
        "ERR-01",
        None,
        {k: {"ok": False, "error": "fail"} for k in ("accounts", "policies", "play", "gemini", "youtube_sw", "google_home", "cloudflare", "openai")},
    )
    assert err.verdict == "ERROR"


def test_shared_clusters_aggregation():
    n1 = evaluate_node_probes("US-A", 80, _base_raw())
    n2 = evaluate_node_probes("US-B", 90, _base_raw(accounts={"ok": True, "region_code": "CN"}))
    n3 = evaluate_node_probes("JP-C", 60, _base_raw(youtube_sw={"ok": True, "region_code": "JP", "seen_ip": "198.51.100.9"}))
    clusters = build_shared_clusters([n1, n2, n3])
    assert len(clusters) == 1
    assert clusters[0].google_seen_ip == "203.0.113.1"
    assert clusters[0].count == 2
    assert clusters[0].verdicts == {"CLEAN": 1, "PARTIAL_CN": 1}


def test_single_summary_ipv6_rotating_pool():
    summary = build_single_summary(
        {
            "public_ip": {"ok": True, "ip": "2001:db8::1"},
            "google_seen_ip": {"ok": True, "ip": "2001:db8::1"},
            "cloudflare": {"ok": True, "ip": "2001:db8::2"},
            "google_accounts": {"ok": True, "region_code": "US"},
            "policies": {"ok": True, "country_code": "US"},
            "google_play": {"ok": True, "country_code": "US"},
            "google_gemini": {"ok": True, "country_code": "US", "available": True},
            "youtube_sw": {"ok": True, "region_code": "US"},
            "google_home": {"ok": True, "country_code": "US"},
            "google_search": {"ok": True, "captcha": False},
        }
    )
    assert summary.consistent is True
    assert summary.rotating_pool is True


def test_single_summary_youtube_split_only_not_misreported():
    """核心 4 线均为 US、仅 YouTube 单独分流到 HK（同 IPv4）时，应识别为影音独立分流，不误报送中或负载均衡池。"""
    summary = build_single_summary(
        {
            "public_ip": {"ok": True, "ip": "203.0.113.55", "country_code": "US", "is_hosting": False, "is_proxy": False},
            "google_seen_ip": {"ok": True, "ip": "198.51.100.196", "country_code": "HK", "is_hosting": True, "is_proxy": True},
            "cloudflare": {"ok": True, "ip": "203.0.113.55", "country_code": "US"},
            "google_accounts": {"ok": True, "region_code": "US"},
            "policies": {"ok": True, "country_code": "US"},
            "google_play": {"ok": True, "country_code": "US"},
            "google_gemini": {"ok": True, "country_code": "US", "available": True},
            "youtube_sw": {"ok": True, "region_code": "HK"},
            "google_search": {"ok": True, "captcha": False},
        }
    )
    assert summary.youtube_split_only is True
    assert summary.core_codes == ["US"]
    assert summary.rotating_pool is False
    assert summary.warnings == []
    assert any("影音线独立分流" in note for note in summary.info_notes)


def test_single_summary_ipv6_leak_still_warns():
    """单节点 IPv6 出口与常规 IPv4 出口不同且核心异常时，必须继续报警。"""
    summary = build_single_summary(
        {
            "public_ip": {"ok": True, "ip": "198.51.100.1", "country_code": "JP"},
            "google_seen_ip": {"ok": True, "ip": "2400:8a20::1", "country_code": "CN"},
            "cloudflare": {"ok": True, "ip": "198.51.100.1", "country_code": "JP"},
            "google_accounts": {"ok": True, "region_code": "CN"},
            "policies": {"ok": True, "country_code": "CN"},
            "google_play": {"ok": True, "country_code": "JP"},
            "google_gemini": {"ok": True, "country_code": "JP", "available": True},
            "youtube_sw": {"ok": True, "region_code": "JP"},
            "google_search": {"ok": True, "captcha": False},
        }
    )
    assert summary.youtube_split_only is False
    assert any("IPv6" in w for w in summary.warnings)
    assert any("CN" in w for w in summary.warnings)
