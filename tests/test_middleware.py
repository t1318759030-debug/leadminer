# tests/test_middleware.py
import pytest
from unittest.mock import MagicMock, patch
from app.middleware import (
    APIKeyMiddleware, AuditMiddleware, RequestSizeLimitMiddleware,
    is_private_url, _is_private_ip, PUBLIC_PATHS, MAX_REQUEST_SIZE,
)
import ipaddress


class TestIsPrivateIp:
    def test_private_ip_10(self):
        assert _is_private_ip(ipaddress.ip_address("10.0.0.1")) is True

    def test_private_ip_172(self):
        assert _is_private_ip(ipaddress.ip_address("172.16.0.1")) is True

    def test_private_ip_192(self):
        assert _is_private_ip(ipaddress.ip_address("192.168.1.1")) is True

    def test_private_ip_127(self):
        assert _is_private_ip(ipaddress.ip_address("127.0.0.1")) is True

    def test_public_ip(self):
        assert _is_private_ip(ipaddress.ip_address("8.8.8.8")) is False

    def test_ipv6_loopback(self):
        assert _is_private_ip(ipaddress.ip_address("::1")) is True


class TestIsPrivateUrl:
    def test_localhost_hostname(self):
        assert is_private_url("http://localhost/admin") is True

    def test_private_ip_url(self):
        assert is_private_url("http://192.168.1.1/admin") is True

    def test_metadata_hostname(self):
        assert is_private_url("http://metadata.google.internal/computeMetadata/v1/") is True

    def test_public_url(self):
        assert is_private_url("https://www.baidu.com/search") is False

    def test_empty_hostname(self):
        assert is_private_url("http:///path") is True

    def test_no_hostname(self):
        assert is_private_url("") is True

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_rebinding_detection(self, mock_getaddrinfo):
        mock_getaddrinfo.return_value = [
            (2, 1, 6, "", ("10.0.0.1", 0)),
        ]
        assert is_private_url("http://evil.example.com/data") is True

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_resolves_to_public(self, mock_getaddrinfo):
        mock_getaddrinfo.return_value = [
            (2, 1, 6, "", ("8.8.8.8", 0)),
        ]
        assert is_private_url("http://safe.example.com/data") is False

    @patch("app.middleware.socket.getaddrinfo")
    def test_dns_resolution_failure(self, mock_getaddrinfo):
        import socket
        mock_getaddrinfo.side_effect = socket.gaierror("DNS failed")
        assert is_private_url("http://unknown.example.com/data") is False


class TestRequestSizeLimitMiddleware:
    def test_max_request_size_value(self):
        assert MAX_REQUEST_SIZE == 10 * 1024 * 1024


class TestPublicPaths:
    def test_health_is_public(self):
        assert "/health" in PUBLIC_PATHS

    def test_docs_is_public(self):
        assert "/docs" in PUBLIC_PATHS

    def test_api_search_not_public(self):
        assert "/api/search" not in PUBLIC_PATHS
