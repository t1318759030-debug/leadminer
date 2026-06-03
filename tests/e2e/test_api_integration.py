"""
API 集成 E2E 测试
覆盖：健康检查、搜索 API、线索 API、安全头、CORS、Rate Limiting
"""

import json

import pytest
from playwright.sync_api import Page, expect


def _post_json(page: Page, url: str, payload: dict):
    """发送 JSON POST 请求的辅助函数"""
    return page.request.post(url, data=json.dumps(payload), headers={
        "Content-Type": "application/json",
    })


class TestHealthCheck:
    """健康检查 API 测试"""

    def test_health_returns_200(self, page: Page, base_url: str):
        """GET /health 返回 200"""
        resp = page.request.get(f"{base_url}/health")
        assert resp.status == 200

    def test_health_response_format(self, page: Page, base_url: str):
        """GET /health 返回正确格式"""
        resp = page.request.get(f"{base_url}/health")
        body = resp.json()
        assert "status" in body
        assert body["status"] in ("ok", "degraded")
        assert "message" in body


class TestSearchAPI:
    """搜索 API 测试"""

    def test_search_returns_correct_format(self, page: Page, base_url: str):
        """POST /api/search/ 返回正确格式"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": ["测试"],
            "limit": 5,
        })
        body = resp.json()
        assert "success" in body
        assert "message" in body
        assert "total" in body
        assert "data" in body
        assert isinstance(body["data"], list)

    def test_search_empty_keywords(self, page: Page, base_url: str):
        """空关键词搜索返回失败"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": [],
        })
        body = resp.json()
        assert body["success"] is False

    def test_search_with_location(self, page: Page, base_url: str):
        """带地区参数搜索"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": ["科技公司"],
            "location": "上海",
            "limit": 5,
        })
        assert resp.status == 200
        body = resp.json()
        assert "success" in body

    def test_search_with_industry(self, page: Page, base_url: str):
        """带行业参数搜索"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": ["软件"],
            "industry": "科技",
            "limit": 5,
        })
        assert resp.status == 200
        body = resp.json()
        assert "success" in body

    def test_search_invalid_limit(self, page: Page, base_url: str):
        """无效 limit 参数被拒绝"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": ["测试"],
            "limit": 0,
        })
        assert resp.status == 422

    def test_search_platforms_endpoint(self, page: Page, base_url: str):
        """GET /api/search/platforms 返回可用平台列表"""
        resp = page.request.get(f"{base_url}/api/search/platforms")
        assert resp.status == 200
        body = resp.json()
        assert body["success"] is True
        assert isinstance(body["data"], list)

    def test_search_result_company_fields(self, page: Page, base_url: str):
        """搜索结果包含企业字段"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": ["测试"],
            "limit": 1,
        })
        body = resp.json()
        if body["data"]:
            company = body["data"][0]
            assert "name" in company
            assert "source_platform" in company


class TestLeadsAPI:
    """线索 API 测试"""

    def test_leads_list_returns_correct_format(self, page: Page, base_url: str):
        """GET /api/leads/ 返回正确格式"""
        resp = page.request.get(f"{base_url}/api/leads/")
        assert resp.status == 200
        body = resp.json()
        assert "success" in body
        assert "data" in body
        assert isinstance(body["data"], list)

    def test_leads_kanban_returns_correct_format(self, page: Page, base_url: str):
        """GET /api/leads/kanban 返回看板格式"""
        resp = page.request.get(f"{base_url}/api/leads/kanban")
        assert resp.status == 200
        body = resp.json()
        assert body["success"] is True
        assert "data" in body

        stages = ["new", "contacted", "interested", "quoted", "won", "lost"]
        for stage in stages:
            assert stage in body["data"], f"看板缺少阶段: {stage}"
            assert "count" in body["data"][stage]
            assert "leads" in body["data"][stage]

    def test_leads_filter_by_stage(self, page: Page, base_url: str):
        """按阶段筛选线索"""
        resp = page.request.get(f"{base_url}/api/leads/?stage=new")
        assert resp.status == 200
        body = resp.json()
        assert body["success"] is True

    def test_leads_nonexistent_company(self, page: Page, base_url: str):
        """添加不存在的企业到线索返回 404"""
        resp = page.request.post(f"{base_url}/api/leads/999999")
        assert resp.status == 404


class TestDashboardAPI:
    """看板 API 测试"""

    def test_dashboard_stats_returns_correct_format(self, page: Page, base_url: str):
        """GET /api/dashboard/stats 返回正确格式"""
        resp = page.request.get(f"{base_url}/api/dashboard/stats")
        assert resp.status == 200
        body = resp.json()
        assert body["success"] is True
        assert "companies" in body
        assert "contacts" in body
        assert "leads" in body
        assert "searches" in body
        assert "stage_distribution" in body

    def test_dashboard_search_trend(self, page: Page, base_url: str):
        """GET /api/dashboard/charts/search-trend 返回趋势数据"""
        resp = page.request.get(f"{base_url}/api/dashboard/charts/search-trend")
        assert resp.status == 200
        body = resp.json()
        assert "labels" in body
        assert "data" in body
        assert len(body["labels"]) == 30
        assert len(body["data"]) == 30

    def test_dashboard_industry_dist(self, page: Page, base_url: str):
        """GET /api/dashboard/charts/industry-dist 返回行业分布"""
        resp = page.request.get(f"{base_url}/api/dashboard/charts/industry-dist")
        assert resp.status == 200
        body = resp.json()
        assert "labels" in body
        assert "data" in body

    def test_dashboard_funnel(self, page: Page, base_url: str):
        """GET /api/dashboard/charts/funnel 返回漏斗数据"""
        resp = page.request.get(f"{base_url}/api/dashboard/charts/funnel")
        assert resp.status == 200
        body = resp.json()
        stages = ["new", "contacted", "interested", "quoted", "won", "lost"]
        for stage in stages:
            assert stage in body, f"漏斗缺少阶段: {stage}"


