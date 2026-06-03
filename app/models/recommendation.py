"""
推荐反馈模型
记录用户对推荐结果的接受/拒绝行为，用于反馈闭环
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index
from app.database import Base
from app.utils import utcnow


class RecommendationFeedback(Base):
    """推荐反馈记录

    记录用户对推荐结果的交互行为，用于调整后续推荐权重。

    Attributes:
        source_company_id: 发起推荐的企业 ID
        recommended_company_id: 被推荐的企业 ID
        action: 用户行为（accepted / rejected / ignored）
        created_at: 反馈时间
    """
    __tablename__ = "recommendation_feedbacks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    recommended_company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    action = Column(String(20), nullable=False, comment="用户行为: accepted/rejected/ignored")
    created_at = Column(DateTime, default=utcnow, index=True)

    __table_args__ = (
        Index("ix_feedback_pair", "source_company_id", "recommended_company_id"),
    )

    def __repr__(self):
        return f"<RecommendationFeedback(source={self.source_company_id}, target={self.recommended_company_id}, action={self.action})>"
