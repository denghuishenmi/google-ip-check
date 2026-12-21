"""跨平台 Clash Verge / Mihomo 环境与订阅发现（使用 PyYAML，绝不读取/泄露订阅 URL 与 Token）。"""

from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from ..models import EnvInfo


def find_clash_verge_dir() -> str | None:
    candidates: list[str] = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            candidates.append(os.path.join(appdata, "io.github.clash-verge-rev.clash-verge-rev"))
            candidates.append(os.path.join(appdata, "clash-verge"))
    else:
        home = os.path.expanduser("~")
        candidates.extend(
            [
                os.path.join(home, "Library", "Application Support", "io.github.clash-verge-rev.clash-verge-rev"),
                os.path.join(home, ".config", "io.github.clash-verge-rev.clash-verge-rev"),
                os.path.join(home, ".local", "share", "io.github.clash-verge-rev.clash-verge-rev"),
            ]
        )
    for d in candidates:
        if d and os.path.isdir(d):
            return d
    return None


def _load_profiles_yaml(clash_dir: str) -> dict[str, Any] | None:
    profiles_yaml = os.path.join(clash_dir, "profiles.yaml")
    if not os.path.isfile(profiles_yaml):
        return None
    try:
        with open(profiles_yaml, encoding="utf-8", errors="ignore") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def find_active_profile(clash_dir: str) -> tuple[str | None, str | None]:
    """安全解析 profiles.yaml，仅提取 current 对应的本地文件名与展示名。"""
    data = _load_profiles_yaml(clash_dir)
    if not data:
        return None, None
    current_uid = str(data.get("current") or "").strip()
    if not current_uid:
        return None, None

    items = data.get("items") or []
    if not isinstance(items, list):
        return None, None

    for item in items:
        if not isinstance(item, dict):
            continue
        uid = str(item.get("uid") or "").strip()
        if uid != current_uid:
            continue
        file_name = item.get("file")
        if not file_name or not isinstance(file_name, str):
            return None, None
        full_path = os.path.join(clash_dir, "profiles", file_name)
        if os.path.isfile(full_path):
            display_name = item.get("name")
            name = str(display_name).strip() if display_name and str(display_name).strip().lower() != "null" else file_name
            return full_path, name
    return None, None


# Clash Verge Rev 为每个订阅自动创建的辅助扩展文件类型，并非完整订阅节点文件
_NON_SUBSCRIPTION_TYPES = frozenset({"script", "merge", "rules", "proxies", "groups"})


def find_flclash_dir() -> str | None:
    """跨平台自动定位 FlClash 数据目录（Windows / macOS / Linux）。"""
    candidates: list[str] = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        local_app = os.environ.get("LOCALAPPDATA", "")
        if appdata:
            candidates.append(os.path.join(appdata, "com.follow", "clash"))
            candidates.append(os.path.join(appdata, "com.follow.clash"))
            candidates.append(os.path.join(appdata, "FlClash"))
        if local_app:
            candidates.append(os.path.join(local_app, "com.follow", "clash"))
            candidates.append(os.path.join(local_app, "FlClash"))
    else:
        home = os.path.expanduser("~")
        candidates.extend(
            [
                os.path.join(home, "Library", "Application Support", "com.follow", "clash"),
                os.path.join(home, "Library", "Application Support", "com.follow.clash"),
                os.path.join(home, ".local", "share", "com.follow", "clash"),
                os.path.join(home, ".config", "com.follow", "clash"),
                os.path.join(home, ".local", "share", "FlClash"),
            ]
        )
    for d in candidates:
        if d and os.path.isdir(os.path.join(d, "profiles")):
            return d
    return None


def _load_flclash_metadata(flclash_dir: str) -> tuple[str | None, dict[str, str]]:
    """安全只读提取 FlClash 当前激活 ID 与各配置展示标签（绝不读取 URL/密钥）。"""
    current_id: str | None = None
    labels: dict[str, str] = {}

    sp_path = os.path.join(flclash_dir, "shared_preferences.json")
    if os.path.isfile(sp_path):
        try:
            with open(sp_path, encoding="utf-8", errors="ignore") as f:
                sp_data = json.load(f)
            if isinstance(sp_data, dict):
                raw_cfg = sp_data.get("flutter.config")
                cfg = json.loads(raw_cfg) if isinstance(raw_cfg, str) else raw_cfg
                if isinstance(cfg, dict):
                    cid = cfg.get("currentProfileId")
                    if cid is not None and str(cid).strip():
                        current_id = str(cid).strip()
                    # 兼容早期 FlClash 将 profiles 列表直接存在 shared_preferences.json 中
                    for item in cfg.get("profiles") or []:
                        if isinstance(item, dict) and item.get("id") is not None:
                            pid = str(item["id"]).strip()
                            lbl = str(item.get("label") or "").strip()
                            if pid and lbl:
                                labels[pid] = lbl
        except Exception:
            pass

    db_path = os.path.join(flclash_dir, "database.sqlite")
    if os.path.isfile(db_path):
        conn: sqlite3.Connection | None = None
        try:
            uri = Path(db_path).resolve().as_uri() + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=1.5)
            for row in conn.execute("SELECT id, label FROM profiles").fetchall():
                pid = str(row[0]).strip() if row[0] is not None else ""
                lbl = str(row[1]).strip() if row[1] is not None else ""
                if pid and lbl:
                    labels[pid] = lbl
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    return current_id, labels


