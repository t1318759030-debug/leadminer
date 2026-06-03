"""
分页模型单元测试

覆盖 PageRequest、PageResponse、PaginationParams、FilterParams。
"""

import pytest
from pydantic import ValidationError

from app.schemas.pagination import (
    FilterParams,
    PageRequest,
    PageResponse,
    PaginationParams,
)


class TestPageRequest:
    """分页请求参数测试"""

    def test_page_request_defaults(self):
        """默认 page=1, page_size=20"""
        pr = PageRequest()

        assert pr.page == 1
        assert pr.page_size == 20

    def test_page_request_offset(self):
        """offset 计算正确：(page - 1) * page_size"""
        pr = PageRequest(page=3, page_size=10)

        assert pr.offset == 20

    def test_page_request_offset_first_page(self):
        """第一页 offset 为 0"""
        pr = PageRequest(page=1, page_size=20)

        assert pr.offset == 0

    def test_page_request_validation_page_too_small(self):
        """page < 1 验证失败"""
        with pytest.raises(ValidationError):
            PageRequest(page=0)

    def test_page_request_validation_page_size_too_large(self):
        """page_size > 100 验证失败"""
        with pytest.raises(ValidationError):
            PageRequest(page_size=101)

    def test_page_request_validation_page_size_zero(self):
        """page_size < 1 验证失败"""
        with pytest.raises(ValidationError):
            PageRequest(page_size=0)


class TestPageResponse:
    """分页响应测试"""

    def test_page_response_create(self):
        """工厂方法创建分页响应，自动计算总页数"""
        items = [{"id": 1}, {"id": 2}]
        response = PageResponse.create(items=items, total=25, page=1, page_size=10)

        assert response.items == items
        assert response.total == 25
        assert response.page == 1
        assert response.page_size == 10
        assert response.total_pages == 3

    def test_page_response_total_pages(self):
        """总页数向上取整"""
        response = PageResponse.create(items=[], total=11, page=1, page_size=10)

        assert response.total_pages == 2

    def test_page_response_total_pages_zero(self):
        """总记录数为 0 时总页数为 0"""
        response = PageResponse.create(items=[], total=0, page=1, page_size=10)

        assert response.total_pages == 0

    def test_page_response_total_pages_exact(self):
        """总记录数恰好整除时总页数正确"""
        response = PageResponse.create(items=[], total=20, page=1, page_size=10)

        assert response.total_pages == 2


class TestPaginationParams:
    """分页参数辅助类测试"""

    def test_pagination_params_to_page_request(self):
        """转换为 PageRequest 保留参数"""
        pp = PaginationParams(page=2, page_size=50)
        pr = pp.to_page_request()

        assert isinstance(pr, PageRequest)
        assert pr.page == 2
        assert pr.page_size == 50


class TestFilterParams:
    """过滤参数测试"""

    def test_filter_params_defaults(self):
        """默认 search=None, sort_by=None, sort_order=desc"""
        fp = FilterParams()

        assert fp.search is None
        assert fp.sort_by is None
        assert fp.sort_order == "desc"

    def test_filter_params_invalid_sort_order(self):
        """无效排序方向回退为 desc"""
        fp = FilterParams(sort_order="invalid")

        assert fp.sort_order == "desc"

    def test_filter_params_valid_sort_order(self):
        """有效排序方向保留"""
        fp = FilterParams(sort_order="asc")

        assert fp.sort_order == "asc"