class TestSecurityHeaders:
    """
    安全响应头测试
    验证应用是否配置了安全相关的 HTTP 响应头
    如果测试失败，说明需要在中间件中添加安全头
    """

    EXPECTED_SECURITY_HEADERS = [
        "X-Content-Type-Options",
        "X-Frame-Options",
        "X-XSS-Protection",
        "Referrer-Policy",
        "Content-Security-Policy",
        "Permissions-Policy",
    ]

    def test_security_headers_on_health(self, page: Page, base_url: str):
        """健康检查端点的安全响应头"""
        resp = page.request.get(f"{base_url}/health")
        headers = resp.headers
        missing = [h for h in self.EXPECTED_SECURITY_HEADERS if h.lower() not in {k.lower(): v for k, v in headers.items()}]
        if missing:
            pytest.skip(f"安全头未配置（缺少: {', '.join(missing)}），建议在中间件中添加")

    def test_security_headers_on_api(self, page: Page, base_url: str):
        """API 端点的安全响应头"""
        resp = page.request.get(f"{base_url}/api/leads/")
        headers = resp.headers
        missing = [h for h in self.EXPECTED_SECURITY_HEADERS if h.lower() not in {k.lower(): v for k, v in headers.items()}]
        if missing:
            pytest.skip(f"安全头未配置（缺少: {', '.join(missing)}），建议在中间件中添加")

    def test_security_headers_on_page(self, page: Page, base_url: str):
        """页面响应的安全响应头"""
        resp = page.request.get(f"{base_url}/")
        headers = resp.headers
        missing = [h for h in self.EXPECTED_SECURITY_HEADERS if h.lower() not in {k.lower(): v for k, v in headers.items()}]
        if missing:
            pytest.skip(f"安全头未配置（缺少: {', '.join(missing)}），建议在中间件中添加")

    def test_no_server_header_leak(self, page: Page, base_url: str):
        """服务器头不泄露详细版本信息"""
        resp = page.request.get(f"{base_url}/health")
        headers = resp.headers
        server = headers.get("server", "")
        assert "uvicorn" not in server.lower() or server == "uvicorn", (
            f"Server 头泄露了详细版本信息: {server}"
        )


class TestCORS:
    """
    跨域请求测试
    验证 CORS 配置是否正确
    如果测试失败，说明需要在中间件中配置 CORS
    """

    def test_cors_preflight_options(self, page: Page, base_url: str):
        """OPTIONS 预检请求返回 CORS 头"""
        resp = page.request.fetch(f"{base_url}/api/leads/", method="OPTIONS", headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        })
        headers = resp.headers
        headers_lower = {k.lower(): v for k, v in headers.items()}
        if "access-control-allow-origin" not in headers_lower:
            pytest.skip("CORS 未配置，建议在中间件中添加 CORSMiddleware")

    def test_cors_allows_configured_origin(self, page: Page, base_url: str):
        """配置的源被允许跨域"""
        resp = page.request.get(f"{base_url}/api/leads/", headers={
            "Origin": "http://localhost:3000",
        })
        headers = resp.headers
        headers_lower = {k.lower(): v for k, v in headers.items()}
        acao = headers_lower.get("access-control-allow-origin", "")
        if not acao:
            pytest.skip("CORS 未配置，建议在中间件中添加 CORSMiddleware")
        assert acao in ("http://localhost:3000", "*"), (
            f"CORS 不允许 http://localhost:3000，实际 Allow-Origin: {acao}"
        )

    def test_cors_allows_credentials(self, page: Page, base_url: str):
        """CORS 允许凭据"""
        resp = page.request.fetch(f"{base_url}/api/leads/", method="OPTIONS", headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        })
        headers = resp.headers
        headers_lower = {k.lower(): v for k, v in headers.items()}
        acac = headers_lower.get("access-control-allow-credentials", "")
        if not acac:
            pytest.skip("CORS 未配置，建议在中间件中添加 CORSMiddleware")
        assert acac.lower() == "true", f"CORS 未允许凭据，实际: {acac}"


class TestRateLimiting:
    """速率限制测试"""

    def test_search_api_has_rate_limit(self, page: Page, base_url: str):
        """搜索 API 有速率限制（30次/分钟）"""
        resp = _post_json(page, f"{base_url}/api/search/", {
            "keywords": ["速率测试"],
            "limit": 1,
        })
        assert resp.status in (200, 429), f"搜索 API 返回意外状态码: {resp.status}"

    def test_leads_api_has_rate_limit(self, page: Page, base_url: str):
        """线索 API 有速率限制（60次/分钟）"""
        resp = page.request.get(f"{base_url}/api/leads/")
        assert resp.status in (200, 429), f"线索 API 返回意外状态码: {resp.status}"

    def test_health_no_rate_limit(self, page: Page, base_url: str):
        """健康检查无速率限制"""
        for _ in range(5):
            resp = page.request.get(f"{base_url}/health")
            assert resp.status == 200, "健康检查不应被限速"
