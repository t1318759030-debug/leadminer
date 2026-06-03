"""
测试多搜索引擎路由工具
测试: MultiSearchTool, _is_chinese
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.tools.tools.web_search import MultiSearchTool, _is_chinese


# ============================================================================
# _is_chinese 测试
# ============================================================================

class TestIsChinese:
    """测试中文检测"""

    def test_chinese_text(self):
        """测试中文文本"""
        assert _is_chinese("你好世界") is True
        assert _is_chinese("北京科技有限公司") is True

    def test_english_text(self):
        """测试英文文本"""
        assert _is_chinese("Hello World") is False
        assert _is_chinese("Apple Inc.") is False

    def test_mixed_text(self):
        """测试混合文本"""
        assert _is_chinese("Hello 世界") is True
        assert _is_chinese("北京 tech") is True

    def test_empty_string(self):
        """测试空字符串"""
        assert _is_chinese("") is False

    def test_numbers_and_symbols(self):
        """测试数字和符号"""
        assert _is_chinese("123456") is False
        assert _is_chinese("!@#$%") is False

    def test_single_chinese_char(self):
        """测试单个中文字符"""
        assert _is_chinese("中") is True


# ============================================================================
# MultiSearchTool 属性测试
# ============================================================================

class TestMultiSearchToolAttributes:
    """测试工具属性"""

    def test_tool_name(self):
        """测试工具名称"""
        tool = MultiSearchTool()
        assert tool.name == "multi_search"

    def test_tool_type(self):
        """测试工具类型"""
        from app.tools.base import ToolType
        tool = MultiSearchTool()
        assert tool.tool_type == ToolType.SEARCH_NETWORK

    def test_input_schema(self):
        """测试输入 schema"""
        tool = MultiSearchTool()
        schema = tool.input_schema
        assert schema["type"] == "object"
        assert "query" in schema["required"]
        assert "engine" in schema["properties"]
        assert schema["properties"]["engine"]["enum"] == ["bing", "duckduckgo", "google", "tavily", "searxng", "auto"]


# ============================================================================
# MultiSearchTool 执行测试
# ============================================================================

class TestMultiSearchToolExecute:
    """测试工具执行"""

    @pytest.mark.asyncio
    async def test_execute_auto_routes_to_bing_for_chinese(self):
        """测试自动路由到 Bing（中文查询）"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_bing', new_callable=AsyncMock) as mock_bing:
            mock_bing.return_value = [{"title": "test", "url": "http://test.com", "snippet": "test"}]
            result = await tool.execute(query="北京科技有限公司")

            mock_bing.assert_called_once()
            assert result.success is True
            assert result.data["engine"] == "bing"

    @pytest.mark.asyncio
    async def test_execute_auto_routes_to_duckduckgo_for_english(self):
        """测试自动路由到 DuckDuckGo（英文查询）"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_duckduckgo', new_callable=AsyncMock) as mock_ddg:
            mock_ddg.return_value = [{"title": "test", "url": "http://test.com", "snippet": "test"}]
            result = await tool.execute(query="Apple Inc. technology company")

            mock_ddg.assert_called_once()
            assert result.success is True
            assert result.data["engine"] == "duckduckgo"

    @pytest.mark.asyncio
    async def test_execute_explicit_bing(self):
        """测试显式指定 Bing"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_bing', new_callable=AsyncMock) as mock_bing:
            mock_bing.return_value = []
            result = await tool.execute(query="test", engine="bing")

            mock_bing.assert_called_once()
            assert result.success is True

    @pytest.mark.asyncio
    async def test_execute_explicit_duckduckgo(self):
        """测试显式指定 DuckDuckGo"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_duckduckgo', new_callable=AsyncMock) as mock_ddg:
            mock_ddg.return_value = []
            result = await tool.execute(query="test", engine="duckduckgo")

            mock_ddg.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_explicit_google(self):
        """测试显式指定 Google"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_google', new_callable=AsyncMock) as mock_google:
            mock_google.return_value = []
            result = await tool.execute(query="test", engine="google")

            mock_google.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_unsupported_engine(self):
        """测试不支持的搜索引擎"""
        tool = MultiSearchTool()
        result = await tool.execute(query="test", engine="yahoo")

        assert result.success is False
        assert "不支持的搜索引擎" in result.error

    @pytest.mark.asyncio
    async def test_execute_returns_results(self):
        """测试返回搜索结果"""
        tool = MultiSearchTool()
        mock_results = [
            {"title": "公司A", "url": "http://a.com", "snippet": "描述A"},
            {"title": "公司B", "url": "http://b.com", "snippet": "描述B"},
        ]

        with patch.object(tool, '_search_bing', new_callable=AsyncMock) as mock_bing:
            mock_bing.return_value = mock_results
            result = await tool.execute(query="test", engine="bing")

            assert result.success is True
            assert result.data["count"] == 2
            assert len(result.data["results"]) == 2
            assert result.data["query"] == "test"

    @pytest.mark.asyncio
    async def test_execute_search_exception(self):
        """测试搜索异常"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_bing', new_callable=AsyncMock) as mock_bing:
            mock_bing.side_effect = Exception("网络错误")
            result = await tool.execute(query="test", engine="bing")

            assert result.success is False
            assert "网络错误" in result.error


# ============================================================================
# MultiSearchTool 搜索方法测试
# ============================================================================

class TestMultiSearchToolBing:
    """测试 Bing 搜索"""

    @pytest.mark.asyncio
    async def test_search_bing_success(self):
        """测试 Bing 搜索成功"""
        tool = MultiSearchTool()

        mock_html = """
        <ol id="b_results">
            <li class="b_algo">
                <h2><a href="http://test.com">Test Company</a></h2>
                <div class="b_caption"><p>A test company description</p></div>
            </li>
        </ol>
        """
        mock_resp = MagicMock()
        mock_resp.text = mock_html
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
            results = await tool._search_bing("test", 10)

        assert len(results) == 1
        assert results[0]["title"] == "Test Company"
        assert results[0]["url"] == "http://test.com"

    @pytest.mark.asyncio
    async def test_search_bing_no_results(self):
        """测试 Bing 搜索无结果"""
        tool = MultiSearchTool()

        mock_resp = MagicMock()
        mock_resp.text = "<html><body></body></html>"
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
            results = await tool._search_bing("test", 10)

        assert results == []


class TestMultiSearchToolDuckDuckGo:
    """测试 DuckDuckGo 搜索"""

    @pytest.mark.asyncio
    async def test_search_duckduckgo_success(self):
        """测试 DuckDuckGo 搜索成功"""
        tool = MultiSearchTool()

        mock_html = """
        <div class="result">
            <a class="result__a" href="http://test.com">Test</a>
            <a class="result__snippet">Snippet text</a>
        </div>
        """
        mock_resp = MagicMock()
        mock_resp.text = mock_html
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
            results = await tool._search_duckduckgo("test", 10)

        assert len(results) == 1
        assert results[0]["title"] == "Test"

    @pytest.mark.asyncio
    async def test_search_duckduckgo_no_results(self):
        """测试 DuckDuckGo 搜索无结果"""
        tool = MultiSearchTool()

        mock_resp = MagicMock()
        mock_resp.text = "<html></html>"
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
            results = await tool._search_duckduckgo("test", 10)

        assert results == []


class TestMultiSearchToolGoogle:
    """测试 Google 搜索"""

    @pytest.mark.asyncio
    async def test_search_google_with_api_keys(self):
        """测试 Google 搜索（有 API Key）"""
        tool = MultiSearchTool()

        mock_resp_data = {
            "items": [
                {"title": "Test", "link": "http://test.com", "snippet": "Snippet"},
            ]
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_resp_data
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.settings") as mock_settings:
            mock_settings.GOOGLE_API_KEY = "test-key"
            mock_settings.GOOGLE_CX = "test-cx"

            with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
                results = await tool._search_google("test", 10)

        assert len(results) == 1
        assert results[0]["title"] == "Test"

    @pytest.mark.asyncio
    async def test_search_google_fallback_to_bing(self):
        """测试 Google 搜索无 API Key 时回退到 Bing"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_bing', new_callable=AsyncMock) as mock_bing:
            mock_bing.return_value = [{"title": "fallback", "url": "http://fallback.com"}]

            with patch("app.tools.tools.web_search.settings") as mock_settings:
                mock_settings.GOOGLE_API_KEY = None
                mock_settings.GOOGLE_CX = None

                results = await tool._search_google("test", 10)

            mock_bing.assert_called_once()
            assert len(results) == 1


