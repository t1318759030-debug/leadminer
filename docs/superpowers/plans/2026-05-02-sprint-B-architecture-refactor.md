# Sprint B：代码架构重构 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 将大文件拆分、消除重复代码、统一错误处理、实现共享连接池，使所有适配器文件 ≤ 150 行。

**架构：** 新增 `app/adapters/parsers/` 目录存放解析逻辑，`app/exceptions.py` 存放自定义异常，registry 管理共享 httpx client。

**技术栈：** Python, httpx, pytest, pytest-asyncio

**预估时间：** 约 2-3 小时（含测试）

---

## 文件结构

| 操作 | 文件 | 说明 |
|------|------|------|
| 创建 | `app/exceptions.py` | 自定义异常类 |
| 创建 | `app/adapters/parsers/__init__.py` | parser 模块入口 |
| 创建 | `app/adapters/parsers/common_parser.py` | 通用提取函数（电话/邮箱/地址等） |
| 创建 | `app/adapters/parsers/tianyancha_parser.py` | 天眼查专用解析 |
| 创建 | `app/adapters/parsers/qichacha_parser.py` | 企查查专用解析 |
| 创建 | `tests/test_common_parser.py` | 通用 parser 测试 |
| 创建 | `tests/test_exceptions.py` | 异常类测试 |
| 修改 | `app/adapters/tianyancha.py` | 简化为路由层，调用 parser |
| 修改 | `app/adapters/qichacha.py` | 简化为路由层，调用 parser |
| 修改 | `app/adapters/registry.py` | 管理共享 httpx client |
| 修改 | `app/main.py` | 创建共享 client 传入 registry |
| 修改 | `app/adapters/base.py` | 基类接收共享 client |
| 修改 | `app/routers/search.py` | 移除 try/except，用全局异常处理 |
| 修改 | `app/services/search_service.py` | 移除 try/except，抛自定义异常 |

---

## 任务 B1：创建自定义异常模块

### 任务 B1：异常类定义

**文件：**
- 创建：`app/exceptions.py`
- 测试：`tests/test_exceptions.py`

- [ ] **步骤 1：编写异常类**

```python
# app/exceptions.py
"""
自定义异常层次结构
统一错误处理，各层抛出自定义异常而非裸 Exception
"""


class LeadMinerError(Exception):
    """所有自定义异常的基类"""
    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class PlatformError(LeadMinerError):
    """平台适配器级别错误（网络失败、反爬、认证失败）"""
    pass


class ParseError(LeadMinerError):
    """解析失败（HTML 结构变化、字段提取失败）"""
    pass


class RateLimitError(PlatformError):
    """请求频率限制"""
    pass


class AuthError(PlatformError):
    """认证失败（API Key 无效、过期）"""
    pass


class SearchError(LeadMinerError):
    """搜索服务级别错误"""
    pass


class ValidationError(LeadMinerError):
    """数据验证失败"""
    pass
```

- [ ] **步骤 2：编写异常测试**

```python
# tests/test_exceptions.py
import pytest
from app.exceptions import (
    LeadMinerError, PlatformError, ParseError,
    RateLimitError, AuthError, SearchError, ValidationError,
)


def test_leadminer_error_basic():
    err = LeadMinerError("测试错误", details={"key": "value"})
    assert str(err) == "测试错误"
    assert err.details == {"key": "value"}


def test_leadminer_error_no_details():
    err = LeadMinerError("简单错误")
    assert err.details == {}


def test_platform_error_inherits():
    err = PlatformError("平台挂了")
    assert isinstance(err, LeadMinerError)


def test_rate_limit_inherits_platform():
    err = RateLimitError("被封了")
    assert isinstance(err, PlatformError)
    assert isinstance(err, LeadMinerError)


def test_auth_error_inherits_platform():
    err = AuthError("key 无效")
    assert isinstance(err, PlatformError)


def test_parse_error_standalone():
    err = ParseError("HTML 解析失败", details={"tag": "div"})
    assert isinstance(err, LeadMinerError)
    assert err.details == {"tag": "div"}


def test_search_error_standalone():
    err = SearchError("搜索超时")
    assert isinstance(err, LeadMinerError)


def test_validation_error_standalone():
    err = ValidationError("字段缺失", details={"field": "name"})
    assert isinstance(err, LeadMinerError)
```

