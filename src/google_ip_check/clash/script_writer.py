"""Script.js 白名单正则生成、Unified Diff 预览、自动备份原子写回与一键回滚。"""

from __future__ import annotations

import datetime
import difflib
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Literal

from ..models import ScriptApplyResponse, ScriptBackupEntry, ScriptPreviewResponse

ANCHOR_START = "// @google-ip-check:whitelist:start"
ANCHOR_END = "// @google-ip-check:whitelist:end"

APP_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BACKUP_DIR = APP_ROOT / "data" / "backups"


def re2_escape(text: str) -> str:
    return re.sub(r"([.\\+*?()|\[\]{}^$])", r"\\\1", text)


def build_whitelist_regex(node_names: list[str]) -> str:
    clean = [n for n in node_names if n]
    if not clean:
        return ""
    pattern = "|".join(re2_escape(n) for n in clean)
    re.compile(pattern)
    return pattern


def build_script_snippet(regex: str, variable_name: str = "GOOGLE_CLEAN_REGEX", group_name: str = "💎 纯净节点") -> str:
    safe_var = variable_name if re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", variable_name) else "GOOGLE_CLEAN_REGEX"
    escaped_js = regex.replace("\\", "\\\\").replace("'", "\\'")
    return (
        f"{ANCHOR_START}\n"
        f"// 分组建议: {group_name}\n"
        f"const {safe_var} = '{escaped_js}';\n"
        f"{ANCHOR_END}"
    )


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validate_js_path(target_path: str) -> Path:
    if not target_path or not target_path.strip():
        raise ValueError("必须指定目标 Script.js 文件路径。")
    path = Path(target_path).expanduser().resolve()
    if path.suffix.lower() not in (".js", ".mjs", ".cjs"):
        raise ValueError("仅允许预览或写入 .js / .mjs / .cjs 脚本文件。")
    if not path.is_file():
        raise FileNotFoundError(f"目标脚本文件不存在: {path}")
    return path


def _compute_updated_content(
    content: str,
    regex: str,
    pattern_mode: Literal["anchor", "variable", "custom_regex"],
    variable_name: str,
    custom_pattern: str,
    group_name: str,
) -> tuple[bool, str, str]:
    snippet = build_script_snippet(regex, variable_name=variable_name, group_name=group_name)
    escaped_js = regex.replace("\\", "\\\\").replace("'", "\\'")

    if pattern_mode == "anchor":
        anchor_re = re.compile(
            re.escape(ANCHOR_START) + r".*?" + re.escape(ANCHOR_END),
            re.S,
        )
        if anchor_re.search(content):
            return True, anchor_re.sub(lambda _m: snippet, content, count=1), "已命中成对锚点标记，仅替换标记区间。"
        return (
            False,
            content,
            f"未找到成对锚点标记（请先在目标 Script.js 中粘贴上方带 {ANCHOR_START} / {ANCHOR_END} 的代码段，或切换为“变量匹配”模式）。",
        )

    if pattern_mode == "variable":
        safe_var = variable_name.strip()
        if not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", safe_var):
            return False, content, "变量名不合法，仅允许字母/数字/下划线/$。"
        var_re = re.compile(
            rf"^(\s*(?:const|let|var)\s+{re.escape(safe_var)}\s*=\s*)(['\"])(.*?)(\2)(\s*;?.*)$",
            re.MULTILINE,
        )
        if var_re.search(content):
            new_content = var_re.sub(
                lambda m: f"{m.group(1)}{m.group(2)}{escaped_js}{m.group(4)}{m.group(5)}",
                content,
                count=1,
            )
            return True, new_content, f"已匹配变量 `{safe_var}` 字符串赋值行，仅替换引号内正则。"
        slash_re = re.compile(
            rf"^(\s*(?:const|let|var)\s+{re.escape(safe_var)}\s*=\s*)/(.*?)/([gimsuy]*)(.*)$",
            re.MULTILINE,
        )
        if slash_re.search(content):
            regex_literal = regex.replace("/", "\\/")
            new_content = slash_re.sub(
                lambda m: f"{m.group(1)}/{regex_literal}/{m.group(3)}{m.group(4)}",
                content,
                count=1,
            )
            return True, new_content, f"已匹配变量 `{safe_var}` 正则字面量行。"
        return False, content, f"未在文件中找到 `const/let/var {safe_var} = ...` 定义行。"

    if pattern_mode == "custom_regex":
        if not custom_pattern.strip():
            return False, content, "请提供包含 1 个捕获组 (...) 的自定义匹配正则。"
        try:
            cre = re.compile(custom_pattern, re.MULTILINE)
        except re.error as exc:
            return False, content, f"自定义正则语法错误: {exc}"
        if cre.groups < 1:
            return False, content, "自定义匹配正则必须至少包含 1 个括号捕获组，用于标示要替换的白名单内容。"
        match = cre.search(content)
        if not match:
            return False, content, "自定义匹配正则未在目标文件中命中任何内容。"
        start, end = match.span(1)
        new_content = content[:start] + escaped_js + content[end:]
        return True, new_content, "已按自定义捕获组精确定位并预览替换。"

    return False, content, f"不支持的匹配模式: {pattern_mode}"


