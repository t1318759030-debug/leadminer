"""
测试 Playwright 浏览器工具
测试: BrowserTool
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.tools.browser_tool import BrowserTool


class TestBrowserToolAttributes:
    """测试工具属性"""

    def test_tool_name(self):
        tool = BrowserTool()
        assert tool.name == "browser"

    def test_tool_type(self):
        from app.tools.base import ToolType
        tool = BrowserTool()
        assert tool.tool_type == ToolType.SEARCH_NETWORK

    def test_input_schema(self):
        tool = BrowserTool()
        schema = tool.input_schema
        assert "url" in schema["required"]
        assert "extract_links" in schema["properties"]
        assert "screenshot" in schema["properties"]
        assert "wait_selector" in schema["properties"]


class TestBrowserToolExecute:
    """测试工具执行"""

    @pytest.mark.asyncio
    async def test_execute_playwright_not_installed(self):
        """测试 Playwright 未安装"""
        tool = BrowserTool()
        # 直接修改模块级别的 HAS_PLAYWRIGHT 标志
        import app.tools.tools.browser_tool as bt_mod
        original = bt_mod.HAS_PLAYWRIGHT
        bt_mod.HAS_PLAYWRIGHT = False
        try:
            result = await tool.execute("http://test.com")
            assert result.success is False
            assert "Playwright" in result.error
        finally:
            bt_mod.HAS_PLAYWRIGHT = original

    def _make_mock_playwright(self):
        """创建模拟 playwright 对象"""
        mock_page = AsyncMock()
        mock_page.goto.return_value = MagicMock(status=200)
        mock_page.evaluate.return_value = "Page content"
        mock_page.title.return_value = "Test Page"

        mock_context = AsyncMock()
        mock_context.new_page.return_value = mock_page

        mock_browser = AsyncMock()
        mock_browser.new_context.return_value = mock_context
        mock_browser.close = AsyncMock()

        mock_chromium = MagicMock()
        mock_chromium.launch = AsyncMock(return_value=mock_browser)

        mock_pw = MagicMock()
        mock_pw.chromium = mock_chromium

        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_pw)
        mock_cm.__aexit__ = AsyncMock(return_value=None)

        return mock_cm, mock_page

    @pytest.mark.asyncio
    async def test_execute_success(self):
        """测试执行成功"""
        tool = BrowserTool()
        mock_cm, mock_page = self._make_mock_playwright()

        import app.tools.tools.browser_tool as bt_mod
        original = bt_mod.HAS_PLAYWRIGHT
        bt_mod.HAS_PLAYWRIGHT = True
        try:
            with patch("app.tools.tools.browser_tool.async_playwright", return_value=mock_cm):
                with patch("app.tools.tools.browser_tool.settings") as mock_settings:
                    mock_settings.USER_AGENT = "TestAgent"
                    result = await tool.execute("http://test.com")
        finally:
            bt_mod.HAS_PLAYWRIGHT = original

        assert result.success is True
        assert result.data["url"] == "http://test.com"
        assert result.data["status_code"] == 200
        assert result.data["title"] == "Test Page"

    @pytest.mark.asyncio
    async def test_execute_with_extract_links(self):
        """测试提取链接"""
        tool = BrowserTool()
        mock_cm, mock_page = self._make_mock_playwright()

        links_data = [
            {"text": "Link 1", "href": "http://test.com/1"},
            {"text": "Link 2", "href": "http://test.com/2"},
        ]
        mock_page.evaluate.side_effect = ["Page content", "Test Page", links_data]

        import app.tools.tools.browser_tool as bt_mod
        original = bt_mod.HAS_PLAYWRIGHT
        bt_mod.HAS_PLAYWRIGHT = True
        try:
            with patch("app.tools.tools.browser_tool.async_playwright", return_value=mock_cm):
                with patch("app.tools.tools.browser_tool.settings") as mock_settings:
                    mock_settings.USER_AGENT = "TestAgent"
                    result = await tool.execute("http://test.com", extract_links=True)
        finally:
            bt_mod.HAS_PLAYWRIGHT = original

        assert result.success is True
        assert "links" in result.data

    @pytest.mark.asyncio
    async def test_execute_browser_error(self):
        """测试浏览器启动失败"""
        tool = BrowserTool()

        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(side_effect=Exception("Browser launch failed"))
        mock_cm.__aexit__ = AsyncMock(return_value=None)

        import app.tools.tools.browser_tool as bt_mod
        original = bt_mod.HAS_PLAYWRIGHT
        bt_mod.HAS_PLAYWRIGHT = True
        try:
            with patch("app.tools.tools.browser_tool.async_playwright", return_value=mock_cm):
                result = await tool.execute("http://test.com")
        finally:
            bt_mod.HAS_PLAYWRIGHT = original

        assert result.success is False
        assert "Browser launch failed" in result.error

    @pytest.mark.asyncio
    async def test_execute_wait_selector(self):
        """测试等待选择器"""
        tool = BrowserTool()
        mock_cm, mock_page = self._make_mock_playwright()
        mock_page.wait_for_selector = AsyncMock()

        import app.tools.tools.browser_tool as bt_mod
        original = bt_mod.HAS_PLAYWRIGHT
        bt_mod.HAS_PLAYWRIGHT = True
        try:
            with patch("app.tools.tools.browser_tool.async_playwright", return_value=mock_cm):
                with patch("app.tools.tools.browser_tool.settings") as mock_settings:
                    mock_settings.USER_AGENT = "TestAgent"
                    await tool.execute("http://test.com", wait_selector="#main-content")
        finally:
            bt_mod.HAS_PLAYWRIGHT = original

        mock_page.wait_for_selector.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_wait_selector_timeout_logged(self):
        """测试等待选择器超时会记录警告"""
        tool = BrowserTool()
        mock_cm, mock_page = self._make_mock_playwright()

        async def raise_timeout(*args, **kwargs):
            raise Exception("Timeout")

        mock_page.wait_for_selector = raise_timeout

        import app.tools.tools.browser_tool as bt_mod
        original = bt_mod.HAS_PLAYWRIGHT
        bt_mod.HAS_PLAYWRIGHT = True
        try:
            with patch("app.tools.tools.browser_tool.async_playwright", return_value=mock_cm):
                with patch("app.tools.tools.browser_tool.settings") as mock_settings:
                    mock_settings.USER_AGENT = "TestAgent"
                    with patch("app.tools.tools.browser_tool.logger") as mock_logger:
                        result = await tool.execute("http://test.com", wait_selector="#missing")
        finally:
            bt_mod.HAS_PLAYWRIGHT = original

        mock_logger.warning.assert_called_once()
        assert result.success is True