- [ ] **步骤 3：运行测试验证通过**

```bash
cd F:/xiaoshougognju && pytest tests/test_exceptions.py -v
```

预期：8 passed

- [ ] **步骤 4：Commit**

```bash
cd F:/xiaoshougognju
git add app/exceptions.py tests/test_exceptions.py
git commit -m "feat(B1): 添加自定义异常层次结构"
```

---

## 任务 B2：创建通用 Parser 模块

### 任务 B2.1：通用提取函数

**文件：**
- 创建：`app/adapters/parsers/__init__.py`
- 创建：`app/adapters/parsers/common_parser.py`
- 创建：`tests/test_common_parser.py`

- [ ] **步骤 1：创建 __init__.py**

```python
# app/adapters/parsers/__init__.py
from app.adapters.parsers.common_parser import (
    extract_phone,
    extract_email,
    extract_address,
    extract_legal_person,
    extract_capital,
    extract_date,
    extract_status,
    extract_company_names,
)

__all__ = [
    "extract_phone", "extract_email", "extract_address",
    "extract_legal_person", "extract_capital", "extract_date",
    "extract_status", "extract_company_names",
]
```

- [ ] **步骤 2：编写通用提取函数**

```python
# app/adapters/parsers/common_parser.py
"""
通用信息提取函数
从 HTML/文本中提取电话、邮箱、地址、法人等字段
被天眼查、企查查等适配器共用
"""

import re
from typing import Optional


def extract_phone(text: str) -> str:
    """从文本中提取手机号或座机号"""
    # 手机号优先
    m = re.search(r'1[3-9]\d{9}', text)
    if m:
        return m.group()
    # 座机号
    m = re.search(r'0\d{2,3}[-\s]?\d{7,8}', text)
    if m:
        return m.group()
    return ""


def extract_email(text: str) -> str:
    """从文本中提取邮箱"""
    m = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    return m.group() if m else ""


def extract_address(text: str) -> str:
    """从文本中提取地址"""
    # 策略1：地址关键词后跟随
    m = re.search(
        r'(?:地址[：:]?\s*|位于\s*|坐落于\s*)([一-龥\d][一-龥\d路街道号楼层室弄巷大道广场村园区大厦幢座栋]+)',
        text,
    )
    if m:
        addr = m.group(1).strip()
        if "有限公司" not in addr and "股份" not in addr and len(addr) > 5:
            return addr
    # 策略2：省市区开头 + 道路门牌
    m = re.search(
        r'([一-龥]{2,}(?:省|市|区|县|镇)[一-龥\d]*?(?:路|街|号|栋|层|室|弄|巷|大道|广场)[一-龥\d]*)',
        text,
    )
    if m:
        addr = m.group(1).strip()
        if "有限公司" not in addr and "股份" not in addr and len(addr) > 5:
            return addr
    return ""


def extract_legal_person(text: str) -> str:
    """提取法定代表人姓名"""
    m = re.search(r'法定代表人[：:]\s*([一-龥]{2,4})', text)
    return m.group(1) if m else ""


def extract_capital(text: str) -> str:
    """提取注册资本"""
    m = re.search(r'注册资本[：:]\s*([\d,.]+\s*(?:万)?元)', text)
    return m.group(1) if m else ""


def extract_date(text: str) -> str:
    """提取成立日期"""
    m = re.search(r'(?:成立日期[：:]?\s*)?(\d{4}[-/]\d{1,2}[-/]\d{1,2})', text)
    return m.group(1) if m else ""


def extract_status(text: str) -> str:
    """提取经营状态"""
    for s in ["存续", "在业", "注销", "吊销", "迁出"]:
        if s in text:
            return s
    return ""


def extract_company_names(text: str) -> list[str]:
    """从文本中提取所有可能的公司名称"""
    companies = re.findall(
        r'([一-龥（()）\w]{4,40}(?:有限公司|股份有限公司|集团))',
        text,
    )
    skip = [
        "国家企业", "全国企业", "工商行政", "信用信息", "促进", "商会",
        "天眼查", "企查查", "爱企查", "搜索引擎", "信息科技有限公司",
        "数据科技有限公司", "网络科技有限公司",
    ]
    seen = set()
    result = []
    for name in companies:
        name = name.strip()
        if name in seen or len(name) < 4:
            continue
        if any(s in name for s in skip):
            continue
        seen.add(name)
        result.append(name)
    return result
```

