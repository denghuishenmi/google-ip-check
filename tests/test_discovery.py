"""PyYAML 订阅发现单测（确认不泄露订阅 URL/Token）。"""

import json
import sqlite3
from pathlib import Path

from google_ip_check.clash.discovery import find_active_profile, list_flclash_profiles, list_local_profiles


def test_find_active_profile_and_list_without_url_leak(tmp_path: Path):
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    (profiles_dir / "sub1.yaml").write_text("proxies: []\n", encoding="utf-8")
    (profiles_dir / "sub2.yml").write_text("proxies: []\n", encoding="utf-8")
    (profiles_dir / "Script.js").write_text("// script", encoding="utf-8")
    (profiles_dir / "rules_tpl.yaml").write_text("prepend: []\n", encoding="utf-8")
    (profiles_dir / "proxies_tpl.yaml").write_text("prepend: []\n", encoding="utf-8")
    (profiles_dir / "groups_tpl.yaml").write_text("prepend: []\n", encoding="utf-8")
    (profiles_dir / "merge_tpl.yaml").write_text("mixed-port: 7890\n", encoding="utf-8")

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
    type: local
    name: "机场 B"
    file: sub2.yml
  - uid: s1
    type: script
    file: Script.js
  - uid: m1
    type: merge
    file: merge_tpl.yaml
  - uid: r1
    type: rules
    file: rules_tpl.yaml
  - uid: p1
    type: proxies
    file: proxies_tpl.yaml
  - uid: g1
    type: groups
    file: groups_tpl.yaml
""",
        encoding="utf-8",
    )

    path, name = find_active_profile(str(tmp_path))
    assert name == "机场 B"
    assert path and path.endswith("sub2.yml")

    listed = list_local_profiles(str(tmp_path))
    assert len(listed) == 2
    assert {x["name"] for x in listed} == {"机场 A", "机场 B"}
    assert "SUPER_SECRET" not in str(listed)
    active_items = [x for x in listed if x["is_active"] == "true"]
    assert len(active_items) == 1 and active_items[0]["name"] == "机场 B"


def test_flclash_discovery_and_provider_cache(tmp_path: Path):
    profiles_dir = tmp_path / "profiles"
    prov_dir = profiles_dir / "providers" / "10086" / "proxies"
    prov_dir.mkdir(parents=True)

    (profiles_dir / "10086.yaml").write_text("proxies: []\n", encoding="utf-8")
    (prov_dir / "cached_sub").write_text(
        "proxies:\n  - {name: US-01, type: ss}\n  - {name: SG-01, type: ss}\n",
        encoding="utf-8",
    )
    (prov_dir / "cached_sub.subscription-info").write_text("upload=0; download=0\n", encoding="utf-8")

    (tmp_path / "shared_preferences.json").write_text(
        json.dumps({"flutter.config": json.dumps({"currentProfileId": "10086"})}),
        encoding="utf-8",
    )

    conn = sqlite3.connect(tmp_path / "database.sqlite")
    conn.execute("CREATE TABLE profiles (id INTEGER, label TEXT, url TEXT, age_secret_key TEXT)")
    conn.execute("INSERT INTO profiles VALUES (10086, '美区链式.yaml', 'https://secret.example/sub', 'SECRET_KEY')")
    conn.commit()
    conn.close()

    listed = list_flclash_profiles(str(tmp_path), mark_active=True)
    assert len(listed) == 2
    assert listed[0]["name"] == "[FlClash] 美区链式.yaml"
    assert listed[0]["is_active"] == "true"
    assert listed[1]["name"] == "[FlClash 订阅缓存] 美区链式.yaml (2 节点)"
    assert listed[1]["is_active"] == "false"
    assert "SECRET" not in str(listed)
