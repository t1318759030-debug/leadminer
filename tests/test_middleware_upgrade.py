"""
测试 middleware.py 升级模块
覆盖: SecurityHeadersMiddleware, RequestSizeLimitMiddleware, AuditMiddleware, is_private_url DNS rebinding
"""

import json
from unittest.mock import patch, MagicMock, AsyncMock

import pytest
from starlette.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.middleware import (
    SecurityHeadersMiddleware,
    RequestSizeLimitMiddleware,
    AuditMiddleware,
    is_private_url,
    _is_private_ip,
    SECURITY_HEADERS,
    MAX_REQUEST_SIZE,
    PUBLIC_PATHS,
    SENSITIVE_PATHS,
)
import ipaddress


# ============================================================================
# 辅助：创建带中间件的测试应用
# ============================================================================


def _make_app(*middlewares):
    """创建带指定中间件的 Starlette 测试应用"""

    async def homepage(request):
        return JSONResponse({"ok": True})

    async def echo(request):
        return JSONResponse({"method": request.method})

    app = Starlette(
        routes=[
            Route("/", homepage),
            Route("/api/test", echo, methods=["GET", "POST", "PUT", "PATCH"]),
        ],
    )
    for mw in middlewares:
        app.add_middleware(mw)
    return app


# ============================================================================
# SecurityHeadersMiddleware 测试
# ============================================================================


class TestSecurityHeadersMiddleware:
    """测试安全响应头中间件"""

    @pytest.fixture
    def client(self):
        app = _make_app(SecurityHeadersMiddleware)
        return TestClient(app)

    def test_x_content_type_options(self, client):
        """验证 X-Content-Type-Options 头"""
        response = client.get("/")
        assert response.headers["x-content-type-options"] == "nosniff"

    def test_x_frame_options(self, client):
        """验证 X-Frame-Options 头"""
        response = client.get("/")
        assert response.headers["x-frame-options"] == "DENY"

    def test_x_xss_protection(self, client):
        """验证 X-XSS-Protection 头"""
        response = client.get("/")
        assert response.headers["x-xss-protection"] == "1; mode=block"

    def test_referrer_policy(self, client):
        """验证 Referrer-Policy 头"""
        response = client.get("/")
        assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"

    def test_content_security_policy(self, client):
        """验证 Content-Security-Policy 头"""
        response = client.get("/")
        csp = response.headers["content-security-policy"]
        assert "default-src 'self'" in csp
        assert "script-src" in csp

    def test_permissions_policy(self, client):
        """验证 Permissions-Policy 头"""
        response = client.get("/")
        pp = response.headers["permissions-policy"]
        assert "camera=()" in pp
        assert "microphone=()" in pp
        assert "geolocation=()" in pp

    def test_all_security_headers_present(self, client):
        """验证全部6个安全头都存在"""
        response = client.get("/")
        for header_name in SECURITY_HEADERS:
            assert header_name in response.headers, f"缺少安全头: {header_name}"

    def test_security_headers_on_post(self, client):
        """POST 请求也有安全头"""
        response = client.post("/api/test")
        assert "x-content-type-options" in response.headers


# ============================================================================
# RequestSizeLimitMiddleware 测试
# ============================================================================


class TestRequestSizeLimitMiddleware:
    """测试请求体大小限制中间件"""

    @pytest.fixture
    def client(self):
        app = _make_app(RequestSizeLimitMiddleware)
        return TestClient(app)

    def test_normal_post_passes(self, client):
        """正常大小的 POST 请求通过"""
        response = client.post("/api/test", json={"data": "small"})
        assert response.status_code == 200

    def test_oversized_post_rejected(self, client):
        """超大 POST 请求被拒绝（413）"""
        oversized_body = "x" * (MAX_REQUEST_SIZE + 1)
        response = client.post(
            "/api/test",
            content=oversized_body.encode(),
            headers={"content-length": str(len(oversized_body))},
        )
        assert response.status_code == 413
        assert response.json()["success"] is False

    def test_get_not_checked(self, client):
        """GET 请求不受大小限制"""
        response = client.get("/api/test")
        assert response.status_code == 200

    def test_boundary_size_rejected(self, client):
        """恰好超过限制的请求被拒绝"""
        body = "x" * (MAX_REQUEST_SIZE + 1)
        response = client.post(
            "/api/test",
            content=body.encode(),
            headers={"content-length": str(len(body))},
        )
        assert response.status_code == 413

    def test_exactly_max_size_passes(self, client):
        """恰好等于限制的请求通过"""
        body = "x" * MAX_REQUEST_SIZE
        response = client.post(
            "/api/test",
            content=body.encode(),
            headers={"content-length": str(len(body))},
        )
        assert response.status_code == 200

    def test_invalid_content_length_passes(self, client):
        """无效的 content-length 头不触发限制"""
        response = client.post(
            "/api/test",
            content=b"test",
            headers={"content-length": "invalid"},
        )
        assert response.status_code == 200


