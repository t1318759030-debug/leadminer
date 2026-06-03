"""
线索跟进 API 路由
"""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.database import SessionLocal
from app.models.follow_up import FollowUp, FOLLOW_UP_TYPES, FOLLOW_UP_TYPE_LABELS
from app.models.company import Company

router = APIRouter()


class FollowUpCreate(BaseModel):
    follow_type: str
    content: str
    next_reminder: Optional[str] = None


@router.get("/")
async def list_all_follow_ups(limit: int = 50, offset: int = 0):
    """获取所有跟进记录（分页）"""
    db = SessionLocal()
    try:
        query = db.query(FollowUp).join(Company).order_by(FollowUp.created_at.desc())
        total = query.count()
        follow_ups = query.offset(offset).limit(limit).all()

        return {
            "success": True,
            "total": total,
            "data": [
                {
                    "id": fu.id,
                    "company_id": fu.company_id,
                    "company_name": fu.company.name,
                    "follow_type": fu.follow_type,
                    "follow_type_label": FOLLOW_UP_TYPE_LABELS.get(fu.follow_type, fu.follow_type),
                    "content": fu.content,
                    "next_reminder": fu.next_reminder.strftime("%Y-%m-%d %H:%M") if fu.next_reminder else None,
                    "created_at": fu.created_at.strftime("%Y-%m-%d %H:%M") if fu.created_at else None,
                }
                for fu in follow_ups
            ],
        }
    finally:
        db.close()


@router.get("/reminders")
async def get_pending_reminders():
    """获取待跟进提醒"""
    from app.services.follow_up_advisor import follow_up_advisor_service
    data = await follow_up_advisor_service.get_pending_reminders()
    return {"success": True, "data": data}


@router.get("/suggest/{company_id}")
async def suggest_next_action(company_id: int):
    """推荐下一步行动"""
    from app.services.follow_up_advisor import follow_up_advisor_service
    result = await follow_up_advisor_service.suggest_next_action(company_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result.get("message", "推荐失败"))
    return result


@router.get("/{company_id}")
async def list_follow_ups(company_id: int):
    """获取线索的跟进时间线"""
    db = SessionLocal()
    try:
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="企业不存在")

        follow_ups = db.query(FollowUp).filter(
            FollowUp.company_id == company_id
        ).order_by(FollowUp.created_at.desc()).all()

        return {
            "success": True,
            "company_name": company.name,
            "data": [
                {
                    "id": fu.id,
                    "company_id": fu.company_id,
                    "follow_type": fu.follow_type,
                    "follow_type_label": FOLLOW_UP_TYPE_LABELS.get(fu.follow_type, fu.follow_type),
                    "content": fu.content,
                    "next_reminder": fu.next_reminder.strftime("%Y-%m-%d %H:%M") if fu.next_reminder else None,
                    "created_at": fu.created_at.strftime("%Y-%m-%d %H:%M") if fu.created_at else None,
                }
                for fu in follow_ups
            ],
        }
    finally:
        db.close()


@router.post("/{company_id}")
async def create_follow_up(company_id: int, body: FollowUpCreate):
    """添加跟进记录"""
    if body.follow_type not in dict(FOLLOW_UP_TYPES):
        raise HTTPException(status_code=400, detail=f"无效类型: {body.follow_type}")

    db = SessionLocal()
    try:
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise HTTPException(status_code=404, detail="企业不存在")

        next_dt = None
        if body.next_reminder:
            try:
                next_dt = datetime.strptime(body.next_reminder, "%Y-%m-%d %H:%M")
            except ValueError:
                raise HTTPException(status_code=400, detail="日期格式错误，应为 YYYY-MM-DD HH:MM")

        fu = FollowUp(
            company_id=company_id,
            follow_type=body.follow_type,
            content=body.content,
            next_reminder=next_dt,
        )
        db.add(fu)
        db.commit()

        return {
            "success": True,
            "message": f"已添加{FOLLOW_UP_TYPE_LABELS.get(body.follow_type, body.follow_type)}记录",
        }
    finally:
        db.close()


@router.delete("/{follow_up_id}")
async def delete_follow_up(follow_up_id: int):
    """删除跟进记录"""
    db = SessionLocal()
    try:
        fu = db.query(FollowUp).filter(FollowUp.id == follow_up_id).first()
        if not fu:
            raise HTTPException(status_code=404, detail="跟进记录不存在")

        db.delete(fu)
        db.commit()
        return {"success": True, "message": "已删除"}
    finally:
        db.close()


@router.post("/auto-schedule/{company_id}")
async def auto_schedule(company_id: int):
    """自动安排跟进时间"""
    from app.services.follow_up_advisor import follow_up_advisor_service
    result = await follow_up_advisor_service.auto_schedule(company_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result.get("message", "安排失败"))
    return result
