"""
联系人模型
存储企业联系人信息
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow


class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)

    # 联系人信息
    name = Column(String(50), comment="姓名")
    title = Column(String(100), comment="职位/头衔")
    department = Column(String(100), comment="部门")

    # 联系方式
    phone = Column(String(20), comment="手机号")
    email = Column(String(200), comment="邮箱")
    wechat = Column(String(100), comment="微信号")
    linkedin = Column(String(300), comment="LinkedIn")
    other_contact = Column(Text, comment="其他联系方式")

    # 验证信息
    verification_score = Column(Integer, default=0, comment="可信度评分 0-100")
    is_primary = Column(Boolean, default=False, comment="是否主要联系人")
    is_verified = Column(Boolean, default=False, comment="是否已验证")

    # 时间戳
    created_at = Column(DateTime, default=utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, comment="更新时间")

    # 关联
    company = relationship("Company", back_populates="contacts")
    verifications = relationship("Verification", back_populates="contact", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Contact(id={self.id}, name='{self.name}', company_id={self.company_id})>"