class TestMultiSearchToolTavily:
    """测试 Tavily 搜索"""

    @pytest.mark.asyncio
    async def test_search_tavily_with_api_key(self):
        """测试 Tavily 搜索（有 API Key）"""
        tool = MultiSearchTool()

        mock_resp_data = {
            "results": [
                {"title": "Tavily Result", "url": "http://tavily.com", "content": "AI search content"},
            ],
            "answer": "This is an AI-generated answer",
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_resp_data
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.settings") as mock_settings:
            mock_settings.TAVILY_API_KEY = "tavily-key"

            with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
                results = await tool._search_tavily("test", 10)

        assert len(results) == 1
        assert results[0]["title"] == "Tavily Result"

    @pytest.mark.asyncio
    async def test_search_tavily_fallback_to_duckduckgo(self):
        """测试 Tavily 无 API Key 时回退到 DuckDuckGo"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_duckduckgo', new_callable=AsyncMock) as mock_ddg:
            mock_ddg.return_value = [{"title": "fallback", "url": "http://fallback.com"}]

            with patch("app.tools.tools.web_search.settings") as mock_settings:
                mock_settings.TAVILY_API_KEY = None

                results = await tool._search_tavily("test", 10)

            mock_ddg.assert_called_once()
            assert len(results) == 1


class TestMultiSearchToolSearXNG:
    """测试 SearXNG 搜索"""

    @pytest.mark.asyncio
    async def test_search_searxng_success(self):
        """测试 SearXNG 搜索成功"""
        tool = MultiSearchTool()

        mock_resp_data = {
            "results": [
                {"title": "SearXNG Result", "url": "http://searxng.com", "content": "Meta search content"},
            ]
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_resp_data
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.settings") as mock_settings:
            mock_settings.SEARXNG_INSTANCE = "https://search.bus-hit.me"
            mock_settings.USER_AGENT = "TestAgent"

            with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
                results = await tool._search_searxng("test", 10)

        assert len(results) == 1
        assert results[0]["title"] == "SearXNG Result"

    @pytest.mark.asyncio
    async def test_search_searxng_default_instance(self):
        """测试 SearXNG 使用默认实例"""
        tool = MultiSearchTool()

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"results": []}
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.tools.tools.web_search.settings") as mock_settings:
            mock_settings.SEARXNG_INSTANCE = ""  # empty means default
            mock_settings.USER_AGENT = "TestAgent"

            with patch("app.tools.tools.web_search.httpx.AsyncClient", return_value=mock_client):
                results = await tool._search_searxng("test", 10)

        # 使用默认 URL
        assert results == []


class TestMultiSearchToolAutoRouteNewEngines:
    """测试新搜索引擎的自动路由"""

    @pytest.mark.asyncio
    async def test_execute_explicit_tavily(self):
        """测试显式指定 Tavily"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_tavily', new_callable=AsyncMock) as mock_tavily:
            mock_tavily.return_value = []
            result = await tool.execute(query="test", engine="tavily")

            mock_tavily.assert_called_once()
            assert result.success is True
            assert result.data["engine"] == "tavily"

    @pytest.mark.asyncio
    async def test_execute_explicit_searxng(self):
        """测试显式指定 SearXNG"""
        tool = MultiSearchTool()

        with patch.object(tool, '_search_searxng', new_callable=AsyncMock) as mock_searxng:
            mock_searxng.return_value = []
            result = await tool.execute(query="test", engine="searxng")

            mock_searxng.assert_called_once()
            assert result.success is True
            assert result.data["engine"] == "searxng"
