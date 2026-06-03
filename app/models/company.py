"""
企业模型
存储从各平台获取的企业基本信息
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, JSON, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # 基本信息
    name = Column(String(200), nullable=False, index=True, comment="企业名称")
    unified_credit_code = Column(String(50), unique=True, index=True, comment="统一社会信用代码")
    industry = Column(String(100), comment="所属行业")
    province = Column(String(50), comment="省份")
    city = Column(String(50), comment="城市")
    address = Column(String(500), comment="详细地址")
    website = Column(String(300), comment="企业官网")

    # 工商信息
    registration_no = Column(String(50), comment="注册号")
    legal_person = Column(String(50), comment="法定代表人")
    registered_capital = Column(String(50), comment="注册资本")
    status = Column(String(50), comment="经营状态")
    establishment_date = Column(String(20), comment="成立日期")
    business_scope = Column(Text, comment="经营范围")

    # 扩展信息
    description = Column(Text, comment="企业简介")
    employee_count = Column(Integer, comment="员工人数")
    annual_revenue = Column(String(50), comment="年营业额")

    # 来源追踪
    source_platform = Column(String(50), index=True, comment="数据来源平台")
    source_url = Column(String(500), comment="来源URL")
    raw_data = Column(JSON, comment="原始数据（JSON）")

    lead_score = Column(Integer, default=0, comment="线索评分 0-100")
    match_reason = Column(Text, comment="匹配/不匹配原因")

    created_at = Column(DateTime, default=utcnow, index=True, comment="创建时间")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, comment="更新时间")

    # 关联
    contacts = relationship("Contact", back_populates="company", cascade="all, delete-orphan")
    lead_stage = relationship("LeadStage", back_populates="company", uselist=False, cascade="all, delete-orphan")
    data_sources = relationship("DataSource", back_populates="company", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Company(id={self.id}, name='{self.name}')>"


class DataSource(Base):
    """数据来源追踪表"""
    __tablename__ = "data_sources"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    platform = Column(String(50), nullable=False, comment="平台名称")
    raw_data = Column(JSON, comment="原始返回数据")
    fetched_at = Column(DateTime, default=utcnow, comment="获取时间")

    company = relationship("Company", back_populates="data_sources")

    def __repr__(self):
        return f"<DataSource(platform='{self.platform}', company_id={self.company_id})>"
