"""
通知推送服务测试
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, patch, MagicMock

from app.database import SessionLocal
from app.models.notification import Notification, NotificationChannel, NOTIFICATION_TYPES, CHANNEL_TYPES


@pytest.fixture()
def setup_db():
    """每个测试前后清理（conftest 已处理建表）"""
    yield


@pytest.fixture
def db():
    """数据库会话"""
    session = SessionLocal()
    yield session
    session.close()


def test_notification_model(db):
    """测试 Notification 模型创建"""
    n = Notification(
        type="company_change",
        title="企业状态变更",
        content="测试公司状态从存续变为注销",
        data={"company_id": 1, "field": "status"},
    )
    db.add(n)
    db.commit()

    saved = db.query(Notification).first()
    assert saved.type == "company_change"
    assert saved.title == "企业状态变更"
    assert saved.is_read is False
    assert saved.data["company_id"] == 1


def test_notification_channel_model(db):
    """测试 NotificationChannel 模型创建"""
    ch = NotificationChannel(
        channel_type="webhook",
        config={"url": "https://example.com/hook", "secret": "abc"},
    )
    db.add(ch)
    db.commit()

    saved = db.query(NotificationChannel).first()
    assert saved.channel_type == "webhook"
    assert saved.config["url"] == "https://example.com/hook"
    assert saved.is_active is True


@pytest.mark.asyncio
async def test_notify_creates_record():
    """测试发送通知创建记录"""
    from app.services.notification import notification_service

    result = await notification_service.notify(
        event_type="company_change",
        title="企业变更",
        content="状态变更",
        data={"company_id": 1},
    )
    assert result["success"] is True
    assert result["type"] == "company_change"

    db = SessionLocal()
    n = db.query(Notification).first()
    assert n is not None
    assert n.title == "企业变更"
    assert n.is_read is False
    db.close()


@pytest.mark.asyncio
async def test_notify_with_webhook_channel(db):
    """测试 Webhook 渠道推送"""
    from app.services.notification import notification_service

    channel = NotificationChannel(
        channel_type="webhook",
        config={"url": "https://example.com/hook"},
    )
    db.add(channel)
    db.commit()

    with patch.object(notification_service, "_send_webhook", new_callable=AsyncMock) as mock_wh:
        mock_wh.return_value = True
        result = await notification_service.notify(
            event_type="trigger_fired",
            title="触发器执行",
            content="搜索完成",
        )
    assert result["success"] is True


@pytest.mark.asyncio
async def test_get_notifications():
    """测试获取通知列表"""
    from app.services.notification import notification_service

    await notification_service.notify(event_type="company_change", title="通知1", content="内容1")
    await notification_service.notify(event_type="search_complete", title="通知2", content="内容2")

    result = await notification_service.get_notifications()
    assert len(result) >= 2


@pytest.mark.asyncio
async def test_get_notifications_unread_only(db):
    """测试只获取未读通知"""
    from app.services.notification import notification_service

    await notification_service.notify(event_type="company_change", title="未读", content="内容")
    await notification_service.notify(event_type="search_complete", title="已读", content="内容")

    n = db.query(Notification).filter(Notification.title == "已读").first()
    n.is_read = True
    db.commit()

    result = await notification_service.get_notifications(unread_only=True)
    titles = [n["title"] for n in result]
    assert "未读" in titles
    assert "已读" not in titles


@pytest.mark.asyncio
async def test_mark_read():
    """测试标记已读"""
    from app.services.notification import notification_service

    created = await notification_service.notify(
        event_type="company_change", title="待读", content="内容"
    )
    nid = created["id"]

    result = await notification_service.mark_read(nid)
    assert result["success"] is True

    db = SessionLocal()
    n = db.query(Notification).filter(Notification.id == nid).first()
    assert n.is_read is True
    db.close()


@pytest.mark.asyncio
async def test_mark_all_read():
    """测试全部标记已读"""
    from app.services.notification import notification_service

    await notification_service.notify(event_type="company_change", title="通知1", content="内容1")
    await notification_service.notify(event_type="search_complete", title="通知2", content="内容2")

    result = await notification_service.mark_all_read()
    assert result["success"] is True

    db = SessionLocal()
    unread = db.query(Notification).filter(Notification.is_read == False).count()
    assert unread == 0
    db.close()


@pytest.mark.asyncio
async def test_configure_channel():
    """测试配置通知渠道"""
    from app.services.notification import notification_service

    result = await notification_service.configure_channel(
        channel_type="webhook",
        config={"url": "https://example.com/hook"},
    )
    assert result["success"] is True
    assert result["channel_type"] == "webhook"


@pytest.mark.asyncio
async def test_get_channels():
    """测试获取渠道列表"""
    from app.services.notification import notification_service

    await notification_service.configure_channel(
        channel_type="webhook",
        config={"url": "https://example.com/hook"},
    )
    result = await notification_service.get_channels()
    assert len(result) >= 1
    assert result[0]["channel_type"] == "webhook"


def test_get_unread_count():
    """测试获取未读数量"""
    from app.services.notification import notification_service

    db = SessionLocal()
    db.add(Notification(type="company_change", title="未读1", content="c"))
    db.add(Notification(type="company_change", title="未读2", content="c"))
    db.add(Notification(type="company_change", title="已读", content="c", is_read=True))
    db.commit()

    count = notification_service.get_unread_count()
    assert count >= 2
    db.close()


@pytest.mark.asyncio
async def test_send_webhook():
    """测试 Webhook 发送"""
    from app.services.notification import notification_service

    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        result = await notification_service._send_webhook(
            "https://example.com/hook", {"title": "测试"}
        )
    assert result is True


@pytest.mark.asyncio
async def test_send_email_interface():
    """测试邮件发送接口（预留）"""
    from app.services.notification import notification_service

    result = await notification_service._send_email(
        to="test@example.com", subject="测试", body="内容"
    )
    assert result is True
