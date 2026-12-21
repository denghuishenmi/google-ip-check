"""PyYAML 订阅发现单测（确认不泄露订阅 URL/Token）。"""

from pathlib import Path

from google_ip_check.clash.discovery import find_active_profile, list_local_profiles


def test_find_active_profile_and_list_without_url_leak(tmp_path: Path):
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    (profiles_dir / "sub1.yaml").write_text("proxies: []\n", encoding="utf-8")
    (profiles_dir / "sub2.yml").write_text("proxies: []\n", encoding="utf-8")
    (profiles_dir / "Script.js").write_text("// script", encoding="utf-8")

    (tmp_path / "profiles.yaml").write_text(
        """
current: "u2"
items:
  - uid: u1
    type: remote
    name: "机场 A"
    file: sub1.yaml
    url: "https://secret.example/sub?token=SUPER_SECRET_1"
  - uid: u2
    type: remote
    name: "机场 B"
    file: sub2.yml
    url: "https://secret.example/sub?token=SUPER_SECRET_2"
  - uid: s1
    type: script
    file: Script.js
""",
        encoding="utf-8",
    )

    path, name = find_active_profile(str(tmp_path))
    assert name == "机场 B"
    assert path and path.endswith("sub2.yml")

    listed = list_local_profiles(str(tmp_path))
    assert len(listed) == 2
    assert "SUPER_SECRET" not in str(listed)
    active_items = [x for x in listed if x["is_active"] == "true"]
    assert len(active_items) == 1 and active_items[0]["name"] == "机场 B"
