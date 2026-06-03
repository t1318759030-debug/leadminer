"""
Prometheus 指标模块单元测试

覆盖指标端点输出和 prometheus_client 不可用时的降级行为。
"""

from unittest.mock import patch, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.metrics import (
    PROMETHEUS_AVAILABLE,
    _NoopMetric,
    _NoopTimer,
    get_metrics_output,
    record_request,
    record_search,
    record_llm_call,
    update_db_pool_metrics,
)


class TestMetricsEndpoint:
    """/metrics 端点测试"""

    @pytest.fixture
    def app(self):
        """创建带 /metrics 端点的测试应用"""
        app = FastAPI()

        @app.get("/metrics")
        async def metrics_endpoint():
            data, content_type = get_metrics_output()
            from fastapi.responses import Response
            return Response(content=data, media_type=content_type)

        return app

    @pytest.fixture
    def client(self, app):
        """测试客户端"""
        return TestClient(app)

    def test_metrics_endpoint(self, client):
        """/metrics 返回 Prometheus 格式数据"""
        response = client.get("/metrics")

        assert response.status_code == 200
        if PROMETHEUS_AVAILABLE:
            assert "text/plain" in response.headers["content-type"]
            assert len(response.content) > 0
        else:
            assert "not installed" in response.text


class TestNoopMetric:
    """Prometheus 不可用时的空操作指标测试"""

    def test_noop_metric_inc(self):
        """_NoopMetric.inc() 不抛异常"""
        metric = _NoopMetric()
        metric.inc()

    def test_noop_metric_labels(self):
        """_NoopMetric.labels() 返回自身"""
        metric = _NoopMetric()
        result = metric.labels("test")

        assert result is metric

    def test_noop_metric_observe(self):
        """_NoopMetric.observe() 不抛异常"""
        metric = _NoopMetric()
        metric.observe(1.0)

    def test_noop_metric_set(self):
        """_NoopMetric.set() 不抛异常"""
        metric = _NoopMetric()
        metric.set(42)

    def test_noop_timer_context_manager(self):
        """_NoopTimer 可作为上下文管理器使用"""
        timer = _NoopTimer()
        with timer:
            pass


class TestMetricsNoopWhenUnavailable:
    """prometheus_client 不可用时的降级测试"""

    def test_get_metrics_output_no_prometheus(self):
        """PROMETHEUS_AVAILABLE 为 False 时返回降级消息"""
        with patch("app.metrics.PROMETHEUS_AVAILABLE", False):
            data, content_type = get_metrics_output()

        assert data == b"# prometheus_client not installed\n"
        assert content_type == "text/plain; version=0.0.4"

    def test_record_request_noop(self):
        """record_request 在 noop 模式下不抛异常"""
        with patch("app.metrics.REQUEST_COUNT", _NoopMetric()), \
             patch("app.metrics.REQUEST_DURATION", _NoopMetric()):
            record_request("GET", "/test", 200, 0.1)

    def test_record_search_noop(self):
        """record_search 在 noop 模式下不抛异常"""
        with patch("app.metrics.SEARCH_COUNT", _NoopMetric()):
            record_search("tianyancha", "success")

    def test_record_llm_call_noop(self):
        """record_llm_call 在 noop 模式下不抛异常"""
        with patch("app.metrics.LLM_CALL_COUNT", _NoopMetric()), \
             patch("app.metrics.LLM_TOKEN_USAGE", _NoopMetric()):
            record_llm_call("openai", "gpt-4", "success", prompt_tokens=100, completion_tokens=50)

    def test_update_db_pool_metrics_noop(self):
        """update_db_pool_metrics 在 noop 模式下不抛异常"""
        with patch("app.metrics.DB_POOL_USAGE", _NoopMetric()):
            update_db_pool_metrics(checked_in=3, checked_out=2, overflow=0, pool_size=5)
