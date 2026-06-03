"""
通用分页模型
提供标准化的分页请求和响应结构
"""

import math
from typing import Generic, TypeVar, Optional

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageRequest(BaseModel):
    """分页请求参数"""
    page: int = Field(default=1, ge=1, description="页码，从1开始")
    page_size: int = Field(default=20, ge=1, le=100, description="每页条数，最大100")

    @property
    def offset(self) -> int:
        """计算 SQL OFFSET 值"""
        return (self.page - 1) * self.page_size


class PageResponse(BaseModel, Generic[T]):
    """通用分页响应"""
    items: list[T] = Field(default_factory=list, description="当前页数据")
    total: int = Field(default=0, ge=0, description="总记录数")
    page: int = Field(default=1, ge=1, description="当前页码")
    page_size: int = Field(default=20, ge=1, description="每页条数")
    total_pages: int = Field(default=0, ge=0, description="总页数")

    @classmethod
    def create(
        cls,
        items: list[T],
        total: int,
        page: int = 1,
        page_size: int = 20,
    ) -> "PageResponse[T]":
        """工厂方法：从数据和分页参数创建分页响应

        Args:
            items: 当前页数据列表
            total: 总记录数
            page: 当前页码
            page_size: 每页条数

        Returns:
            PageResponse 实例
        """
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )


class PaginationParams:
    """从查询参数提取分页信息（用于 FastAPI Depends）"""

    def __init__(
        self,
        page: int = Field(default=1, ge=1, description="页码"),
        page_size: int = Field(default=20, ge=1, le=100, description="每页条数"),
    ):
        self.page = page
        self.page_size = page_size

    def to_page_request(self) -> PageRequest:
        """转换为 PageRequest 模型"""
        return PageRequest(page=self.page, page_size=self.page_size)


class FilterParams:
    """通用查询过滤参数（用于 FastAPI Depends）"""

    def __init__(
        self,
        search: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ):
        self.search = search
        self.sort_by = sort_by
        self.sort_order = sort_order if sort_order in ("asc", "desc") else "desc"
