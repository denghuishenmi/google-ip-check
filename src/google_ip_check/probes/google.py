"""谷歌全系异步探针（单出口与批量检测完全共用同一套函数）。"""

from __future__ import annotations

from typing import Any

import httpx

from .client import fetch_text
from .constants import YOUTUBE_MWEB_CLIENT_VERSION
from .parsers import (
    parse_accounts_region,
    parse_gemini_region,
    parse_google_home,
    parse_google_maps_coords,
    parse_googlevideo_cdn,
    parse_play_region,
    parse_policies_country,
    parse_search_captcha,
    parse_youtube_premium,
    parse_youtube_sw_data,
)


def _attach_latency(parsed: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    parsed["latency_ms"] = res.get("latency_ms")
    return parsed


async def probe_google_accounts(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(
        client,
        "https://accounts.google.com/v3/signin/identifier?flowName=GlifSetupAndroid",
        timeout=timeout,
    )
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_accounts_region(res["body"]), res)


async def probe_google_policies(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://policies.google.com/terms?hl=en", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_policies_country(res["body"], res.get("final_url")), res)


async def probe_google_play(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(
        client,
        "https://play.google.com/",
        timeout=timeout,
        extra_headers={
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_play_region(res["body"]), res)


async def probe_google_gemini(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://gemini.google.com", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_gemini_region(res["body"]), res)


async def probe_youtube_sw_data(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://www.youtube.com/sw.js_data", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_youtube_sw_data(res["body"]), res)


async def probe_youtube_premium(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    payload = {
        "context": {
            "client": {
                "clientName": "MWEB",
                "clientVersion": YOUTUBE_MWEB_CLIENT_VERSION,
                "hl": "en",
                "gl": "US",
            }
        },
        "browseId": "SPunlimited",
    }
    res = await fetch_text(
        client,
        "https://www.youtube.com/youtubei/v1/browse",
        method="POST",
        timeout=timeout,
        json_body=payload,
    )
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_youtube_premium(res["body"]), res)


async def probe_googlevideo_cdn(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(
        client,
        "https://redirector.googlevideo.com/report_mapping?di=no",
        timeout=timeout,
    )
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_googlevideo_cdn(res["body"]), res)


async def probe_google_maps_coords(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://www.google.com/maps?hl=en", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_google_maps_coords(res["body"]), res)


async def probe_google_home(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://www.google.com/?hl=en", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error"), "final_url": res.get("final_url")}, res)
    return _attach_latency(parse_google_home(res["body"], res.get("final_url")), res)


async def probe_google_search_captcha(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(
        client,
        "https://www.google.com/search?q=cats",
        timeout=timeout,
        extra_headers={"Cookie": "SOCS=CAI"},
    )
    parsed = parse_search_captcha(
        ok=bool(res.get("ok")),
        final_url=res.get("final_url", ""),
        status=res.get("status"),
        body=res.get("body", ""),
        error=res.get("error"),
    )
    return _attach_latency(parsed, res)