- [ ] **步骤 3：编写 parser 测试**

```python
# tests/test_common_parser.py
import pytest
from app.adapters.parsers.common_parser import (
    extract_phone, extract_email, extract_address,
    extract_legal_person, extract_capital, extract_date,
    extract_status, extract_company_names,
)


class TestExtractPhone:
    def test_mobile_phone(self):
        assert extract_phone("联系电话：13812345678") == "13812345678"

    def test_landline(self):
        result = extract_phone("电话：021-12345678")
        assert result == "021-12345678"

    def test_landline_no_dash(self):
        result = extract_phone("电话 02112345678")
        assert result == "02112345678"

    def test_no_phone(self):
        assert extract_phone("没有电话的文本") == ""

    def test_mobile_priority_over_landline(self):
        text = "手机13812345678 座机021-12345678"
        assert extract_phone(text) == "13812345678"


class TestExtractEmail:
    def test_valid_email(self):
        assert extract_email("邮箱：test@example.com") == "test@example.com"

    def test_email_with_plus(self):
        assert extract_email("contact+test@domain.org") == "contact+test@domain.org"

    def test_no_email(self):
        assert extract_email("没有邮箱的文本") == ""


class TestExtractAddress:
    def test_address_with_keyword(self):
        result = extract_address("地址：北京市朝阳区建国路88号")
        assert "北京市朝阳区建国路88号" == result

    def test_address_with_province(self):
        result = extract_address("上海市浦东新区陆家嘴环路100号")
        assert result == "上海市浦东新区陆家嘴环路100号"

    def test_address_excludes_company(self):
        # 地址中不应包含公司名称
        result = extract_address("地址：北京市朝阳区某某有限公司")
        assert result == ""

    def test_no_address(self):
        assert extract_address("没有地址的文本") == ""


class TestExtractLegalPerson:
    def test_valid_legal_person(self):
        assert extract_legal_person("法定代表人：张三") == "张三"

    def test_with_colon_variant(self):
        assert extract_legal_person("法定代表人:李四") == "李四"

    def test_no_legal_person(self):
        assert extract_legal_person("没有法人的文本") == ""


class TestExtractCapital:
    def test_valid_capital(self):
        assert extract_capital("注册资本：100万元") == "100万元"

    def test_capital_no_wan(self):
        assert extract_capital("注册资本：5000元") == "5000元"

    def test_no_capital(self):
        assert extract_capital("没有资本的文本") == ""


class TestExtractDate:
    def test_date_with_label(self):
        assert extract_date("成立日期：2020-01-15") == "2020-01-15"

    def test_date_bare(self):
        assert extract_date("2021-06-30 开业") == "2021-06-30"

    def test_no_date(self):
        assert extract_date("没有日期的文本") == ""


class TestExtractStatus:
    @pytest.mark.parametrize("status", ["存续", "在业", "注销", "吊销", "迁出"])
    def test_all_statuses(self, status):
        assert extract_status(f"公司状态：{status}") == status

    def test_no_status(self):
        assert extract_status("没有状态的文本") == ""


class TestExtractCompanyNames:
    def test_valid_names(self):
        text = "上海科技有限公司和北京集团股份有限公司"
        names = extract_company_names(text)
        assert len(names) == 2
        assert "上海科技有限公司" in names
        assert "北京集团股份有限公司" in names

    def test_skips_search_engines(self):
        text = "天眼查企查查爱企查搜索引擎"
        assert extract_company_names(text) == []

    def test_dedup(self):
        text = "上海科技有限公司上海科技有限公司"
        assert len(extract_company_names(text)) == 1

    def test_min_length(self):
        assert extract_company_names("小公司有限公司") == []
```

- [ ] **步骤 4：运行测试验证通过**

```bash
cd F:/xiaoshougognju && pytest tests/test_common_parser.py -v
```

预期：25+ passed

- [ ] **步骤 5：Commit**

```bash
cd F:/xiaoshougognju
git add app/adapters/parsers/ tests/test_common_parser.py
git commit -m "feat(B2): 创建通用 parser 模块，提取公共提取逻辑"
```

---

## 任务 B3：简化天眼查适配器

### 任务 B3：tianyancha.py 重构

