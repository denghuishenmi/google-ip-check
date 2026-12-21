"""Clash / Mihomo 订阅发现、隔离沙盒与 Script.js 白名单写回模块。"""

from .discovery import (
    find_active_profile,
    find_clash_verge_dir,
    find_default_script_path,
    find_mihomo_binary,
    inspect_environment,
    list_local_profiles,
)
from .sandbox import MihomoSandbox
from .script_writer import (
    apply_script_update,
    build_script_snippet,
    build_whitelist_regex,
    list_backups,
    preview_script_diff,
    re2_escape,
    rollback_backup,
)

__all__ = [
    "MihomoSandbox",
    "apply_script_update",
    "build_script_snippet",
    "build_whitelist_regex",
    "find_active_profile",
    "find_clash_verge_dir",
    "find_default_script_path",
    "find_mihomo_binary",
    "inspect_environment",
    "list_backups",
    "list_local_profiles",
    "preview_script_diff",
    "re2_escape",
    "rollback_backup",
]
