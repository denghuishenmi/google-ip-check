"""跨大厂独立基准、三级归属库兜底与 OpenAI 门禁异步探针。"""

from __future__ import annotations

import json
from typing import Any

import httpx

from .client import fetch_text
from .constants import OPENAI_STATUS_URL
from .parsers import (
    parse_apple_gcc,
    parse_cloudflare_trace,
    parse_onetrust_geo,
    parse_openai_gate,
)


def _attach_latency(parsed: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    parsed["latency_ms"] = res.get("latency_ms")
    return parsed


async def lookup_ip_geo(
    client: httpx.AsyncClient,
    ip_addr: str | None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """三级归属库兜底查询：ip-api.com (含风险属性) -> ipwho.is -> ipinfo.io。"""
    fields = "status,message,query,country,countryCode,regionName,city,isp,org,as,mobile,proxy,hosting"
    geo_url = (
        f"http://ip-api.com/json/{ip_addr}?lang=zh-CN&fields={fields}"
        if ip_addr
        else f"http://ip-api.com/json/?lang=zh-CN&fields={fields}"
    )
    geo_res = await fetch_text(client, geo_url, timeout=min(timeout, 5.0))
    if geo_res.get("ok"):
        try:
            data = json.loads(geo_res["body"])
            if data.get("status") == "success":
                return {
                    "ok": True,
                    "ip": data.get("query") or ip_addr,
                    "country": data.get("country"),
                    "country_code": data.get("countryCode"),
                    "region": data.get("regionName"),
                    "city": data.get("city"),
                    "isp": data.get("isp") or data.get("org"),
                    "asn": data.get("as"),
                    "is_mobile": bool(data.get("mobile")),
                    "is_proxy": bool(data.get("proxy")),
                    "is_hosting": bool(data.get("hosting")),
                    "source": "ip-api.com",
                    "latency_ms": geo_res.get("latency_ms"),
                }
        except Exception:
            pass

    ipwho_url = f"https://ipwho.is/{ip_addr}" if ip_addr else "https://ipwho.is/"
    ipwho_res = await fetch_text(client, ipwho_url, timeout=min(timeout, 8.0))
    if ipwho_res.get("ok"):
        try:
            data = json.loads(ipwho_res["body"])
            if data.get("success") is True:
                conn = data.get("connection") or {}
                asn_val = f"AS{conn['asn']}" if conn.get("asn") else None
                org_val = conn.get("isp") or conn.get("org")
                asn_line = f"{asn_val} {org_val}".strip() if asn_val and org_val else (asn_val or org_val)
                return {
                    "ok": True,
                    "ip": data.get("ip") or ip_addr,
                    "country": data.get("country"),
                    "country_code": data.get("country_code"),
                    "region": data.get("region"),
                    "city": data.get("city"),
                    "isp": org_val,
                    "asn": asn_line,
                    "source": "ipwho.is",
                    "latency_ms": ipwho_res.get("latency_ms"),
                }
        except Exception:
            pass

    ipinfo_url = f"https://ipinfo.io/{ip_addr}/json" if ip_addr else "https://ipinfo.io/json"
    ipinfo_res = await fetch_text(client, ipinfo_url, timeout=min(timeout, 8.0))
    if ipinfo_res.get("ok"):
        try:
            data = json.loads(ipinfo_res["body"])
            if data.get("ip") or data.get("country"):
                cc = data.get("country")
                return {
                    "ok": True,
                    "ip": data.get("ip") or ip_addr,
                    "country": cc,
                    "country_code": cc,
                    "region": data.get("region"),
                    "city": data.get("city"),
                    "isp": data.get("org"),
                    "asn": data.get("org"),
                    "source": "ipinfo.io",
                    "latency_ms": ipinfo_res.get("latency_ms"),
                }
        except Exception:
            pass

    if ip_addr:
        return {"ok": True, "ip": ip_addr}
    return {"ok": False, "error": geo_res.get("error", "常规地址库查询失败")}


async def probe_current_ip(client: httpx.AsyncClient, timeout: float = 12.0) -> dict[str, Any]:
    ip_addr = None
    ipify_res = await fetch_text(client, "https://api.ipify.org?format=json", timeout=timeout)
    if ipify_res.get("ok"):
        try:
            ip_addr = json.loads(ipify_res["body"]).get("ip")
        except Exception:
            ip_addr = None
    res = await lookup_ip_geo(client, ip_addr, timeout=timeout)
    if not res.get("ok") and ipify_res.get("error"):
        res["error"] = ipify_res["error"]
    return res


async def probe_apple_gcc(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://gspe1-ssl.ls.apple.com/pep/gcc", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_apple_gcc(res["body"]), res)


async def probe_onetrust_geo(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(
        client,
        "https://geolocation.onetrust.com/cookieconsentpub/v1/geo/location",
        timeout=timeout,
    )
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_onetrust_geo(res["body"]), res)


async def probe_cloudflare_trace(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, "https://www.cloudflare.com/cdn-cgi/trace", timeout=timeout)
    if not res.get("ok"):
        return _attach_latency({"ok": False, "error": res.get("error")}, res)
    return _attach_latency(parse_cloudflare_trace(res["body"]), res)


async def probe_openai_gate(client: httpx.AsyncClient, timeout: float | None = None) -> dict[str, Any]:
    res = await fetch_text(client, OPENAI_STATUS_URL, timeout=timeout)
    parsed = parse_openai_gate(
        ok=bool(res.get("ok")),
        status=res.get("status"),
        body=res.get("body", ""),
        error=res.get("error"),
    )
    return _attach_latency(parsed, res)
