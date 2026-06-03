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

TY_SEARCH_SELECTORS = (
    '[class*="result-list"] > div, '
    '[class*="search-result"] > div, '
    '[class*="company-list"] > div, '
    '.index_list-wrap__LwARW > div, '
    '[class*="resultItem"], '
    '[class*="search-item"], '
    '[data-cy="search-result-item"]'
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
