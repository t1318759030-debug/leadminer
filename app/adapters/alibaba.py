"""
阿里巴巴/1688 适配器
从 1688.com 搜索供应商和企业信息
完全免费，无需 API Key
"""

import re
import httpx
import asyncio
from typing import Optional
from loguru import logger
from bs4 import BeautifulSoup
from app.adapters.base import BaseSource, CompanyResult


class AlibabaAdapter(BaseSource):
    """阿里巴巴/1688 适配器"""

    name = "alibaba"
    BASE_URL = "https://s.1688.com"

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://www.1688.com/",
            },
            follow_redirects=True,
        )

    async def search(
        self,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        limit: int = 20,
    ) -> list[CompanyResult]:
        """搜索供应商"""
        query = self._build_search_query(keywords, location, industry)
        logger.info(f"[1688] 搜索: {query}, limit={limit}")

        all_results = []

        # 搜索策略
        queries = [
            f"{query} 厂家",
            f"{query} 供应商",
        ]
        if location:
            queries.insert(0, f"{location} {query}")

        for q in queries[:2]:
            try:
                results = await self._search_company(q, limit)
                all_results.extend(results)
                logger.info(f"[1688] '{q[:20]}' 返回 {len(results)} 条")
                await asyncio.sleep(1)
            except Exception as e:
                logger.warning(f"[1688] 搜索失败: {e}")

        # 去重
        seen = set()
        unique = []
        for c in all_results:
            if c.name not in seen:
                seen.add(c.name)
                unique.append(c)

        logger.info(f"[1688] 搜索完成，共 {len(unique)} 条去重结果")
        return unique[:limit]

    async def _search_company(self, query: str, limit: int) -> list[CompanyResult]:
        """搜索企业供应商"""
        results = []
        url = "https://s.1688.com/company/company_search.htm"
        params = {"keywords": query, "n": "y"}

        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            results = self._parse_search_results(response.text)
        except Exception as e:
            logger.warning(f"[1688] 搜索请求失败: {e}")

        return results[:limit]

    def _parse_search_results(self, html: str) -> list[CompanyResult]:
        """解析搜索结果"""
        results = []
        soup = BeautifulSoup(html, "lxml")

        # 1688 企业搜索结果
        cards = soup.select(
            '[class*="company-item"], '
            '[class*="sm-companyCard"], '
            '[class*="company-card"], '
            '.company-list > div, '
            '[class*="offer-list"] > div'
        )

        if not cards:
            # 从页面文本提取
            return self._extract_from_text(soup)

        for card in cards:
            company = self._parse_card(card)
            if company:
                results.append(company)

        return results

    def _parse_card(self, card) -> Optional[CompanyResult]:
        """解析企业卡片"""
        text = card.get_text(" ", strip=True)

        # 提取企业名称
        name_el = card.select_one(
            'a[href*="company"], [class*="company-name"], [class*="name"], h3 a'
        )
        name = ""
        if name_el:
            name = name_el.get_text(strip=True)

        if not name:
            # 从文本提取公司名
            match = re.search(r'([一-龥（()）\w]{4,30}(?:有限公司|股份有限公司|集团))', text)
            if match:
                name = match.group(1)

        if not name or len(name) < 4:
            return None

        # 清理
        name = re.sub(r'<[^>]+>', '', name).strip()

        href = ""
        if name_el:
            href = name_el.get("href", "")
            if href and not href.startswith("http"):
                href = f"https://detail.1688.com{href}"

        # 提取主营产品
        description = ""
        desc_el = card.select_one('[class*="product"], [class*="biz"], [class*="scope"]')
        if desc_el:
            description = desc_el.get_text(strip=True)[:200]

        # 提取地址
        address = ""
        addr_match = re.search(
            r'([一-龥]{2,}(?:省|市|区|县)[一-龥\d]*?(?:路|街|号|栋|层|室)[一-龥\d]*)',
            text,
        )
        if addr_match:
            address = addr_match.group(1)

        # 提取电话
        phone = ""
        m = re.search(r'1[3-9]\d{9}', text)
        if m:
            phone = m.group()
        if not phone:
            m = re.search(r'0\d{2,3}[-\s]?\d{7,8}', text)
            if m:
                phone = m.group()

        return CompanyResult(
            name=name,
            address=address,
            phone=phone,
            description=description,
            source_platform="alibaba",
            source_url=href,
            raw_data={"text": text[:500]},
        )

    def _extract_from_text(self, soup: BeautifulSoup) -> list[CompanyResult]:
        """从页面文本提取企业"""
        results = []
        text = soup.get_text(" ", strip=True)

        companies = re.findall(
            r'([一-龥（()）\w]{4,40}(?:有限公司|股份有限公司|集团|厂|商行|商店))',
            text,
        )
        seen = set()
        for name in companies:
            name = name.strip()
            if name in seen or len(name) < 4:
                continue
            skip = ["1688", "阿里巴巴", "淘宝", "天猫", "支付宝", "国家企业", "工商"]
            if any(s in name for s in skip):
                continue
            seen.add(name)
            results.append(CompanyResult(
                name=name,
                source_platform="alibaba",
            ))

        return results

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情"""
        logger.info(f"[1688] 获取详情: {company_id_or_url}")

        if not company_id_or_url.startswith("http"):
            return None

        try:
            r = await self.client.get(company_id_or_url)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")

            name_el = soup.select_one("h1, [class*='company-name'], [class*='header']")
            name = name_el.get_text(strip=True) if name_el else ""

            text = soup.get_text(" ", strip=True)

            phone = ""
            m = re.search(r'1[3-9]\d{9}', text)
            if m:
                phone = m.group()
            if not phone:
                m = re.search(r'0\d{2,3}[-\s]?\d{7,8}', text)
                if m:
                    phone = m.group()

            email = ""
            m = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
            if m:
                email = m.group()

            address = ""
            m = re.search(r'([一-龥]{2,}(?:省|市|区|县)[一-龥\d]*?(?:路|街|号|栋|层|室)[一-龥\d]*)', text)
            if m:
                address = m.group(1)

            if name:
                return CompanyResult(
                    name=name, phone=phone, email=email, address=address,
                    source_platform="alibaba", source_url=company_id_or_url,
                )
        except Exception as e:
            logger.warning(f"[1688] 获取详情失败: {e}")

        return None

    async def close(self):
        await self.client.aclose()
