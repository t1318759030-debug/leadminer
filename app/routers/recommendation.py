"""
AI 推荐引擎 API 路由
提供相似企业推荐、画像推荐、线索画像分析、推荐反馈接口
"""

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from loguru import logger

from app.services.recommendation import recommendation_service

router = APIRouter()


class ProfileRecommendRequest(BaseModel):
    """画像推荐请求"""
    industry: str
    location: Optional[str] = None
    capital_min: Optional[float] = None
    capital_max: Optional[float] = None
    limit: int = 10


class FeedbackRequest(BaseModel):
    """推荐反馈请求"""
    source_company_id: int
    recommended_company_id: int
    action: str


@router.post("/similar/{company_id}")
async def recommend_similar(company_id: int, limit: int = 10):
    """基于指定企业推荐相似企业

    Args:
        company_id: 目标企业 ID
        limit: 最大返回数量
    """
    try:
        results = await recommendation_service.recommend_similar(
            company_id=company_id, limit=limit
        )
        return {
            "success": True,
            "data": results,
            "total": len(results),
        }
    except Exception as e:
        logger.error(f"推荐相似企业失败: {e}")
        raise HTTPException(status_code=500, detail=f"推荐失败: {str(e)}")


@router.post("/by-profile")
async def recommend_by_profile(request: ProfileRecommendRequest):
    """基于画像特征推荐企业"""
    capital_range = None
    if request.capital_min is not None and request.capital_max is not None:
        capital_range = (request.capital_min, request.capital_max)

    try:
        results = await recommendation_service.recommend_by_profile(
            industry=request.industry,
            location=request.location,
            capital_range=capital_range,
            limit=request.limit,
        )
        return {
            "success": True,
            "data": results,
            "total": len(results),
        }
    except Exception as e:
        logger.error(f"画像推荐失败: {e}")
        raise HTTPException(status_code=500, detail=f"推荐失败: {str(e)}")


@router.get("/lead-profile")
async def get_lead_profile():
    """获取线索画像分析"""
    try:
        profile = await recommendation_service.get_lead_profile()
        return {
            "success": True,
            "data": profile,
        }
    except Exception as e:
        logger.error(f"线索画像分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


@router.post("/feedback")
async def record_feedback(request: FeedbackRequest):
    """记录用户对推荐结果的反馈

    支持的行为：accepted（接受）、rejected（拒绝）、ignored（忽略）
    反馈将影响后续推荐权重
    """
    try:
        success = recommendation_service.record_feedback(
            source_company_id=request.source_company_id,
            recommended_company_id=request.recommended_company_id,
            action=request.action,
        )
        if not success:
            raise HTTPException(status_code=400, detail=f"无效的反馈行为: {request.action}")
        return {
            "success": True,
            "message": "反馈已记录",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"记录推荐反馈失败: {e}")
        raise HTTPException(status_code=500, detail=f"记录失败: {str(e)}")
