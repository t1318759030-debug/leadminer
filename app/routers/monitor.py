"""
企业变更监控 API 路由
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional

from app.services.change_monitor import change_monitor_service

router = APIRouter()


class WatchRequest(BaseModel):
    """监控请求"""
    watch_fields: Optional[list[str]] = None


@router.post("/watch/{company_id}")
async def watch_company(company_id: int, request: WatchRequest = None):
    """开始监控企业"""
    fields = request.watch_fields if request else None
    result = await change_monitor_service.watch_company(company_id, watch_fields=fields)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "操作失败"))
    return result


@router.delete("/watch/{company_id}")
async def unwatch_company(company_id: int):
    """停止监控"""
    result = await change_monitor_service.unwatch_company(company_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "操作失败"))
    return result


@router.get("/changes")
async def get_changes(company_id: Optional[int] = Query(None)):
    """获取变更记录（手动触发检测）"""
    changes = await change_monitor_service.check_changes(company_id=company_id)
    return {"success": True, "changes": changes, "count": len(changes)}


@router.get("/watchlist")
async def get_watchlist():
    """获取监控列表"""
    watched = await change_monitor_service.get_watched_companies()
    return {"success": True, "watchlist": watched, "count": len(watched)}


@router.get("/history/{company_id}")
async def get_history(company_id: int, limit: int = Query(20, ge=1, le=100)):
    """获取变更历史"""
    history = await change_monitor_service.get_change_history(company_id, limit=limit)
    return {"success": True, "history": history, "count": len(history)}


@router.post("/check")
async def manual_check(company_id: Optional[int] = Query(None)):
    """手动触发检测"""
    changes = await change_monitor_service.check_changes(company_id=company_id)
    return {"success": True, "changes": changes, "count": len(changes)}


@router.post("/check-all")
async def check_all():
    """批量检测所有监控企业的变更"""
    result = await change_monitor_service.check_all_changes()
    return {"success": True, **result}


@router.get("/change-trend")
async def change_trend(days: int = Query(30, ge=1, le=365)):
    """获取变更趋势统计"""
    result = await change_monitor_service.get_change_trend(days=days)
    return {"success": True, **result}
