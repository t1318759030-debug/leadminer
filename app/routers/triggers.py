"""
搜索触发规则 API 路由
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.search_trigger import search_trigger_service

router = APIRouter()


class CreateTriggerRequest(BaseModel):
    """创建触发规则请求"""
    name: str
    keywords: list[str]
    location: Optional[str] = None
    industry: Optional[str] = None
    conditions: Optional[dict] = None


class ScheduleRequest(BaseModel):
    """调度请求"""
    schedule: str


@router.post("/")
async def create_trigger(request: CreateTriggerRequest):
    """创建搜索触发规则"""
    result = await search_trigger_service.create_trigger(
        name=request.name,
        keywords=request.keywords,
        location=request.location,
        industry=request.industry,
        conditions=request.conditions,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "创建失败"))
    return result


@router.delete("/{trigger_id}")
async def delete_trigger(trigger_id: int):
    """删除触发规则"""
    result = await search_trigger_service.delete_trigger(trigger_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "删除失败"))
    return result


@router.get("/")
async def get_triggers(active_only: bool = False):
    """获取触发规则列表"""
    triggers = await search_trigger_service.get_triggers(active_only=active_only)
    return {"success": True, "triggers": triggers, "count": len(triggers)}


@router.post("/{trigger_id}/run")
async def run_trigger(trigger_id: int):
    """手动执行触发器"""
    result = await search_trigger_service.run_trigger(trigger_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "执行失败"))
    return result


@router.post("/{trigger_id}/schedule")
async def schedule_trigger(trigger_id: int, request: ScheduleRequest):
    """设置触发器调度"""
    result = await search_trigger_service.schedule_trigger(trigger_id, request.schedule)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "设置调度失败"))
    return result


@router.get("/{trigger_id}/new-results")
async def get_new_results(trigger_id: int):
    """获取触发器新增结果"""
    result = await search_trigger_service.get_new_results(trigger_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "获取失败"))
    return result
