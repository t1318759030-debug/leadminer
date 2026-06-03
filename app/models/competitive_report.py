"""
竞争情报数据模型
存储竞品分析报告和供应链关系
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, JSON, ForeignKey
from app.database import Base
from app.utils import utcnow


class CompetitorReport(Base):
    """竞品分析报告"""
    __tablename__ = "competitor_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True, comment="目标企业ID")
    competitors = Column(JSON, comment="竞品列表 [{name, industry, capital, similarity_score}]")
    analysis = Column(Text, comment="AI 分析文本")
    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    def __repr__(self):
        return f"<CompetitorReport(id={self.id}, company_id={self.company_id})>"


class SupplyChainRelation(Base):
    """供应链关系"""
    __tablename__ = "supply_chain_relations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True, comment="源企业ID")
    target_company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True, comment="目标企业ID")
    relation_type = Column(String(50), nullable=False, comment="关系类型: competitor/supplier/customer/partner")
    confidence = Column(Float, default=0.5, comment="置信度 0-1")
    evidence = Column(Text, comment="依据")
    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    def __repr__(self):
        return f"<SupplyChainRelation({self.relation_type}, {self.source_company_id}->{self.target_company_id})>"
