"""
爱企查适配器（百度旗下，免费）
网站: https://aiqicha.baidu.com/

参考 datugou/spiders 项目的 aiqicha 爬虫：
- 搜索结果以 pageData JSON 嵌入页面
- 支持按省份、注册资本等级、行业代码筛选
- 超过1000条时自动拆分检索
"""

import re
import json
import httpx
from typing import Optional
from loguru import logger
from bs4 import BeautifulSoup
from app.adapters.base import BaseSource, CompanyResult

# 省份代码（来自 datugou/spiders aiqicha 爬虫）
PROVINCE_CODES = {
    "北京": 110000, "天津": 120000, "河北": 130000, "山西": 140000,
    "内蒙古": 150000, "辽宁": 210000, "吉林": 220000, "黑龙江": 230000,
    "上海": 310000, "江苏": 320000, "浙江": 330000, "安徽": 340000,
    "福建": 350000, "江西": 360000, "山东": 370000, "河南": 410000,
    "湖北": 420000, "湖南": 430000, "广东": 440000, "广西": 450000,
    "海南": 460000, "重庆": 500000, "四川": 510000, "贵州": 520000,
    "云南": 530000, "西藏": 540000, "陕西": 610000, "甘肃": 620000,
    "青海": 630000, "宁夏": 640000, "新疆": 650000,
}


