"""终端真彩色（TrueColor）Obsidian 极简纯炭视觉系统与排版辅助函数。"""

from __future__ import annotations

import re

from rich import box

from ..models import BatchCounts, NodeResult

# Obsidian 极简纯炭高可读语义真彩色（面向深色终端精调，确保 AA/AAA 对比度）
C_TEXT = "#e6e9ef"
C_CLEAN = "#34d399"
C_CN = "#f87171"
C_RESTRICTED = "#fb923c"
C_INCOMPLETE = "#fbbf24"
C_SPLIT = "#c084fc"
C_ERROR = "#71717a"
C_MUTED = "#8a93a5"
C_DIM = "#525b6d"
C_BORDER = "#2a303c"
C_ACCENT = "#7dd3fc"

RESTRICTED_CODES = {"HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"}

VERDICT_COLOR: dict[str, str] = {
    "CLEAN": C_CLEAN,
    "PARTIAL_CN": C_CN,
    "RESTRICTED": C_RESTRICTED,
    "INCOMPLETE": C_INCOMPLETE,
    "SPLIT": C_SPLIT,
    "ERROR": C_ERROR,
}

VERDICT_SHORT: dict[str, str] = {
    "CLEAN": "纯净",
    "PARTIAL_CN": "送中",
    "RESTRICTED": "受限",
    "INCOMPLETE": "超时",
    "SPLIT": "分裂",
    "ERROR": "断开",
}

PANEL_BOX = box.ROUNDED
TABLE_BOX = box.SIMPLE_HEAD

_FLAG_RE = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")
_FLAG_ALIASES = {"UM": "US"}


def _decode_flag(flag_pair: str) -> str:
    code = "".join(chr(ord(ch) - 0x1F1E6 + ord("A")) for ch in flag_pair)
    return _FLAG_ALIASES.get(code, code)


def extract_flag_and_clean_name(name: str) -> tuple[str | None, str]:
    """提取节点名中退化的国旗区域符号（如 🇸🇬 -> SG）并返回净化后的名称，不改动底层数据。"""
    if not name:
        return None, ""
    flag_code: str | None = None

    def _repl(match: re.Match[str]) -> str:
        nonlocal flag_code
        if flag_code is None:
            flag_code = _decode_flag(match.group(0))
        return ""

    cleaned = _FLAG_RE.sub(_repl, name)
    cleaned = cleaned.replace("\ufe0f", "").replace("\u200d", "").strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return flag_code, cleaned or name


def clean_node_display_name(name: str, *, with_code: bool = True) -> str:
    """将 Windows 终端易退化错位的国旗 Emoji 净化为等宽规整的纯文本展示名。"""
    code, rest = extract_flag_and_clean_name(name)
    if code and with_code:
        return f"[{code}] {rest}"
    return rest


def format_node_display_markup(name: str, *, max_len: int | None = None) -> str:
    """带高可读银白正文与克制灰地区微标的节点显示串（供 TUI / Rich 表格刀切对齐）。"""
    code, rest = extract_flag_and_clean_name(name)
    if max_len is not None and max_len > 4:
        budget = max_len - (4 if code else 0)
        if len(rest) > budget:
            rest = rest[: max(1, budget - 1)] + "…"
    safe_rest = rest.replace("[", r"\[")
    if code:
        return f"[{C_MUTED}]{code}[/{C_MUTED}] [{C_TEXT}]{safe_rest}[/{C_TEXT}]"
    return f"[{C_TEXT}]{safe_rest}[/{C_TEXT}]"


def format_verdict_badge(verdict: str, compact: bool = False) -> str:
    color = VERDICT_COLOR.get(verdict, C_MUTED)
    label = VERDICT_SHORT.get(verdict, verdict) if compact else {
        "CLEAN": "全线真纯净",
        "PARTIAL_CN": "已送中(CN)",
        "RESTRICTED": "地区/AI受限",
        "INCOMPLETE": "偶发超时",
        "SPLIT": "多线分裂",
        "ERROR": "不可用",
    }.get(verdict, verdict)
    return f"[bold {color}]●[/bold {color}] [{color}]{label}[/{color}]"


