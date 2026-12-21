"""异步 httpx 连接池工厂与统一请求封装（替代 Windows curl.exe 进程风暴，支持秒级取消）。"""

from __future__ import annotations

import asyncio
import ssl
import time
from typing import Any

import httpx

from .constants import USER_AGENT


def friendly_net_error(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return f"请求超时 ({type(exc).__name__})"
    if isinstance(exc, httpx.ConnectError):
        msg = str(exc)
        if "SSL" in msg or "CERTIFICATE" in msg.upper() or isinstance(exc.__cause__, ssl.SSLError):
            return "TLS 握手失败（可能被代理拦截或重置）"
        return f"连接失败: {msg}"
    if isinstance(exc, httpx.ProxyError):
        return f"代理连接异常: {exc}"
    if isinstance(exc, FileNotFoundError):
        return "连接被代理拦截或重置（可能命中广告拦截规则）"
    return str(exc)


def create_async_client(
    proxy: str | None = None,
    timeout: float = 15.0,
    max_connections: int = 20,
    max_keepalive: int = 10,
    trust_env: bool = True,
) -> httpx.AsyncClient:
    """构建带连接复用的异步客户端；若显式传入 proxy，则忽略系统环境代理干扰。"""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    }
    limits = httpx.Limits(
        max_connections=max_connections,
        max_keepalive_connections=max_keepalive,
    )
    return httpx.AsyncClient(
        proxy=proxy if proxy else None,
        trust_env=trust_env if not proxy else False,
        follow_redirects=True,
        timeout=httpx.Timeout(timeout),
        limits=limits,
        headers=headers,
    )


async def fetch_text(
    client: httpx.AsyncClient,
    url: str,
    *,
    method: str = "GET",
    timeout: float | None = None,
    content: bytes | None = None,
    json_body: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """执行单次 HTTP 请求并返回结构化结果（保留耗时，严禁吞掉 CancelledError）。"""
    t0 = time.perf_counter()
    try:
        kwargs: dict[str, Any] = {}
        if timeout is not None:
            kwargs["timeout"] = httpx.Timeout(timeout)
        if content is not None:
            kwargs["content"] = content
        if json_body is not None:
            kwargs["json"] = json_body
        if extra_headers:
            kwargs["headers"] = extra_headers

        resp = await client.request(method, url, **kwargs)
        latency_ms = int((time.perf_counter() - t0) * 1000)
        body = resp.text
        final_url = str(resp.url)
        if resp.status_code >= 400:
            return {
                "ok": False,
                "status": resp.status_code,
                "final_url": final_url,
                "error": f"HTTP {resp.status_code}",
                "body": body,
                "latency_ms": latency_ms,
            }
        return {
            "ok": True,
            "status": resp.status_code,
            "final_url": final_url,
            "body": body,
            "latency_ms": latency_ms,
        }
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "status": None,
            "final_url": url,
            "error": friendly_net_error(exc),
            "body": "",
            "latency_ms": latency_ms,
        }
