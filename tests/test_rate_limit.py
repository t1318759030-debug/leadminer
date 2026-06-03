"""
测试 rate_limit.py 模块
覆盖: limiter 实例存在、配置正确
"""

import pytest

from app.rate_limit import limiter


class TestRateLimiter:
    """测试速率限制器实例"""

    def test_limiter_exists(self):
        """limiter 实例存在"""
        assert limiter is not None

    def test_limiter_type(self):
        """limiter 是 slowapi.Limiter 实例"""
        from slowapi import Limiter
        assert isinstance(limiter, Limiter)

    def test_limiter_has_key_func(self):
        """limiter 配置了 key_func"""
        assert limiter._key_func is not None

    def test_limiter_key_func_returns_ip(self):
        """key_func 返回远程 IP 地址"""
        from unittest.mock import MagicMock
        mock_request = MagicMock()
        mock_request.client.host = "127.0.0.1"
        key = limiter._key_func(mock_request)
        assert key == "127.0.0.1"
