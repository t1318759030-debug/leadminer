"""
国家企业信用信息公示系统适配器
网站: https://www.gsxt.gov.cn/
最权威的免费企业工商信息数据源

通过搜索引擎间接搜索工商信息
"""

import re
import httpx
from typing import Optional
from loguru import logger
from bs4 import BeautifulSoup
from app.adapters.base import BaseSource, CompanyResult


class GsxtAdapter(BaseSource):
    """国家企业信用信息公示系统适配器（通过必应搜索间接获取）"""

    name = "gsxt"
    BASE_URL = "https://www.gsxt.gov.cn"

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "Accept-Language": "zh-CN,zh;q=0.9",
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
        """通过必应搜索工商信息"""
        query = self._build_search_query(keywords, location, industry)
        logger.info(f"[工商系统] 搜索: {query}, limit={limit}")

        results = []
        try:
            results = await self._search_via_bing(query, limit)
            logger.info(f"[工商系统] 搜索完成，返回 {len(results)} 条结果")
        except Exception as e:
            logger.error(f"[工商系统] 搜索异常: {e}")

        return results[:limit]

    async def _search_via_bing(self, query: str, limit: int) -> list[CompanyResult]:
        """通过必应搜索工商信息"""
        results = []
        search_query = f"site:gsxt.gov.cn {query}"

        try:
            response = await self.client.get(
                "https://cn.bing.com/search",
                params={"q": search_query, "ensearch": "0"},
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

                company = self._extract_from_result(title, snippet, href)
                if company and company.is_valid():
                    results.append(company)

        except Exception as e:
            logger.warning(f"[工商系统] 必应搜索失败: {e}")

        return results

    def _extract_from_result(self, title: str, snippet: str, url: str) -> Optional[CompanyResult]:
        """从搜索结果提取工商信息"""
        # 过滤非工商系统网站
        skip_sites = [
            "zhihu.com", "baidu.com", "csdn.net", "jianshu.com", "bilibili.com",
            "douyin.com", "weibo.com", "douban.com", "mp.weixin.qq.com",
            "sohu.com", "163.com", "sina.com", "google.com", "bing.com",
        ]
        if any(site in url.lower() for site in skip_sites):
            return None

        # 必须来自 gsxt.gov.cn
        if "gsxt.gov.cn" not in url.lower():
            return None

        text = f"{title} {snippet}"

        # 提取企业名称（去除后缀）
        name = title
        for suffix in ["-国家企业信用信息公示系统", "-国家企业信用", "—国家企业", "|国家企业",
                       "-全国企业信用信息公示系统", "|信用信息公示"]:
            name = name.replace(suffix, "")
        name = name.strip()

        if not name or len(name) < 4:
            return None

        # 排除非企业名称
        skip_names = [
            "全国企业信用", "国家企业信用", "小微企业名录", "信息公示", "信用信息",
            "国家市场监督管理", "工商行政管理",
            "论坛", "协会", "学会", "研究院", "促进", "商会", "联盟",
            "培训", "学校", "大学", "学院", "医院", "政府", "委员会",
        ]
        if any(s in name for s in skip_names):
            return None

        # 必须有公司后缀
        if not re.search(r'(?:公司|集团|企业|工厂|商店|商行|中心)', name):
            return None

        # 提取统一社会信用代码
        credit_code = ""
        code_match = re.search(r'[0-9A-HJ-NPQRTUWXY]{2}\d{6}[0-9A-HJ-NPQRTUWXY]{10}', text)
        if code_match:
            credit_code = code_match.group()

        # 提取法人
        legal_person = ""
        lp_match = re.search(r'法定代表人[：:]\s*([一-龥]{2,4})', text)
        if lp_match:
            legal_person = lp_match.group(1)

        # 提取注册资本
        capital = ""
        cap_match = re.search(r'注册资本[：:]\s*([\d,.]+\s*(?:万)?元)', text)
        if cap_match:
            capital = cap_match.group(1)

        # 提取状态
        status = ""
        for s in ["存续", "在业", "注销", "吊销", "迁出"]:
            if s in text:
                status = s
                break

        return CompanyResult(
            name=name,
            unified_credit_code=credit_code,
            legal_person=legal_person,
            registered_capital=capital,
            status=status,
            source_platform="gsxt",
            source_url=url,
            raw_data={"title": title, "snippet": snippet},
        )

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情"""
        logger.info(f"[工商系统] 获取详情: {company_id_or_url}")
        if not company_id_or_url.startswith("http"):
            url = f"{self.BASE_URL}/corp-query-entprise-info-{company_id_or_url}.html"
        else:
            url = company_id_or_url
        return None

    async def close(self):
        await self.client.aclose()