class AiqichaAdapter(BaseSource):
    """爱企查适配器（参考 datugou/spiders 的 aiqicha 爬虫）"""

    name = "aiqicha"
    BASE_URL = "https://aiqicha.baidu.com"

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://aiqicha.baidu.com/",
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
        """搜索企业（参考 datugou/spiders 的 pageData 提取方式）"""
        query = self._build_search_query(keywords, location, industry)
        logger.info(f"[爱企查] 搜索: {query}, limit={limit}")

        all_results = []

        # 策略1: 直接搜索
        try:
            results = await self._search_direct(query, limit)
            all_results.extend(results)
            logger.info(f"[爱企查] 直接搜索返回 {len(results)} 条")
        except Exception as e:
            logger.warning(f"[爱企查] 直接搜索失败: {e}")

        # 策略2: 如果有地区，用省份代码筛选（参考 datugou/spiders）
        if location:
            province_code = self._get_province_code(location)
            if province_code:
                try:
                    results = await self._search_with_province(query, province_code, limit)
                    all_results.extend(results)
                    logger.info(f"[爱企查] 省份筛选[{location}] 返回 {len(results)} 条")
                except Exception as e:
                    logger.warning(f"[爱企查] 省份筛选失败: {e}")

        # 去重
        seen = set()
        unique = []
        for c in all_results:
            if c.name not in seen:
                seen.add(c.name)
                unique.append(c)

        logger.info(f"[爱企查] 搜索完成，共 {len(unique)} 条去重结果")
        return unique[:limit]

    async def _search_direct(self, query: str, limit: int) -> list[CompanyResult]:
        """直接搜索（提取 pageData JSON）"""
        results = []

        for page in range(1, 4):  # 最多3页
            url = f"{self.BASE_URL}/s?q={query}&t=0&p={page}"
            try:
                response = await self.client.get(url)
                response.raise_for_status()
                page_results = self._extract_from_pagedata(response.text)
                if not page_results:
                    # 回退到 HTML 解析
                    page_results = self._parse_html(response.text)
                if not page_results:
                    break
                results.extend(page_results)
                if len(results) >= limit:
                    break
            except Exception as e:
                logger.warning(f"[爱企查] 第{page}页失败: {e}")
                break

        return results[:limit]

    async def _search_with_province(self, query: str, province_code: int, limit: int) -> list[CompanyResult]:
        """按省份筛选搜索（参考 datugou/spiders 的筛选逻辑）"""
        results = []

        # 构造筛选URL（参考 datugou/spiders）
        filter_json = json.dumps({"provinceCode": province_code}, ensure_ascii=False)
        url = f"{self.BASE_URL}/s?q={query}&f={filter_json}"

        try:
            response = await self.client.get(url)
            response.raise_for_status()
            results = self._extract_from_pagedata(response.text)
            if not results:
                results = self._parse_html(response.text)
        except Exception as e:
            logger.warning(f"[爱企查] 省份搜索失败: {e}")

        return results[:limit]

    def _extract_from_pagedata(self, html: str) -> list[CompanyResult]:
        """从页面中的 pageData JSON 提取企业信息（参考 datugou/spiders）"""
        results = []

        # 提取 pageData JSON（参考 datugou/spiders: pageData = ({.*})）
        match = re.search(r'pageData\s*=\s*(\{.*?\})\s*;?\s*(?:</script>|$)', html, re.DOTALL)
        if not match:
            # 尝试其他模式
            match = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;', html, re.DOTALL)

        if not match:
            return results

        try:
            data = json.loads(match.group(1))

            # 提取结果列表（参考 datugou/spiders: data['result']['resultList']）
            result_list = []
            if isinstance(data, dict):
                if "result" in data and isinstance(data["result"], dict):
                    result_list = data["result"].get("resultList", [])
                elif "resultList" in data:
                    result_list = data["resultList"]

            for item in result_list:
                if not isinstance(item, dict):
                    continue

                name = item.get("title", item.get("name", item.get("companyName", "")))
                if not name or len(name) < 3:
                    continue

                # 清理HTML标签
                name = re.sub(r'<[^>]+>', '', name).strip()

                company = CompanyResult(
                    name=name,
                    unified_credit_code=item.get("creditCode", item.get("unifiedCreditCode", "")),
                    industry=item.get("industry", item.get("industryName", "")),
                    address=item.get("address", item.get("regAddr", "")),
                    legal_person=item.get("legalPerson", item.get("operName", "")),
                    registered_capital=item.get("regCapital", item.get("regCap", "")),
                    status=item.get("status", item.get("regStatus", "")),
                    establishment_date=item.get("startDate", item.get("estiblishTime", "")),
                    phone=item.get("phone", item.get("contactPhone", "")),
                    email=item.get("email", item.get("contactEmail", "")),
                    website=item.get("website", item.get("websiteUrl", "")),
                    source_platform="aiqicha",
                    source_url=item.get("url", item.get("detailUrl", "")),
                    raw_data=item,
                )
                results.append(company)

        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.debug(f"[爱企查] pageData解析失败: {e}")

        return results

    def _parse_html(self, html: str) -> list[CompanyResult]:
        """HTML 解析回退方案"""
        results = []
        soup = BeautifulSoup(html, "lxml")

        # 查找企业卡片
        cards = soup.select(
            ".result-list .result-item, .company-card, .list-item, "
            "[class*='company'], [class*='result-item']"
        )

        for card in cards:
            name_el = card.select_one(
                "a.title, h3 a, .company-name, [class*='name'], [class*='title']"
            )
            if not name_el:
                continue

            name = name_el.get_text(strip=True)
            href = name_el.get("href", "")

            if not name or len(name) < 3:
                continue

            # 清理HTML标签
            name = re.sub(r'<[^>]+>', '', name).strip()

            info_text = card.get_text(" ", strip=True)

            company = CompanyResult(
                name=name,
                industry=self._extract_field(info_text, ["行业", "所属行业"]),
                address=self._extract_address(info_text),
                legal_person=self._extract_field(info_text, ["法人", "法定代表人"]),
                registered_capital=self._extract_field(info_text, ["注册资本"]),
                status=self._extract_status(info_text),
                source_platform="aiqicha",
                source_url=f"https://aiqicha.baidu.com{href}" if href and not href.startswith("http") else href,
                raw_data={"text": info_text[:500]},
            )
            if company.is_valid():
                results.append(company)

        return results

    def _get_province_code(self, location: str) -> Optional[int]:
        """获取省份代码"""
        for name, code in PROVINCE_CODES.items():
            if name in location:
                return code
        return None

    def _extract_field(self, text: str, keywords: list[str]) -> str:
        """从文本中提取指定字段"""
        for kw in keywords:
            match = re.search(rf'{kw}[：:]\s*([一-龥\w]+)', text)
            if match:
                return match.group(1).strip()
        return ""

    def _extract_address(self, text: str) -> str:
        """提取地址"""
        match = re.search(
            r'([一-龥]{2,}(?:省|市|区|县|镇)[一-龥\d]*?(?:路|街|号|栋|层|室|弄|巷|大道|广场)[一-龥\d]*)',
            text,
        )
        return match.group(1) if match else ""

    def _extract_status(self, text: str) -> str:
        """提取经营状态"""
        for status in ["存续", "在业", "注销", "吊销", "迁出", "停业"]:
            if status in text:
                return status
        return ""

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情"""
        logger.info(f"[爱企查] 获取详情: {company_id_or_url}")

        try:
            if company_id_or_url.startswith("http"):
                url = company_id_or_url
            else:
                url = f"{self.BASE_URL}/company/{company_id_or_url}"

            response = await self.client.get(url)
            response.raise_for_status()

            # 尝试从 pageData 提取
            results = self._extract_from_pagedata(response.text)
            if results:
                return results[0]

            # 回退到 HTML 解析
            return self._parse_detail_html(response.text, url)

        except Exception as e:
            logger.error(f"[爱企查] 获取详情异常: {e}")
            return None

    def _parse_detail_html(self, html: str, url: str) -> Optional[CompanyResult]:
        """HTML 解析详情页"""
        soup = BeautifulSoup(html, "lxml")

        name_el = soup.select_one("h1, .company-name, .header-title")
        if not name_el:
            return None

        name = name_el.get_text(strip=True)

        # 提取信息行
        info = {}
        for row in soup.select("table tr, .info-item, .detail-info .row"):
            cells = row.select("td, .label, .value")
            if len(cells) >= 2:
                label = cells[0].get_text(strip=True)
                value = cells[1].get_text(strip=True)
                if label and value:
                    info[label] = value

        page_text = soup.get_text(" ", strip=True)

        phone = info.get("电话", "")
        if not phone:
            m = re.search(r'1[3-9]\d{9}', page_text)
            if m:
                phone = m.group()

        email = info.get("邮箱", "")
        if not email:
            m = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', page_text)
            if m:
                email = m.group()

        return CompanyResult(
            name=name,
            unified_credit_code=info.get("统一社会信用代码", ""),
            industry=info.get("行业", info.get("所属行业", "")),
            address=info.get("地址", info.get("企业地址", "")),
            legal_person=info.get("法定代表人", info.get("法人", "")),
            registered_capital=info.get("注册资本", ""),
            status=info.get("经营状态", ""),
            establishment_date=info.get("成立日期", ""),
            business_scope=info.get("经营范围", ""),
            phone=phone,
            email=email,
            website=info.get("网址", info.get("网站", "")),
            source_platform="aiqicha",
            source_url=url,
            raw_data=info,
        )

    async def close(self):
        await self.client.aclose()
