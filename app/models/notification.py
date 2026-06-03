"""
通知推送模型
站内通知和外部渠道推送
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, JSON
from app.database import Base
from app.utils import utcnow


NOTIFICATION_TYPES = ["company_change", "search_complete", "follow_up_reminder", "trigger_fired"]
CHANNEL_TYPES = ["webhook", "email", "in_app"]


class Notification(Base):
    """通知记录"""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    type = Column(String(50), nullable=False, index=True, comment="通知类型")
    title = Column(String(500), nullable=False, comment="通知标题")
    content = Column(Text, comment="通知内容")
    data = Column(JSON, default=dict, comment="附加数据")
    is_read = Column(Boolean, default=False, index=True, comment="是否已读")

    created_at = Column(DateTime, default=utcnow, index=True, comment="创建时间")

    def __repr__(self):
        return f"<Notification(type='{self.type}', read={self.is_read})>"


class NotificationChannel(Base):
    """通知渠道配置"""
    __tablename__ = "notification_channels"

    id = Column(Integer, primary_key=True, autoincrement=True)
    channel_type = Column(String(50), nullable=False, comment="渠道类型")
    config = Column(JSON, nullable=False, comment="渠道配置")
    is_active = Column(Boolean, default=True, index=True, comment="是否活跃")

    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    def __repr__(self):
        return f"<NotificationChannel(type='{self.channel_type}', active={self.is_active})>"