def _count_yaml_proxies(path: Path) -> int:
    """轻量校验文件是否为含 proxies 列表的节点 YAML，并返回节点数。"""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "proxies:" not in text[:8192]:
            return 0
        data = yaml.safe_load(text)
        if isinstance(data, dict) and isinstance(data.get("proxies"), list):
            return len(data["proxies"])
    except Exception:
        return 0
    return 0


def list_flclash_profiles(flclash_dir: str | None, *, mark_active: bool = True) -> list[dict[str, str]]:
    """列出 FlClash 本地订阅文件及其 proxy-providers 缓存节点文件（不含 URL/Token）。"""
    if not flclash_dir or not os.path.isdir(flclash_dir):
        return []
    profiles_dir = Path(flclash_dir) / "profiles"
    if not profiles_dir.is_dir():
        return []

    current_id, labels = _load_flclash_metadata(flclash_dir)
    out: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    yaml_files = sorted(
        [*profiles_dir.glob("*.yaml"), *profiles_dir.glob("*.yml")],
        key=lambda p: (0 if p.stem == current_id else 1, p.name),
    )
    for yp in yaml_files:
        norm = str(yp.resolve())
        if norm in seen_paths:
            continue
        seen_paths.add(norm)
        pid = yp.stem
        base_label = labels.get(pid) or yp.name
        is_act = mark_active and bool(current_id and pid == current_id)
        out.append(
            {
                "name": f"[FlClash] {base_label}",
                "path": norm,
                "is_active": "true" if is_act else "false",
            }
        )

        # 若该 FlClash 配置引用了远程 proxy-providers，一并发现其已缓存到本地的完整节点列表
        prov_proxies_dir = profiles_dir / "providers" / pid / "proxies"
        if prov_proxies_dir.is_dir():
            for cand in sorted(prov_proxies_dir.iterdir(), key=lambda p: p.name):
                if not cand.is_file() or cand.name.endswith((".subscription-info", ".json", ".tmp")):
                    continue
                cnorm = str(cand.resolve())
                if cnorm in seen_paths:
                    continue
                cnt = _count_yaml_proxies(cand)
                if cnt > 0:
                    seen_paths.add(cnorm)
                    out.append(
                        {
                            "name": f"[FlClash 订阅缓存] {base_label} ({cnt} 节点)",
                            "path": cnorm,
                            "is_active": "false",
                        }
                    )

    return out


def list_local_profiles(clash_dir: str | None) -> list[dict[str, str]]:
    """列出本地已存在的 Clash Verge 完整订阅文件（已过滤 rules/proxies/groups/script/merge 辅助模板）。"""
    if not clash_dir or not os.path.isdir(clash_dir):
        return []
    data = _load_profiles_yaml(clash_dir)
    current_uid = str(data.get("current") or "").strip() if data else ""
    out: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    if data and isinstance(data.get("items"), list):
        for item in data["items"]:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("type") or "").strip().lower()
            if item_type in _NON_SUBSCRIPTION_TYPES:
                continue
            file_name = item.get("file")
            if not file_name or not isinstance(file_name, str) or not file_name.endswith((".yaml", ".yml")):
                continue
            full_path = os.path.join(clash_dir, "profiles", file_name)
            if not os.path.isfile(full_path):
                continue
            norm = os.path.abspath(full_path)
            if norm in seen_paths:
                continue
            seen_paths.add(norm)
            display = item.get("name")
            name = str(display).strip() if display and str(display).strip().lower() != "null" else file_name
            uid = str(item.get("uid") or "").strip()
            out.append(
                {
                    "name": name,
                    "path": norm,
                    "is_active": "true" if uid and uid == current_uid else "false",
                }
            )
    return out


