"""确定性脱敏掩码器单测。"""

from google_ip_check.engine.verdict import build_shared_clusters, evaluate_node_probes
from google_ip_check.models import BatchReport
from google_ip_check.privacy import DeterministicMasker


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
