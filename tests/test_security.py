"""
安全测试

验证 JWT、CSRF、安全头、SSRF 防护、请求大小限制等安全机制。
使用单一 TestClient 避免事件循环冲突，中间件逻辑通过直接调用测试。
"""

import hashlib
import hmac
import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import Settings, settings
from app.security.csrf import (
    CSRF_COOKIE_MAX_AGE,
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    CSRFMiddleware,
    generate_csrf_token,
    validate_csrf_token,
)
from app.security.jwt import (
    create_access_token,
    decode_access_token,
    token_blacklist,
)
from app.middleware import (
    MAX_REQUEST_SIZE,
    PUBLIC_PATHS,
    SECURITY_HEADERS,
    APIKeyMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    is_private_url,
)


class TestNoHardcodedSecrets:
    """检查代码中没有硬编码密钥"""

    SECRET_PATTERNS = [
        (re.compile(r'(?:password|passwd|pwd)\s*=\s*["\'][^"\']{4,}["\']', re.I), "硬编码密码"),
        (re.compile(r'(?:api_key|apikey|api-key)\s*=\s*["\'][^"\']{8,}["\']', re.I), "硬编码 API Key"),
        (re.compile(r'(?:secret|token)\s*=\s*["\'][^"\']{8,}["\']', re.I), "硬编码密钥/Token"),
    ]

    SKIP_PATTERNS = [
        "generate_secret_key",
        "change-me-in-production",
        "test-secret",
        "example",
        "placeholder",
        "your-secret",
        "environ",
        "os.getenv",
        "settings.",
        "Field(",
        "Optional[",
        "None",
        "model_config",
        "csrf_token",
        "token_hex",
        "token_urlsafe",
    ]

    def test_no_hardcoded_secrets(self):
        """扫描源代码，确保没有硬编码的密钥、密码或 Token"""
        src_dir = Path(__file__).parent.parent / "app"
        violations = []

        for py_file in src_dir.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8", errors="ignore")
            for pattern, desc in self.SECRET_PATTERNS:
                for match in pattern.finditer(content):
                    matched_text = match.group(0)
                    if any(skip in matched_text for skip in self.SKIP_PATTERNS):
                        continue
                    line_num = content[:match.start()].count("\n") + 1
                    violations.append(
                        f"{desc} @ {py_file.relative_to(src_dir.parent)}:{line_num} → {matched_text[:60]}"
                    )

        assert len(violations) == 0, (
            f"发现 {len(violations)} 处疑似硬编码密钥:\n" + "\n".join(violations)
        )


