"""
搜索触发规则模型
定义自动搜索的触发条件
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, JSON
from app.database import Base
from app.utils import utcnow


class SearchTrigger(Base):
    """搜索触发规则"""
    __tablename__ = "search_triggers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, comment="规则名称")
    keywords = Column(JSON, nullable=False, comment="搜索关键词列表")
    location = Column(String(100), comment="地区筛选")
    industry = Column(String(100), comment="行业筛选")
    conditions = Column(JSON, default=dict, comment="触发条件")
    is_active = Column(Boolean, default=True, index=True, comment="是否活跃")
    last_run = Column(DateTime, comment="上次执行时间")
    last_result_count = Column(Integer, default=0, comment="上次结果数量")
    consecutive_empty_count = Column(Integer, default=0, comment="连续空结果次数")
    last_results = Column(JSON, default=list, comment="上次执行结果（企业名称列表）")

    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    def __repr__(self):
        return f"<SearchTrigger(name='{self.name}', active={self.is_active})>"
