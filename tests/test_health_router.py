"""
健康检查路由单元测试

覆盖存活探针、就绪探针和详细状态检查。
使用 mock 隔离数据库和外部依赖。
"""

from unittest.mock import patch, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.health import router


@pytest.fixture
def app():
    """创建挂载健康检查路由的测试应用"""
    app = FastAPI()
    app.include_router(router, prefix="/health")
    return app


@pytest.fixture
def client(app):
    """测试客户端"""
    return TestClient(app)


class TestLivenessProbe:
    """存活探针测试"""

    def test_liveness_probe(self, client):
        """/health/live 返回 200 和 alive 状态"""
        with patch("app.routers.health.settings") as mock_settings:
            mock_settings.ENVIRONMENT = "test"

            response = client.get("/health/live")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
        assert data["environment"] == "test"


class TestReadinessProbe:
    """就绪探针测试"""

    def test_readiness_probe_healthy(self, client):
        """所有依赖健康时返回 200 和 ready 状态"""
        with patch("app.routers.health.settings") as mock_settings, \
             patch("app.routers.health.check_db_health", return_value={"status": "healthy"}), \
             patch("app.routers.health._check_adapters", return_value={"status": "healthy"}), \
             patch("app.routers.health._check_llm", return_value={"status": "healthy"}):

            mock_settings.ENVIRONMENT = "test"

            response = client.get("/health/ready")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"
        assert "checks" in data
        assert data["checks"]["database"]["status"] == "healthy"

    def test_readiness_probe_db_unhealthy(self, client):
        """数据库不健康时返回 503"""
        with patch("app.routers.health.settings") as mock_settings, \
             patch("app.routers.health.check_db_health", return_value={"status": "unhealthy"}), \
             patch("app.routers.health._check_adapters", return_value={"status": "healthy"}), \
             patch("app.routers.health._check_llm", return_value={"status": "healthy"}):

            mock_settings.ENVIRONMENT = "test"

            response = client.get("/health/ready")

        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "not_ready"


class TestDetailProbe:
    """详细状态检查测试"""

    def test_detail_probe(self, client):
        """/health/detail 返回系统详细信息"""
        with patch("app.routers.health.settings") as mock_settings, \
             patch("app.routers.health.check_db_health", return_value={"status": "healthy", "dialect": "sqlite"}), \
             patch("app.routers.health.get_pool_stats", return_value={"sync_pool": {"status": "sqlite_null_pool"}}), \
             patch("app.routers.health._check_adapters", return_value={"status": "healthy"}), \
             patch("app.routers.health._check_llm", return_value={"status": "healthy"}):

            mock_settings.ENVIRONMENT = "test"

            response = client.get("/health/detail")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "system" in data
        assert "database" in data
        assert data["environment"] == "test"
        assert data["version"] == "2.0.0"
