"""
行业洞察报告模型
存储行业分析数据，包括企业统计、热门关键词、增长趋势和 AI 分析
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, JSON
from app.database import Base
from app.utils import utcnow


class IndustryReport(Base):
    """行业洞察报告"""
    __tablename__ = "industry_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)

    industry = Column(String(100), nullable=False, index=True, comment="行业名称")
    location = Column(String(100), comment="地区")

    company_count = Column(Integer, default=0, comment="企业数量")
    avg_capital = Column(String(50), comment="平均注册资本")

    top_companies = Column(JSON, comment="头部企业 [{name, capital, score}]")
    hot_keywords = Column(JSON, comment="热门关键词")
    growth_trend = Column(JSON, comment="增长趋势 [{month, count}]")

    analysis = Column(Text, comment="AI 分析文本")
    recommendations = Column(Text, comment="推荐策略")

    created_at = Column(DateTime, default=utcnow, index=True, comment="创建时间")

    def __repr__(self):
        return f"<IndustryReport(id={self.id}, industry='{self.industry}')>"
