"""
适配器基类
所有平台适配器都实现这个接口
参考 LeadMiner 的 BaseSource 设计
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
from loguru import logger


@dataclass
class CompanyResult:
    """
    搜索结果：标准化的企业信息
    所有平台适配器都返回这个格式
    """
    name: str                                    # 企业名称（必填）
    unified_credit_code: Optional[str] = None    # 统一社会信用代码
    industry: Optional[str] = None               # 行业
    province: Optional[str] = None               # 省份
    city: Optional[str] = None                   # 城市
    address: Optional[str] = None                # 地址
    website: Optional[str] = None                # 官网
    legal_person: Optional[str] = None           # 法人
    registered_capital: Optional[str] = None     # 注册资本
    status: Optional[str] = None                 # 经营状态
    establishment_date: Optional[str] = None     # 成立日期
    business_scope: Optional[str] = None         # 经营范围
    description: Optional[str] = None            # 简介
    employee_count: Optional[int] = None         # 员工人数
    phone: Optional[str] = None                  # 电话
    email: Optional[str] = None                  # 邮箱
    source_platform: Optional[str] = None        # 来源平台
    source_url: Optional[str] = None             # 来源URL
    raw_data: Optional[dict] = None              # 原始数据
    db_id: Optional[int] = None                  # 数据库ID（保存后填充）

    def is_valid(self) -> bool:
        """至少要有企业名称"""
        return bool(self.name and self.name.strip())


class BaseSource(ABC):
    """
    平台适配器基类

    每个平台实现这个接口，上层代码不关心数据来自哪里。
    添加新平台只需要：
    1. 创建 adapters/新平台.py
    2. 继承 BaseSource
    3. 实现 search() 和 get_detail()
    4. 在 registry.py 注册
    """

    #: 平台标识（用于日志和数据来源标记）
    name: str = "unnamed"

    @abstractmethod
    async def search(
        self,
        keywords: list[str],
        location: Optional[str] = None,
        industry: Optional[str] = None,
        limit: int = 20,
    ) -> list[CompanyResult]:
        """
        搜索企业

        Args:
            keywords: 关键词列表（支持多关键词）
            location: 地区筛选（如"上海"）
            industry: 行业筛选（如"科技"）
            limit: 最大返回数量

        Returns:
            标准化的企业结果列表
        """
        ...

    @abstractmethod
    async def get_detail(self, company_id_or_url: str) -> Optional[CompanyResult]:
        """
        获取企业详情

        Args:
            company_id_or_url: 企业ID或详情页URL

        Returns:
            详细的企业信息，失败返回 None
        """
        ...

    async def get_contacts(self, company_id_or_url: str) -> list[dict]:
        """
        获取企业联系人（可选实现）

        Args:
            company_id_or_url: 企业ID或详情页URL

        Returns:
            联系人列表 [{"name": "", "title": "", "phone": "", "email": ""}]
        """
        logger.warning(f"{self.name} 不支持获取联系人")
        return []

    def _build_search_query(self, keywords: list[str], location: Optional[str] = None, industry: Optional[str] = None) -> str:
        """构建搜索查询字符串"""
        parts = keywords.copy()
        if location:
            parts.insert(0, location)
        if industry:
            parts.append(industry)
        return " ".join(parts)
