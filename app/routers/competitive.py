"""
竞争情报 API 路由
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.competitive_intel import competitive_intel_service

router = APIRouter()


class AnalyzeRequest(BaseModel):
    """竞争分析请求"""
    company_id: int
    analysis_type: str = "competitors"


@router.post("/analyze")
async def analyze(request: AnalyzeRequest):
    """竞争分析（通用入口）

    analysis_type 可选: competitors, supply-chain, positioning, swot
    """
    atype = request.analysis_type
    company_id = request.company_id

    if atype == "competitors":
        result = await competitive_intel_service.analyze_competitors(company_id)
    elif atype == "supply-chain":
        result = await competitive_intel_service.find_supply_chain(company_id)
    elif atype == "positioning":
        result = await competitive_intel_service.competitive_positioning(company_id)
    elif atype == "swot":
        result = await competitive_intel_service.swot_analysis(company_id)
    else:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的分析类型: {atype}，可选: competitors, supply-chain, positioning, swot",
        )

    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "分析失败"))
    return result


@router.post("/competitors/{company_id}")
async def analyze_competitors(company_id: int):
    """竞品分析"""
    result = await competitive_intel_service.analyze_competitors(company_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "竞品分析失败"))
    return result


@router.post("/supply-chain/{company_id}")
async def find_supply_chain(company_id: int):
    """供应链分析"""
    result = await competitive_intel_service.find_supply_chain(company_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "供应链分析失败"))
    return result


@router.get("/landscape")
async def get_industry_landscape(industry: str, location: Optional[str] = None):
    """行业竞争格局"""
    result = await competitive_intel_service.get_industry_landscape(industry, location)
    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("message", "行业格局分析失败"))
    return result


@router.post("/positioning/{company_id}")
async def competitive_positioning(company_id: int):
    """竞争定位矩阵分析"""
    result = await competitive_intel_service.competitive_positioning(company_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "竞争定位分析失败"))
    return result


@router.post("/swot/{company_id}")
async def swot_analysis(company_id: int):
    """SWOT 分析"""
    result = await competitive_intel_service.swot_analysis(company_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "SWOT分析失败"))
    return result
