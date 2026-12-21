"""跨批次漂移对比单测。"""

from google_ip_check.engine.diff import diff_batch_reports
from google_ip_check.engine.verdict import evaluate_node_probes
from google_ip_check.models import BatchReport


def _mk_node(name: str, cc: str, delay: int, oai: bool = True):
    return evaluate_node_probes(
        name,
        delay,
        {
            "accounts": {"ok": True, "region_code": cc},
            "policies": {"ok": True, "country_code": cc},
            "play": {"ok": True, "country_code": cc},
            "gemini": {"ok": True, "country_code": cc, "available": cc != "CN"},
            "youtube_sw": {"ok": True, "region_code": cc, "has_google_cn": cc == "CN"},
            "google_home": {"ok": True, "country_code": cc, "has_google_cn": False},
            "cloudflare": {"ok": True, "country_code": cc, "ip": "203.0.113.1"},
            "openai": {"ok": True, "available": oai, "status": 200 if oai else 403},
        },
    )


def test_diff_detects_cn_regression_recovery_delay_and_membership():
    base = BatchReport(
        run_id="r1",
        generated_at="2026-12-18 10:00:00",
        profile_name="sub.yaml",
        nodes=[
            _mk_node("US-1", "US", 100),
            _mk_node("JP-1", "CN", 120, oai=False),
            _mk_node("OLD-1", "SG", 90),
        ],
    )
    target = BatchReport(
        run_id="r2",
        generated_at="2026-12-19 10:00:00",
        profile_name="sub.yaml",
        nodes=[
            _mk_node("US-1", "CN", 300, oai=False),
            _mk_node("JP-1", "JP", 120),
            _mk_node("NEW-1", "US", 110),
        ],
    )
    diff = diff_batch_reports(base, target)
    assert [x.node for x in diff.regressed_to_cn] == ["US-1"]
    assert [x.node for x in diff.became_clean] == ["JP-1"]
    assert [x.node for x in diff.delay_changes] == ["US-1"]
    assert [x.node for x in diff.added] == ["NEW-1"]
    assert [x.node for x in diff.removed] == ["OLD-1"]
