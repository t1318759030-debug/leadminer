"""
验证记录模型
记录每次验证的结果
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils import utcnow


class Verification(Base):
    __tablename__ = "verifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    contact_id = Column(Integer, ForeignKey("contacts.id"), nullable=False, index=True)

    # 验证信息
    level = Column(Integer, nullable=False, comment="验证级别 1-6")
    method = Column(String(100), nullable=False, comment="验证方法")
    result = Column(String(20), nullable=False, comment="验证结果: pass/fail/pending")
    score = Column(Integer, default=0, comment="本级得分")
    detail = Column(Text, comment="验证详情")

    # 时间戳
    verified_at = Column(DateTime, default=utcnow, comment="验证时间")

    # 关联
    contact = relationship("Contact", back_populates="verifications")

    def __repr__(self):
        return f"<Verification(level={self.level}, result='{self.result}')>"
