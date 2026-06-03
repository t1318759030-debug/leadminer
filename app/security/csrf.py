"""
CSRF 保护模块

双重提交 Cookie 模式：服务端签发 CSRF Token 到 Cookie，
前端在状态变更请求中通过 Header 回传，服务端比对验证。
"""

import hashlib
import hmac
import secrets
import time
from typing import Optional

from fastapi import Request
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import settings

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_TOKEN_LENGTH = 32
CSRF_COOKIE_MAX_AGE = 3600

CSRF_EXEMPT_PATHS: set[str] = {
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
}

CSRF_EXEMPT_PREFIXES: tuple[str, ...] = (
    "/static",
)

SAFE_METHODS: set[str] = {"GET", "HEAD", "OPTIONS"}


def generate_csrf_token(secret: str) -> str:
    """
    生成 CSRF Token

    Token 由随机值 + 时间戳 + HMAC 签名组成，
    防止伪造和重放。

    Args:
        secret: 签名密钥

    Returns:
        格式为 "随机值.时间戳.签名" 的 Token 字符串
    """
    random_part = secrets.token_hex(CSRF_TOKEN_LENGTH)
    timestamp = str(int(time.time()))
    message = f"{random_part}.{timestamp}"
    signature = hmac.new(
        secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{message}.{signature}"


def validate_csrf_token(token: str, secret: str, max_age: int = CSRF_COOKIE_MAX_AGE) -> bool:
    """
    验证 CSRF Token 的完整性和时效性

    Args:
        token: 待验证的 Token 字符串
        secret: 签名密钥
        max_age: Token 最大存活秒数

    Returns:
        Token 是否有效
    """
    if not token:
        return False

    parts = token.split(".")
    if len(parts) != 3:
        return False

    random_part, timestamp_str, provided_signature = parts

    try:
        timestamp = int(timestamp_str)
    except ValueError:
        return False

    if time.time() - timestamp > max_age:
        return False

    message = f"{random_part}.{timestamp_str}"
    expected_signature = hmac.new(
        secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(provided_signature, expected_signature):
        return False

    return True


class CSRFMiddleware(BaseHTTPMiddleware):
    """
    CSRF 保护中间件

    双重提交 Cookie 模式：
    1. GET 请求：签发 CSRF Token 到 Cookie
    2. POST/PUT/DELETE 请求：从 Header 读取 Token 并与 Cookie 比对

    排除路径：API 文档、health、静态资源
    """

    async def dispatch(self, request: Request, call_next):
        if not settings.CSRF_ENABLED:
            return await call_next(request)

        path = request.url.path

        if path in CSRF_EXEMPT_PATHS:
            return await call_next(request)

        for prefix in CSRF_EXEMPT_PREFIXES:
            if path.startswith(prefix):
                return await call_next(request)

        if request.method in SAFE_METHODS:
            response = await call_next(request)
            self._set_csrf_cookie(response)
            return response

        cookie_token: Optional[str] = request.cookies.get(CSRF_COOKIE_NAME)
        header_token: Optional[str] = request.headers.get(CSRF_HEADER_NAME)

        if not cookie_token or not header_token:
            logger.warning(
                f"CSRF 验证失败: 缺少 Token | path={path} | "
                f"cookie={'有' if cookie_token else '无'} | header={'有' if header_token else '无'}"
            )
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "CSRF Token 缺失"},
            )

        if not hmac.compare_digest(cookie_token, header_token):
            logger.warning(f"CSRF 验证失败: Token 不匹配 | path={path}")
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "CSRF Token 验证失败"},
            )

        if not validate_csrf_token(cookie_token, settings.CSRF_SECRET):
            logger.warning(f"CSRF 验证失败: Token 无效或过期 | path={path}")
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "CSRF Token 无效或已过期"},
            )

        response = await call_next(request)
        self._set_csrf_cookie(response)
        return response

    def _set_csrf_cookie(self, response: JSONResponse) -> None:
        token = generate_csrf_token(settings.CSRF_SECRET)
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=token,
            max_age=CSRF_COOKIE_MAX_AGE,
            httponly=False,
            secure=settings.SECURE_COOKIES,
            samesite="lax",
            path="/",
        )