# ============================================================================
# AuditMiddleware 测试
# ============================================================================


class TestAuditMiddleware:
    """测试审计日志中间件"""

    @pytest.fixture
    def client(self):
        app = _make_app(AuditMiddleware)
        return TestClient(app)

    def test_normal_request_logged(self, client):
        """普通请求被审计记录"""
        with patch("app.middleware.logger") as mock_logger:
            response = client.get("/")
            assert response.status_code == 200
            mock_logger.info.assert_called_once()
            log_msg = mock_logger.info.call_args[0][0]
            assert "AUDIT" in log_msg
            assert "GET" in log_msg

    def test_request_duration_recorded(self, client):
        """审计日志包含耗时"""
        with patch("app.middleware.logger") as mock_logger:
            client.get("/")
            log_msg = mock_logger.info.call_args[0][0]
            assert "duration=" in log_msg
            assert "ms" in log_msg

    def test_status_code_recorded(self, client):
        """审计日志包含状态码"""
        with patch("app.middleware.logger") as mock_logger:
            client.get("/")
            log_msg = mock_logger.info.call_args[0][0]
            assert "status=200" in log_msg

    def test_sensitive_path_logs_keywords(self, client):
        """敏感路径 POST 请求记录关键词摘要"""
        sensitive_app = Starlette(
            routes=[
                Route("/api/search", lambda r: JSONResponse({"ok": True}), methods=["POST"]),
            ],
        )
        sensitive_app.add_middleware(AuditMiddleware)
        sensitive_client = TestClient(sensitive_app)

        with patch("app.middleware.logger") as mock_logger:
            sensitive_client.post("/api/search", json={"keywords": ["公司A", "公司B"]})
            log_msg = mock_logger.info.call_args[0][0]
            assert "keywords=" in log_msg

    def test_sensitive_path_empty_keywords(self, client):
        """敏感路径空关键词记录 empty"""
        sensitive_app = Starlette(
            routes=[
                Route("/api/search", lambda r: JSONResponse({"ok": True}), methods=["POST"]),
            ],
        )
        sensitive_app.add_middleware(AuditMiddleware)
        sensitive_client = TestClient(sensitive_app)

        with patch("app.middleware.logger") as mock_logger:
            sensitive_client.post("/api/search", json={})
            log_msg = mock_logger.info.call_args[0][0]
            assert "empty" in log_msg

    def test_sensitive_path_unreadable_body(self, client):
        """敏感路径请求体不可读时记录 unreadable"""
        sensitive_app = Starlette(
            routes=[
                Route("/api/search", lambda r: JSONResponse({"ok": True}), methods=["POST"]),
            ],
        )
        sensitive_app.add_middleware(AuditMiddleware)
        sensitive_client = TestClient(sensitive_app)

        with patch("app.middleware.logger") as mock_logger:
            with patch("json.loads", side_effect=Exception("解析失败")):
                sensitive_client.post("/api/search", content=b"bad json")
                log_msg = mock_logger.info.call_args[0][0]
                assert "unreadable" in log_msg


# ============================================================================
# is_private_url DNS rebinding 防护测试
# ============================================================================