class TestCSRFTokenSecurity:
    """CSRF Token 安全属性测试"""

    def test_csrf_token_hmac_signature(self):
        """CSRF Token 的 HMAC 签名不可伪造：用错误密钥验证应失败"""
        secret = "correct-secret-key"
        token = generate_csrf_token(secret)

        assert validate_csrf_token(token, secret) is True
        assert validate_csrf_token(token, "wrong-secret-key") is False

    def test_csrf_token_expiry(self):
        """CSRF Token 过期后无效"""
        secret = "test-secret"
        token = generate_csrf_token(secret)

        assert validate_csrf_token(token, secret, max_age=3600) is True
        assert validate_csrf_token(token, secret, max_age=0) is False

    def test_csrf_token_tampered_invalid(self):
        """篡改 Token 任意部分后验证失败"""
        secret = "test-secret"
        token = generate_csrf_token(secret)
        parts = token.split(".")
        assert len(parts) == 3

        tampered_random = "a" * 64 + "." + parts[1] + "." + parts[2]
        assert validate_csrf_token(tampered_random, secret) is False

        tampered_sig = parts[0] + "." + parts[1] + "." + "f" * 64
        assert validate_csrf_token(tampered_sig, secret) is False

    def test_csrf_token_format_validation(self):
        """格式错误的 Token 验证失败"""
        secret = "test-secret"
        assert validate_csrf_token("", secret) is False
        assert validate_csrf_token("only.one.dot", secret) is False
        assert validate_csrf_token("a.b.c.d", secret) is False
        assert validate_csrf_token("random.timestamp.not-a-hex-signature", secret) is False

    def test_csrf_middleware_rejects_missing_token(self):
        """CSRF 中间件拒绝缺少 Token 的状态变更请求"""
        mini_app = FastAPI()
        mini_app.add_middleware(CSRFMiddleware)

        @mini_app.post("/api/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", "test-csrf-secret"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.post("/api/test", json={"data": "test"})
                assert resp.status_code == 403
                assert "CSRF" in resp.json()["message"]

    def test_csrf_middleware_allows_safe_methods(self):
        """CSRF 中间件允许 GET 请求（安全方法）"""
        mini_app = FastAPI()
        mini_app.add_middleware(CSRFMiddleware)

        @mini_app.get("/api/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", "test-csrf-secret"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.get("/api/test")
                assert resp.status_code == 200

    def test_csrf_middleware_valid_token_passes(self):
        """CSRF 中间件通过正确 Token 的请求"""
        secret = "test-csrf-secret"
        mini_app = FastAPI()
        mini_app.add_middleware(CSRFMiddleware)

        @mini_app.post("/api/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", secret):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                get_resp = c.get("/api/test")
                csrf_cookie = get_resp.cookies.get(CSRF_COOKIE_NAME)
                assert csrf_cookie is not None

                post_resp = c.post(
                    "/api/test",
                    json={"data": "test"},
                    headers={CSRF_HEADER_NAME: csrf_cookie},
                )
                assert post_resp.status_code == 200


class TestJWTCSRFKeySeparation:
    """JWT 和 CSRF 使用不同密钥"""

    def test_jwt_secret_separate_from_csrf(self):
        """JWT_SECRET 和 CSRF_SECRET 必须是不同的值"""
        assert settings.JWT_SECRET != settings.CSRF_SECRET, (
            "JWT_SECRET 和 CSRF_SECRET 不能使用相同的密钥，"
            "否则 CSRF Token 泄露会导致 JWT 伪造"
        )


class TestSecurityHeaders:
    """安全响应头测试"""

    @pytest.mark.parametrize("header_name,expected_value", SECURITY_HEADERS.items())
    def test_security_header_present(self, client, header_name, expected_value):
        """所有响应包含安全头"""
        resp = client.get("/health/live")
        assert resp.headers.get(header_name) == expected_value, (
            f"缺少安全头 {header_name}，期望值: {expected_value}"
        )

    def test_hsts_header_when_secure_cookies(self):
        """启用 SECURE_COOKIES 时包含 HSTS 头"""
        mini_app = FastAPI()
        mini_app.add_middleware(SecurityHeadersMiddleware)

        @mini_app.get("/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.SECURE_COOKIES", True):
            with TestClient(mini_app) as c:
                resp = c.get("/test")
                assert "Strict-Transport-Security" in resp.headers
                assert "max-age=31536000" in resp.headers["Strict-Transport-Security"]

    def test_security_headers_middleware_directly(self):
        """直接测试安全头中间件添加所有头"""
        mini_app = FastAPI()
        mini_app.add_middleware(SecurityHeadersMiddleware)

        @mini_app.get("/test")
        async def test_endpoint():
            return {"ok": True}

        with TestClient(mini_app) as c:
            resp = c.get("/test")
            for header_name, expected_value in SECURITY_HEADERS.items():
                assert resp.headers.get(header_name) == expected_value


class TestCORSHeaders:
    """CORS 配置测试"""

    def test_cors_allowed_origin(self, client):
        """允许的源可以跨域访问"""
        resp = client.options(
            "/health/live",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"

    def test_cors_disallowed_origin(self, client):
        """不在白名单的源不允许跨域访问"""
        resp = client.options(
            "/health/live",
            headers={
                "Origin": "http://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.headers.get("access-control-allow-origin") != "http://evil.example.com"

    def test_cors_allows_csrf_header(self, client):
        """CORS 允许 X-CSRF-Token 头"""
        resp = client.options(
            "/health/live",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Headers": "X-CSRF-Token",
                "Access-Control-Request-Method": "POST",
            },
        )
        allowed_headers = resp.headers.get("access-control-allow-headers", "")
        assert "x-csrf-token" in allowed_headers.lower(), (
            f"CORS 应允许 X-CSRF-Token 头，实际允许: {allowed_headers}"
        )


class TestRequestSizeLimit:
    """请求大小限制测试"""

    def test_request_size_limit_rejects_oversized(self):
        """超过 10MB 的请求被拒绝"""
        mini_app = FastAPI()
        mini_app.add_middleware(RequestSizeLimitMiddleware)

        @mini_app.post("/test")
        async def test_endpoint():
            return {"ok": True}

        with TestClient(mini_app, raise_server_exceptions=False) as c:
            resp = c.post(
                "/test",
                content=b"x" * 100,
                headers={"Content-Length": str(MAX_REQUEST_SIZE + 1)},
            )
            assert resp.status_code == 413

    def test_request_size_limit_allows_normal(self, client):
        """正常大小的请求不被拒绝"""
        resp = client.post(
            "/api/search/",
            json={"keywords": ["test"]},
        )
        assert resp.status_code != 413


class TestAPIKeyAuthentication:
    """API Key 认证测试"""

    def test_api_key_rejects_missing_key(self):
        """缺少 API Key 时拒绝访问受保护路径"""
        mini_app = FastAPI()
        mini_app.add_middleware(APIKeyMiddleware)

        @mini_app.post("/api/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.API_KEY_ENABLED", True), \
             patch("app.config.settings.API_KEY", "my-secret-key"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.post("/api/test", json={"data": "test"})
                assert resp.status_code == 401

    def test_api_key_rejects_wrong_key(self):
        """错误的 API Key 拒绝访问"""
        mini_app = FastAPI()
        mini_app.add_middleware(APIKeyMiddleware)

        @mini_app.post("/api/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.API_KEY_ENABLED", True), \
             patch("app.config.settings.API_KEY", "my-secret-key"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.post(
                    "/api/test",
                    json={"data": "test"},
                    headers={"X-API-Key": "wrong-key"},
                )
                assert resp.status_code == 401

    def test_api_key_accepts_correct_key(self):
        """正确的 API Key 允许访问"""
        mini_app = FastAPI()
        mini_app.add_middleware(APIKeyMiddleware)

        @mini_app.post("/api/test")
        async def test_endpoint():
            return {"ok": True}

        with patch("app.config.settings.API_KEY_ENABLED", True), \
             patch("app.config.settings.API_KEY", "my-secret-key"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.post(
                    "/api/test",
                    json={"data": "test"},
                    headers={"X-API-Key": "my-secret-key"},
                )
                assert resp.status_code == 200

    def test_api_key_allows_public_paths(self):
        """公开路径不需要 API Key"""
        mini_app = FastAPI()
        mini_app.add_middleware(APIKeyMiddleware)

        @mini_app.get("/")
        async def test_endpoint():
            return {"status": "ok"}

        with patch("app.config.settings.API_KEY_ENABLED", True), \
             patch("app.config.settings.API_KEY", "my-secret-key"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.get("/")
                assert resp.status_code == 200

    def test_api_key_uses_constant_time_comparison(self):
        """API Key 使用 hmac.compare_digest 防止时序攻击"""
        import inspect
        source = inspect.getsource(APIKeyMiddleware.dispatch)
        assert "compare_digest" in source, (
            "API Key 比较应使用 hmac.compare_digest 防止时序攻击"
        )


class TestSSRFProtection:
    """SSRF 防护测试"""

    @pytest.mark.parametrize("url", [
        "http://127.0.0.1/admin",
        "http://10.0.0.1/internal",
        "http://172.16.0.1/secret",
        "http://192.168.1.1/config",
        "http://169.254.169.254/metadata",
        "http://localhost/etc/passwd",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://metadata.internal/",
    ])
    def test_private_url_blocked(self, url):
        """私有网络 URL 被阻止"""
        assert is_private_url(url) is True, f"应阻止私有网络 URL: {url}"

    @pytest.mark.parametrize("url", [
        "https://www.baidu.com",
        "https://api.example.com/data",
        "https://github.com/org/repo",
    ])
    def test_public_url_allowed(self, url):
        """公网 URL 不被阻止"""
        assert is_private_url(url) is False, f"不应阻止公网 URL: {url}"

    def test_ipv6_loopback_blocked(self):
        """IPv6 回环地址被阻止"""
        assert is_private_url("http://[::1]/admin") is True


class TestSessionSecret:
    """SESSION_SECRET 安全测试"""

    def test_session_secret_not_default(self):
        """SESSION_SECRET 不能是默认值 'change-me-in-production'"""
        assert settings.SESSION_SECRET != "change-me-in-production", (
            "SESSION_SECRET 仍为默认值 'change-me-in-production'，"
            "生产环境中此值会被自动替换，但应显式配置"
        )


class TestJWTProductionSecurity:
    """JWT 生产环境安全测试"""

    def test_jwt_production_requires_secret(self):
        """生产环境必须设置 JWT_SECRET"""
        with pytest.raises(ValueError, match="JWT_SECRET"):
            Settings(
                ENVIRONMENT="prod",
                JWT_SECRET="",
                CSRF_SECRET="some-csrf-secret",
            )

    def test_jwt_token_creation_and_validation(self):
        """JWT Token 创建和验证流程正常"""
        token = create_access_token({"sub": "user123", "role": "admin"})
        payload = decode_access_token(token)
        assert payload["sub"] == "user123"
        assert payload["role"] == "admin"
        assert payload["type"] == "access"

    def test_jwt_blacklist_works(self):
        """JWT 黑名单功能正常"""
        token = create_access_token({"sub": "user456"})
        payload_before = decode_access_token(token)
        assert payload_before["sub"] == "user456"

        from app.security.jwt import revoke_token
        revoke_result = revoke_token(token)
        assert revoke_result is True

        with pytest.raises(Exception):
            decode_access_token(token)


class TestRequestIDMiddleware:
    """请求 ID 中间件测试"""

    def test_request_id_in_response(self, client):
        """响应中包含 X-Request-ID 头"""
        resp = client.get("/health/live")
        assert "X-Request-ID" in resp.headers

    def test_custom_request_id_preserved(self, client):
        """自定义请求 ID 被保留在响应中"""
        custom_id = "test-req-12345"
        resp = client.get("/health/live", headers={"X-Request-ID": custom_id})
        assert resp.headers.get("X-Request-ID") == custom_id
