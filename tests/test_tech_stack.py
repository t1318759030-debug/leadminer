"""
测试网站技术栈检测工具
测试: TechStackTool, _detect_server, _detect_language, _detect_cdn, _detect_cms,
      _detect_frontend, _detect_analytics, _detect_crm
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.tools.tech_stack import (
    TechStackTool,
    _detect_server,
    _detect_language,
    _detect_cdn,
    _detect_cms,
    _detect_frontend,
    _detect_analytics,
    _detect_crm,
)
from bs4 import BeautifulSoup


# ============================================================================
# TechStackTool 属性测试
# ============================================================================

class TestTechStackToolAttributes:
    """测试工具属性"""

    def test_tool_name(self):
        tool = TechStackTool()
        assert tool.name == "tech_stack_detect"

    def test_tool_type(self):
        from app.tools.base import ToolType
        tool = TechStackTool()
        assert tool.tool_type == ToolType.ANALYSIS

    def test_input_schema(self):
        tool = TechStackTool()
        schema = tool.input_schema
        assert "url" in schema["required"]
        assert "deep_scan" in schema["properties"]


# ============================================================================
# TechStackTool 执行测试
# ============================================================================

class TestTechStackToolExecute:
    """测试工具执行"""

    @pytest.mark.asyncio
    async def test_execute_success(self):
        """测试执行成功"""
        tool = TechStackTool()

        mock_resp = MagicMock()
        mock_resp.headers = {
            "server": "nginx",
            "content-type": "text/html; charset=utf-8",
        }
        mock_resp.text = "<html><body><h1>Test</h1></body></html>"
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.tech_stack.httpx.AsyncClient", return_value=mock_client):
            result = await tool.execute("http://test.com")

        assert result.success is True
        assert result.data["url"] == "http://test.com"
        assert result.data["server"] == "Nginx"

    @pytest.mark.asyncio
    async def test_execute_adds_https(self):
        """测试自动添加 https"""
        tool = TechStackTool()

        captured_url = None

        async def capture_get(url, **kwargs):
            nonlocal captured_url
            captured_url = url
            mock_resp = MagicMock()
            mock_resp.headers = {"content-type": "text/html"}
            mock_resp.text = "<html></html>"
            mock_resp.raise_for_status = MagicMock()
            return mock_resp

        mock_client = AsyncMock()
        mock_client.get = capture_get
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.tech_stack.httpx.AsyncClient", return_value=mock_client):
            await tool.execute("test.com")

        assert captured_url == "https://test.com"

    @pytest.mark.asyncio
    async def test_execute_failure(self):
        """测试执行失败"""
        tool = TechStackTool()

        mock_client = AsyncMock()
        mock_client.get.side_effect = Exception("Connection error")
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.tech_stack.httpx.AsyncClient", return_value=mock_client):
            result = await tool.execute("http://test.com")

        assert result.success is False
        assert "Connection error" in result.error

    @pytest.mark.asyncio
    async def test_execute_deep_scan(self):
        """测试深度扫描"""
        tool = TechStackTool()

        mock_resp = MagicMock()
        mock_resp.headers = {
            "server": "nginx",
            "content-type": "text/html",
        }
        mock_resp.text = """
        <html>
            <meta name="generator" content="WordPress 6.0">
            <script src="https://www.google-analytics.com/analytics.js"></script>
        </html>
        """
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.tech_stack.httpx.AsyncClient", return_value=mock_client):
            result = await tool.execute("http://test.com", deep_scan=True)

        assert result.success is True
        assert result.data["cms"] == "WordPress"
        assert "Google Analytics" in result.data["analytics"]


# ============================================================================
# _detect_server 测试
# ============================================================================

class TestDetectServer:
    """测试 Web 服务器检测"""

    def test_nginx(self):
        assert _detect_server({"server": "nginx/1.18.0"}) == "Nginx"

    def test_apache(self):
        assert _detect_server({"server": "Apache/2.4.41"}) == "Apache"

    def test_iis(self):
        assert _detect_server({"server": "Microsoft-IIS/10.0"}) == "IIS"

    def test_cloudflare(self):
        assert _detect_server({"server": "cloudflare"}) == "Cloudflare"

    def test_unknown(self):
        assert _detect_server({"server": "unknown-server"}) == "unknown-server"

    def test_empty(self):
        assert _detect_server({}) is None


# ============================================================================
# _detect_language 测试
# ============================================================================

class TestDetectLanguage:
    """测试后端语言检测"""

    def test_php(self):
        assert _detect_language({"x-powered-by": "PHP/7.4"}) == "PHP"

    def test_express(self):
        assert _detect_language({"x-powered-by": "Express"}) == "Node.js/Express"

    def test_aspnet(self):
        assert _detect_language({"x-powered-by": "ASP.NET"}) == "ASP.NET"

    def test_django(self):
        assert _detect_language({"x-powered-by": "Django"}) == "Python/Django"

    def test_flask(self):
        assert _detect_language({"x-powered-by": "Flask"}) == "Python/Flask"

    def test_fastapi(self):
        assert _detect_language({"x-powered-by": "FastAPI"}) == "Python/FastAPI"

    def test_empty(self):
        assert _detect_language({}) is None


# ============================================================================
# _detect_cdn 测试
# ============================================================================

class TestDetectCDN:
    """测试 CDN 检测"""

    def test_cloudflare_cf_ray(self):
        assert _detect_cdn({"cf-ray": "abc123"}) == "Cloudflare"

    def test_cloudfront(self):
        assert _detect_cdn({"via": "1.1 cloudfront.net"}) == "AWS CloudFront"

    def test_aliyun(self):
        assert _detect_cdn({"via": "aliyun-cdn"}) == "阿里云CDN"

    def test_no_cdn(self):
        assert _detect_cdn({}) is None


# ============================================================================
# _detect_cms 测试
# ============================================================================

class TestDetectCMS:
    """测试 CMS 检测"""

    def test_wordpress_meta(self):
        html = '<html><meta name="generator" content="WordPress 6.0"></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "WordPress"

    def test_wordpress_path(self):
        html = '<html><link href="/wp-content/style.css"></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "WordPress"

    def test_joomla(self):
        html = '<html><meta name="generator" content="Joomla!"></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "Joomla"

    def test_drupal(self):
        html = '<html><meta name="generator" content="Drupal 9"></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "Drupal"

    def test_shopify(self):
        html = '<html><a href="https://mystore.myshopify.com">Shop</a></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "Shopify"

    def test_dedecms(self):
        html = '<html><script src="/dedecms/main.js"></script></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "DedeCMS"

    def test_empirecms(self):
        html = '<html><!-- empirecms --></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) == "EmpireCMS"

    def test_no_cms(self):
        html = '<html><body>Hello</body></html>'
        soup = BeautifulSoup(html, "html.parser")
        assert _detect_cms(soup, html) is None


# ============================================================================
# _detect_frontend 测试
# ============================================================================

class TestDetectFrontend:
    """测试前端框架检测"""

    def test_react(self):
        assert "React" in _detect_frontend('<div id="__react"></div>')

    def test_vue(self):
        html = '<html><script>window.__vue__ = {}</script></html>'
        assert "Vue.js" in _detect_frontend(html)

    def test_angular(self):
        html = '<html><script src="angular.js"></script><div ng-app="myapp"></div></html>'
        assert "Angular" in _detect_frontend(html)

    def test_jquery(self):
        assert "jQuery" in _detect_frontend('<script src="jquery.min.js"></script>')

    def test_bootstrap(self):
        assert "Bootstrap" in _detect_frontend('<link href="bootstrap.css">')

    def test_tailwind(self):
        assert "Tailwind CSS" in _detect_frontend('<script src="tailwind.js"></script>')

    def test_no_framework(self):
        assert _detect_frontend("<html><body></body></html>") == []


# ============================================================================
# _detect_analytics 测试
# ============================================================================

class TestDetectAnalytics:
    """测试分析工具检测"""

    def test_google_analytics(self):
        html = '<script src="google-analytics.com/ga.js"></script>'
        assert "Google Analytics" in _detect_analytics(html)

    def test_baidu_analytics(self):
        html = '<script src="hm.baidu.com/h.js"></script>'
        assert "百度统计" in _detect_analytics(html)

    def test_hotjar(self):
        html = '<script src="static.hotjar.com"></script>'
        assert "Hotjar" in _detect_analytics(html)

    def test_meta_pixel(self):
        html = '<img src="facebook.com/tr?id=123">'
        assert "Meta Pixel" in _detect_analytics(html)

    def test_gtm(self):
        html = '<script src="gtm.js"></script>'
        assert "Google Tag Manager" in _detect_analytics(html)

    def test_no_analytics(self):
        assert _detect_analytics("<html><body></body></html>") == []


# ============================================================================
# _detect_crm 测试
# ============================================================================

class TestDetectCRM:
    """测试 CRM 系统检测"""

    def test_salesforce(self):
        assert _detect_crm("<html>powered by salesforce</html>") == "Salesforce"

    def test_hubspot(self):
        assert _detect_crm("<html>hubspot tracking</html>") == "HubSpot"

    def test_zoho(self):
        assert _detect_crm("<html>zoho crm widget</html>") == "Zoho CRM"

    def test_fxiaoke(self):
        assert _detect_crm("<html>纷享销客 CRM</html>") == "纷享销客"

    def test_xiaoshouyi(self):
        assert _detect_crm("<html>销售易平台</html>") == "销售易"

    def test_no_crm(self):
        assert _detect_crm("<html><body></body></html>") is None


# ============================================================================
# _detect_email_system 测试
# ============================================================================

class TestDetectEmailSystem:
    """测试邮箱系统检测"""

    @pytest.mark.asyncio
    async def test_detect_owa(self):
        """测试检测 OWA"""
        from app.tools.tools.tech_stack import _detect_email_system

        async def mock_get(url, **kwargs):
            mock_resp = MagicMock()
            if "/owa" in url:
                mock_resp.status_code = 200
                mock_resp.text = "<html>Outlook Web Access</html>"
            else:
                mock_resp.status_code = 404
                mock_resp.text = ""
            return mock_resp

        mock_client = AsyncMock()
        mock_client.get = mock_get

        result = await _detect_email_system("http://test.com", mock_client)
        assert result == "Microsoft Exchange/OWA"

    @pytest.mark.asyncio
    async def test_detect_no_email_system(self):
        """测试无邮箱系统"""
        from app.tools.tools.tech_stack import _detect_email_system

        async def mock_get(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 404
            return mock_resp

        mock_client = AsyncMock()
        mock_client.get = mock_get

        result = await _detect_email_system("http://test.com", mock_client)
        assert result is None