def find_any_active_profile(data_dir: str | None = None) -> tuple[str | None, str | None, str | None]:
    """依次尝试从 Clash Verge Rev 与 FlClash 自动定位当前激活订阅，返回 (profile_path, profile_name, effective_dir)。"""
    clash_dir = data_dir or find_clash_verge_dir()
    if clash_dir:
        p, name = find_active_profile(clash_dir)
        if p:
            return p, name, clash_dir
    fl_dir = data_dir if (data_dir and os.path.isfile(os.path.join(data_dir, "shared_preferences.json"))) else find_flclash_dir()
    if fl_dir:
        fl_list = list_flclash_profiles(fl_dir, mark_active=True)
        if fl_list:
            act = next((x for x in fl_list if x["is_active"] == "true"), fl_list[0])
            return act["path"], act["name"], fl_dir
    return None, None, clash_dir or fl_dir


def find_default_script_path(clash_dir: str | None) -> str | None:
    if not clash_dir or not os.path.isdir(clash_dir):
        return None
    candidates = [
        Path(clash_dir) / "profiles" / "Script.js",
        Path(clash_dir) / "Script.js",
    ]
    for c in candidates:
        if c.is_file():
            return str(c.resolve())
    return None


def find_mihomo_binary() -> str | None:
    env_bin = os.environ.get("MIHOMO_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin):
        return env_bin

    candidates: list[str] = []
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        home = os.path.expanduser("~")
        candidates.extend(
            [
                r"D:\Clash Verge\verge-mihomo.exe",
                r"D:\Program Files\Clash Verge\verge-mihomo.exe",
                r"C:\Program Files\Clash Verge\verge-mihomo.exe",
                os.path.join(local_app, "Programs", "Clash Verge", "verge-mihomo.exe"),
                r"C:\Program Files\Mihomo Party\resources\sidecar\mihomo.exe",
                os.path.join(home, "scoop", "apps", "mihomo", "current", "mihomo.exe"),
            ]
        )
    else:
        home = os.path.expanduser("~")
        candidates.extend(
            [
                "/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo",
                "/Applications/Clash Verge.app/Contents/MacOS/mihomo",
                "/Applications/Mihomo Party.app/Contents/Resources/sidecar/mihomo",
                "/opt/homebrew/bin/mihomo",
                "/usr/local/bin/mihomo",
                "/usr/bin/mihomo",
                os.path.join(home, ".local", "bin", "mihomo"),
            ]
        )

    for path in candidates:
        if path and os.path.isfile(path):
            return path

    return shutil.which("verge-mihomo") or shutil.which("mihomo")


def get_mihomo_version(binary_path: str | None) -> str | None:
    if not binary_path or not os.path.isfile(binary_path):
        return None
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            [binary_path, "-v"],
            capture_output=True,
            text=True,
            timeout=3,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        first = (proc.stdout or proc.stderr or "").strip().splitlines()
        return first[0][:120] if first else None
    except Exception:
        return None


def inspect_environment() -> EnvInfo:
    clash_dir = find_clash_verge_dir()
    flclash_dir = find_flclash_dir()
    active_path, active_name = find_active_profile(clash_dir) if clash_dir else (None, None)
    mihomo_bin = find_mihomo_binary()
    mihomo_ver = get_mihomo_version(mihomo_bin)

    verge_profiles = list_local_profiles(clash_dir)
    flclash_profiles = list_flclash_profiles(flclash_dir, mark_active=active_path is None)

    profiles: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for p in (*verge_profiles, *flclash_profiles):
        if p["path"] not in seen_paths:
            seen_paths.add(p["path"])
            profiles.append(p)

    # 若未检测到 Clash Verge 激活项但本机安装了 FlClash，则自动回退到 FlClash 激活配置
    if not active_path and flclash_profiles:
        active_fl = next((p for p in flclash_profiles if p["is_active"] == "true"), flclash_profiles[0])
        active_path = active_fl["path"]
        active_name = active_fl["name"]

    effective_dir = clash_dir or flclash_dir
    default_script = find_default_script_path(clash_dir)

    warnings: list[str] = []
    if not effective_dir:
        warnings.append("未自动发现 Clash Verge 或 FlClash 配置目录（可手动上传或指定订阅 YAML 文件）。")
    elif not active_path:
        warnings.append("未检测到当前激活的 Clash 订阅（可从下拉列表选择或上传 YAML）。")
    if not mihomo_bin:
        warnings.append("未找到 verge-mihomo / mihomo 可执行文件（可设置环境变量 MIHOMO_BIN 或在参数中指定）。")

    return EnvInfo(
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        platform=f"{platform.system()} {platform.release()}",
        clash_dir=effective_dir,
        active_profile_name=active_name,
        active_profile_path=active_path,
        mihomo_bin=mihomo_bin,
        mihomo_version=mihomo_ver,
        default_script_path=default_script,
        available_profiles=profiles,
        ready_for_batch=bool(mihomo_bin and (active_path or profiles)),
        warnings=warnings,
    )
