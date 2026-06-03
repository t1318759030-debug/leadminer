"""
测试子域名发现工具
测试: SubdomainFinderTool, _resolve_dns, _classify_subdomains
"""

import pytest
import socket
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.tools.subdomain import (
    SubdomainFinderTool,
    _resolve_dns,
    _classify_subdomains,
)


# ============================================================================
# SubdomainFinderTool 属性测试
# ============================================================================

class TestSubdomainFinderToolAttributes:
    """测试工具属性"""

    def test_tool_name(self):
        tool = SubdomainFinderTool()
        assert tool.name == "subdomain_finder"

    def test_tool_type(self):
        from app.tools.base import ToolType
        tool = SubdomainFinderTool()
        assert tool.tool_type == ToolType.ANALYSIS

    def test_input_schema(self):
        tool = SubdomainFinderTool()
        schema = tool.input_schema
        assert "domain" in schema["required"]
        assert "method" in schema["properties"]
        assert schema["properties"]["method"]["enum"] == ["crtsh", "dns", "all"]


# ============================================================================
# SubdomainFinderTool 执行测试
# ============================================================================

class TestSubdomainFinderToolExecute:
    """测试工具执行"""

    @pytest.mark.asyncio
    async def test_execute_success(self):
        """测试执行成功"""
        tool = SubdomainFinderTool()

        with patch.object(tool, '_find_via_crtsh', new_callable=AsyncMock) as mock_crt:
            mock_crt.return_value = {"www.test.com", "api.test.com"}

            with patch.object(tool, '_find_via_dns', new_callable=AsyncMock) as mock_dns:
                mock_dns.return_value = {"www.test.com", "mail.test.com"}

                result = await tool.execute("test.com")

                assert result.success is True
                assert result.data["domain"] == "test.com"
                # 应该有去重后的子域名
                assert result.data["count"] >= 3
                assert "categories" in result.data

    @pytest.mark.asyncio
    async def test_execute_strips_http(self):
        """测试去除 URL 前缀"""
        tool = SubdomainFinderTool()

        with patch.object(tool, '_find_via_crtsh', new_callable=AsyncMock) as mock_crt:
            mock_crt.return_value = set()

            with patch.object(tool, '_find_via_dns', new_callable=AsyncMock) as mock_dns:
                mock_dns.return_value = set()

                result = await tool.execute("https://www.test.com")

                assert result.data["domain"] == "test.com"

    @pytest.mark.asyncio
    async def test_execute_strips_www(self):
        """测试去除 www 前缀"""
        tool = SubdomainFinderTool()

        with patch.object(tool, '_find_via_crtsh', new_callable=AsyncMock) as mock_crt:
            mock_crt.return_value = set()

            with patch.object(tool, '_find_via_dns', new_callable=AsyncMock) as mock_dns:
                mock_dns.return_value = set()

                result = await tool.execute("www.test.com")

                assert result.data["domain"] == "test.com"

    @pytest.mark.asyncio
    async def test_execute_case_insensitive(self):
        """测试大小写不敏感"""
        tool = SubdomainFinderTool()

        with patch.object(tool, '_find_via_crtsh', new_callable=AsyncMock) as mock_crt:
            mock_crt.return_value = set()

            with patch.object(tool, '_find_via_dns', new_callable=AsyncMock) as mock_dns:
                mock_dns.return_value = set()

                result = await tool.execute("TEST.COM")

                assert result.data["domain"] == "test.com"

    @pytest.mark.asyncio
    async def test_execute_crtsh_only(self):
        """测试仅 crt.sh 方法"""
        tool = SubdomainFinderTool()

        with patch.object(tool, '_find_via_crtsh', new_callable=AsyncMock) as mock_crt:
            mock_crt.return_value = {"api.test.com"}

            result = await tool.execute("test.com", method="crtsh")

            mock_crt.assert_called_once()
            assert "api.test.com" in result.data["subdomains"]

    @pytest.mark.asyncio
    async def test_execute_dns_only(self):
        """测试仅 DNS 方法"""
        tool = SubdomainFinderTool()

        with patch.object(tool, '_find_via_dns', new_callable=AsyncMock) as mock_dns:
            mock_dns.return_value = {"www.test.com"}

            result = await tool.execute("test.com", method="dns")

            mock_dns.assert_called_once()
            assert "www.test.com" in result.data["subdomains"]


# ============================================================================
# _find_via_crtsh 测试
# ============================================================================

