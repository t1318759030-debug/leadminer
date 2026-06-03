"""
搜索 API 路由
"""

import re
from typing import Optional

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, field_validator
from loguru import logger

from app.services.search_service import search_service
from app.adapters.registry import registry
from app.exceptions import LeadMinerError, InputValidationError
from app.rate_limit import limiter

router = APIRouter()

KEYWORD_MAX_LENGTH = 100
LOCATION_MAX_LENGTH = 50
INDUSTRY_MAX_LENGTH = 50
KEYWORD_PATTERN = re.compile(r"^[\u4e00-\u9fff\u3400-\u4dbfa-zA-Z0-9\s\-_·&\.\+\(\)（）]+$")


class SearchRequest(BaseModel):
    """搜索请求"""

    keywords: list[str]
    location: Optional[str] = None
    industry: Optional[str] = None
    platforms: Optional[list[str]] = None
    limit: int = 20

    model_config = {"str_max_length": 200, "str_strip_whitespace": True}

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, v: list[str]) -> list[str]:
        """验证关键词列表：数量、长度、内容"""
        if len(v) > 20:
            raise ValueError("关键词数量不能超过20个")
        for kw in v:
            if len(kw) > KEYWORD_MAX_LENGTH:
                raise ValueError(f"单个关键词最长 {KEYWORD_MAX_LENGTH} 个字符")
            if not KEYWORD_PATTERN.match(kw):
                raise ValueError(f"关键词包含非法字符: {kw[:20]}")
        return v

    @field_validator("location")
    @classmethod
    def validate_location(cls, v: Optional[str]) -> Optional[str]:
        """验证地区参数长度"""
        if v and len(v) > LOCATION_MAX_LENGTH:
            raise ValueError(f"地区参数最长 {LOCATION_MAX_LENGTH} 个字符")
        return v

    @field_validator("industry")
    @classmethod
    def validate_industry(cls, v: Optional[str]) -> Optional[str]:
        """验证行业参数长度"""
        if v and len(v) > INDUSTRY_MAX_LENGTH:
            raise ValueError(f"行业参数最长 {INDUSTRY_MAX_LENGTH} 个字符")
        return v

    @field_validator("limit")
    @classmethod
    def validate_limit(cls, v: int) -> int:
        if v < 1:
            raise ValueError("limit 必须 >= 1")
        if v > 100:
            return 100
        return v


class CompanyResponse(BaseModel):
    """企业响应"""

    id: Optional[int] = None
    name: str
    unified_credit_code: Optional[str] = None
    industry: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    website: Optional[str] = None
    legal_person: Optional[str] = None
    registered_capital: Optional[str] = None
    status: Optional[str] = None
    establishment_date: Optional[str] = None
    description: Optional[str] = None
    employee_count: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    source_platform: Optional[str] = None


class SearchResponse(BaseModel):
    """搜索响应"""

    success: bool
    message: str
    total: int
    data: list[CompanyResponse]


@router.post("/", response_model=SearchResponse)
@limiter.limit("30/minute")
async def search_companies(request: Request, search_request: SearchRequest):
    """
    搜索企业

    支持多关键词、多平台并发搜索、自动去重。
    每分钟最多30次请求。
    """
    logger.info(f"收到搜索请求: keywords_count={len(search_request.keywords)}")

    if not search_request.keywords:
        return SearchResponse(
            success=False,
            message="请提供至少一个关键词",
            total=0,
            data=[],
        )

    try:
        results = await search_service.search_and_save(
            keywords=search_request.keywords,
            location=search_request.location,
            industry=search_request.industry,
            platforms=search_request.platforms,
            limit=search_request.limit,
        )

        logger.info(f"搜索完成: 找到 {len(results)} 家企业")

        return SearchResponse(
            success=True,
            message=f"搜索成功，找到 {len(results)} 家企业",
            total=len(results),
            data=[
                CompanyResponse(
                    id=r.db_id,
                    name=r.name,
                    unified_credit_code=r.unified_credit_code,
                    industry=r.industry,
                    province=r.province,
                    city=r.city,
                    address=r.address,
                    website=r.website,
                    legal_person=r.legal_person,
                    registered_capital=r.registered_capital,
                    status=r.status,
                    establishment_date=r.establishment_date,
                    description=r.description,
                    employee_count=r.employee_count,
                    phone=r.phone,
                    email=r.email,
                    source_platform=r.source_platform,
                )
                for r in results
            ],
        )

    except InputValidationError as e:
        logger.warning(f"搜索输入验证失败: {e.message}")
        return SearchResponse(
            success=False,
            message=e.message,
            total=0,
            data=[],
        )

    except LeadMinerError as e:
        logger.error(f"搜索业务错误: error_code={e.error_code}, message={e.message}")
        return SearchResponse(
            success=False,
            message="搜索失败，请稍后重试",
            total=0,
            data=[],
        )


@router.get("/platforms")
async def list_platforms():
    """获取所有可用平台"""
    adapters = registry.get_available()
    return {
        "success": True,
        "data": [
            {
                "name": a.name,
                "available": True,
            }
            for a in adapters
        ],
    }


@router.get("/all-platforms")
async def list_all_platforms():
    """获取所有注册平台（包括未配置的）"""
    all_adapters = registry.get_all()
    available = registry.get_available()
    available_names = {a.name for a in available}

    return {
        "success": True,
        "data": [
            {
                "name": a.name,
                "available": a.name in available_names,
            }
            for a in all_adapters
        ],
    }
