"""
测试 LLM 提供商适配器模块
测试: LLMMessage, LLMResponse, OpenAIProvider, AnthropicProvider, GroqProvider, LLMRouter
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.llm.providers import (
    LLMMessage,
    LLMResponse,
    BaseProvider,
    OpenAIProvider,
    AnthropicProvider,
    GroqProvider,
    LLMRouter,
    _do_request,
    _do_anthropic_request,
)


# ============================================================================
# LLMMessage 测试
# ============================================================================

class TestLLMMessage:
    """测试消息数据类"""

    def test_system_message(self):
        """测试系统消息"""
        msg = LLMMessage(role="system", content="You are a helpful assistant.")
        assert msg.role == "system"
        assert msg.content == "You are a helpful assistant."

    def test_user_message(self):
        """测试用户消息"""
        msg = LLMMessage(role="user", content="Hello")
        assert msg.role == "user"
        assert msg.content == "Hello"

    def test_assistant_message(self):
        """测试助手消息"""
        msg = LLMMessage(role="assistant", content="Hi there!")
        assert msg.role == "assistant"
        assert msg.content == "Hi there!"

    def test_empty_content(self):
        """测试空内容"""
        msg = LLMMessage(role="user", content="")
        assert msg.content == ""


# ============================================================================
# LLMResponse 测试
# ============================================================================

class TestLLMResponse:
    """测试响应数据类"""

    def test_success_response(self):
        """测试成功响应"""
        resp = LLMResponse(
            content="Hello!",
            model="gpt-4o",
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            finish_reason="stop",
        )
        assert resp.content == "Hello!"
        assert resp.model == "gpt-4o"
        assert resp.usage["total_tokens"] == 30
        assert resp.finish_reason == "stop"
        assert resp.error is None

    def test_error_response(self):
        """测试错误响应"""
        resp = LLMResponse(
            content="",
            model="",
            error="Connection refused",
        )
        assert resp.error == "Connection refused"
        assert resp.content == ""

    def test_default_values(self):
        """测试默认值"""
        resp = LLMResponse(content="test", model="test-model")
        assert resp.usage == {}
        assert resp.finish_reason == "stop"
        assert resp.error is None


# ============================================================================
# BaseProvider 测试
# ============================================================================

class TestBaseProvider:
    """测试基类"""

    def test_base_provider_is_abstract(self):
        """验证 BaseProvider 是抽象类"""
        with pytest.raises(TypeError):
            BaseProvider()


# ============================================================================
# OpenAIProvider 测试
# ============================================================================

class TestOpenAIProvider:
    """测试 OpenAI 提供商"""

    def test_init_default_url(self):
        """测试使用默认 URL 初始化"""
        provider = OpenAIProvider(api_key="test-key")
        assert provider.api_key == "test-key"
        assert provider.base_url == "https://api.openai.com/v1"

    def test_init_custom_url(self):
        """测试使用自定义 URL 初始化"""
        provider = OpenAIProvider(api_key="test-key", base_url="https://custom.api/v1")
        assert provider.base_url == "https://custom.api/v1"

    def test_init_trailing_slash_stripped(self):
        """测试 URL 尾部斜杠被去除"""
        provider = OpenAIProvider(api_key="test-key", base_url="https://api.openai.com/v1/")
        assert provider.base_url == "https://api.openai.com/v1"

    def test_provider_name(self):
        """测试提供商名称"""
        provider = OpenAIProvider(api_key="test-key")
        assert provider.name == "openai"

    @pytest.mark.asyncio
    async def test_chat_success(self):
        """测试聊天成功"""
        mock_response_data = {
            "choices": [{
                "message": {"content": "Hello!"},
                "finish_reason": "stop"
            }],
            "model": "gpt-4o",
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        }

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_response_data
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = OpenAIProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await provider.chat(
                messages=[LLMMessage(role="user", content="Hello")],
                model="gpt-4o",
            )

        assert result.content == "Hello!"
        assert result.model == "gpt-4o"
        assert result.usage["total_tokens"] == 30

    @pytest.mark.asyncio
    async def test_chat_default_model(self):
        """测试默认模型为 gpt-4o"""
        captured_payload = {}

        async def capture_post(url, json, headers):
            captured_payload["model"] = json.get("model")
            mock_resp = MagicMock()
            mock_resp.json.return_value = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "model": "gpt-4o"}
            mock_resp.raise_for_status = MagicMock()
            return mock_resp

        mock_client = AsyncMock()
        mock_client.post = capture_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = OpenAIProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            await provider.chat(messages=[LLMMessage(role="user", content="test")])

        assert captured_payload["model"] == "gpt-4o"

    @pytest.mark.asyncio
    async def test_chat_with_tools(self):
        """测试带工具的聊天"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "model": "gpt-4o",
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = OpenAIProvider(api_key="test-key")
        tools = [{"type": "function", "function": {"name": "search"}}]

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await provider.chat_with_tools(
                messages=[LLMMessage(role="user", content="search")],
                tools=tools,
            )

        assert result.content == "ok"

    @pytest.mark.asyncio
    async def test_chat_request_error(self):
        """测试请求失败时返回错误响应"""
        mock_client = AsyncMock()
        mock_client.post.side_effect = Exception("Connection refused")
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = OpenAIProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await provider.chat(messages=[LLMMessage(role="user", content="test")])

        assert result.success is False or result.error is not None
        assert "Connection refused" in result.error


