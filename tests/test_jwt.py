"""
JWT 认证模块单元测试

覆盖 Token 签发、验证、刷新、黑名单和 JWTBearer 依赖类。
"""

import time
from datetime import timedelta

import jwt
import pytest
from fastapi import HTTPException
from unittest.mock import patch, MagicMock

from app.config import settings
from app.security.jwt import (
    TokenBlacklist,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    refresh_access_token,
    revoke_token,
    token_blacklist,
    JWTBearer,
)


@pytest.fixture(autouse=True)
def _reset_blacklist():
    """每个测试前重置全局黑名单"""
    token_blacklist._blacklist.clear()
    yield
    token_blacklist._blacklist.clear()


class TestCreateAccessToken:
    """创建 Access Token 测试"""

    def test_create_access_token(self):
        """创建 access token 成功，载荷包含必要字段"""
        data = {"sub": "user123", "role": "admin"}
        token = create_access_token(data)

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )

        assert payload["sub"] == "user123"
        assert payload["role"] == "admin"
        assert payload["type"] == "access"
        assert "exp" in payload
        assert "iat" in payload
        assert "jti" in payload

    def test_create_access_token_custom_expiry(self):
        """自定义过期时间生效"""
        data = {"sub": "user123"}
        delta = timedelta(minutes=5)
        token = create_access_token(data, expires_delta=delta)

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )

        assert payload["exp"] - payload["iat"] == 300

    def test_create_access_token_preserves_jti(self):
        """传入的 jti 不会被覆盖"""
        data = {"sub": "user123", "jti": "custom-jti"}
        token = create_access_token(data)

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )

        assert payload["jti"] == "custom-jti"


class TestCreateRefreshToken:
    """创建 Refresh Token 测试"""

    def test_create_refresh_token(self):
        """创建 refresh token 成功，类型为 refresh"""
        data = {"sub": "user123"}
        token = create_refresh_token(data)

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )

        assert payload["sub"] == "user123"
        assert payload["type"] == "refresh"
        assert "jti" in payload
        assert "exp" in payload

    def test_create_refresh_token_default_expiry(self):
        """refresh token 默认过期时间为 7 天"""
        data = {"sub": "user123"}
        token = create_refresh_token(data)

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )

        duration = payload["exp"] - payload["iat"]
        assert 7 * 24 * 3600 - 5 <= duration <= 7 * 24 * 3600 + 5


class TestDecodeAccessToken:
    """解码验证 Token 测试"""

    def test_decode_access_token_valid(self):
        """解码有效 token 返回完整载荷"""
        data = {"sub": "user123", "role": "admin"}
        token = create_access_token(data)

        payload = decode_access_token(token)

        assert payload["sub"] == "user123"
        assert payload["role"] == "admin"

    def test_decode_access_token_expired(self):
        """过期 token 抛出 401"""
        data = {"sub": "user123"}
        token = create_access_token(data, expires_delta=timedelta(seconds=-1))

        with pytest.raises(HTTPException) as exc_info:
            decode_access_token(token)

        assert exc_info.value.status_code == 401
        assert "过期" in exc_info.value.detail

    def test_decode_access_token_invalid(self):
        """无效 token 抛出 401"""
        with pytest.raises(HTTPException) as exc_info:
            decode_access_token("invalid.token.string")

        assert exc_info.value.status_code == 401
        assert "无效" in exc_info.value.detail

    def test_decode_access_token_blacklisted(self):
        """黑名单中的 token 抛出 401"""
        data = {"sub": "user123"}
        token = create_access_token(data)

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        jti = payload["jti"]
        token_blacklist.add(jti, 3600)

        with pytest.raises(HTTPException) as exc_info:
            decode_access_token(token)

        assert exc_info.value.status_code == 401
        assert "撤销" in exc_info.value.detail


class TestRevokeToken:
    """撤销 Token 测试"""

    def test_revoke_token(self):
        """撤销有效 token 成功返回 True"""
        data = {"sub": "user123"}
        token = create_access_token(data)

        result = revoke_token(token)

        assert result is True

        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        assert token_blacklist.is_blacklisted(payload["jti"])

    def test_revoke_token_invalid(self):
        """撤销无效 token 返回 False"""
        result = revoke_token("not.a.valid.token")

        assert result is False


class TestRefreshAccessToken:
    """刷新 Token 测试"""

    def test_refresh_access_token(self):
        """使用 refresh token 换取新的 access token"""
        data = {"sub": "user123"}
        refresh = create_refresh_token(data)

        new_token = refresh_access_token(refresh)

        new_payload = jwt.decode(
            new_token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )

        assert new_payload["sub"] == "user123"
        assert new_payload["type"] == "access"

    def test_refresh_access_token_wrong_type(self):
        """使用 access token 刷新失败，抛出 401"""
        data = {"sub": "user123"}
        access = create_access_token(data)

        with pytest.raises(HTTPException) as exc_info:
            refresh_access_token(access)

        assert exc_info.value.status_code == 401
        assert "Refresh" in exc_info.value.detail


class TestTokenBlacklist:
    """Token 黑名单测试"""

    def test_token_blacklist_cleanup(self):
        """黑名单自动清理过期条目"""
        bl = TokenBlacklist()
        bl.add("jti1", 0.01)
        bl.add("jti2", 3600)

        time.sleep(0.02)

        cleaned = bl.cleanup()

        assert cleaned == 1
        assert not bl.is_blacklisted("jti1")
        assert bl.is_blacklisted("jti2")


class TestJWTBearer:
    """JWTBearer 依赖类测试"""

    @pytest.mark.asyncio
    async def test_jwt_bearer_disabled(self):
        """JWT 禁用时直接放行，返回空字典"""
        bearer = JWTBearer()
        mock_request = MagicMock()

        with patch("app.security.jwt.settings") as mock_settings:
            mock_settings.JWT_ENABLED = False
            result = await bearer(mock_request)

        assert result == {}

    @pytest.mark.asyncio
    async def test_jwt_bearer_enabled(self):
        """JWT 启用时验证 Bearer token 并返回载荷"""
        data = {"sub": "user123"}
        token = create_access_token(data)

        mock_credentials = MagicMock()
        mock_credentials.scheme = "Bearer"
        mock_credentials.credentials = token

        mock_request = MagicMock()

        with patch("app.security.jwt.settings") as mock_settings:
            mock_settings.JWT_ENABLED = True
            mock_settings.JWT_SECRET = settings.JWT_SECRET
            mock_settings.JWT_ALGORITHM = settings.JWT_ALGORITHM

            with patch(
                "fastapi.security.HTTPBearer.__call__",
                return_value=mock_credentials,
            ):
                bearer = JWTBearer()
                result = await bearer(mock_request)

        assert result["sub"] == "user123"
