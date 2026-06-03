"""
线索跟进记录模型
类似 CRM 的时间线功能
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow

FOLLOW_UP_TYPES = [
    ("call", "电话"),
    ("email", "邮件"),
    ("meeting", "面谈"),
    ("note", "备注"),
]

FOLLOW_UP_TYPE_LABELS = {k: v for k, v in FOLLOW_UP_TYPES}


class FollowUp(Base):
    """跟进记录"""
    __tablename__ = "follow_ups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    follow_type = Column(String(20), nullable=False, comment="跟进类型：call/email/meeting/note")
    content = Column(Text, nullable=False, comment="跟进内容")
    next_reminder = Column(DateTime, comment="下次跟进提醒时间")

    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    # 关联
    company = relationship("Company")

    def __repr__(self):
        return f"<FollowUp(company_id={self.company_id}, type='{self.follow_type}')>"
