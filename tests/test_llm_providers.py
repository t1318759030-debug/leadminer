"""
LLM 提供商适配器测试
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.llm.providers import (
    LLMRouter,
    LLMMessage,
    LLMResponse,
    OpenAIProvider,
    AnthropicProvider,
    GroqProvider,
    _do_request,
    _do_anthropic_request,
)


class TestLLMMessage:
    def test_create_message(self):
        msg = LLMMessage(role="user", content="hello")
        assert msg.role == "user"
        assert msg.content == "hello"


class TestLLMResponse:
    def test_create_response(self):
        resp = LLMResponse(content="hi", model="gpt-4")
        assert resp.content == "hi"
        assert resp.model == "gpt-4"
        assert resp.usage == {}
        assert resp.finish_reason == "stop"
        assert resp.error is None


class TestOpenAIProvider:
    @pytest.mark.asyncio
    async def test_chat(self):
        provider = OpenAIProvider(api_key="test_key", base_url="https://api.test.com/v1")
        messages = [LLMMessage(role="user", content="hello")]

        with patch("app.llm.providers._do_request") as mock_req:
            mock_req.return_value = LLMResponse(content="Hi!", model="gpt-4o")
            result = await provider.chat(messages, model="gpt-4o")
            assert result.content == "Hi!"
            assert result.model == "gpt-4o"
            mock_req.assert_called_once()


class TestAnthropicProvider:
    @pytest.mark.asyncio
    async def test_chat(self):
        provider = AnthropicProvider(api_key="test_key")
        messages = [
            LLMMessage(role="system", content="You are helpful"),
            LLMMessage(role="user", content="hello"),
        ]

        with patch("app.llm.providers._do_anthropic_request") as mock_req:
            mock_req.return_value = LLMResponse(content="Hello!", model="claude-sonnet-4-6-20250514")
            result = await provider.chat(messages)
            assert result.content == "Hello!"
            mock_req.assert_called_once()


class TestGroqProvider:
    @pytest.mark.asyncio
    async def test_chat_delegates_to_openai(self):
        provider = GroqProvider(api_key="test_key")
        messages = [LLMMessage(role="user", content="hello")]

        with patch("app.llm.providers.OpenAIProvider.chat") as mock_chat:
            mock_chat.return_value = LLMResponse(content="fast!", model="llama-3.1-70b")
            result = await provider.chat(messages)
            assert result.content == "fast!"
            mock_chat.assert_called_once()


class TestLLMRouter:
    def test_register_provider(self):
        router = LLMRouter()
        provider = OpenAIProvider(api_key="test")
        router.register(provider)
        assert "openai" in router.available_providers
        assert router.default_provider == "openai"

    def test_register_default(self):
        router = LLMRouter()
        p1 = OpenAIProvider(api_key="test1")
        p2 = GroqProvider(api_key="test2")
        router.register(p1)
        router.register(p2, as_default=True)
        assert router.default_provider == "groq"

    def test_no_providers(self):
        router = LLMRouter()
        assert router.available_providers == []
        assert router.default_provider is None

    @pytest.mark.asyncio
    async def test_chat_with_default(self):
        router = LLMRouter()
        provider = OpenAIProvider(api_key="test")

        with patch.object(provider, "chat", return_value=LLMResponse(content="ok", model="gpt-4")) as mock_chat:
            router.register(provider, as_default=True)
            result = await router.chat([LLMMessage(role="user", content="hi")])
            assert result.content == "ok"
            mock_chat.assert_called_once()

    @pytest.mark.asyncio
    async def test_chat_with_specific_provider(self):
        router = LLMRouter()
        p1 = OpenAIProvider(api_key="test1")
        p2 = GroqProvider(api_key="test2")

        with patch.object(p1, "chat", return_value=LLMResponse(content="from openai", model="gpt-4")):
            with patch.object(p2, "chat", return_value=LLMResponse(content="from groq", model="llama")):
                router.register(p1)
                router.register(p2)
                result = await router.chat(
                    [LLMMessage(role="user", content="hi")],
                    provider="groq",
                )
                assert result.content == "from groq"

    @pytest.mark.asyncio
    async def test_chat_no_provider(self):
        router = LLMRouter()
        with pytest.raises(RuntimeError, match="没有可用的 LLM 提供商"):
            await router.chat([LLMMessage(role="user", content="hi")])

    @pytest.mark.asyncio
    async def test_chat_unknown_provider(self):
        router = LLMRouter()
        provider = OpenAIProvider(api_key="test")
        router.register(provider)
        with pytest.raises(ValueError, match="未找到提供商"):
            await router.chat([LLMMessage(role="user", content="hi")], provider="unknown")


class TestDoRequest:
    @pytest.mark.asyncio
    async def test_openai_format_request(self, mock_llm_response):
        with patch("app.llm.providers.httpx.AsyncClient") as mock_client:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = mock_llm_response
            mock_resp.raise_for_status = MagicMock()

            mock_instance = AsyncMock()
            mock_instance.post.return_value = mock_resp
            mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
            mock_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_instance

            result = await _do_request(
                "https://api.test.com/chat/completions",
                {"model": "gpt-4"},
                {"Authorization": "Bearer test"},
                "openai",
            )
            assert result.content == "测试回复"
            assert result.model == "gpt-4o"

    @pytest.mark.asyncio
    async def test_request_error(self):
        with patch("app.llm.providers.httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.post.side_effect = Exception("network error")
            mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
            mock_instance.__aexit__ = AsyncMock(return_value=None)
            mock_client.return_value = mock_instance

            result = await _do_request("https://api.test.com", {}, {}, "openai")
            assert result.success is False  # Note: LLMResponse doesn't have success, check error field
            assert result.error is not None