**文件：**
- 创建：`app/adapters/parsers/tianyancha_parser.py`
- 修改：`app/adapters/tianyancha.py`

- [ ] **步骤 1：创建天眼查专用 parser**

```python
# app/adapters/parsers/tianyancha_parser.py
"""
天眼查专用解析函数
从天眼查 HTML/API 响应中提取企业信息
"""

from typing import Optional
from bs4 import BeautifulSoup
from app.adapters.base import CompanyResult
from app.adapters.parsers.common_parser import (
    extract_phone, extract_email, extract_address,
    extract_legal_person, extract_capital, extract_date,
    extract_status, extract_company_names,
)


def parse_tianyancha_web_card(card) -> Optional[CompanyResult]:
    """解析天眼查搜索结果中的单个企业卡片"""
    name_el = card.select_one(
        'a[href*="/company/"], h3 a, [class*="name"] a, [class*="title"] a'
    )
    if not name_el:
        return None

    name = name_el.get_text(strip=True)
    if not name or len(name) < 4:
        return None

    href = name_el.get("href", "")
    if href and not href.startswith("http"):
        href = f"https://www.tianyancha.com{href}"

    text = card.get_text(" ", strip=True)

    return CompanyResult(
        name=name,
        legal_person=extract_legal_person(text),
        registered_capital=extract_capital(text),
        status=extract_status(text),
        establishment_date=extract_date(text),
        address=extract_address(text),
        phone=extract_phone(text),
        email=extract_email(text),
        source_platform="tianyancha",
        source_url=href,
        raw_data={"text": text[:500]},
    )


def parse_tianyancha_api_item(item: dict) -> CompanyResult:
    """解析天眼查 API 搜索结果项"""
    return CompanyResult(
        name=item.get("name", ""),
        unified_credit_code=item.get("creditCode", ""),
        industry=item.get("industry", ""),
        province=item.get("province", ""),
        city=item.get("city", ""),
        address=item.get("regLocation", ""),
        website=item.get("website", ""),
        legal_person=item.get("legalPersonName", ""),
        registered_capital=item.get("regCapital", ""),
        status=item.get("regStatus", ""),
        establishment_date=item.get("estiblishTime", ""),
        business_scope=item.get("businessScope", ""),
        description=item.get("brief", ""),
        employee_count=item.get("socialStaffNum"),
        source_platform="tianyancha",
        source_url=item.get("url", ""),
        raw_data=item,
    )


def parse_tianyancha_api_detail(result: dict) -> CompanyResult:
    """解析天眼查 API 详情响应"""
    return CompanyResult(
        name=result.get("name", ""),
        unified_credit_code=result.get("creditCode", ""),
        industry=result.get("industry", ""),
        province=result.get("province", ""),
        city=result.get("city", ""),
        address=result.get("regLocation", ""),
        website=result.get("website", ""),
        legal_person=result.get("legalPersonName", ""),
        registered_capital=result.get("regCapital", ""),
        status=result.get("regStatus", ""),
        establishment_date=result.get("estiblishTime", ""),
        business_scope=result.get("businessScope", ""),
        description=result.get("brief", ""),
        employee_count=result.get("socialStaffNum"),
        phone=result.get("phoneNumber", ""),
        email=result.get("email", ""),
        source_platform="tianyancha",
        source_url=result.get("url", ""),
        raw_data=result,
    )


def extract_from_tianyancha_text(soup: BeautifulSoup) -> list[CompanyResult]:
    """从天眼查页面文本中提取公司名称（回退方案）"""
    text = soup.get_text(" ", strip=True)
    names = extract_company_names(text)
    return [
        CompanyResult(name=name, source_platform="tianyancha")
        for name in names
    ]
```

- [ ] **步骤 2：简化 tianyancha.py 适配器**

