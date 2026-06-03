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

QC_SEARCH_SELECTORS = (
    '[class*="result-list"] > div, '
    '[class*="search-result"] > div, '
    '[class*="list-item"], '
    '[class*="company-item"], '
    '.m-t-lg > div, '
    '[class*="app-list"] > div'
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
