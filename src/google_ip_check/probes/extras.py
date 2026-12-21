"""方案 1（App Engine 回显）与方案 2（Maps Geolocation 官方接口）异步探针。"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

import httpx

from ..privacy import redact_url_secrets
from .client import fetch_text
from .constants import MAPS_GEOLOCATION_ENDPOINT


async def check_via_appengine(
    client: httpx.AsyncClient,
    url: str,
    timeout: float = 15.0,
) -> dict[str, Any]:
    res = await fetch_text(
        client,
        url,
        timeout=timeout,
        extra_headers={"Accept": "application/json"},
    )
    if not res.get("ok"):
        detail = (res.get("body") or "")[:300]
        err = f"{res.get('error')}: {detail}" if detail else res.get("error")
        return {"ok": False, "error": err, "latency_ms": res.get("latency_ms")}
    try:
        data = json.loads(res["body"])
        return {"ok": True, "status": res.get("status"), "data": data, "latency_ms": res.get("latency_ms")}
    except Exception as exc:
        return {"ok": False, "error": f"解析回显 JSON 失败: {exc}", "latency_ms": res.get("latency_ms")}


async def check_via_maps_geolocation(
    client: httpx.AsyncClient,
    api_key: str,
    timeout: float = 15.0,
) -> dict[str, Any]:
    url = f"{MAPS_GEOLOCATION_ENDPOINT}?{urllib.parse.urlencode({'key': api_key})}"
    res = await fetch_text(
        client,
        url,
        method="POST",
        timeout=timeout,
        json_body={"considerIp": True},
    )
    if not res.get("ok"):
        raw_err = res.get("body") or ""
        msg = res.get("error") or "未知错误"
        if raw_err:
            try:
                err_json = json.loads(raw_err)
                msg = f"{res.get('error')}: {err_json.get('error', {}).get('message', raw_err)}"
            except Exception:
                msg = f"{res.get('error')}: {raw_err[:200]}"
        safe_msg = redact_url_secrets(str(msg), extra_secrets=[api_key]) or "未知错误"
        return {"ok": False, "error": safe_msg, "latency_ms": res.get("latency_ms")}
    try:
        data = json.loads(res["body"])
        loc = data.get("location", {})
        lat = loc.get("lat")
        lng = loc.get("lng")
        return {
            "ok": True,
            "lat": lat,
            "lng": lng,
            "accuracy_meters": data.get("accuracy"),
            "maps_url": f"https://www.google.com/maps?q={lat},{lng}" if lat is not None and lng is not None else None,
            "raw": data,
            "latency_ms": res.get("latency_ms"),
        }
    except Exception as exc:
        safe_exc = redact_url_secrets(str(exc), extra_secrets=[api_key])
        return {"ok": False, "error": f"解析地理定位结果失败: {safe_exc}", "latency_ms": res.get("latency_ms")}
