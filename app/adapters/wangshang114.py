"""
网上114适配器（54114.cn）
参考 datugou/spiders 项目的 54114 爬虫
免费企业信息目录，支持行业分类+地区筛选
"""

import re
import httpx
from typing import Optional
from loguru import logger
from bs4 import BeautifulSoup
from app.adapters.base import BaseSource, CompanyResult

# 省份代码映射（来自 datugou/spiders）
PROVINCE_CODES = {
    "北京": "beijing", "上海": "shanghai", "广东": "guangdong",
    "浙江": "zhejiang", "江苏": "jiangsu", "山东": "shandong",
    "四川": "sichuan", "湖北": "hubei", "湖南": "hunan",
    "河南": "henan", "河北": "hebei", "福建": "fujian",
    "安徽": "anhui", "辽宁": "liaoning", "重庆": "chongqing",
    "天津": "tianjin", "陕西": "shaanxi", "云南": "yunnan",
    "广西": "guangxi", "江西": "jiangxi", "山西": "shanxi",
    "黑龙江": "heilongjiang", "吉林": "jilin", "贵州": "guizhou",
    "甘肃": "gansu", "内蒙古": "neimenggu", "新疆": "xinjiang",
    "海南": "hainan", "宁夏": "ningxia", "青海": "qinghai",
    "西藏": "xizang",
}

# 行业分类（常见的前30个）
INDUSTRY_CATEGORIES = {
    "科技": 1, "软件": 2, "电子": 3, "机械": 4, "化工": 5,
    "建筑": 6, "贸易": 7, "食品": 8, "服装": 9, "医药": 10,
    "教育": 11, "咨询": 12, "物流": 13, "金融": 14, "房产": 15,
    "农业": 16, "能源": 17, "环保": 18, "传媒": 19, "旅游": 20,
    "餐饮": 21, "汽车": 22, "家居": 23, "珠宝": 24, "体育": 25,
    "娱乐": 26, "安防": 27, "通信": 28, "电气": 29, "材料": 30,
}