class TestIsPrivateUrlDnsRebinding:
    """测试 DNS rebinding 防护"""

    def test_localhost_hostname(self):
        """localhost 域名判定为私有"""
        assert is_private_url("http://localhost/admin") is True

    def test_private_ip_url(self):
        """私有 IP 地址判定为私有"""
        assert is_private_url("http://192.168.1.1/admin") is True

    def test_10_network(self):
        """10.x.x.x 网段判定为私有"""
        assert is_private_url("http://10.0.0.1/secret") is True

    def test_127_network(self):
        """127.x.x.x 网段判定为私有"""
        assert is_private_url("http://127.0.0.1/api") is True

    def test_metadata_hostname(self):
        """云元数据域名判定为私有"""
        assert is_private_url("http://metadata.google.internal/computeMetadata/v1/") is True

    def test_metadata_internal(self):
        """metadata.internal 判定为私有"""
        assert is_private_url("http://metadata.internal/test") is True

    def test_public_url(self):
        """公网 URL 判定为非私有"""
        with patch("app.middleware.socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(2, 1, 6, "", ("93.184.216.34", 0))]
            assert is_private_url("https://www.example.com/page") is False

    def test_empty_url(self):
        """空 URL 判定为私有"""
        assert is_private_url("") is True

    def test_no_hostname(self):
        """无主机名的 URL 判定为私有"""
        assert is_private_url("http:///path") is True

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_rebinding_to_private(self, mock_getaddrinfo):
        """DNS 解析到私有 IP 判定为私有（DNS rebinding 防护）"""
        mock_getaddrinfo.return_value = [
            (2, 1, 6, "", ("10.0.0.1", 0)),
        ]
        assert is_private_url("http://evil.example.com/data") is True

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_resolves_to_public(self, mock_getaddrinfo):
        """DNS 解析到公网 IP 判定为非私有"""
        mock_getaddrinfo.return_value = [
            (2, 1, 6, "", ("8.8.8.8", 0)),
        ]
        assert is_private_url("http://safe.example.com/data") is False

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_resolution_failure(self, mock_getaddrinfo):
        """DNS 解析失败不判定为私有"""
        import socket
        mock_getaddrinfo.side_effect = socket.gaierror("DNS failed")
        assert is_private_url("http://unknown.example.com/data") is False

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_mixed_results_with_private(self, mock_getaddrinfo):
        """DNS 解析结果中包含私有 IP 判定为私有"""
        mock_getaddrinfo.return_value = [
            (2, 1, 6, "", ("8.8.8.8", 0)),
            (2, 1, 6, "", ("192.168.1.1", 0)),
        ]
        assert is_private_url("http://mixed.example.com/data") is True

    def test_ipv6_loopback(self):
        """IPv6 回环地址判定为私有"""
        assert is_private_url("http://[::1]/admin") is True

    def test_outer_exception_returns_true(self):
        """外层异常时判定为私有（安全优先）"""
        with patch("app.middleware.urlparse", side_effect=Exception("解析异常")):
            assert is_private_url("http://anything.com") is True


# ============================================================================
# _is_private_ip 测试
# ============================================================================


class TestIsPrivateIp:
    """测试私有 IP 检查函数"""

    def test_10_network(self):
        assert _is_private_ip(ipaddress.ip_address("10.0.0.1")) is True

    def test_172_network(self):
        assert _is_private_ip(ipaddress.ip_address("172.16.0.1")) is True

    def test_192_network(self):
        assert _is_private_ip(ipaddress.ip_address("192.168.1.1")) is True

    def test_127_network(self):
        assert _is_private_ip(ipaddress.ip_address("127.0.0.1")) is True

    def test_169_254_link_local(self):
        assert _is_private_ip(ipaddress.ip_address("169.254.0.1")) is True

    def test_public_ip(self):
        assert _is_private_ip(ipaddress.ip_address("8.8.8.8")) is False

    def test_ipv6_loopback(self):
        assert _is_private_ip(ipaddress.ip_address("::1")) is True

    def test_ipv6_unique_local(self):
        assert _is_private_ip(ipaddress.ip_address("fc00::1")) is True

    def test_ipv6_public(self):
        assert _is_private_ip(ipaddress.ip_address("2001:4860:4860::8888")) is False


# ============================================================================
# 常量验证
# ============================================================================


class TestConstants:
    """测试中间件相关常量"""

    def test_max_request_size(self):
        assert MAX_REQUEST_SIZE == 10 * 1024 * 1024

    def test_public_paths_contains_health(self):
        assert "/health" in PUBLIC_PATHS

    def test_public_paths_contains_docs(self):
        assert "/docs" in PUBLIC_PATHS

    def test_sensitive_paths_contains_search(self):
        assert "/api/search" in SENSITIVE_PATHS

    def test_security_headers_count(self):
        assert len(SECURITY_HEADERS) == 6
