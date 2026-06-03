"""
依赖注入模块单元测试

覆盖 get_db_session、get_pagination_params、get_filter_params。
通过 FastAPI TestClient 测试依赖注入，确保 Query 默认值正确解析。
"""

from unittest.mock import patch, MagicMock

import pytest
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.dependencies import (
    get_db_session,
    get_filter_params,
    get_pagination_params,
)
from app.schemas.pagination import FilterParams, PageRequest


class TestGetDbSession:
    """数据库会话依赖测试"""

    def test_get_db_session(self):
        """get_db_session 生成器 yield 数据库会话并正确关闭"""
        mock_session = MagicMock(spec=Session)
        mock_session.close = MagicMock()

        with patch("app.dependencies.SessionLocal", return_value=mock_session):
            gen = get_db_session()
            db = next(gen)

        assert db is mock_session

        with patch("app.dependencies.SessionLocal", return_value=mock_session):
            gen = get_db_session()
            next(gen)
            try:
                gen.send(None)
            except StopIteration:
                pass

        mock_session.close.assert_called()

    def test_get_db_session_closes_on_exception(self):
        """会话异常时也正确关闭"""
        mock_session = MagicMock(spec=Session)
        mock_session.close = MagicMock()

        with patch("app.dependencies.SessionLocal", return_value=mock_session):
            gen = get_db_session()
            db = next(gen)

        assert db is mock_session

        mock_session.close.assert_not_called()

        try:
            gen.throw(Exception("test error"))
        except Exception:
            pass

        mock_session.close.assert_called()


class TestGetPaginationParams:
    """分页参数依赖测试"""

    @pytest.fixture
    def app(self):
        """创建挂载分页依赖的测试应用"""
        app = FastAPI()

        @app.get("/pagination")
        async def pagination_endpoint(pagination: PageRequest = Depends(get_pagination_params)):
            return {
                "page": pagination.page,
                "page_size": pagination.page_size,
                "offset": pagination.offset,
            }

        return app

    @pytest.fixture
    def client(self, app):
        """测试客户端"""
        return TestClient(app)

    def test_get_pagination_params(self, client):
        """传入分页参数返回正确的 PageRequest"""
        response = client.get("/pagination?page=3&page_size=50")

        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 3
        assert data["page_size"] == 50
        assert data["offset"] == 100

    def test_get_pagination_params_defaults(self, client):
        """默认分页参数为 page=1, page_size=20"""
        response = client.get("/pagination")

        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 20
        assert data["offset"] == 0


class TestGetFilterParams:
    """过滤参数依赖测试"""

    @pytest.fixture
    def app(self):
        """创建挂载过滤依赖的测试应用"""
        app = FastAPI()

        @app.get("/filter")
        async def filter_endpoint(filters: FilterParams = Depends(get_filter_params)):
            return {
                "search": filters.search,
                "sort_by": filters.sort_by,
                "sort_order": filters.sort_order,
            }

        return app

    @pytest.fixture
    def client(self, app):
        """测试客户端"""
        return TestClient(app)

    def test_get_filter_params(self, client):
        """传入过滤参数返回正确的 FilterParams"""
        response = client.get("/filter?search=测试&sort_by=name&sort_order=asc")

        assert response.status_code == 200
        data = response.json()
        assert data["search"] == "测试"
        assert data["sort_by"] == "name"
        assert data["sort_order"] == "asc"

    def test_get_filter_params_defaults(self, client):
        """默认过滤参数为 search=None, sort_by=None, sort_order=desc"""
        response = client.get("/filter")

        assert response.status_code == 200
        data = response.json()
        assert data["search"] is None
        assert data["sort_by"] is None
        assert data["sort_order"] == "desc"

    def test_get_filter_params_invalid_sort_order(self, client):
        """无效排序方向回退为 desc"""
        response = client.get("/filter?sort_order=invalid")

        assert response.status_code == 200
        data = response.json()
        assert data["sort_order"] == "desc"