```python
# app/adapters/tianyancha.py (完整替换)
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
    parse_tianyancha_web_card,
    parse_tianyancha_api_item,
    parse_tianyancha_api_detail,
    extract_from_tianyancha_text,
)
from app.config import settings
from app.exceptions import PlatformError, AuthError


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
        self,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        limit: int = 20,
    ) -> list[CompanyResult]:
        """搜索企业（API 模式优先，回退到网页爬虫）"""
        query = self._build_search_query(keywords, location, industry)
        logger.info(f"[天眼查] 搜索: {query}, limit={limit}")

        if self.api_key:
            try:
                results = await self._search_api(query, location, limit)
                if results:
                    return results
            except AuthError:
                raise
            except Exception as e:
                logger.warning(f"[天眼查] API 搜索失败: {e}")

        all_results = []
        strategies = [query]
        if location and keywords:
            for kw in keywords[:2]:
                strategies.append(f"{location}{kw}")
        if industry:
            strategies.append(f"{industry}公司")
            if location:
                strategies.append(f"{location}{industry}")

        seen_strategies = set()
        unique_strategies = []
        for s in strategies:
            s = s.strip()
            if s and s not in seen_strategies:
                seen_strategies.add(s)
                unique_strategies.append(s)

        for strat_query in unique_strategies[:3]:
            try:
                for page in range(1, 4):
                    results = await self._search_web(strat_query, page)
                    if not results:
                        break
                    all_results.extend(results)
                    if page < 3:
                        await asyncio.sleep(1.5)
            except Exception as e:
                logger.warning(f"[天眼查] 网页搜索失败: {e}")

        seen = set()
        unique = []
        for c in all_results:
            if c.name not in seen:
                seen.add(c.name)
                unique.append(c)

        logger.info(f"[天眼查] 搜索完成，共 {len(unique)} 条去重结果")
        return unique[:limit]

    async def _search_api(self, query: str, location: Optional[str], limit: int) -> list[CompanyResult]:
        """通过 API 搜索"""
        results = []
        page = 1
        page_size = min(limit, 20)

        while len(results) < limit:
            params = {"keyword": query, "pageNum": page, "pageSize": page_size}
            if location:
                params["province"] = location

            response = await self.client.get(
                f"{self.API_BASE}/ic/search/2.0",
                params=params,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            )
            data = response.json()

            if data.get("error_code") == 401:
                raise AuthError("天眼查 API Key 无效或已过期")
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
                raise PlatformError(f"天眼查请求频率限制: {e}")
            raise PlatformError(f"天眼查 HTTP 错误: {e}")
        except Exception as e:
            logger.warning(f"[天眼查] 网页访问失败(p{page}): {e}")
            return []

    def _parse_web_search(self, html: str) -> list[CompanyResult]:
        """解析天眼查搜索结果页面"""
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select(
            '[class*="result-list"] > div, '
            '[class*="search-result"] > div, '
            '[class*="company-list"] > div, '
            '.index_list-wrap__LwARW > div, '
            '[class*="resultItem"], '
            '[class*="search-item"], '
            '[data-cy="search-result-item"]'
        )
        if not cards:
            return extract_from_tianyancha_text(soup)

        results = []
        for card in cards:
            company = parse_tianyancha_web_card(card)
            if company:
                results.append(company)
        return results

    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """获取企业详情"""
        logger.info(f"[天眼查] 获取详情: {company_id_or_url}")

        if self.api_key:
            try:
                if company_id_or_url.isdigit():
                    params = {"id": company_id_or_url}
                else:
                    params = {"keyword": company_id_or_url}

                response = await self.client.get(
                    f"{self.API_BASE}/ic/baseinfo/2.0",
                    params=params,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                )
                data = response.json()
                if data.get("error_code") == 0:
                    return parse_tianyancha_api_detail(data.get("result", {}))
            except Exception as e:
                logger.warning(f"[天眼查] API 详情失败: {e}")

        if company_id_or_url.startswith("http"):
            try:
                r = await self.client.get(company_id_or_url)
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "lxml")
                name_el = soup.select_one("h1, [class*='company-name'], [class*='header']")
                name = name_el.get_text(strip=True) if name_el else ""
                text = soup.get_text(" ", strip=True)

                if name:
                    return CompanyResult(
                        name=name,
                        phone=extract_phone(text),
                        email=extract_email(text),
                        source_platform="tianyancha",
                        source_url=company_id_or_url,
                    )
            except Exception as e:
                logger.warning(f"[天眼查] 网页详情失败: {e}")

        return None

    async def close(self):
        if self._owns_client:
            await self.client.aclose()
```

- [ ] **步骤 3：运行所有测试确认通过**

```bash
cd F:/xiaoshougognju && pytest tests/ -v --tb=short -k "test_" 2>&1 | head -50
```

