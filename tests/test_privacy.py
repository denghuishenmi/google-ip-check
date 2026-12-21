"""确定性脱敏掩码器单测。"""

from google_ip_check.engine.verdict import build_shared_clusters, build_single_summary, evaluate_node_probes
from google_ip_check.models import BatchReport, SingleProbeReport
from google_ip_check.privacy import DeterministicMasker, redact_proxy_credentials, redact_url_secrets


def test_masker_preserves_cluster_mapping_and_hides_secrets():
    raw = {
        "accounts": {"ok": True, "region_code": "US"},
        "policies": {"ok": True, "country_code": "US"},
        "play": {"ok": True, "country_code": "US"},
        "gemini": {"ok": True, "country_code": "US", "available": True},
        "youtube_sw": {"ok": True, "region_code": "US", "seen_ip": "198.51.100.42", "has_google_cn": False},
        "google_home": {"ok": True, "country_code": "US", "has_google_cn": False},
        "cloudflare": {"ok": True, "country_code": "US", "ip": "198.51.100.42"},
        "openai": {"ok": True, "available": True, "status": 200},
    }
    n1 = evaluate_node_probes("MySecretAirport 美国 洛杉矶 01", 80, raw)
    n2 = evaluate_node_probes("MySecretAirport 美国 洛杉矶 02", 90, raw)
    report = BatchReport(
        run_id="run_test",
        generated_at="2026-12-19 20:00:00",
        profile_name="private-sub.yaml",
        nodes=[n1, n2],
        shared_google_exit_clusters=build_shared_clusters([n1, n2]),
        clean_node_names=[n1.node, n2.node],
    )

    masked = DeterministicMasker(["MySecretAirport"]).mask_batch_report(report)
    assert masked.profile_name == "masked-profile.yaml"
    assert "MySecretAirport" not in masked.model_dump_json()
    assert "198.51.100.42" not in masked.model_dump_json()
    # 两个节点仍指向同一脱敏出口 IP
    assert masked.nodes[0].google_seen_ip == masked.nodes[1].google_seen_ip
    assert masked.shared_google_exit_clusters[0].google_seen_ip == masked.nodes[0].google_seen_ip


def test_redact_proxy_and_url_secrets_and_mask_single_info_notes():
    assert redact_proxy_credentials("socks5://alice:s3cr3tPass@203.0.113.8:6273") == "socks5://***@203.0.113.8:6273"
    assert redact_proxy_credentials("http://127.0.0.1:7890") == "http://127.0.0.1:7890"

    err = "Request failed for https://www.googleapis.com/geolocation/v1/geolocate?key=FAKE_MAPS_KEY_12345 via http://bob:pw@203.0.113.9:8080"
    cleaned = redact_url_secrets(err, extra_secrets=["FAKE_MAPS_KEY_12345"])
    assert cleaned is not None
    assert "FAKE_MAPS_KEY_12345" not in cleaned
    assert "bob:pw" not in cleaned
    assert "key=***" in cleaned

    results = {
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
    summary = build_single_summary(results)
    summary.info_notes.append("补充 IPv6 出口 2001:db8:abcd::99 提示")
    rep = SingleProbeReport(
        run_id="single_mask_test",
        generated_at="2026-12-21 14:00:00",
        target_label="当前出口",
        results=results,
        summary=summary,
    )
    masked_rep = DeterministicMasker().mask_single_report(rep)
    dumped = masked_rep.model_dump_json()
    assert "203.0.113.55" not in dumped
    assert "198.51.100.196" not in dumped
    assert "2001:db8:abcd::99" not in dumped