# ============================================================================
# AnthropicProvider 测试
# ============================================================================

class TestAnthropicProvider:
    """测试 Anthropic 提供商"""

    def test_init(self):
        """测试初始化"""
        provider = AnthropicProvider(api_key="test-key")
        assert provider.api_key == "test-key"
        assert provider.base_url == "https://api.anthropic.com/v1"
        assert provider.name == "anthropic"

    @pytest.mark.asyncio
    async def test_chat_success(self):
        """测试聊天成功"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"type": "text", "text": "Hello!"}],
            "model": "claude-sonnet-4-6-20250514",
            "usage": {"input_tokens": 10, "output_tokens": 20},
            "stop_reason": "end_turn",
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = AnthropicProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await provider.chat(
                messages=[LLMMessage(role="user", content="Hello")],
            )

        assert result.content == "Hello!"
        assert result.finish_reason == "end_turn"

    @pytest.mark.asyncio
    async def test_chat_separates_system_message(self):
        """测试系统消息被分离"""
        captured_payload = {}

        async def capture_post(url, json, headers):
            captured_payload.update(json)
            mock_resp = MagicMock()
            mock_resp.json.return_value = {
                "content": [{"type": "text", "text": "ok"}],
                "model": "claude-sonnet-4-6-20250514",
            }
            mock_resp.raise_for_status = MagicMock()
            return mock_resp

        mock_client = AsyncMock()
        mock_client.post = capture_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = AnthropicProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            await provider.chat(messages=[
                LLMMessage(role="system", content="You are helpful."),
                LLMMessage(role="user", content="Hi"),
            ])

        assert captured_payload["system"] == "You are helpful."
        # 系统消息不应出现在 messages 列表中
        roles = [m["role"] for m in captured_payload["messages"]]
        assert "system" not in roles

    @pytest.mark.asyncio
    async def test_chat_default_model(self):
        """测试默认模型"""
        captured_payload = {}

        async def capture_post(url, json, headers):
            captured_payload["model"] = json.get("model")
            mock_resp = MagicMock()
            mock_resp.json.return_value = {"content": [{"type": "text", "text": "ok"}], "model": "claude"}
            mock_resp.raise_for_status = MagicMock()
            return mock_resp

        mock_client = AsyncMock()
        mock_client.post = capture_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = AnthropicProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            await provider.chat(messages=[LLMMessage(role="user", content="test")])

        assert captured_payload["model"] == "claude-sonnet-4-6-20250514"


# ============================================================================
# GroqProvider 测试
# ============================================================================

class TestGroqProvider:
    """测试 Groq 提供商"""

    def test_init(self):
        """测试初始化"""
        provider = GroqProvider(api_key="test-key")
        assert provider.api_key == "test-key"
        assert provider.base_url == "https://api.groq.com/openai/v1"
        assert provider.name == "groq"

    def test_uses_openai_compatible_api(self):
        """测试使用 OpenAI 兼容 API"""
        provider = GroqProvider(api_key="test-key")
        # Groq 内部使用 OpenAIProvider
        internal = OpenAIProvider(api_key=provider.api_key, base_url=provider.base_url)
        assert internal.base_url == "https://api.groq.com/openai/v1"

    @pytest.mark.asyncio
    async def test_chat_default_model(self):
        """测试默认模型为 llama-3.1-70b"""
        captured_payload = {}

        async def capture_post(url, json, headers):
            captured_payload["model"] = json.get("model")
            mock_resp = MagicMock()
            mock_resp.json.return_value = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "model": "llama"}
            mock_resp.raise_for_status = MagicMock()
            return mock_resp

        mock_client = AsyncMock()
        mock_client.post = capture_post
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        provider = GroqProvider(api_key="test-key")

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            await provider.chat(messages=[LLMMessage(role="user", content="test")])

        assert captured_payload["model"] == "llama-3.1-70b-versatile"


# ============================================================================
# LLMRouter 测试
# ============================================================================

class TestLLMRouter:
    """测试 LLM 路由器"""

    def test_init_empty(self):
        """测试初始化空路由器"""
        router = LLMRouter()
        assert router.available_providers == []
        assert router.default_provider is None

    def test_register_provider(self):
        """测试注册提供商"""
        router = LLMRouter()
        provider = OpenAIProvider(api_key="test-key")
        router.register(provider)

        assert router.available_providers == ["openai"]
        assert router.default_provider == "openai"

    def test_register_provider_as_default(self):
        """测试注册为默认提供商"""
        router = LLMRouter()
        provider1 = OpenAIProvider(api_key="key1")
        provider2 = AnthropicProvider(api_key="key2")

        router.register(provider1)
        router.register(provider2, as_default=True)

        assert router.default_provider == "anthropic"

    def test_first_provider_is_default(self):
        """测试第一个注册的提供商是默认"""
        router = LLMRouter()
        provider = OpenAIProvider(api_key="test-key")
        router.register(provider)

        assert router.default_provider == "openai"

    @pytest.mark.asyncio
    async def test_chat_default_provider(self):
        """测试使用默认提供商"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "model": "gpt-4o",
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        router = LLMRouter()
        provider = OpenAIProvider(api_key="test-key")
        router.register(provider)

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await router.chat(messages=[LLMMessage(role="user", content="test")])

        assert result.content == "ok"

    @pytest.mark.asyncio
    async def test_chat_specific_provider(self):
        """测试指定提供商"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "model": "gpt-4o",
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        router = LLMRouter()
        provider = OpenAIProvider(api_key="test-key")
        router.register(provider)

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await router.chat(
                messages=[LLMMessage(role="user", content="test")],
                provider="openai",
            )

        assert result.content == "ok"

    @pytest.mark.asyncio
    async def test_chat_no_provider(self):
        """测试没有提供商时抛出异常"""
        router = LLMRouter()
        with pytest.raises(RuntimeError, match="没有可用的 LLM 提供商"):
            await router.chat(messages=[LLMMessage(role="user", content="test")])

    @pytest.mark.asyncio
    async def test_chat_unknown_provider(self):
        """测试未知提供商时抛出异常"""
        router = LLMRouter()
        provider = OpenAIProvider(api_key="test-key")
        router.register(provider)

        with pytest.raises(ValueError, match="未找到提供商"):
            await router.chat(
                messages=[LLMMessage(role="user", content="test")],
                provider="unknown",
            )

    def test_available_providers(self):
        """测试获取可用提供商列表"""
        router = LLMRouter()
        router.register(OpenAIProvider(api_key="key1"))

        # 再创建一个路由器测试多个
        router2 = LLMRouter()
        router2.register(OpenAIProvider(api_key="key1"))
        router2.register(AnthropicProvider(api_key="key2"))

        assert len(router2.available_providers) == 2
        assert "openai" in router2.available_providers
        assert "anthropic" in router2.available_providers


# ============================================================================
# 全局路由器测试
# ============================================================================

class TestGlobalRouter:
    """测试全局路由器"""

    def test_global_singleton_exists(self):
        """测试全局单例存在"""
        from app.llm.providers import router
        assert isinstance(router, LLMRouter)


# ============================================================================
# 底层请求函数测试
# ============================================================================

class TestDoRequest:
    """测试底层请求函数"""

    @pytest.mark.asyncio
    async def test_do_request_success(self):
        """测试 OpenAI 格式请求成功"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "Hello!"}, "finish_reason": "stop"}],
            "model": "gpt-4o",
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await _do_request("http://test", {}, {}, "test-provider")

        assert result.content == "Hello!"
        assert result.model == "gpt-4o"

    @pytest.mark.asyncio
    async def test_do_request_error(self):
        """测试请求失败"""
        mock_client = AsyncMock()
        mock_client.post.side_effect = Exception("Connection error")
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await _do_request("http://test", {}, {}, "test-provider")

        assert result.error == "Connection error"
        assert result.content == ""

    @pytest.mark.asyncio
    async def test_do_anthropic_request_success(self):
        """测试 Anthropic 格式请求成功"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"type": "text", "text": "Hello!"}, {"type": "text", "text": " World!"}],
            "model": "claude",
            "usage": {"input_tokens": 10, "output_tokens": 20},
            "stop_reason": "end_turn",
        }
        mock_resp.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await _do_anthropic_request("http://test", {}, {}, "anthropic")

        assert result.content == "Hello! World!"
        assert result.finish_reason == "end_turn"

    @pytest.mark.asyncio
    async def test_do_anthropic_request_error(self):
        """测试 Anthropic 请求失败"""
        mock_client = AsyncMock()
        mock_client.post.side_effect = Exception("Timeout")
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("app.llm.providers.httpx.AsyncClient", return_value=mock_client):
            result = await _do_anthropic_request("http://test", {}, {}, "anthropic")

        assert result.error == "Timeout"
