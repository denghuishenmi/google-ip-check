"""FastAPI 安全边界、令牌兑换 Cookie、Host/Origin 防护与历史导出集成测试。"""

from pathlib import Path

from fastapi.testclient import TestClient

from google_ip_check.engine.verdict import compute_clean_whitelist, compute_counts, evaluate_node_probes
from google_ip_check.models import BatchReport
from google_ip_check.server.app import create_app


def _seed_batch(app, run_id: str = "run_demo"):
    raw = {
        "accounts": {"ok": True, "region_code": "US"},
        "policies": {"ok": True, "country_code": "US"},
        "play": {"ok": True, "country_code": "US"},
        "gemini": {"ok": True, "country_code": "US", "available": True},
        "youtube_sw": {"ok": True, "region_code": "US", "seen_ip": "203.0.113.88", "has_google_cn": False},
        "google_home": {"ok": True, "country_code": "US", "has_google_cn": False},
        "cloudflare": {"ok": True, "country_code": "US", "ip": "203.0.113.88"},
        "openai": {"ok": True, "available": True, "status": 200},
    }
    n1 = evaluate_node_probes("SecretVendor 美国 01", 88, raw)
    clean_names, rx = compute_clean_whitelist([n1])
    report = BatchReport(
        run_id=run_id,
        generated_at="2026-12-19 20:00:00",
        profile_name="demo.yaml",
        total_tested=1,
        counts=compute_counts([n1]),
        clean_node_names=clean_names,
        verified_whitelist_regex=rx,
        nodes=[n1],
    )
    app.state.store.save_batch(report)


def test_auth_host_origin_and_export(tmp_path: Path):
    app = create_app(
        db_path=tmp_path / "test.db",
        allowed_hosts={"testserver"},
        bootstrap_token="tok_test_123",
    )
    _seed_batch(app)
    client = TestClient(app)

    # 无令牌访问 API 必须 401
    assert client.get("/api/history/batches").status_code == 401

    # 非法 Host（DNS Rebinding）必须 403
    assert client.get("/api/history/batches", headers={"host": "evil.com"}).status_code == 403

    # 一次性令牌兑换 HttpOnly Cookie 并重定向
    r_boot = client.get("/?token=tok_test_123", follow_redirects=False)
    assert r_boot.status_code == 302
    assert r_boot.headers["location"] == "/"
    assert "httponly" in r_boot.headers.get("set-cookie", "").lower()

    # 跨源写请求（CSRF）必须 403
    assert (
        client.delete("/api/history/batches/run_demo", headers={"origin": "https://evil.example"}).status_code == 403
    )

    # 正常认证访问
    batches = client.get("/api/history/batches")
    assert batches.status_code == 200
    assert batches.json()[0]["run_id"] == "run_demo"

    # 脱敏导出
    exp = client.post("/api/history/batches/run_demo/export?format=html&masked=true")
    assert exp.status_code == 200
    assert "203.0.113.88" not in exp.text
    assert "text/html" in exp.headers["content-type"]

    # 上传非法非 YAML 文件被拒
    bad_up = client.post("/api/profile/upload", files={"file": ("evil.txt", b"hi", "text/plain")})
    assert bad_up.status_code == 400
