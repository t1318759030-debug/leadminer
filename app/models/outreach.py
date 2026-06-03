"""
触达话术草稿模型
存储生成的邮件、电话、微信等触达话术
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow


OUTREACH_TYPES = [
    ("email", "邮件"),
    ("call", "电话"),
    ("wechat", "微信"),
    ("followup", "跟进"),
]

OUTREACH_TYPE_LABELS = {k: v for k, v in OUTREACH_TYPES}

OUTREACH_STATUS_CHOICES = [
    ("draft", "草稿"),
    ("sent", "已发送"),
    ("replied", "已回复"),
    ("converted", "已转化"),
    ("failed", "发送失败"),
]

OUTREACH_STATUS_LABELS = {k: v for k, v in OUTREACH_STATUS_CHOICES}

TONE_CHOICES = ["professional", "friendly", "formal"]
TONE_LABELS = {"professional": "专业", "friendly": "友好", "formal": "正式"}


class OutreachDraft(Base):
    """触达话术草稿"""
    __tablename__ = "outreach_drafts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    type = Column(String(20), nullable=False, comment="话术类型：email/call/wechat/followup")
    content = Column(Text, nullable=False, comment="话术内容")
    product_desc = Column(Text, comment="产品描述")
    tone = Column(String(20), default="professional", comment="语气：professional/friendly/formal")
    status = Column(String(20), default="draft", comment="状态：draft/sent/replied/converted/failed")
    sent_at = Column(DateTime, comment="发送时间")
    replied_at = Column(DateTime, comment="回复时间")
    effectiveness_score = Column(Float, default=0, comment="效果评分 0-100")

    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    company = relationship("Company")

    def __repr__(self):
        return f"<OutreachDraft(company_id={self.company_id}, type='{self.type}')>"
