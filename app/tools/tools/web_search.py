"""
多搜索引擎路由工具
模仿 PentAGI 的 7 个搜索引擎路由设计

支持的搜索引擎：
- bing: 中文企业搜索（默认）
- duckduckgo: 隐私搜索，无需 API Key
- google: Google Custom Search（需 API Key）
- tavily: AI 搜索，返回答案+深度内容（需 API Key）
- searxng: 开源元搜索，聚合多引擎（自建实例）

自动路由：根据搜索类型选择最合适的引擎
"""

import asyncio
from typing import Optional

import httpx
from bs4 import BeautifulSoup
from loguru import logger

from app.tools.base import BaseTool, ToolResult, ToolType
from app.config import settings


class MultiSearchTool(BaseTool):
    """
    多搜索引擎路由工具

    参考 PentAGI 的设计：
    - 多个搜索引擎，按类型自动路由
    - 统一的结果格式
    - 支持快速搜索和深度搜索两种模式
    """

    name = "multi_search"
    description = "在多个搜索引擎中搜索企业信息。支持 bing（中文企业搜索）、duckduckgo（隐私搜索）、google（Google 搜索）、tavily（AI 搜索）、searxng（元搜索）。自动选择最合适的引擎或同时搜索多个引擎。"
    tool_type = ToolType.SEARCH_NETWORK

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索查询"},
                "engine": {
                    "type": "string",
                    "enum": ["bing", "duckduckgo", "google", "tavily", "searxng", "auto"],
                    "description": "搜索引擎，auto 表示自动选择",
                },
                "num_results": {"type": "integer", "description": "结果数量", "default": 10},
            },
            "required": ["query"],
        }

    async def execute(self, query: str, engine: str = "auto", num_results: int = 10, **kwargs) -> ToolResult:
        """执行搜索"""
        if engine == "auto":
            # 中文查询默认用 Bing，英文用 DuckDuckGo
            engine = "bing" if _is_chinese(query) else "duckduckgo"

        results = []
        try:
            if engine == "bing":
                results = await self._search_bing(query, num_results)
            elif engine == "duckduckgo":
                results = await self._search_duckduckgo(query, num_results)
            elif engine == "google":
                results = await self._search_google(query, num_results)
            elif engine == "tavily":
                results = await self._search_tavily(query, num_results)
            elif engine == "searxng":
                results = await self._search_searxng(query, num_results)
            else:
                return ToolResult(success=False, error=f"不支持的搜索引擎: {engine}")
        except Exception as e:
            logger.error(f"搜索失败: {e}")
            return ToolResult(success=False, error=str(e))

        return ToolResult(
            success=True,
            data={
                "query": query,
                "engine": engine,
                "results": results,
                "count": len(results),
            },
        )

    async def _search_bing(self, query: str, limit: int) -> list[dict]:
        """必应搜索（通过 cn.bing.com）"""
        url = f"https://cn.bing.com/search?q={httpx.URL(query)}&count={limit}"
        headers = {
            "User-Agent": settings.USER_AGENT,
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

        async with httpx.AsyncClient(follow_redirects=True) as client:
            resp = await client.get(url, headers=headers, timeout=15)
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        for li in soup.select("ol#b_results > li.b_algo")[:limit]:
            title_el = li.select_one("h2 a")
            snippet_el = li.select_one("div.b_caption p, div.b_lineclamp2")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "url": title_el.get("href", ""),
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                })

        return results

    async def _search_duckduckgo(self, query: str, limit: int) -> list[dict]:
        """DuckDuckGo 搜索（HTML 解析，无需 API Key）"""
        url = "https://html.duckduckgo.com/html/"
        data = {"q": query}
        headers = {"User-Agent": settings.USER_AGENT}

        async with httpx.AsyncClient(follow_redirects=True) as client:
            resp = await client.post(url, data=data, headers=headers, timeout=15)
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        for div in soup.select("div.result")[:limit]:
            title_el = div.select_one("a.result__a")
            snippet_el = div.select_one("a.result__snippet")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "url": title_el.get("href", ""),
                    "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                })

        return results

    async def _search_google(self, query: str, limit: int) -> list[dict]:
        """Google Custom Search（需要 API Key）"""
        api_key = getattr(settings, "GOOGLE_API_KEY", None)
        cx = getattr(settings, "GOOGLE_CX", None)

        if not api_key or not cx:
            logger.warning("Google API Key 或 CX Key 未配置，回退到 Bing")
            return await self._search_bing(query, limit)

        url = "https://www.googleapis.com/customsearch/v1"
        params = {
            "key": api_key,
            "cx": cx,
            "q": query,
            "num": limit,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.get(url, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data.get("items", [])[:limit]:
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            })

        return results

    async def _search_tavily(self, query: str, limit: int) -> list[dict]:
        """Tavily AI 搜索（需要 API Key）"""
        api_key = getattr(settings, "TAVILY_API_KEY", None)
        if not api_key:
            logger.warning("Tavily API Key 未配置，回退到 DuckDuckGo")
            return await self._search_duckduckgo(query, limit)

        url = "https://api.tavily.com/search"
        payload = {
            "api_key": api_key,
            "query": query,
            "max_results": limit,
            "search_depth": "basic",
            "include_answer": True,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, timeout=15)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data.get("results", [])[:limit]:
            results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("content", ""),
            })
        return results

    async def _search_searxng(self, query: str, limit: int) -> list[dict]:
        """SearXNG 元搜索（自建实例）"""
        instance = getattr(settings, "SEARXNG_INSTANCE", "https://search.bus-hit.me")
        url = f"{instance}/search"
        params = {
            "q": query,
            "format": "json",
            "categories": "general",
            "language": "zh-CN",
            "engines": "google,bing,duckduckgo",
        }
        headers = {"User-Agent": settings.USER_AGENT}

        async with httpx.AsyncClient() as client:
            resp = await client.get(url, params=params, headers=headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data.get("results", [])[:limit]:
            results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("content", ""),
            })
        return results


def _is_chinese(text: str) -> bool:
    """简单判断文本是否包含中文字符"""
    return any("一" <= c <= "鿿" for c in text)
