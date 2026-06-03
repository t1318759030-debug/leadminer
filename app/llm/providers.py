"""
统一 LLM 提供商适配器
模仿 PentAGI 的 providers/ 设计，支持多种 LLM 后端

支持的提供商：
- openai: OpenAI API (GPT-4, GPT-4o)
- anthropic: Anthropic API (Claude)
- deepseek: DeepSeek API
- qwen: 阿里云通义千问
- ollama: 本地 Ollama 服务
- groq: Groq API (快速推理)

统一接口：所有提供商使用相同的调用方式
"""

from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass, field

import httpx
from loguru import logger

from app.config import settings


@dataclass
class LLMMessage:
    """对话消息"""
    role: str  # "system", "user", "assistant"
    content: str


@dataclass
class LLMResponse:
    """LLM 响应"""
    content: str
    model: str
    success: bool = True
    usage: dict = field(default_factory=dict)
    finish_reason: str = "stop"
    error: Optional[str] = None


class BaseProvider(ABC):
    """LLM 提供商基类"""

    name: str = "unnamed"

    @abstractmethod
    async def chat(
        self,
        messages: list[LLMMessage],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: Optional[list[dict]] = None,
    ) -> LLMResponse:
        """发送对话请求"""
        ...

    @abstractmethod
    async def chat_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """发送带工具调用的对话请求"""
        ...


class OpenAIProvider(BaseProvider):
    """OpenAI / 兼容 OpenAI 接口的提供商（DeepSeek、通义千问等）"""

    name = "openai"

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    async def chat(
        self,
        messages: list[LLMMessage],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: Optional[list[dict]] = None,
    ) -> LLMResponse:
        model = model or "gpt-4o"
        url = f"{self.base_url}/chat/completions"

        payload = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        return await _do_request(url, payload, headers, self.name)

    async def chat_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        return await self.chat(messages, model, temperature, max_tokens, tools=tools)


class AnthropicProvider(BaseProvider):
    """Anthropic Claude API"""

    name = "anthropic"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.anthropic.com/v1"

    async def chat(
        self,
        messages: list[LLMMessage],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: Optional[list[dict]] = None,
    ) -> LLMResponse:
        model = model or "claude-sonnet-4-6-20250514"

        # 分离系统消息
        system_msg = next((m.content for m in messages if m.role == "system"), None)
        chat_messages = [
            {"role": m.role, "content": m.content}
            for m in messages
            if m.role in ("user", "assistant")
        ]

        url = f"{self.base_url}/messages"
        payload = {
            "model": model,
            "messages": chat_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_msg:
            payload["system"] = system_msg
        if tools:
            payload["tools"] = tools

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        return await _do_anthropic_request(url, payload, headers, self.name)

    async def chat_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        return await self.chat(messages, model, temperature, max_tokens, tools=tools)


class GroqProvider(BaseProvider):
    """Groq API（超快速推理）"""

    name = "groq"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.groq.com/openai/v1"
        self._inner = OpenAIProvider(api_key=self.api_key, base_url=self.base_url)

    async def chat(
        self,
        messages: list[LLMMessage],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: Optional[list[dict]] = None,
    ) -> LLMResponse:
        model = model or "llama-3.1-70b-versatile"
        return await self._inner.chat(messages, model, temperature, max_tokens, tools)

    async def chat_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        return await self.chat(messages, model, temperature, max_tokens, tools=tools)


class LLMRouter:
    """
    LLM 路由器
    自动选择最合适的提供商，或手动指定

    使用方式：
    1. 注册提供商
    2. 调用 chat() 自动路由或指定提供商
    """

    def __init__(self):
        self._providers: dict[str, BaseProvider] = {}
        self._default: Optional[str] = None

    def register(self, provider: BaseProvider, as_default: bool = False):
        """注册提供商"""
        self._providers[provider.name] = provider
        if as_default or not self._default:
            self._default = provider.name
        logger.info(f"已注册 LLM 提供商: {provider.name}")

    async def chat(
        self,
        messages: list[LLMMessage],
        provider: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs,
    ) -> LLMResponse:
        """发送对话请求"""
        provider_name = provider or self._default
        if not provider_name:
            raise RuntimeError("没有可用的 LLM 提供商")

        p = self._providers.get(provider_name)
        if not p:
            raise ValueError(f"未找到提供商: {provider_name}。可用: {list(self._providers.keys())}")

        return await p.chat(messages, model=model, **kwargs)

    @property
    def available_providers(self) -> list[str]:
        return list(self._providers.keys())

    @property
    def default_provider(self) -> Optional[str]:
        return self._default


# 全局路由器实例
router = LLMRouter()

_shared_llm_client: Optional[httpx.AsyncClient] = None


def get_llm_client() -> httpx.AsyncClient:
    """获取或创建共享的 LLM httpx 客户端"""
    global _shared_llm_client
    if _shared_llm_client is None or _shared_llm_client.is_closed:
        _shared_llm_client = httpx.AsyncClient(timeout=60)
    return _shared_llm_client


async def close_llm_client():
    """关闭共享的 LLM httpx 客户端"""
    global _shared_llm_client
    if _shared_llm_client and not _shared_llm_client.is_closed:
        await _shared_llm_client.aclose()
    _shared_llm_client = None


async def _do_request(url: str, payload: dict, headers: dict, provider_name: str) -> LLMResponse:
    """发送 OpenAI 兼容格式的 HTTP 请求"""
    try:
        client = get_llm_client()
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

        choices = data.get("choices")
        if not choices:
            return LLMResponse(content="", model="", success=False, error="API 返回空 choices")
        choice = choices[0]
        message = choice.get("message", {})

        return LLMResponse(
            content=message.get("content", ""),
            model=data.get("model", ""),
            usage=data.get("usage", {}),
            finish_reason=choice.get("finish_reason", "stop"),
        )
    except Exception as e:
        logger.error(f"LLM 请求失败 ({provider_name}): {e}")
        return LLMResponse(content="", model="", success=False, error=str(e))


async def _do_anthropic_request(url: str, payload: dict, headers: dict, provider_name: str) -> LLMResponse:
    """发送 Anthropic 格式的 HTTP 请求"""
    try:
        client = get_llm_client()
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

        content_blocks = data.get("content", [])
        text = ""
        for block in content_blocks:
            if block.get("type") == "text":
                text += block.get("text", "")

        return LLMResponse(
            content=text,
            model=data.get("model", ""),
            usage=data.get("usage", {}),
            finish_reason=data.get("stop_reason", "end_turn"),
        )
    except Exception as e:
        logger.error(f"LLM 请求失败 ({provider_name}): {e}")
        return LLMResponse(content="", model="", success=False, error=str(e))
