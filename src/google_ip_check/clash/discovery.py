"""跨平台 Clash Verge / Mihomo 环境与订阅发现（使用 PyYAML，绝不读取/泄露订阅 URL 与 Token）。"""

from __future__ import annotations

import os
import platform
import shutil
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


def list_local_profiles(clash_dir: str | None) -> list[dict[str, str]]:
    """列出本地已存在的 Clash 订阅文件（仅返回本地文件名、展示名与路径，不含 URL/Token）。"""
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
            item_type = str(item.get("type") or "").lower()
            if item_type in ("script", "merge"):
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
    active_path, active_name = find_active_profile(clash_dir) if clash_dir else (None, None)
    mihomo_bin = find_mihomo_binary()
    mihomo_ver = get_mihomo_version(mihomo_bin)
    profiles = list_local_profiles(clash_dir)
    default_script = find_default_script_path(clash_dir)

    warnings: list[str] = []
    if not clash_dir:
        warnings.append("未自动发现 Clash Verge 配置目录（可手动上传或指定订阅 YAML 文件）。")
    elif not active_path:
        warnings.append("未检测到当前激活的 Clash 订阅（可从下拉列表选择或上传 YAML）。")
    if not mihomo_bin:
        warnings.append("未找到 verge-mihomo / mihomo 可执行文件（可设置环境变量 MIHOMO_BIN 或在参数中指定）。")

    return EnvInfo(
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        platform=f"{platform.system()} {platform.release()}",
        clash_dir=clash_dir,
        active_profile_name=active_name,
        active_profile_path=active_path,
        mihomo_bin=mihomo_bin,
        mihomo_version=mihomo_ver,
        default_script_path=default_script,
        available_profiles=profiles,
        ready_for_batch=bool(mihomo_bin and (active_path or profiles)),
        warnings=warnings,
    )