class Wangshang114Adapter(BaseSource):
    """网上114适配器（参考 datugou/spiders 的 54114 爬虫）"""

    name = "wangshang114"
    BASE_URL = "http://m.54114.cn"

    def __init__(self):
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Linux; Android 10; SM-G975F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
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
        """搜索企业（多策略：关键词搜索 + 行业目录）"""
        logger.info(f"[网上114] 搜索: keywords={keywords}, location={location}, limit={limit}")

        all_results = []

        # 策略1: 关键词搜索
        for kw in keywords[:2]:
            try:
                results = await self._search_by_keyword(kw, limit)
                all_results.extend(results)
                logger.info(f"[网上114] 关键词[{kw}] 返回 {len(results)} 条")
            except Exception as e:
                logger.warning(f"[网上114] 关键词搜索失败: {e}")

        # 策略2: 如果有地区+行业，按行业目录搜索
        if location and industry:
            try:
                results = await self._search_by_industry(location, industry, limit)
                all_results.extend(results)
                logger.info(f"[网上114] 行业目录[{location}-{industry}] 返回 {len(results)} 条")
            except Exception as e:
                logger.warning(f"[网上114] 行业目录搜索失败: {e}")

        # 去重
        seen = set()
        unique = []
        for c in all_results:
            if c.name not in seen:
                seen.add(c.name)
                unique.append(c)

        logger.info(f"[网上114] 搜索完成，共 {len(unique)} 条去重结果")
        return unique[:limit]

    async def _search_by_keyword(self, keyword: str, limit: int) -> list[CompanyResult]:
        """关键词搜索"""
        results = []
        url = f"{self.BASE_URL}/search/"
        params = {"kw": keyword, "page": 1}

        for page in range(1, 4):  # 最多3页
            params["page"] = page
            try:
                response = await self.client.get(url, params=params)
                response.raise_for_status()
                page_results = self._parse_search_results(response.text)
                if not page_results:
                    break
                results.extend(page_results)
                if len(results) >= limit:
                    break
            except Exception as e:
                logger.warning(f"[网上114] 搜索第{page}页失败: {e}")
                break

        return results[:limit]

    async def _search_by_industry(self, location: str, industry: str, limit: int) -> list[CompanyResult]:
        """按行业目录搜索（参考 datugou/spiders 的 54114 爬虫逻辑）"""
        results = []

        # 找到省份代码
        province_code = None
        for name, code in PROVINCE_CODES.items():
            if name in location:
                province_code = code
                break

        if not province_code:
            return []

        # 找到行业分类号
        hy_num = None
        for name, num in INDUSTRY_CATEGORIES.items():
            if name in industry:
                hy_num = num
                break

        if not hy_num:
            # 用通用搜索
            return await self._search_by_keyword(f"{location} {industry}", limit)

        # 访问行业目录页
        url = f"{self.BASE_URL}/{province_code}/hangye{hy_num}/"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            results = self._parse_industry_page(response.text, limit)
        except Exception as e:
            logger.warning(f"[网上114] 行业目录访问失败: {e}")

        return results[:limit]

    def _parse_search_results(self, html: str) -> list[CompanyResult]:
        """解析搜索结果页面（参考 datugou/spiders 的解析逻辑）"""
        results = []
        soup = BeautifulSoup(html, "lxml")

        # 提取企业链接和名称（参考 54114 spider: href="(.+html)" title="(.*?)"）
        for link in soup.select("a[href$='.html']"):
            href = link.get("href", "")
            title = link.get("title", "") or link.get_text(strip=True)

            if not title or len(title) < 3:
                continue

            # 排除非企业链接
            if any(skip in title for skip in ["首页", "登录", "注册", "帮助", "关于"]):
                continue

            # 检查是否是企业详情页链接
            if not re.search(r'/\d+\.html$', href):
                continue

            company = CompanyResult(
                name=title,
                source_platform="wangshang114",
                source_url=f"{self.BASE_URL}{href}" if not href.startswith("http") else href,
            )
            results.append(company)

        return results

    def _parse_industry_page(self, html: str, limit: int) -> list[CompanyResult]:
        """解析行业目录页面"""
        results = []
        soup = BeautifulSoup(html, "lxml")

        # 提取企业列表
        for link in soup.select("a[href$='.html']"):
            href = link.get("href", "")
            title = link.get("title", "") or link.get_text(strip=True)

            if not title or len(title) < 3:
                continue

            if not re.search(r'/\d+\.html$', href):
                continue

            company = CompanyResult(
                name=title,
                source_platform="wangshang114",
                source_url=f"{self.BASE_URL}{href}" if not href.startswith("http") else href,
            )
            results.append(company)

            if len(results) >= limit:
                break

        return results

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情（参考 datugou/spiders 的详情页解析）"""
        logger.info(f"[网上114] 获取详情: {company_id_or_url}")

        try:
            if not company_id_or_url.startswith("http"):
                url = f"{self.BASE_URL}{company_id_or_url}"
            else:
                url = company_id_or_url

            response = await self.client.get(url)
            response.raise_for_status()

            return self._parse_detail_page(response.text, url)

        except Exception as e:
            logger.error(f"[网上114] 获取详情异常: {e}")
            return None

    def _parse_detail_page(self, html: str, url: str) -> Optional[CompanyResult]:
        """解析详情页面（参考 datugou/spiders: hynav2 div 中的 li 元素）"""
        soup = BeautifulSoup(html, "lxml")

        # 提取企业名称
        name_el = soup.select_one("h1, .company-name, .title, .compname")
        if not name_el:
            return None

        name = name_el.get_text(strip=True)
        if len(name) < 3:
            return None

        # 提取联系信息（参考 datugou/spiders: hynav2 div 中的 li 元素）
        info = {}

        # 方法1: 从 hynav2 div 提取（datugou/spiders 的方式）
        hynav = soup.select_one(".hynav2, .hynav, .info-list, .detail-info")
        if hynav:
            for li in hynav.select("li"):
                text = li.get_text(strip=True)
                if "：" in text:
                    parts = text.split("：", 1)
                    if len(parts) == 2:
                        key, value = parts
                        info[key.strip()] = value.strip()

        # 方法2: 从整个页面提取
        page_text = soup.get_text(" ", strip=True)

        # 提取电话
        phone = info.get("电话", info.get("联系电话", ""))
        if not phone:
            phone_match = re.search(r'1[3-9]\d{9}', page_text)
            if phone_match:
                phone = phone_match.group()
            else:
                landline = re.search(r'0\d{2,3}[-\s]?\d{7,8}', page_text)
                if landline:
                    phone = landline.group()

        # 提取邮箱
        email = info.get("邮箱", info.get("电子邮箱", ""))
        if not email:
            email_match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', page_text)
            if email_match:
                email = email_match.group()

        # 提取地址
        address = info.get("地址", info.get("公司地址", ""))
        if not address:
            addr_match = re.search(
                r'([一-龥]{2,}(?:省|市|区|县|镇)[一-龥\d]*?(?:路|街|号|栋|层|室|弄|巷|大道|广场)[一-龥\d]*)',
                page_text,
            )
            if addr_match:
                address = addr_match.group(1)

        # 提取法人
        legal_person = info.get("法定代表人", info.get("法人", info.get("负责人", "")))

        return CompanyResult(
            name=name,
            legal_person=legal_person,
            address=address,
            phone=phone,
            email=email,
            website=info.get("网址", info.get("网站", "")),
            business_scope=info.get("经营范围", info.get("公司简介", "")),
            source_platform="wangshang114",
            source_url=url,
            raw_data=info,
        )

    async def close(self):
        await self.client.aclose()
