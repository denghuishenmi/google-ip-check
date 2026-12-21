"""纯函数 HTML / JSON 探针解析器（无网络依赖，便于离线单元测试与单点修复）。"""

from __future__ import annotations

import html
import json
import re
from typing import Any

from .constants import GEMINI_RESTRICTED_CODES, IATA_MAP, normalize_country_code


def parse_accounts_region(body: str) -> dict[str, Any]:
    match = re.search(r'name="region"\s+value="([^"]*)"', body)
    region = match.group(1).strip().upper() if match and match.group(1).strip() else None
    if not region:
        return {"ok": False, "error": "页面未包含 region 隐藏字段"}
    return {"ok": True, "region_code": region}


def parse_policies_country(body: str, final_url: str | None = None) -> dict[str, Any]:
    match = re.search(r"Country version:\s*</a>\s*([^<]+?)</p>", body, re.IGNORECASE)
    if not match:
        plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)))
        match = re.search(r"Country version:\s*([A-Za-z0-9 ,.&()'/-]{2,50})", plain)
    if not match:
        return {"ok": False, "error": "未解析到服务条款国家版本", "final_url": final_url}
    country_version = html.unescape(match.group(1).strip())
    return {
        "ok": True,
        "country_version": country_version,
        "country_code": normalize_country_code(country_version),
        "final_url": final_url,
    }


def parse_play_region(body: str) -> dict[str, Any]:
    match = re.search(r'<div class="yVZQTb">([^<(]+)', body)
    if not match:
        return {"ok": False, "error": "未从商店页脚解析到地区名称"}
    region_name = html.unescape(match.group(1).strip())
    return {
        "ok": True,
        "region_name": region_name,
        "country_code": normalize_country_code(region_name),
    }


def parse_gemini_region(body: str) -> dict[str, Any]:
    match = re.search(r',2,1,200,"([A-Z]{3})"', body)
    code3 = match.group(1) if match else None
    code2 = normalize_country_code(code3) if code3 else None
    body_lower = body.lower()
    explicit_unsupported = any(
        k in body_lower
        for k in (
            "not available in your country",
            "isn’t supported",
            "isn't supported",
            "bard_not_available",
        )
    )
    if not code3 and not explicit_unsupported:
        return {"ok": False, "error": "未从页面解析到 Gemini 地区代码"}
    restricted = bool(explicit_unsupported or (code2 in GEMINI_RESTRICTED_CODES))
    return {
        "ok": True,
        "region_code3": code3,
        "country_code": code2,
        "available": not restricted,
    }


def parse_youtube_sw_data(raw_body: str) -> dict[str, Any]:
    has_google_cn = "www.google.cn" in raw_body
    raw = raw_body[4:] if raw_body.startswith(")]}'") else raw_body
    try:
        parsed = json.loads(raw.strip())
        slot = parsed[0][2][0][0]
        if not isinstance(slot, list):
            raise ValueError("sw.js_data 槽位格式非数组")
        lang = slot[0] if len(slot) > 0 else None
        country_code = slot[1] if len(slot) > 1 and isinstance(slot[1], str) else None
        seen_ip = slot[3] if len(slot) > 3 and isinstance(slot[3], str) and slot[3] else None
        return {
            "ok": True,
            "lang": lang,
            "region_code": "CN" if has_google_cn else (country_code.upper() if country_code else None),
            "seen_ip": seen_ip,
            "has_google_cn": has_google_cn,
        }
    except Exception as exc:
        if has_google_cn:
            return {
                "ok": True,
                "lang": None,
                "region_code": "CN",
                "seen_ip": None,
                "has_google_cn": True,
            }
        return {"ok": False, "error": f"解析 sw.js_data 失败: {exc}"}


def parse_youtube_premium(body: str) -> dict[str, Any]:
    return {"ok": True, "premium_available": "premiumPurchaseButtonRenderer" in body}