预期：所有之前通过的测试仍然通过

- [ ] **步骤 4：验证文件大小**

```bash
cd F:/xiaoshougognju && wc -l app/adapters/tianyancha.py app/adapters/parsers/tianyancha_parser.py app/adapters/parsers/common_parser.py
```

预期：tianyancha.py ≤ 150 行

- [ ] **步骤 5：Commit**

```bash
cd F:/xiaoshougognju
git add app/adapters/tianyancha.py app/adapters/parsers/tianyancha_parser.py app/adapters/parsers/__init__.py
git commit -m "refactor(B3): 拆分天眼查适配器，解析逻辑提取到 parser 模块"
```

---

## 任务 B4：简化企查查适配器

### 任务 B4：qichacha.py 重构

**文件：**
- 创建：`app/adapters/parsers/qichacha_parser.py`
- 修改：`app/adapters/qichacha.py`

- [ ] **步骤 1：创建企查查专用 parser**

```python
# app/adapters/parsers/qichacha_parser.py
"""
企查查专用解析函数
"""

from typing import Optional
from bs4 import BeautifulSoup
from app.adapters.base import CompanyResult
from app.adapters.parsers.common_parser import (
    extract_phone, extract_email, extract_address,
    extract_legal_person, extract_capital, extract_date,
    extract_status, extract_company_names,
)


def parse_qichacha_web_card(card) -> Optional[CompanyResult]:
    """解析企查查搜索结果中的单个企业卡片"""
    name_el = card.select_one(
        'a[href*="/firm/"], a[href*="/company/"], h3 a, [class*="name"] a, [class*="title"] a'
    )
    if not name_el:
        return None

    name = name_el.get_text(strip=True)
    if not name or len(name) < 4:
        return None

    href = name_el.get("href", "")
    if href and not href.startswith("http"):
        href = f"https://www.qcc.com{href}"

    text = card.get_text(" ", strip=True)

    return CompanyResult(
        name=name,
        legal_person=extract_legal_person(text),
        registered_capital=extract_capital(text),
        status=extract_status(text),
        establishment_date=extract_date(text),
        address=extract_address(text),
        phone=extract_phone(text),
        email=extract_email(text),
        source_platform="qichacha",
        source_url=href,
        raw_data={"text": text[:500]},
    )


def parse_qichacha_api_item(item: dict) -> CompanyResult:
    """解析企查查 API 搜索结果项"""
    return CompanyResult(
        name=item.get("Name", ""),
        unified_credit_code=item.get("CreditCode", ""),
        industry=item.get("Industry", ""),
        province=item.get("Province", ""),
        city=item.get("City", ""),
        address=item.get("Address", ""),
        legal_person=item.get("OperName", ""),
        registered_capital=item.get("RegCapital", ""),
        status=item.get("Status", ""),
        establishment_date=item.get("StartDate", ""),
        source_platform="qichacha",
        source_url=item.get("Url", ""),
        raw_data=item,
    )


def extract_from_qichacha_text(soup: BeautifulSoup) -> list[CompanyResult]:
    """从企查查页面文本中提取公司名称（回退方案）"""
    text = soup.get_text(" ", strip=True)
    names = extract_company_names(text)
    return [
        CompanyResult(name=name, source_platform="qichacha")
        for name in names
    ]
```

- [ ] **步骤 2：简化 qichacha.py**

与 tianyancha.py 同样的模式——将所有 `_parse_web_card`、`_extract_from_text`、`_parse_api_item` 替换为调用 parser。`get_detail` 中也使用 `extract_phone`/`extract_email`。

- [ ] **步骤 3：运行测试确认通过**

```bash
cd F:/xiaoshougognju && pytest tests/ -v --tb=short -x 2>&1 | tail -20
```

- [ ] **步骤 4：Commit**

```bash
cd F:/xiaoshougognju
git add app/adapters/qichacha.py app/adapters/parsers/qichacha_parser.py
git commit -m "refactor(B4): 拆分企查查适配器，解析逻辑提取到 parser 模块"
```

---

## 任务 B5：共享 httpx 连接池

### 任务 B5：registry 管理共享 client

**文件：**
- 修改：`app/adapters/registry.py`
- 修改：`app/adapters/base.py`
- 修改：`app/main.py`

