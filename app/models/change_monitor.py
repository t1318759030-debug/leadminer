"""
企业变更监控模型
监控企业关键字段变更并记录
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, Boolean, JSON, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow


DEFAULT_WATCH_FIELDS = ["status", "legal_person", "registered_capital", "address", "business_scope"]


class CompanyWatch(Base):
    """企业监控配置"""
    __tablename__ = "company_watches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True, comment="企业ID")
    watch_fields = Column(JSON, default=lambda: DEFAULT_WATCH_FIELDS, comment="监控字段列表")
    last_snapshot = Column(JSON, default=dict, comment="上次快照")
    is_active = Column(Boolean, default=True, index=True, comment="是否活跃")

    created_at = Column(DateTime, default=utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, comment="更新时间")

    company = relationship("Company")

    def __repr__(self):
        return f"<CompanyWatch(company_id={self.company_id}, active={self.is_active})>"


class ChangeRecord(Base):
    """变更记录"""
    __tablename__ = "change_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True, comment="企业ID")
    field_name = Column(String(100), nullable=False, comment="变更字段")
    old_value = Column(Text, comment="旧值")
    new_value = Column(Text, comment="新值")
    significance = Column(Float, default=0.0, comment="变更显著性 0-1")
    semantic_detail = Column(JSON, default=dict, comment="语义分析详情")
    detected_at = Column(DateTime, default=utcnow, index=True, comment="检测时间")

    company = relationship("Company")

    def __repr__(self):
        return f"<ChangeRecord(company_id={self.company_id}, field='{self.field_name}')>"