def parse_googlevideo_cdn(body: str) -> dict[str, Any]:
    line = body.strip().splitlines()[0] if body.strip() else ""
    match = re.search(r"(\S+)\s*=>\s*(\S+)", line)
    if not match:
        return {"ok": False, "error": f"未解析到节点映射: {line[:80]}"}
    seen_ip, node = match.group(1), match.group(2)
    iata_match = (
        re.match(r"^([a-z]{3})[0-9]", node)
        or re.match(r"^[a-z]+-([a-z]{3})[0-9]", node)
        or re.match(r"^[a-z]{2}([a-z]{3})[a-z]-[a-z0-9]+$", node)
    )
    iata = iata_match.group(1) if iata_match else None
    location = IATA_MAP.get(iata) if iata else None
    return {
        "ok": True,
        "seen_ip": seen_ip,
        "node": node,
        "iata": iata.upper() if iata else None,
        "location": location,
    }


def parse_google_maps_coords(body: str) -> dict[str, Any]:
    match = re.search(
        r"APP_INITIALIZATION_STATE=\[\[\[([0-9eE.+\-]+),([0-9eE.+\-]+),([0-9eE.+\-]+)\]",
        body,
    )
    if not match:
        return {"ok": False, "error": "未从页面解析到初始坐标"}
    lng = round(float(match.group(2)), 6)
    lat = round(float(match.group(3)), 6)
    return {
        "ok": True,
        "lat": lat,
        "lng": lng,
        "maps_url": f"https://www.google.com/maps?q={lat},{lng}",
    }


def parse_google_home(body: str, final_url: str | None = None) -> dict[str, Any]:
    has_google_cn = "www.google.cn" in body
    footer_match = re.search(
        r'<div[^>]*class="[^"]*(?:O3yKUb|uU7dJb)[^"]*"[^>]*>([^<]{2,40})</div>',
        body,
    ) or re.search(
        r'role="contentinfo"[^>]*>.*?<div[^>]*>([A-Za-z][A-Za-z \-&()]{1,35})</div>',
        body,
        re.S,
    )
    footer_country = html.unescape(footer_match.group(1).strip()) if footer_match else None
    return {
        "ok": True,
        "final_url": final_url,
        "footer_country": footer_country,
        "country_code": normalize_country_code(footer_country),
        "has_google_cn": has_google_cn,
    }


def parse_search_captcha(
    ok: bool,
    final_url: str,
    status: int | None,
    body: str,
    error: str | None = None,
) -> dict[str, Any]:
    body_lower = body.lower()
    blocked_text = any(k in body_lower for k in ("unusual traffic from", "unaddressed abuse"))
    if "/sorry/" in final_url or status == 429 or blocked_text:
        return {"ok": True, "captcha": True, "status": status, "final_url": final_url}
    if not ok:
        return {"ok": False, "error": error or f"HTTP {status}", "status": status}
    return {"ok": True, "captcha": False, "status": status, "final_url": final_url}


def parse_apple_gcc(body: str) -> dict[str, Any]:
    code = body.strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", code):
        return {"ok": False, "error": f"返回格式异常: {code[:30]}"}
    return {"ok": True, "country_code": code}


def parse_onetrust_geo(body: str) -> dict[str, Any]:
    country_m = re.search(r'"country"\s*:\s*"([^"]+)"', body)
    state_m = re.search(r'"stateName"\s*:\s*"([^"]*)"', body)
    if not country_m:
        return {"ok": False, "error": "未解析到 country 字段"}
    return {
        "ok": True,
        "country_code": country_m.group(1).strip().upper(),
        "state_name": state_m.group(1).strip() if state_m and state_m.group(1).strip() else None,
    }


def parse_cloudflare_trace(body: str) -> dict[str, Any]:
    kv = dict(line.split("=", 1) for line in body.splitlines() if "=" in line)
    colo = kv.get("colo", "").upper() or None
    return {
        "ok": True,
        "ip": kv.get("ip"),
        "country_code": kv.get("loc", "").upper() or None,
        "colo": colo,
        "colo_location": IATA_MAP.get(colo.lower()) if colo else None,
        "warp": kv.get("warp"),
    }


def parse_openai_gate(
    ok: bool,
    status: int | None,
    body: str,
    error: str | None = None,
) -> dict[str, Any]:
    body_low = (body or "").lower()
    if ok and status == 200 and "unsupported" not in body_low:
        return {"ok": True, "available": True, "status": status}
    if status in (403, 451) or "unsupported" in body_low or "country" in body_low:
        return {"ok": True, "available": False, "status": status}
    return {"ok": False, "available": False, "status": status, "error": error or f"HTTP {status}"}
