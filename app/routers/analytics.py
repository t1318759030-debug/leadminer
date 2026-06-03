"""
销售漏斗分析 API 路由
"""

from fastapi import APIRouter, HTTPException, Query
from app.services.funnel_analytics import funnel_analytics_service

router = APIRouter()


@router.get("/funnel")
async def get_funnel_stats():
    """获取漏斗统计"""
    result = await funnel_analytics_service.get_funnel_stats()
    return result


@router.get("/conversion-rates")
async def get_conversion_rates():
    """获取转化率"""
    result = await funnel_analytics_service.get_conversion_rates()
    return result


@router.get("/bottleneck")
async def get_bottleneck_analysis():
    """瓶颈分析"""
    result = await funnel_analytics_service.get_bottleneck_analysis()
    return result


@router.post("/predict/{company_id}")
async def predict_close_probability(company_id: int):
    """预测成交概率"""
    result = await funnel_analytics_service.predict_close_probability(company_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result.get("message", "预测失败"))
    return result


@router.get("/funnel/trend")
async def get_funnel_trend(days: int = Query(default=30, ge=7, le=365)):
    """获取漏斗时序趋势"""
    result = await funnel_analytics_service.get_funnel_trend(days)
    return result


@router.get("/cohort")
async def get_cohort_analysis(period: str = Query(default="weekly", pattern="^(weekly|monthly)$")):
    """队列分析"""
    result = await funnel_analytics_service.get_cohort_analysis(period)
    return result


@router.get("/action-recommendations/{company_id}")
async def get_action_recommendations(company_id: int):
    """获取行动建议"""
    result = await funnel_analytics_service.get_action_recommendations(company_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result.get("message", "企业不存在"))
    return result


@router.get("/industry-benchmark")
async def get_industry_benchmark(industry: str = Query(..., min_length=1)):
    """获取行业转化率基准"""
    result = await funnel_analytics_service.get_industry_benchmark(industry)
    return result
