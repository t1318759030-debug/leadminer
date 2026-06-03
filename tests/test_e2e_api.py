"""
API 集成 E2E 测试

使用 TestClient 测试完整的 API 流程：
搜索→线索→看板、健康检查、指标端点、CSRF 流程、错误响应。
使用 conftest.py 中的会话级 TestClient。
"""

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.security.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, CSRFMiddleware


class TestSearchAndLeadsFlow:
    """搜索→查看结果→添加线索→查看线索 完整流程"""

    def test_search_and_leads_flow(self, client):
        """完整用户流程：搜索企业→查看线索列表→查看看板"""
        search_resp = client.post(
            "/api/search/",
            json={"keywords": ["测试公司"], "limit": 5},
        )
        assert search_resp.status_code == 200
        search_data = search_resp.json()
        assert "success" in search_data
        assert "data" in search_data

        leads_resp = client.get("/api/leads/")
        assert leads_resp.status_code == 200
        leads_data = leads_resp.json()
        assert "items" in leads_data or "success" in leads_data

        kanban_resp = client.get("/api/leads/kanban")
        assert kanban_resp.status_code == 200
        kanban_data = kanban_resp.json()
        assert "data" in kanban_data

    def test_add_lead_for_nonexistent_company(self, client):
        """为不存在的企业添加线索应返回 404"""
        resp = client.post("/api/leads/99999?stage=new")
        assert resp.status_code == 404

    def test_search_platforms_endpoint(self, client):
        """搜索平台列表端点正常"""
        resp = client.get("/api/search/platforms")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert isinstance(data["data"], list)

    def test_search_all_platforms_endpoint(self, client):
        """全量平台列表端点正常"""
        resp = client.get("/api/search/all-platforms")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert isinstance(data["data"], list)


class TestHealthEndpoints:
    """健康检查端点测试"""

    def test_liveness_probe(self, client):
        """存活探针返回 alive"""
        resp = client.get("/health/live")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "alive"

    def test_readiness_probe(self, client):
        """就绪探针返回 ready 或 not_ready"""
        resp = client.get("/health/ready")
        assert resp.status_code in (200, 503)
        data = resp.json()
        assert data["status"] in ("ready", "not_ready")

    def test_detail_probe(self, client):
        """详细状态探针返回系统信息"""
        resp = client.get("/health/detail")
        assert resp.status_code == 200
        data = resp.json()
        assert "system" in data
        assert "database" in data

    def test_legacy_health_endpoint(self, client):
        """旧版 /health 端点可访问"""
        resp = client.get("/health")
        assert resp.status_code in (200, 307, 308)


class TestMetricsEndpoint:
    """Prometheus 指标端点测试"""

    def test_metrics_endpoint_returns_content(self, client):
        """指标端点返回内容"""
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert len(resp.content) > 0

    def test_metrics_content_type(self, client):
        """指标端点返回正确的 Content-Type"""
        resp = client.get("/metrics")
        content_type = resp.headers.get("content-type", "")
        assert "text/" in content_type


class TestCSRFflow:
    """CSRF Token 完整流程测试

    使用 mini_app 避免与模块级 TestClient 的事件循环冲突。
    """

    def _create_csrf_app(self):
        """创建带 CSRF 中间件的测试应用"""
        mini_app = FastAPI()
        mini_app.add_middleware(CSRFMiddleware)

        @mini_app.get("/api/data")
        async def get_data():
            return {"ok": True}

        @mini_app.post("/api/data")
        async def post_data():
            return {"ok": True}

        return mini_app

    def test_csrf_token_issued_on_get(self):
        """GET 请求时签发 CSRF Token 到 Cookie"""
        mini_app = self._create_csrf_app()
        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", "test-csrf-secret"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                resp = c.get("/api/data")
                assert resp.status_code == 200
                assert CSRF_COOKIE_NAME in resp.cookies, "GET 请求应在 Cookie 中签发 CSRF Token"

    def test_csrf_flow_full(self):
        """CSRF Token 签发→使用→验证完整流程"""
        mini_app = self._create_csrf_app()
        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", "test-csrf-secret"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                get_resp = c.get("/api/data")
                assert get_resp.status_code == 200

                csrf_cookie = get_resp.cookies.get(CSRF_COOKIE_NAME)
                assert csrf_cookie is not None, "GET 请求应签发 CSRF Cookie"

                post_resp = c.post(
                    "/api/data",
                    json={"test": True},
                    headers={CSRF_HEADER_NAME: csrf_cookie},
                )
                assert post_resp.status_code == 200, "使用正确的 CSRF Token 应通过验证"

    def test_csrf_mismatch_rejected(self):
        """Cookie 和 Header 中的 CSRF Token 不匹配时被拒绝"""
        mini_app = self._create_csrf_app()
        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", "test-csrf-secret"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                c.get("/api/data")

                post_resp = c.post(
                    "/api/data",
                    json={"test": True},
                    headers={CSRF_HEADER_NAME: "fake-token-value"},
                )
                assert post_resp.status_code == 403
                assert "CSRF" in post_resp.json()["message"]

    def test_csrf_missing_token_rejected(self):
        """缺少 CSRF Token 的 POST 请求被拒绝"""
        mini_app = self._create_csrf_app()
        with patch("app.config.settings.CSRF_ENABLED", True), \
             patch("app.config.settings.CSRF_SECRET", "test-csrf-secret"):
            with TestClient(mini_app, raise_server_exceptions=False) as c:
                post_resp = c.post("/api/data", json={"test": True})
                assert post_resp.status_code == 403
                assert "CSRF" in post_resp.json()["message"]


class TestErrorResponses:
    """错误响应格式测试"""

    def test_404_for_unknown_api(self, client):
        """未知 API 路径返回 404"""
        resp = client.get("/api/nonexistent")
        assert resp.status_code == 404

    def test_search_validation_empty_keywords(self, client):
        """空关键词列表的搜索请求返回失败"""
        resp = client.post(
            "/api/search/",
            json={"keywords": []},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False

    def test_search_validation_invalid_limit(self, client):
        """无效 limit 值的搜索请求返回 422"""
        resp = client.post(
            "/api/search/",
            json={"keywords": ["测试"], "limit": -1},
        )
        assert resp.status_code == 422

    def test_lead_update_invalid_stage(self, client):
        """更新线索使用无效阶段返回 400"""
        resp = client.put(
            "/api/leads/1",
            json={"stage": "invalid_stage"},
        )
        assert resp.status_code == 400

    def test_dashboard_stats_format(self, client):
        """看板统计端点返回正确格式"""
        resp = client.get("/api/dashboard/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "companies" in data
        assert "contacts" in data
        assert "leads" in data
        assert "searches" in data

    def test_dashboard_chart_endpoints(self, client):
        """看板图表端点返回正确格式"""
        trend_resp = client.get("/api/dashboard/charts/search-trend")
        assert trend_resp.status_code == 200
        trend_data = trend_resp.json()
        assert "labels" in trend_data
        assert "data" in trend_data

        industry_resp = client.get("/api/dashboard/charts/industry-dist")
        assert industry_resp.status_code == 200
        industry_data = industry_resp.json()
        assert "labels" in industry_data
        assert "data" in industry_data

        funnel_resp = client.get("/api/dashboard/charts/funnel")
        assert funnel_resp.status_code == 200
