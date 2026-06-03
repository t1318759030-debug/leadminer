"""
通知推送 API 路由
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional

from app.services.notification import notification_service

router = APIRouter()


class ConfigureChannelRequest(BaseModel):
    """配置渠道请求"""
    channel_type: str
    config: dict


@router.get("/")
async def get_notifications(
    limit: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
):
    """获取通知列表"""
    notifications = await notification_service.get_notifications(
        limit=limit, unread_only=unread_only
    )
    return {"success": True, "notifications": notifications, "count": len(notifications)}


@router.post("/{notification_id}/read")
async def mark_read(notification_id: int):
    """标记已读"""
    result = await notification_service.mark_read(notification_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "操作失败"))
    return result


@router.post("/read-all")
async def mark_all_read():
    """全部已读"""
    result = await notification_service.mark_all_read()
    return result


@router.get("/unread-count")
async def get_unread_count():
    """获取未读数量"""
    count = notification_service.get_unread_count()
    return {"success": True, "unread_count": count}


@router.post("/configure")
async def configure_channel(request: ConfigureChannelRequest):
    """配置通知渠道"""
    result = await notification_service.configure_channel(
        channel_type=request.channel_type,
        config=request.config,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "配置失败"))
    return result


@router.get("/channels")
async def get_channels():
    """获取渠道配置"""
    channels = await notification_service.get_channels()
    return {"success": True, "channels": channels, "count": len(channels)}
