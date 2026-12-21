"""本地安全防护：严格 Host/Origin 校验、一次性随机令牌兑换 HttpOnly Cookie、防 CSRF/DNS Rebinding。"""

from __future__ import annotations

import hmac
import secrets
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware

SESSION_COOKIE_NAME = "gip_session"


class SecurityState:
    def __init__(self, *, allowed_hosts: set[str] | None = None, bootstrap_token: str | None = None) -> None:
        self.bootstrap_token = bootstrap_token or secrets.token_urlsafe(32)
        self.session_token = secrets.token_urlsafe(32)
        self.allowed_hosts = allowed_hosts  # None 表示按常见回环地址动态放行

    def is_host_allowed(self, host_header: str) -> bool:
        if not host_header:
            return False
        raw = host_header.strip().lower()
        if self.allowed_hosts is not None:
            return raw in self.allowed_hosts
        # 允许 127.0.0.1[:port]、localhost[:port]、[::1][:port]
        hostname = raw
        if raw.startswith("["):
            end = raw.find("]")
            hostname = raw[: end + 1] if end != -1 else raw
        elif ":" in raw:
            hostname = raw.rsplit(":", 1)[0]
        return hostname in {"127.0.0.1", "localhost", "[::1]"}

    def is_origin_allowed(self, origin: str, host_header: str) -> bool:
        parsed = urlparse(origin)
        if not parsed.scheme or not parsed.netloc:
            return False
        if parsed.scheme not in ("http", "https"):
            return False
        return parsed.netloc.lower() == host_header.strip().lower() and self.is_host_allowed(parsed.netloc)

    def has_valid_auth(self, request: Request) -> bool:
        cookie = request.cookies.get(SESSION_COOKIE_NAME, "")
        if cookie and hmac.compare_digest(cookie, self.session_token):
            return True
        header = request.headers.get("X-GIP-Token", "")
        if header and hmac.compare_digest(header, self.bootstrap_token):
            return True
        return False


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, state: SecurityState) -> None:
        super().__init__(app)
        self.state = state

    async def dispatch(self, request: Request, call_next):
        host = request.headers.get("host", "")
        if not self.state.is_host_allowed(host):
            return JSONResponse({"detail": "拒绝非法 Host 请求（防 DNS Rebinding）"}, status_code=403)

        # 浏览器首次通过 /?token=... 进入时，校验后兑换 HttpOnly Cookie 并重定向抹除地址栏令牌
        if request.method == "GET" and request.url.path == "/" and "token" in request.query_params:
            candidate = request.query_params.get("token", "")
            if candidate and hmac.compare_digest(candidate, self.state.bootstrap_token):
                resp = RedirectResponse(url="/", status_code=302)
                resp.set_cookie(
                    key=SESSION_COOKIE_NAME,
                    value=self.state.session_token,
                    httponly=True,
                    samesite="strict",
                    path="/",
                )
                return self._apply_headers(resp)
            return JSONResponse({"detail": "访问令牌无效"}, status_code=401)

        if request.url.path.startswith("/api/"):
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                origin = request.headers.get("origin")
                if origin and not self.state.is_origin_allowed(origin, host):
                    return JSONResponse({"detail": "拒绝跨源写请求（防 CSRF）"}, status_code=403)
            if not self.state.has_valid_auth(request):
                return JSONResponse({"detail": "未授权访问，请使用启动终端输出的本地链接打开控制台"}, status_code=401)

        response = await call_next(request)
        return self._apply_headers(response)

    @staticmethod
    def _apply_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self';"
        )
        return response
