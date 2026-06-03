"""
JWT 认证模块

提供 Token 签发、验证、刷新和黑名单功能。
JWT 认证通过配置开关控制，默认关闭。
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from loguru import logger

from app.config import settings


class TokenBlacklist:
    """
    内存 Token 黑名单，TTL 自动过期

    存储已撤销的 Token jti，定期清理过期条目。
    """

    def __init__(self) -> None:
        self._blacklist: dict[str, float] = {}

    def add(self, jti: str, ttl_seconds: float) -> None:
        self._blacklist[jti] = time.monotonic() + ttl_seconds

    def is_blacklisted(self, jti: str) -> bool:
        if jti not in self._blacklist:
            return False
        if time.monotonic() > self._blacklist[jti]:
            del self._blacklist[jti]
            return False
        return True

    def cleanup(self) -> int:
        now = time.monotonic()
        expired = [jti for jti, expires_at in self._blacklist.items() if now > expires_at]
        for jti in expired:
            del self._blacklist[jti]
        return len(expired)


token_blacklist = TokenBlacklist()


def create_access_token(
    data: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    签发 JWT Access Token

    Args:
        data: 载荷数据（通常包含 sub, role 等）
        expires_delta: 过期时间增量，默认使用配置中的 JWT_EXPIRE_MINUTES

    Returns:
        编码后的 JWT 字符串
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    )
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
    })
    if "jti" not in to_encode:
        import uuid
        to_encode["jti"] = str(uuid.uuid4())
    encoded = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return encoded


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    签发 JWT Refresh Token

    Args:
        data: 载荷数据（通常包含 sub）
        expires_delta: 过期时间增量，默认 7 天

    Returns:
        编码后的 JWT 字符串
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(days=7)
    )
    import uuid
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "refresh",
        "jti": str(uuid.uuid4()),
    })
    encoded = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return encoded


def decode_access_token(token: str) -> dict[str, Any]:
    """
    解码并验证 JWT Token

    Args:
        token: JWT 字符串

    Returns:
        解码后的载荷字典

    Raises:
        HTTPException: Token 无效、过期或在黑名单中
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"无效的 Token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    jti = payload.get("jti")
    if jti and token_blacklist.is_blacklisted(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 已被撤销",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload


def revoke_token(token: str) -> bool:
    """
    撤销 Token（加入黑名单）

    Args:
        token: JWT 字符串

    Returns:
        是否成功撤销
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_exp": False},
        )
        jti = payload.get("jti")
        exp = payload.get("exp")
        if not jti:
            return False

        if exp:
            ttl = max(exp - time.time(), 0)
        else:
            ttl = settings.JWT_EXPIRE_MINUTES * 60

        token_blacklist.add(jti, ttl)
        logger.info(f"Token 已撤销: jti={jti}")
        return True
    except jwt.InvalidTokenError:
        return False


def refresh_access_token(refresh_token: str) -> str:
    """
    使用 Refresh Token 换取新的 Access Token

    Args:
        refresh_token: Refresh Token 字符串

    Returns:
        新的 Access Token 字符串

    Raises:
        HTTPException: Refresh Token 无效或不是 refresh 类型
    """
    payload = decode_access_token(refresh_token)

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的 Refresh Token",
        )

    old_jti = payload.get("jti")
    if old_jti:
        exp = payload.get("exp")
        ttl = max(exp - time.time(), 0) if exp else 7 * 24 * 3600
        token_blacklist.add(old_jti, ttl)

    new_data = {k: v for k, v in payload.items() if k not in {"exp", "iat", "type", "jti"}}
    return create_access_token(new_data)


class JWTBearer(HTTPBearer):
    """
    FastAPI 依赖类：JWT Bearer 认证

    用法:
        @router.get("/protected")
        async def protected(current_user: dict = Depends(JWTBearer())):
            ...

    JWT 认证通过 settings.JWT_ENABLED 开关控制。
    关闭时所有请求直接放行，payload 为空字典。
    """

    def __init__(self, auto_error: bool = True) -> None:
        super().__init__(auto_error=auto_error)

    async def __call__(self, request: Request) -> dict[str, Any]:
        if not settings.JWT_ENABLED:
            return {}

        credentials: Optional[HTTPAuthorizationCredentials] = await super().__call__(request)

        if not credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="缺少认证凭据",
            )

        if credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="认证方案必须是 Bearer",
            )

        payload = decode_access_token(credentials.credentials)
        return payload


jwt_bearer = JWTBearer()