- [ ] **步骤 1：修改 registry.py 支持共享 client**

在 `app/adapters/registry.py` 中：

```python
# 在 AdapterRegistry 类中添加：
class AdapterRegistry:
    # ... 已有代码 ...

    def set_shared_client(self, client):
        """设置共享的 httpx client"""
        self._shared_client = client

    def get_shared_client(self):
        return getattr(self, '_shared_client', None)
```

- [ ] **步骤 2：修改 main.py 创建共享 client**

在 `app/main.py` 的 `startup()` 函数中：

```python
@app.on_event("startup")
async def startup():
    # ... 已有代码 ...
    import httpx
    from app.adapters.registry import registry

    # 创建共享 httpx client
    shared_client = httpx.AsyncClient(
        timeout=30.0,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
        follow_redirects=True,
    )
    registry.set_shared_client(shared_client)

    # 注册适配器时传入共享 client
    from app.adapters.tianyancha import TianyanchaAdapter
    registry.register(TianyanchaAdapter(client=shared_client))
    # ... 其他适配器类似 ...
```

- [ ] **步骤 3：修改 shutdown 关闭共享 client**

```python
@app.on_event("shutdown")
async def shutdown():
    global scheduler, shared_client
    if scheduler and scheduler.running:
        scheduler.shutdown()
    if shared_client:
        await shared_client.aclose()
```

- [ ] **步骤 4：Commit**

```bash
cd F:/xiaoshougognju
git add app/adapters/registry.py app/adapters/base.py app/main.py
git commit -m "feat(B5): 实现共享 httpx 连接池，避免重复创建连接"
```

---

## 任务 B6：全局异常处理中间件

### 任务 B6：统一错误响应

**文件：**
- 修改：`app/main.py`
- 修改：`app/routers/search.py`
- 修改：`app/services/search_service.py`

- [ ] **步骤 1：在 main.py 添加全局异常处理器**

```python
# app/main.py 顶部添加
from fastapi.responses import JSONResponse
from app.exceptions import LeadMinerError, PlatformError, ParseError, RateLimitError, AuthError

# 在 app = FastAPI(...) 之后添加
@app.exception_handler(AuthError)
async def auth_error_handler(request, exc: AuthError):
    return JSONResponse(status_code=401, content={"success": False, "message": exc.message})

@app.exception_handler(RateLimitError)
async def rate_limit_handler(request, exc: RateLimitError):
    return JSONResponse(status_code=429, content={"success": False, "message": "请求过于频繁，请稍后重试"})

@app.exception_handler(PlatformError)
async def platform_error_handler(request, exc: PlatformError):
    return JSONResponse(status_code=502, content={"success": False, "message": exc.message})

@app.exception_handler(ParseError)
async def parse_error_handler(request, exc: ParseError):
    return JSONResponse(status_code=500, content={"success": False, "message": f"数据解析失败: {exc.message}"})

@app.exception_handler(LeadMinerError)
async def leadminer_error_handler(request, exc: LeadMinerError):
    return JSONResponse(status_code=500, content={"success": False, "message": exc.message})
```

- [ ] **步骤 2：简化 search.py router**

将 router 中的 try/except 改为捕获 `Exception` 并返回标准响应，具体的平台错误由全局处理器接管。

- [ ] **步骤 3：运行测试确认通过**

```bash
cd F:/xiaoshougognju && pytest tests/ -v --tb=short -x 2>&1 | tail -20
```

- [ ] **步骤 4：Commit**

```bash
cd F:/xiaoshougognju
git add app/main.py app/routers/search.py app/services/search_service.py
git commit -m "feat(B6): 添加全局异常处理中间件，简化 router 层错误处理"
```

---

## Sprint B 最终验证

- [ ] **运行完整测试套件**

```bash
cd F:/xiaoshougognju && pytest tests/ -v --tb=short 2>&1 | tail -30
```

预期：424+ passed, 0 failed

- [ ] **验证文件大小**

```bash
cd F:/xiaoshougognju && wc -l app/adapters/*.py app/adapters/parsers/*.py
```

预期：所有适配器主文件 ≤ 150 行

- [ ] **最终 Commit**

```bash
cd F:/xiaoshougognju
git add -A
git commit -m "feat(Sprint B): 完成代码架构重构 — 文件拆分、重复消除、异常统一、连接池共享"
```
