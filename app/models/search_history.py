"""
搜索历史和搜索模板模型
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, JSON
from app.database import Base
from app.utils import utcnow


class SearchHistory(Base):
    """搜索历史"""
    __tablename__ = "search_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keywords = Column(JSON, nullable=False, comment="关键词列表")
    filters = Column(JSON, comment="筛选条件（地区/行业/规模）")
    platforms = Column(JSON, comment="搜索平台列表")
    result_count = Column(Integer, default=0, comment="结果数量")
    searched_at = Column(DateTime, default=utcnow, comment="搜索时间")

    def __repr__(self):
        return f"<SearchHistory(keywords={self.keywords}, result_count={self.result_count})>"


class SearchTemplate(Base):
    """搜索模板（保存常用搜索条件）"""
    __tablename__ = "search_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, comment="模板名称")
    keywords = Column(JSON, nullable=False, comment="关键词列表")
    filters = Column(JSON, comment="筛选条件")
    usage_count = Column(Integer, default=0, comment="使用次数")
    created_at = Column(DateTime, default=utcnow, comment="创建时间")

    def __repr__(self):
        return f"<SearchTemplate(name='{self.name}')>"
