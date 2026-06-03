"""
触达话术 API 路由
"""

from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.outreach_generator import outreach_generator_service
from app.services.outreach_analytics import outreach_analytics_service

router = APIRouter()


class OutreachGenerateRequest(BaseModel):
    company_id: int
    product_desc: str
    tone: Optional[str] = "professional"


class OutreachRefineRequest(BaseModel):
    draft_id: int
    feedback: str
    feedback_type: Optional[str] = None


class OutreachSequenceRequest(BaseModel):
    company_id: int
    product_desc: str
    sequence_type: Optional[str] = "standard"


class OutreachStatusRequest(BaseModel):
    status: str


@router.post("/email")
async def generate_email(body: OutreachGenerateRequest):
    """生成邮件触达话术"""
    if body.tone not in ("professional", "friendly", "formal"):
        raise HTTPException(status_code=400, detail="无效语气，可选: professional/friendly/formal")
    result = await outreach_generator_service.generate_email(body.company_id, body.product_desc, body.tone)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/call-script")
async def generate_call_script(body: OutreachGenerateRequest):
    """生成电话话术"""
    result = await outreach_generator_service.generate_call_script(body.company_id, body.product_desc)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/wechat")
async def generate_wechat(body: OutreachGenerateRequest):
    """生成微信消息"""
    result = await outreach_generator_service.generate_wechat_message(body.company_id, body.product_desc)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/sequence")
async def generate_sequence(body: OutreachSequenceRequest):
    """生成多步触达序列

    sequence_type 可选: standard(邮件→3天电话→7天微信) / aggressive(电话→1天邮件→3天微信) / gentle(微信→7天邮件→14天电话)
    """
    result = await outreach_generator_service.generate_outreach_sequence(
        body.company_id, body.product_desc, body.sequence_type
    )
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/refine")
async def refine_draft(body: OutreachRefineRequest):
    """根据反馈优化草稿

    feedback_type 可选: too_long / too_formal / too_generic / missing_value_prop
    """
    if body.feedback_type and body.feedback_type not in ("too_long", "too_formal", "too_generic", "missing_value_prop"):
        raise HTTPException(status_code=400, detail="无效反馈类型，可选: too_long/too_formal/too_generic/missing_value_prop")
    result = await outreach_analytics_service.refine_draft(body.draft_id, body.feedback, body.feedback_type)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.put("/drafts/{draft_id}/status")
async def update_draft_status(draft_id: int, body: OutreachStatusRequest):
    """更新话术状态

    status 可选: draft / sent / replied / converted / failed
    """
    result = outreach_analytics_service.update_draft_status(draft_id, body.status)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.get("/effectiveness")
async def get_effectiveness_stats():
    """获取话术效果统计"""
    result = outreach_analytics_service.get_effectiveness_stats()
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return {"success": True, "data": result}


@router.get("/best-templates")
async def get_best_templates(type: Optional[str] = None):
    """获取最佳表现模板"""
    if type and type not in ("email", "call", "wechat"):
        raise HTTPException(status_code=400, detail="无效类型，可选: email/call/wechat")
    data = outreach_analytics_service.get_best_performing_templates(type)
    return {"success": True, "data": data}


@router.get("/history/{company_id}")
async def get_history(company_id: int):
    """获取历史草稿"""
    data = await outreach_generator_service.get_history(company_id)
    return {"success": True, "data": data}