def preview_script_diff(
    target_path: str,
    regex: str,
    *,
    pattern_mode: Literal["anchor", "variable", "custom_regex"] = "anchor",
    variable_name: str = "GOOGLE_CLEAN_REGEX",
    custom_pattern: str = "",
    group_name: str = "💎 纯净节点",
) -> ScriptPreviewResponse:
    if regex:
        re.compile(regex)
    path = _validate_js_path(target_path)
    original = path.read_text(encoding="utf-8")
    base_sha = _sha256_text(original)
    snippet = build_script_snippet(regex, variable_name=variable_name, group_name=group_name)

    matched, updated, message = _compute_updated_content(
        original, regex, pattern_mode, variable_name, custom_pattern, group_name
    )
    diff_lines = list(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{path.name}",
            tofile=f"b/{path.name}",
        )
    )
    return ScriptPreviewResponse(
        target_path=str(path),
        matched=matched,
        pattern_mode=pattern_mode,
        message=message,
        base_sha256=base_sha,
        diff_text="".join(diff_lines),
        changed=updated != original,
        snippet=snippet,
    )


def _atomic_write_utf8(path: Path, content: str) -> None:
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def apply_script_update(
    target_path: str,
    regex: str,
    expected_sha256: str,
    *,
    pattern_mode: Literal["anchor", "variable", "custom_regex"] = "anchor",
    variable_name: str = "GOOGLE_CLEAN_REGEX",
    custom_pattern: str = "",
    group_name: str = "💎 纯净节点",
    backup_dir: Path | None = None,
) -> ScriptApplyResponse:
    if regex:
        re.compile(regex)
    path = _validate_js_path(target_path)
    original = path.read_text(encoding="utf-8")
    actual_sha = _sha256_text(original)
    if actual_sha != expected_sha256:
        raise ValueError("目标文件在预览后已被外部修改，请重新预览 Diff 后再确认写回。")

    matched, updated, message = _compute_updated_content(
        original, regex, pattern_mode, variable_name, custom_pattern, group_name
    )
    if not matched:
        return ScriptApplyResponse(
            ok=False,
            target_path=str(path),
            backup=None,
            new_sha256=actual_sha,
            message=message,
        )
    if updated == original:
        return ScriptApplyResponse(
            ok=True,
            target_path=str(path),
            backup=None,
            new_sha256=actual_sha,
            message="内容未发生变化，无需重复写入。",
        )

    bdir = backup_dir or DEFAULT_BACKUP_DIR
    bdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_id = f"{ts}_{uuid.uuid4().hex[:6]}"
    bak_file = bdir / f"{path.name}.{backup_id}.bak"
    meta_file = bdir / f"{backup_id}.meta.json"

    _atomic_write_utf8(bak_file, original)
    meta = {
        "backup_id": backup_id,
        "filename": bak_file.name,
        "target_path": str(path),
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "size_bytes": len(original.encode("utf-8")),
    }
    meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    _atomic_write_utf8(path, updated)
    return ScriptApplyResponse(
        ok=True,
        target_path=str(path),
        backup=ScriptBackupEntry(**meta),
        new_sha256=_sha256_text(updated),
        message="已自动备份原文件并完成原子写入。",
    )


def list_backups(backup_dir: Path | None = None) -> list[ScriptBackupEntry]:
    bdir = backup_dir or DEFAULT_BACKUP_DIR
    if not bdir.is_dir():
        return []
    entries: list[ScriptBackupEntry] = []
    for meta_file in sorted(bdir.glob("*.meta.json"), reverse=True):
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            if (bdir / data["filename"]).is_file():
                entries.append(ScriptBackupEntry(**data))
        except Exception:
            continue
    return entries


def rollback_backup(
    backup_id: str,
    target_path: str | None = None,
    *,
    backup_dir: Path | None = None,
) -> ScriptApplyResponse:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", backup_id):
        raise ValueError("非法的备份编号。")
    bdir = backup_dir or DEFAULT_BACKUP_DIR
    meta_file = bdir / f"{backup_id}.meta.json"
    if not meta_file.is_file():
        raise FileNotFoundError(f"未找到备份记录: {backup_id}")
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    bak_file = bdir / meta["filename"]
    if not bak_file.is_file():
        raise FileNotFoundError(f"备份文件已丢失: {bak_file}")

    dest = _validate_js_path(target_path or meta["target_path"])
    content = bak_file.read_text(encoding="utf-8")
    _atomic_write_utf8(dest, content)
    return ScriptApplyResponse(
        ok=True,
        target_path=str(dest),
        backup=ScriptBackupEntry(**meta),
        new_sha256=_sha256_text(content),
        message=f"已从备份 {backup_id} 成功回滚。",
    )
