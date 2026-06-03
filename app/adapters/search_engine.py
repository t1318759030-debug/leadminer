"""
搜索引擎适配器
通过必应中国搜索提取企业信息
完全免费，无需 API Key

注意：搜狗/360/百度在服务器环境下会触发验证码，
优先使用必应中国（cn.bing.com）
"""

import re
import httpx
from typing import Optional
from loguru import logger
from bs4 import BeautifulSoup
from app.adapters.base import BaseSource, CompanyResult


class SearchEngineAdapter(BaseSource):
    """搜索引擎适配器（必应中国为主）"""

    name = "search_engine"

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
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
        """通过搜索引擎搜索企业"""
        base_query = self._build_search_query(keywords, location, industry)
        logger.info(f"[搜索引擎] 搜索: {base_query}, limit={limit}")

        all_results = []

        # 策略列表（更精准的搜索词）
        queries = [
            f"{base_query} 有限公司 电话 地址",
            f"{base_query} 公司 官网 联系方式",
        ]

        if location:
            queries.insert(0, f"{location} {industry or keywords[0] if keywords else ''} 有限公司名录")

        for query in queries[:3]:
            try:
                r = await self._search_bing(query, limit)
                all_results.extend(r)
                logger.info(f"[搜索引擎] 必应[{query[:25]}...] 返回 {len(r)} 条")
            except Exception as e:
                logger.warning(f"[搜索引擎] 必应失败: {e}")

        # 去重（按名称）
        seen = set()
        unique = []
        for c in all_results:
            key = c.name.strip()
            if key not in seen:
                seen.add(key)
                unique.append(c)

        logger.info(f"[搜索引擎] 搜索完成，共 {len(unique)} 条去重结果")
        return unique[:limit]

    async def _search_bing(self, query: str, limit: int) -> list[CompanyResult]:
        """必应中国搜索"""
        results = []
        response = await self.client.get(
            "https://cn.bing.com/search",
            params={"q": query, "ensearch": "0"},
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "lxml")

        for item in soup.select("#b_results .b_algo"):
            title_el = item.select_one("h2 a")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            href = title_el.get("href", "")
            snippet_el = item.select_one(".b_caption p, .b_lineclamp2")
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""
            company = self._extract_company(title, snippet, href)
            if company:
                results.append(company)

        return results

    def _extract_company(self, title: str, snippet: str, url: str) -> Optional[CompanyResult]:
        """从搜索结果提取企业信息"""
        text = f"{title} {snippet}"

        # 排除非企业页面
        skip_sites = [
            "zhihu.com", "baidu.com", "zhidao.baidu", "tieba.baidu",
            "csdn.net", "jianshu.com", "bilibili.com", "douyin.com", "weibo.com",
            "douban.com", "mp.weixin.qq.com", "sohu.com", "163.com", "sina.com",
            "google.com", "bing.com", "wikipedia.org", "github.com",
            "tianyancha.com", "qcc.com", "aiqicha.baidu.com",  # 排除竞品
        ]
        if any(site in url.lower() for site in skip_sites):
            return None

        # 排除知识问答
        skip_kw = ["怎么办", "好不好", "是什么", "有哪些", "如何", "为什么", "推荐", "排名", "评测", "哪个好"]
        if any(p in title for p in skip_kw):
            return None

        # 提取企业名称（必须有公司后缀）
        suffixes = r"(?:有限公司|股份有限公司|集团|有限责任公司)"
        match = re.search(r'[一-龥（()）\w]{4,30}' + suffixes, text)
        if not match:
            return None

        name = match.group().strip()

        # 清理噪音
        name = re.sub(r'^\d+', '', name)
        for prefix in ["【", "「", "〖", "欢迎来到", "欢迎访问", "官网-", "首页-"]:
            name = name.replace(prefix, "")
        name = name.strip()

        if len(name) < 4:
            return None

        # 去重名称（如 "上海XX公司上海XX公司" -> "上海XX公司"）
        half = len(name) // 2
        if half >= 4 and name[:half] == name[half:half * 2]:
            name = name[:half]

        # 提取电话
        phone = ""
        phone_match = re.search(r'1[3-9]\d{9}', text)
        if phone_match:
            phone = phone_match.group()
        if not phone:
            landline = re.search(r'0\d{2,3}[-\s]?\d{7,8}', text)
            if landline:
                phone = landline.group()

        # 提取邮箱
        email = ""
        email_match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
        if email_match:
            email = email_match.group()

        # 提取地址
        address = ""
        addr_prefix = re.search(
            r'(?:地址[为是：:]?\s*|位于\s*|坐落于\s*)([一-龥\d][一-龥\d路街道号楼层室弄巷大道广场村园区大厦幢座栋]+)',
            text,
        )
        if addr_prefix:
            addr = addr_prefix.group(1).strip()
            if "有限公司" not in addr and "股份" not in addr and len(addr) > 5:
                address = addr
        else:
            addr_match = re.search(
                r'([一-龥]{2,}(?:省|市|区|县|镇)[一-龥\d]*?(?:路|街|号|栋|层|室|弄|巷|大道|广场)[一-龥\d]*)',
                text,
            )
            if addr_match:
                addr = addr_match.group(1).strip()
                if "有限公司" not in addr and "股份" not in addr and len(addr) > 5:
                    address = addr

        # 提取法人
        legal_person = ""
        lp_match = re.search(r'法定代表人[：:]\s*([一-龥]{2,4})', text)
        if lp_match:
            legal_person = lp_match.group(1)

        return CompanyResult(
            name=name,
            address=address,
            phone=phone,
            email=email,
            legal_person=legal_person,
            description=snippet[:200] if snippet else "",
            source_platform="search_engine",
            source_url=url,
            raw_data={"title": title, "snippet": snippet},
        )

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """访问企业官网获取详情"""
        if not company_id_or_url.startswith("http"):
            return None

        try:
            response = await self.client.get(company_id_or_url)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "lxml")

            title = soup.title.get_text(strip=True) if soup.title else ""
            page_text = soup.get_text(" ", strip=True)

            phone = ""
            m = re.search(r'1[3-9]\d{9}', page_text)
            if m:
                phone = m.group()
            if not phone:
                m = re.search(r'0\d{2,3}[-\s]?\d{7,8}', page_text)
                if m:
                    phone = m.group()

            email = ""
            m = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', page_text)
            if m:
                email = m.group()

            return CompanyResult(
                name=title, website=company_id_or_url,
                phone=phone, email=email,
                source_platform="search_engine", source_url=company_id_or_url,
            )
        except Exception as e:
            logger.error(f"[搜索引擎] 获取详情异常: {e}")
            return None

    async def close(self):
        await self.client.aclose()
