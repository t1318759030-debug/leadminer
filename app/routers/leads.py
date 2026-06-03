"""
线索管理 API 路由
看板式线索阶段管理，使用依赖注入和分页
"""

from typing import Optional
from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel, Field
from loguru import logger
from sqlalchemy.orm import Session, joinedload

from app.dependencies import get_db_session, get_pagination_params
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead_stage import LeadStage, LEAD_STAGES, LEAD_STAGE_LABELS
from app.rate_limit import limiter
from app.schemas.pagination import PageRequest, PageResponse

router = APIRouter()


class LeadUpdateRequest(BaseModel):
    """线索更新请求"""
    stage: str = Field(..., description="线索阶段")
    notes: Optional[str] = Field(default=None, max_length=2000, description="备注")
    next_action: Optional[str] = Field(default=None, max_length=200, description="下一步行动")

    def validate_stage(self) -> None:
        """验证阶段值是否合法"""
        if self.stage not in LEAD_STAGES:
            raise HTTPException(
                status_code=400,
                detail=f"无效的阶段: {self.stage}，可选值: {LEAD_STAGES}",
            )


class LeadResponse(BaseModel):
    """线索响应"""
    id: int
    company_name: str
    company_id: int
    stage: str
    stage_label: str
    score: int
    notes: Optional[str] = None
    next_action: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None

    class Config:
        from_attributes = True


@router.get("/")
@limiter.limit("60/minute")
async def list_leads(
    request: Request,
    stage: Optional[str] = None,
    db: Session = Depends(get_db_session),
    pagination: PageRequest = Depends(get_pagination_params),
):
    """获取线索列表（支持阶段筛选和分页）"""
    query = db.query(LeadStage).join(Company).options(
        joinedload(LeadStage.company).joinedload(Company.contacts)
    )

    if stage:
        if stage not in LEAD_STAGES:
            raise HTTPException(status_code=400, detail=f"无效的阶段: {stage}")
        query = query.filter(LeadStage.stage == stage)

    total = query.count()

    leads = query.order_by(LeadStage.score.desc()).offset(
        pagination.offset
    ).limit(pagination.page_size).all()

    items = [
        {
            "id": lead.id,
            "company_name": lead.company.name,
            "company_id": lead.company_id,
            "stage": lead.stage,
            "stage_label": LEAD_STAGE_LABELS.get(lead.stage, lead.stage),
            "score": lead.score or 0,
            "notes": lead.notes,
            "next_action": lead.next_action,
            "phone": lead.company.contacts[0].phone if lead.company.contacts else None,
            "email": lead.company.contacts[0].email if lead.company.contacts else None,
        }
        for lead in leads
    ]

    return PageResponse.create(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/kanban")
@limiter.limit("60/minute")
async def kanban_view(request: Request, db: Session = Depends(get_db_session)):
    """看板视图（按阶段分组）"""
    all_leads = db.query(LeadStage).join(Company).options(
        joinedload(LeadStage.company).joinedload(Company.contacts)
    ).order_by(LeadStage.score.desc()).all()

    result = {}
    for stage in LEAD_STAGES:
        stage_leads = [l for l in all_leads if l.stage == stage]
        result[stage] = {
            "label": LEAD_STAGE_LABELS.get(stage, stage),
            "count": len(stage_leads),
            "leads": [
                {
                    "id": lead.id,
                    "company_name": lead.company.name,
                    "company_id": lead.company_id,
                    "score": lead.score or 0,
                    "notes": lead.notes,
                    "phone": lead.company.contacts[0].phone if lead.company.contacts else None,
                }
                for lead in stage_leads
            ],
        }

    return {"success": True, "data": result}


@router.post("/{company_id}")
@limiter.limit("60/minute")
async def add_to_leads(
    request: Request,
    company_id: int,
    stage: str = "new",
    db: Session = Depends(get_db_session),
):
    """将企业添加到线索管理"""
    if stage not in LEAD_STAGES:
        raise HTTPException(status_code=400, detail=f"无效的阶段: {stage}，可选值: {LEAD_STAGES}")

    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="企业不存在")

    existing = db.query(LeadStage).filter(LeadStage.company_id == company_id).first()
    if existing:
        return {"success": False, "message": "该企业已在线索管理中"}

    lead = LeadStage(
        company_id=company_id,
        stage=stage,
        score=company.lead_score or 0,
    )
    db.add(lead)
    db.commit()

    return {"success": True, "message": f"已添加到{LEAD_STAGE_LABELS.get(stage, stage)}"}


@router.put("/{lead_id}")
@limiter.limit("60/minute")
async def update_lead(
    request: Request,
    lead_id: int,
    req: LeadUpdateRequest,
    db: Session = Depends(get_db_session),
):
    """更新线索（阶段、备注、下一步操作）"""
    req.validate_stage()

    lead = db.query(LeadStage).filter(LeadStage.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="线索不存在")

    lead.stage = req.stage
    if req.notes is not None:
        lead.notes = req.notes
    if req.next_action is not None:
        lead.next_action = req.next_action

    db.commit()

    return {
        "success": True,
        "message": f"已更新为{LEAD_STAGE_LABELS.get(req.stage, req.stage)}",
    }


@router.delete("/{lead_id}")
@limiter.limit("60/minute")
async def delete_lead(request: Request, lead_id: int, db: Session = Depends(get_db_session)):
    """删除线索"""
    lead = db.query(LeadStage).filter(LeadStage.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="线索不存在")

    db.delete(lead)
    db.commit()

    return {"success": True, "message": "已删除"}
