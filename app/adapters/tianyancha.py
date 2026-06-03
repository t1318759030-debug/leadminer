"""
天眼查适配器
支持两种模式：
1. API 模式（需要付费 API Key）- 更稳定、数据更完整
2. 网页爬虫模式（免费）- 无需 API Key，支持分页
"""

import asyncio
from typing import Optional
import httpx
from loguru import logger
from bs4 import BeautifulSoup
from app.adapters.base import BaseSource, CompanyResult
from app.adapters.parsers.tianyancha_parser import (
    parse_tianyancha_web_card, parse_tianyancha_api_item,
    parse_tianyancha_api_detail, extract_from_tianyancha_text,
    TY_SEARCH_SELECTORS,
)
from app.config import settings


class TianyanchaAdapter(BaseSource):
    """天眼查适配器（API + 免费网页爬虫双模式）"""

    name = "tianyancha"
    API_BASE = "https://open.tianyancha.com/services/open"
    WEB_BASE = "https://www.tianyancha.com"

    def __init__(self, client: Optional[httpx.AsyncClient] = None):
        self.api_key = settings.TIANYANCHA_API_KEY
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://www.tianyancha.com/",
            },
            follow_redirects=True,
        )

    async def search(
        self, keywords: list[str], location: Optional[str] = None,
        industry: Optional[str] = None, limit: int = 20,
    ) -> list[CompanyResult]:
        """搜索企业（API 模式优先，回退到网页爬虫）"""
        query = self._build_search_query(keywords, location, industry)
        logger.info(f"[天眼查] 搜索: {query}, limit={limit}")

        if self.api_key:
            try:
                results = await self._search_api(query, location, limit)
                if results:
                    return results
            except Exception as e:
                logger.warning(f"[天眼查] API 搜索失败: {e}")

        return await self._search_web_multi(query, location, industry, limit, keywords=keywords)

    async def _search_web_multi(self, query: str, location: Optional[str], industry: Optional[str], limit: int, keywords: Optional[list[str]] = None) -> list[CompanyResult]:
        """多策略网页搜索"""
        strategies = [query]
        if location:
            strategies.extend(f"{location}{kw}" for kw in (keywords or [])[:2])
        if industry:
            strategies.append(f"{industry}公司")
            if location:
                strategies.append(f"{location}{industry}")

        seen, all_results = set(), []
        for sq in [s.strip() for s in strategies if s.strip()][:3]:
            if sq in seen:
                continue
            seen.add(sq)
            try:
                for page in range(1, 4):
                    results = await self._search_web(sq, page)
                    if not results:
                        break
                    all_results.extend(results)
                    if page < 3:
                        await asyncio.sleep(1.5)
            except Exception as e:
                logger.warning(f"[天眼查] 网页搜索失败: {e}")

        seen_names, unique = set(), []
        for c in all_results:
            if c.name not in seen_names:
                seen_names.add(c.name)
                unique.append(c)
        return unique[:limit]

    async def _search_api(self, query: str, location: Optional[str], limit: int) -> list[CompanyResult]:
        """通过 API 搜索"""
        results, page, page_size = [], 1, min(limit, 20)
        while len(results) < limit:
            params = {"keyword": query, "pageNum": page, "pageSize": page_size}
            if location:
                params["province"] = location
            resp = await self.client.get(f"{self.API_BASE}/ic/search/2.0", params=params,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
            data = resp.json()
            if data.get("error_code") != 0:
                break
            items = data.get("result", {}).get("items", [])
            if not items:
                break
            for item in items:
                company = parse_tianyancha_api_item(item)
                if company.is_valid():
                    results.append(company)
            total = data.get("result", {}).get("total", 0)
            if page * page_size >= total:
                break
            page += 1
        return results[:limit]

    async def _search_web(self, query: str, page: int = 1) -> list[CompanyResult]:
        """通过网页爬虫搜索"""
        url = f"{self.WEB_BASE}/search"
        params = {"key": query}
        if page > 1:
            params["pageNum"] = page

        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            return self._parse_web_search(response.text)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                from app.exceptions import PlatformError
                raise PlatformError(f"天眼查请求频率限制: {e}")
            raise Exception(f"天眼查 HTTP 错误: {e}")
        except Exception as e:
            logger.warning(f"[天眼查] 网页访问失败(p{page}): {e}")
            return []

    def _parse_web_search(self, html: str) -> list[CompanyResult]:
        """解析天眼查搜索结果页面"""
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select(TY_SEARCH_SELECTORS)
        if not cards:
            return extract_from_tianyancha_text(soup)
        return [c for card in cards if (c := parse_tianyancha_web_card(card))]

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情"""
        logger.info(f"[天眼查] 获取详情: {company_id_or_url}")
        if self.api_key:
            try:
                params = {"id": company_id_or_url} if company_id_or_url.isdigit() else {"keyword": company_id_or_url}
                response = await self.client.get(
                    f"{self.API_BASE}/ic/baseinfo/2.0", params=params,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                )
                data = response.json()
                if data.get("error_code") == 0:
                    return parse_tianyancha_api_detail(data.get("result", {}))
            except Exception as e:
                logger.warning(f"[天眼查] API 详情失败: {e}")

        if company_id_or_url.startswith("http"):
            try:
                from app.adapters.parsers.common_parser import extract_phone, extract_email
                r = await self.client.get(company_id_or_url)
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "lxml")
                name_el = soup.select_one("h1, [class*='company-name'], [class*='header']")
                name = name_el.get_text(strip=True) if name_el else ""
                if name:
                    text = soup.get_text(" ", strip=True)
                    return CompanyResult(
                        name=name, phone=extract_phone(text), email=extract_email(text),
                        source_platform="tianyancha", source_url=company_id_or_url,
                    )
            except Exception as e:
                logger.warning(f"[天眼查] 网页详情失败: {e}")
        return None

    async def close(self):
        if self._owns_client:
            await self.client.aclose()