def format_region_chip(code: str | None, *, highlight_restricted: bool = True) -> str:
    if not code:
        return f"[{C_DIM}]·[/{C_DIM}]"
    upper = code.upper()
    if highlight_restricted and upper == "CN":
        return f"[bold {C_CN}]{upper}[/bold {C_CN}]"
    if highlight_restricted and upper in RESTRICTED_CODES:
        return f"[{C_RESTRICTED}]{upper}[/{C_RESTRICTED}]"
    return f"[bold {C_TEXT}]{upper}[/bold {C_TEXT}]" if highlight_restricted else f"[{C_MUTED}]{upper}[/{C_MUTED}]"


def format_delay(delay_ms: int | None) -> str:
    if delay_ms is None:
        return f"[{C_DIM}]超时[/{C_DIM}]"
    if delay_ms < 180:
        return f"[{C_CLEAN}]{delay_ms}ms[/{C_CLEAN}]"
    if delay_ms <= 360:
        return f"[{C_INCOMPLETE}]{delay_ms}ms[/{C_INCOMPLETE}]"
    return f"[{C_CN}]{delay_ms}ms[/{C_CN}]"


def format_oai(available: bool | None) -> str:
    if available is True:
        return f"[bold {C_CLEAN}]OK[/bold {C_CLEAN}]"
    if available is False:
        return f"[bold {C_CN}]NO[/bold {C_CN}]"
    return f"[{C_DIM}]·[/{C_DIM}]"


def render_ratio_bar(pct: float, *, width: int = 20, fill_color: str = C_CLEAN) -> str:
    clamped = max(0.0, min(100.0, pct))
    filled = round((clamped / 100.0) * width)
    empty = max(0, width - filled)
    return f"[{fill_color}]{'━' * filled}[/{fill_color}][{C_BORDER}]{'─' * empty}[/{C_BORDER}]"


def render_multi_segment_bar(counts: BatchCounts, total: int, *, width: int = 24) -> str:
    """多段彩色细比例条，一屏展示全量纯净/送中/受限/超时/分裂/不可用构成。"""
    if total <= 0:
        return f"[{C_BORDER}]{'─' * width}[/{C_BORDER}]"
    segments = [
        (counts.CLEAN, C_CLEAN),
        (counts.PARTIAL_CN, C_CN),
        (counts.RESTRICTED, C_RESTRICTED),
        (counts.INCOMPLETE, C_INCOMPLETE),
        (counts.SPLIT, C_SPLIT),
        (counts.ERROR, C_ERROR),
    ]
    non_zero = [(val, col) for val, col in segments if val > 0]
    if not non_zero:
        return f"[{C_BORDER}]{'─' * width}[/{C_BORDER}]"

    # 按比例分配格数，保证非零段至少占 1 格且总长精确等于 width
    alloc: list[tuple[int, str]] = []
    remaining = width
    for idx, (val, col) in enumerate(non_zero):
        if idx == len(non_zero) - 1:
            chars = max(1, remaining)
        else:
            raw = round((val / total) * width)
            max_allowed = max(1, remaining - (len(non_zero) - 1 - idx))
            chars = min(max_allowed, max(1, raw))
        alloc.append((chars, col))
        remaining = max(0, remaining - chars)

    return "".join(f"[{col}]{'━' * n}[/{col}]" for n, col in alloc if n > 0)


def render_latency_meter(latency_ms: int | None, *, max_ms: int = 2500, width: int = 10) -> str:
    if latency_ms is None:
        return f"[{C_DIM}]{'·' * width}    -[/{C_DIM}]"
    ratio = min(1.0, max(0.08, latency_ms / max(1, max_ms)))
    filled = max(1, round(ratio * width))
    empty = max(0, width - filled)
    color = C_CLEAN if latency_ms < 600 else (C_INCOMPLETE if latency_ms < 1400 else C_CN)
    return f"[{color}]{'━' * filled}[/{color}][{C_BORDER}]{'─' * empty}[/{C_BORDER}] [{C_MUTED}]{latency_ms:>4d}ms[/{C_MUTED}]"


def format_compact_google_line(node: NodeResult) -> str:
    """窄终端下将谷歌 5 条核心业务线折叠为高可读单行紧凑矩阵，彻底避免表格折行。"""
    items = [
        ("登", node.accounts),
        ("款", node.policies),
        ("店", node.play),
        ("模", node.gemini),
        ("影", node.youtube),
    ]
    parts = [f"[{C_MUTED}]{k}:[/{C_MUTED}]{format_region_chip(v)}" for k, v in items]
    return " ".join(parts)
