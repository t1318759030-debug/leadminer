"""
CSRF 保护模块单元测试

覆盖 Token 生成、验证和 CSRFMiddleware 中间件行为。
"""

import hashlib
import hmac
import time
from unittest.mock import patch, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from app.security.csrf import (
    CSRF_COOKIE_NAME,
    CSRF_COOKIE_MAX_AGE,
    CSRF_HEADER_NAME,
    CSRFMiddleware,
    generate_csrf_token,
    validate_csrf_token,
)


@pytest.fixture
def csrf_secret():
    """测试用 CSRF 密钥"""
    return "test-csrf-secret-key-for-testing"


class TestGenerateCsrfToken:
    """CSRF Token 生成测试"""

    def test_generate_csrf_token_format(self, csrf_secret):
        """生成的 token 格式为 '随机值.时间戳.签名'，包含三段"""
        token = generate_csrf_token(csrf_secret)

        parts = token.split(".")
        assert len(parts) == 3

        random_part, timestamp_str, signature = parts
        assert len(random_part) == 64
        assert timestamp_str.isdigit()
        assert len(signature) == 64

    def test_generate_csrf_token_unique(self, csrf_secret):
        """每次生成的 token 不同"""
        token1 = generate_csrf_token(csrf_secret)
        token2 = generate_csrf_token(csrf_secret)

        assert token1 != token2


class TestValidateCsrfToken:
    """CSRF Token 验证测试"""

    def test_validate_csrf_token_valid(self, csrf_secret):
        """有效 token 验证通过"""
        token = generate_csrf_token(csrf_secret)

        assert validate_csrf_token(token, csrf_secret) is True

    def test_validate_csrf_token_expired(self, csrf_secret):
        """过期 token 验证失败"""
        random_part = "a" * 64
        old_timestamp = str(int(time.time()) - CSRF_COOKIE_MAX_AGE - 100)
        message = f"{random_part}.{old_timestamp}"
        signature = hmac.new(
            csrf_secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        token = f"{message}.{signature}"

        assert validate_csrf_token(token, csrf_secret) is False

    def test_validate_csrf_token_tampered(self, csrf_secret):
        """篡改的 token 验证失败"""
        token = generate_csrf_token(csrf_secret)
        parts = token.split(".")
        tampered_random = "b" * 64
        tampered_token = f"{tampered_random}.{parts[1]}.{parts[2]}"

        assert validate_csrf_token(tampered_token, csrf_secret) is False

    def test_validate_csrf_token_empty(self, csrf_secret):
        """空 token 验证失败"""
        assert validate_csrf_token("", csrf_secret) is False

    def test_validate_csrf_token_wrong_secret(self, csrf_secret):
        """用错误密钥验证失败"""
        token = generate_csrf_token(csrf_secret)

        assert validate_csrf_token(token, "wrong-secret") is False


class TestCSRFMiddleware:
    """CSRF 中间件测试"""

    @pytest.fixture
    def app(self):
        """创建带 CSRF 中间件的测试 FastAPI 应用"""
        app = FastAPI()

        @app.get("/test-safe")
        async def safe_endpoint():
            return {"method": "GET"}

        @app.post("/test-unsafe")
        async def unsafe_endpoint():
            return {"method": "POST"}

        @app.get("/health")
        async def health_endpoint():
            return {"status": "ok"}

        @app.get("/static/style.css")
        async def static_endpoint():
            return {"type": "css"}

        app.add_middleware(CSRFMiddleware)
        return app

    @pytest.fixture
    def client(self, app):
        """测试客户端"""
        return TestClient(app)

    def test_csrf_middleware_safe_methods(self, client):
        """GET 请求自动设置 CSRF cookie"""
        with patch("app.security.csrf.settings") as mock_settings:
            mock_settings.CSRF_ENABLED = True
            mock_settings.CSRF_SECRET = "test-secret"
            mock_settings.SECURE_COOKIES = False

            response = client.get("/test-safe")

        assert response.status_code == 200
        assert CSRF_COOKIE_NAME in response.cookies

    def test_csrf_middleware_unsafe_missing_token(self, client):
        """POST 请求缺少 CSRF token 返回 403"""
        with patch("app.security.csrf.settings") as mock_settings:
            mock_settings.CSRF_ENABLED = True
            mock_settings.CSRF_SECRET = "test-secret"
            mock_settings.SECURE_COOKIES = False

            response = client.post("/test-unsafe")

        assert response.status_code == 403
        assert "缺失" in response.json()["message"]

    def test_csrf_middleware_unsafe_valid_token(self, client):
        """POST 请求携带有效 CSRF token 通过验证"""
        with patch("app.security.csrf.settings") as mock_settings:
            mock_settings.CSRF_ENABLED = True
            mock_settings.CSRF_SECRET = "test-secret"
            mock_settings.SECURE_COOKIES = False

            get_response = client.get("/test-safe")
            csrf_cookie = get_response.cookies.get(CSRF_COOKIE_NAME)

            response = client.post(
                "/test-unsafe",
                headers={CSRF_HEADER_NAME: csrf_cookie},
                cookies={CSRF_COOKIE_NAME: csrf_cookie},
            )

        assert response.status_code == 200

    def test_csrf_middleware_exempt_paths(self, client):
        """豁免路径（/health）不验证 CSRF"""
        with patch("app.security.csrf.settings") as mock_settings:
            mock_settings.CSRF_ENABLED = True
            mock_settings.CSRF_SECRET = "test-secret"
            mock_settings.SECURE_COOKIES = False

            response = client.get("/health")

        assert response.status_code == 200

    def test_csrf_middleware_disabled(self, client):
        """CSRF 禁用时不验证，请求直接通过"""
        with patch("app.security.csrf.settings") as mock_settings:
            mock_settings.CSRF_ENABLED = False
            mock_settings.CSRF_SECRET = "test-secret"
            mock_settings.SECURE_COOKIES = False

            response = client.post("/test-unsafe")

        assert response.status_code == 200
