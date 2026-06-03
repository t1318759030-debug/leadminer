"""
行业洞察 API 路由
提供行业报告生成、热门关键词、增长趋势、历史报告查询
"""

from typing import Optional
from fastapi import APIRouter, Query
from pydantic import BaseModel
from loguru import logger

from app.services.industry_insight import industry_insight_service

router = APIRouter()


class ReportRequest(BaseModel):
    """行业报告请求"""
    industry: str
    location: Optional[str] = None

    model_config = {"str_max_length": 200, "str_strip_whitespace": True}

    def model_post_init(self, __context):
        if not self.industry.strip():
            raise ValueError("行业名称不能为空")


class ReportResponse(BaseModel):
    """行业报告响应"""
    success: bool
    message: str
    data: Optional[dict] = None


class HotKeywordsResponse(BaseModel):
    """热门关键词响应"""
    success: bool
    industry: str
    keywords: list[str]


class GrowthTrendResponse(BaseModel):
    """增长趋势响应"""
    success: bool
    industry: str
    trend: list[dict]


class ReportListResponse(BaseModel):
    """历史报告列表响应"""
    success: bool
    total: int
    data: list[dict]


@router.post("/report", response_model=ReportResponse)
async def generate_report(request: ReportRequest):
    """生成行业洞察报告

    统计行业企业数据，调用 LLM 生成分析和推荐策略
    """
    logger.info(f"生成行业报告: industry={request.industry}, location={request.location}")

    try:
        result = await industry_insight_service.generate_report(
            industry=request.industry,
            location=request.location,
        )
        return ReportResponse(
            success=True,
            message=f"行业报告生成完成，共 {result['company_count']} 家企业",
            data=result,
        )
    except Exception as e:
        logger.error(f"生成行业报告失败: {e}")
        return ReportResponse(
            success=False,
            message="报告生成失败，请稍后重试",
        )


@router.get("/hot-keywords", response_model=HotKeywordsResponse)
async def get_hot_keywords(
    industry: str = Query(..., description="行业名称"),
    location: Optional[str] = Query(None, description="地区"),
    top_k: int = Query(20, ge=1, le=100, description="返回数量"),
):
    """获取行业热门关键词"""
    try:
        keywords = await industry_insight_service.get_hot_keywords(
            industry=industry,
            location=location,
            top_k=top_k,
        )
        return HotKeywordsResponse(
            success=True,
            industry=industry,
            keywords=keywords,
        )
    except Exception as e:
        logger.error(f"获取热门关键词失败: {e}")
        return HotKeywordsResponse(success=False, industry=industry, keywords=[])


@router.get("/growth-trend", response_model=GrowthTrendResponse)
async def get_growth_trend(
    industry: str = Query(..., description="行业名称"),
    months: int = Query(12, ge=1, le=60, description="统计月数"),
):
    """获取行业增长趋势"""
    try:
        trend = await industry_insight_service.get_growth_trend(
            industry=industry,
            months=months,
        )
        return GrowthTrendResponse(
            success=True,
            industry=industry,
            trend=trend,
        )
    except Exception as e:
        logger.error(f"获取增长趋势失败: {e}")
        return GrowthTrendResponse(success=False, industry=industry, trend=[])


@router.get("/reports", response_model=ReportListResponse)
async def list_reports(
    industry: Optional[str] = Query(None, description="按行业筛选"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
):
    """获取历史报告列表"""
    try:
        reports = await industry_insight_service.get_report_list(
            industry=industry,
            limit=limit,
        )
        return ReportListResponse(
            success=True,
            total=len(reports),
            data=reports,
        )
    except Exception as e:
        logger.error(f"获取报告列表失败: {e}")
        return ReportListResponse(success=False, total=0, data=[])
