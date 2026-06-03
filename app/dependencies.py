"""
FastAPI 依赖注入容器
将全局实例替换为依赖注入，提高可测试性和可维护性
"""

from typing import Generator, Optional

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.schemas.pagination import PageRequest, PaginationParams, FilterParams


def get_db_session() -> Generator[Session, None, None]:
    """获取同步数据库会话（替代手动 SessionLocal()）

    用法:
        @router.get("/")
        async def list_items(db: Session = Depends(get_db_session)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_search_service():
    """获取搜索服务实例

    用法:
        @router.get("/")
        async def search(service = Depends(get_search_service)):
            ...
    """
    from app.services.search_service import SearchService
    return SearchService()


def get_observability_service():
    """获取可观测性服务实例

    用法:
        @router.get("/")
        async def endpoint(obs = Depends(get_observability_service)):
            ...
    """
    from app.observability import ObservabilityService
    return ObservabilityService()


def get_pagination_params(
    page: int = Query(default=1, ge=1, description="页码，从1开始"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页条数"),
) -> PageRequest:
    """从查询参数提取分页信息

    用法:
        @router.get("/")
        async def list_items(pagination: PageRequest = Depends(get_pagination_params)):
            offset = pagination.offset
            limit = pagination.page_size
    """
    return PageRequest(page=page, page_size=page_size)


def get_filter_params(
    search: Optional[str] = Query(default=None, description="搜索关键词"),
    sort_by: Optional[str] = Query(default=None, description="排序字段"),
    sort_order: str = Query(default="desc", description="排序方向 asc/desc"),
) -> FilterParams:
    """从查询参数提取过滤信息

    用法:
        @router.get("/")
        async def list_items(
            pagination: PageRequest = Depends(get_pagination_params),
            filters: FilterParams = Depends(get_filter_params),
        ):
            ...
    """
    return FilterParams(search=search, sort_by=sort_by, sort_order=sort_order)
