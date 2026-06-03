"""
验证 API 路由
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional

from app.services.verification import verification_service
from app.rate_limit import limiter

router = APIRouter()


class ManualVerifyRequest(BaseModel):
    """人工确认请求"""
    verified: bool
    note: Optional[str] = None


@router.post("/contact/{contact_id}")
@limiter.limit("10/minute")
async def verify_contact(request: Request, contact_id: int):
    """对联系人进行完整验证"""
    result = await verification_service.verify_contact(contact_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "验证失败"))
    return result


@router.post("/contact/{contact_id}/manual")
@limiter.limit("10/minute")
async def manual_verify(request: Request, contact_id: int, req: ManualVerifyRequest):
    """人工确认"""
    result = await verification_service.manual_verify(
        contact_id, req.verified, req.note or ""
    )
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "操作失败"))
    return result