class TestFindViaCrtsh:
    """测试 crt.sh 发现"""

    @pytest.mark.asyncio
    async def test_crtsh_success(self):
        """测试 crt.sh 查询成功"""
        tool = SubdomainFinderTool()

        # crt.sh 返回的 JSON 会被代码重新拼接，需要模拟正确的格式
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = '{"name_value": "www.test.com"}\n{"name_value": "api.test.com"}'

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.subdomain.httpx.AsyncClient", return_value=mock_client):
            result = await tool._find_via_crtsh("test.com")

        assert "www.test.com" in result
        assert "api.test.com" in result

    @pytest.mark.asyncio
    async def test_crtsh_non_200(self):
        """测试 crt.sh 返回非 200 状态码"""
        tool = SubdomainFinderTool()

        mock_resp = MagicMock()
        mock_resp.status_code = 500

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.subdomain.httpx.AsyncClient", return_value=mock_client):
            result = await tool._find_via_crtsh("test.com")

        assert result == set()

    @pytest.mark.asyncio
    async def test_crtsh_invalid_json(self):
        """测试 crt.sh 返回无效 JSON"""
        tool = SubdomainFinderTool()

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = "not valid json"

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.subdomain.httpx.AsyncClient", return_value=mock_client):
            result = await tool._find_via_crtsh("test.com")

        assert result == set()

    @pytest.mark.asyncio
    async def test_crtsh_exception(self):
        """测试 crt.sh 异常"""
        tool = SubdomainFinderTool()

        mock_client = AsyncMock()
        mock_client.get.side_effect = Exception("Network error")
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.subdomain.httpx.AsyncClient", return_value=mock_client):
            result = await tool._find_via_crtsh("test.com")

        assert result == set()

    @pytest.mark.asyncio
    async def test_crtsh_multiline_names(self):
        """测试 crt.sh 多行名称值"""
        tool = SubdomainFinderTool()

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = '{"name_value": "www.test.com\\napi.test.com"}'

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.subdomain.httpx.AsyncClient", return_value=mock_client):
            result = await tool._find_via_crtsh("test.com")

        assert "www.test.com" in result
        assert "api.test.com" in result


# ============================================================================
# _find_via_dns 测试
# ============================================================================

class TestFindViaDns:
    """测试 DNS 发现"""

    @pytest.mark.asyncio
    async def test_dns_find_subdomains(self):
        """测试 DNS 发现子域名"""
        tool = SubdomainFinderTool()

        resolved_domains = set()

        async def mock_resolve(hostname):
            if hostname in ["www.test.com", "api.test.com"]:
                resolved_domains.add(hostname)
                return True
            return False

        with patch("app.tools.tools.subdomain._resolve_dns", side_effect=mock_resolve):
            result = await tool._find_via_dns("test.com")

        assert "test.com" in result  # 主域名始终包含
        assert "www.test.com" in result
        assert "api.test.com" in result

    @pytest.mark.asyncio
    async def test_dns_no_resolvable(self):
        """测试 DNS 无解析结果"""
        tool = SubdomainFinderTool()

        with patch("app.tools.tools.subdomain._resolve_dns", return_value=False):
            result = await tool._find_via_dns("test.com")

        assert result == {"test.com"}  # 只有主域名


# ============================================================================
# _resolve_dns 测试
# ============================================================================

class TestResolveDns:
    """测试 DNS 解析"""

    @pytest.mark.asyncio
    async def test_resolve_success(self):
        """测试解析成功"""
        with patch("socket.gethostbyname", return_value="1.2.3.4"):
            result = await _resolve_dns("www.test.com")
            assert result is True

    @pytest.mark.asyncio
    async def test_resolve_failure(self):
        """测试解析失败"""
        with patch("socket.gethostbyname", side_effect=socket.gaierror):
            result = await _resolve_dns("nonexistent.test.com")
            assert result is False

    @pytest.mark.asyncio
    async def test_resolve_herror(self):
        """测试 herror 异常"""
        with patch("socket.gethostbyname", side_effect=socket.herror):
            result = await _resolve_dns("invalid.test.com")
            assert result is False


# ============================================================================
# _classify_subdomains 测试
# ============================================================================

class TestClassifySubdomains:
    """测试子域名分类"""

    def test_main_domain(self):
        """测试主域名分类"""
        result = _classify_subdomains({"test.com", "www.test.com"}, "test.com")
        assert "test.com" in result["main"]
        assert "www.test.com" in result["main"]

    def test_email_subdomains(self):
        """测试邮箱子域名"""
        result = _classify_subdomains({"mail.test.com", "webmail.test.com", "owa.test.com"}, "test.com")
        assert "mail.test.com" in result["email"]
        assert "webmail.test.com" in result["email"]
        assert "owa.test.com" in result["email"]

    def test_development_subdomains(self):
        """测试开发子域名"""
        result = _classify_subdomains({"dev.test.com", "test.test.com", "staging.test.com", "api.test.com"}, "test.com")
        assert "dev.test.com" in result["development"]
        assert "staging.test.com" in result["development"]

    def test_business_subdomains(self):
        """测试业务子域名"""
        result = _classify_subdomains({"crm.test.com", "shop.test.com", "portal.test.com"}, "test.com")
        assert "crm.test.com" in result["business"]
        assert "shop.test.com" in result["business"]

    def test_infrastructure_subdomains(self):
        """测试基础设施子域名"""
        result = _classify_subdomains({"cdn.test.com", "static.test.com", "img.test.com"}, "test.com")
        assert "cdn.test.com" in result["infrastructure"]

    def test_other_subdomains(self):
        """测试其他子域名"""
        result = _classify_subdomains({"random.test.com", "unknown.test.com"}, "test.com")
        assert "random.test.com" in result["other"]
        assert "unknown.test.com" in result["other"]

    def test_empty_categories_removed(self):
        """测试空分类被移除"""
        result = _classify_subdomains({"www.test.com"}, "test.com")
        assert "email" not in result
        assert "development" not in result
        assert "business" not in result
