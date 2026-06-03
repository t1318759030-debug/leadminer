"""
线索阶段模型
管理线索的销售漏斗阶段
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow


# 线索阶段常量
LEAD_STAGES = [
    "new",          # 新线索
    "contacted",    # 已联系
    "interested",   # 有意向
    "quoted",       # 已报价
    "won",          # 已成交
    "lost",         # 已丢失
]

LEAD_STAGE_LABELS = {
    "new": "新线索",
    "contacted": "已联系",
    "interested": "有意向",
    "quoted": "已报价",
    "won": "已成交",
    "lost": "已丢失",
}


class LeadStage(Base):
    """线索阶段"""
    __tablename__ = "lead_stages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), unique=True, nullable=False, index=True)

    stage = Column(String(20), nullable=False, default="new", comment="当前阶段")
    score = Column(Integer, default=0, comment="线索评分 0-100")
    notes = Column(Text, comment="备注")
    next_action = Column(String(200), comment="下一步行动")

    # 时间戳
    created_at = Column(DateTime, default=utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, comment="更新时间")

    # 关联
    company = relationship("Company", back_populates="lead_stage")

    def __repr__(self):
        return f"<LeadStage(company_id={self.company_id}, stage='{self.stage}')>"
