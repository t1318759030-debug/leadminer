"""
安全中间件
API Key 认证 + SSRF 防护 + 审计日志 + 请求大小限制 + 安全响应头 + CSRF + HSTS + 请求ID追踪
"""

import hmac
import ipaddress
import socket
import time
import uuid
from urllib.parse import urlparse

from fastapi import Request
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import settings

PUBLIC_PATHS = {"/health", "/", "/leads", "/dashboard", "/docs", "/openapi.json", "/redoc", "/metrics"}

SENSITIVE_PATHS = {"/api/search", "/api/export", "/api/verification"}

MAX_REQUEST_SIZE = 10 * 1024 * 1024


class APIKeyMiddleware(BaseHTTPMiddleware):
    """
    API Key 认证中间件

    在 .env 中设置 API_KEY=your-secret-key 和 API_KEY_ENABLED=true 启用。
    请求时通过 Header X-API-Key 或查询参数 api_key 传递。
    使用 hmac.compare_digest 防止时序攻击。
    """

    async def dispatch(self, request: Request, call_next):
        if not settings.API_KEY_ENABLED:
            return await call_next(request)

        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        if request.url.path.startswith("/static"):
            return await call_next(request)

        api_key = request.headers.get("X-API-Key") or request.query_params.get("api_key")
        if api_key and settings.API_KEY and hmac.compare_digest(api_key, settings.API_KEY):
            return await call_next(request)

        logger.warning(f"API Key 认证失败: path={request.url.path}, ip={request.client.host if request.client else 'unknown'}")
        return JSONResponse(
            status_code=401,
            content={"success": False, "message": "无效或缺失的 API Key，请通过 X-API-Key Header 或 api_key 参数传递"},
        )


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    请求ID追踪中间件

    - 优先使用上游传入的 X-Request-ID
    - 未传入时自动生成 UUID4
    - 将 request_id 写入响应头 X-Request-ID
    - 将 request_id 写入 request.state.request_id（向后兼容）
    - 将 request_id 注入日志上下文（通过 ContextVar）
    """

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id

        from app.observability import set_request_id
        set_request_id(request_id)

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class AuditMiddleware(BaseHTTPMiddleware):
    """
    审计日志中间件

    记录所有 API 请求的路径、方法、IP、用户ID、请求ID、耗时、状态码。
    敏感路径只记录关键词摘要，不记录完整请求体。
    """

    async def dispatch(self, request: Request, call_next):
        start_time = time.monotonic()

        response = await call_next(request)

        duration_ms = round((time.monotonic() - start_time) * 1000, 2)
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        method = request.method
        status_code = response.status_code
        request_id = getattr(request.state, "request_id", "-")

        user_id = "-"
        if getattr(settings, "JWT_ENABLED", False):
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                try:
                    from app.security.jwt import decode_access_token
                    payload = decode_access_token(auth_header[7:])
                    user_id = payload.get("sub", "-")
                except Exception:
                    user_id = "unauthenticated"

        if path in SENSITIVE_PATHS and method == "POST":
            try:
                body = await request.body()
                import json
                data = json.loads(body)
                keywords = data.get("keywords", [])
                keyword_summary = f"count={len(keywords)}, sample={keywords[:3]}" if keywords else "empty"
            except Exception:
                keyword_summary = "unreadable"
            logger.info(
                f"AUDIT | {method} {path} | ip={client_ip} | user={user_id} | "
                f"req_id={request_id} | status={status_code} | "
                f"duration={duration_ms}ms | keywords={keyword_summary}"
            )
        else:
            logger.info(
                f"AUDIT | {method} {path} | ip={client_ip} | user={user_id} | "
                f"req_id={request_id} | status={status_code} | duration={duration_ms}ms"
            )

        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """
    请求体大小限制中间件

    默认限制 10MB，防止超大请求耗尽服务器资源。
    """

    async def dispatch(self, request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH"):
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    length = int(content_length)
                    if length > MAX_REQUEST_SIZE:
                        logger.warning(f"请求体过大: {length} bytes, path={request.url.path}")
                        return JSONResponse(
                            status_code=413,
                            content={"success": False, "message": f"请求体过大，最大允许 {MAX_REQUEST_SIZE // (1024 * 1024)}MB"},
                        )
                except ValueError:
                    pass

        return await call_next(request)


PRIVATE_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
]


def _is_private_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """检查 IP 地址是否属于私有网络"""
    for network in PRIVATE_NETWORKS:
        if ip in network:
            return True
    return False


def is_private_url(url: str) -> bool:
    """
    检查 URL 是否指向私有网络地址（SSRF 防护）

    包含 DNS rebinding 防护：解析域名后再次验证 IP 地址，
    防止攻击者首次解析到公网 IP、后续解析到内网 IP 的攻击方式。
    """
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        if not hostname:
            return True

        try:
            ip = ipaddress.ip_address(hostname)
            if _is_private_ip(ip):
                return True
        except ValueError:
            pass

        dangerous_hostnames = {"localhost", "metadata.google.internal", "metadata.internal"}
        if hostname.lower() in dangerous_hostnames:
            return True

        try:
            resolved_ips = socket.getaddrinfo(hostname, None)
            for _, _, _, _, sockaddr in resolved_ips:
                resolved_ip = ipaddress.ip_address(sockaddr[0])
                if _is_private_ip(resolved_ip):
                    logger.warning(f"SSRF DNS rebinding 检测: {hostname} 解析到私有地址 {resolved_ip}")
                    return True
        except socket.gaierror:
            pass

        return False
    except Exception:
        return True


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.googleapis.com https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'"
    ),
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

HSTS_HEADER = "Strict-Transport-Security"
HSTS_VALUE = "max-age=31536000; includeSubDomains; preload"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    安全响应头中间件

    为所有响应添加安全相关的 HTTP 头，防止常见的 Web 攻击：
    - X-Content-Type-Options: 防止 MIME 类型嗅探
    - X-Frame-Options: 防止点击劫持
    - X-XSS-Protection: 启用浏览器 XSS 过滤器
    - Referrer-Policy: 控制 Referer 头泄露
    - Content-Security-Policy: 防止 XSS 和数据注入
    - Permissions-Policy: 禁用不需要的浏览器 API
    - Strict-Transport-Security: 生产环境强制 HTTPS（HSTS）
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for header_name, header_value in SECURITY_HEADERS.items():
            response.headers[header_name] = header_value
        if getattr(settings, "SECURE_COOKIES", False) or getattr(settings, "is_production", False):
            response.headers[HSTS_HEADER] = HSTS_VALUE
        return response
