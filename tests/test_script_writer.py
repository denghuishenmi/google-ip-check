"""Script.js Diff 预览、SHA256 防并发覆盖、自动备份原子写回与回滚单测。"""

from pathlib import Path

import pytest

from google_ip_check.clash.script_writer import (
    ANCHOR_END,
    ANCHOR_START,
    apply_script_update,
    build_whitelist_regex,
    list_backups,
    preview_script_diff,
    rollback_backup,
)


def test_anchor_preview_apply_and_rollback(tmp_path: Path):
    js_file = tmp_path / "Script.js"
    backup_dir = tmp_path / "backups"
    original = (
        "function main(config) {\n"
        f"  {ANCHOR_START}\n"
        "  const GOOGLE_CLEAN_REGEX = 'OLD';\n"
        f"  {ANCHOR_END}\n"
        "  return config;\n"
        "}\n"
    )
    js_file.write_text(original, encoding="utf-8")

    rx = build_whitelist_regex(["US [01]", "SG (Pro)"])
    preview = preview_script_diff(str(js_file), rx, pattern_mode="anchor")
    assert preview.matched is True
    assert preview.changed is True
    assert "-  const GOOGLE_CLEAN_REGEX = 'OLD';" in preview.diff_text

    applied = apply_script_update(
        str(js_file),
        rx,
        preview.base_sha256,
        pattern_mode="anchor",
        backup_dir=backup_dir,
    )
    assert applied.ok is True and applied.backup is not None
    assert "US \\\\[01\\\\]" in js_file.read_text(encoding="utf-8")

    # SHA256 不一致必须拒绝覆盖
    with pytest.raises(ValueError, match="外部修改"):
        apply_script_update(str(js_file), "NEW", preview.base_sha256, backup_dir=backup_dir)

    backups = list_backups(backup_dir)
    assert len(backups) == 1
    rolled = rollback_backup(backups[0].backup_id, backup_dir=backup_dir)
    assert rolled.ok is True
    assert js_file.read_text(encoding="utf-8") == original


def test_variable_mode_and_extension_guard(tmp_path: Path):
    js_file = tmp_path / "override.js"
    js_file.write_text("const MY_RX = 'OLD_VAL';\n", encoding="utf-8")
    p = preview_script_diff(str(js_file), "US|JP", pattern_mode="variable", variable_name="MY_RX")
    assert p.matched is True and "+const MY_RX = 'US|JP';" in p.diff_text

    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match="仅允许"):
        preview_script_diff(str(txt_file), "US")
