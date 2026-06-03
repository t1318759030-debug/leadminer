"""
v3.0 新模块测试
测试缓存、任务队列、WebSocket、GraphQL、RBAC、遥测、i18n
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
import json


class TestRedisCache:
    """Redis 缓存层测试"""

    def test_cache_import(self):
        from app.cache import RedisCache, get_cache
        assert RedisCache is not None
        assert callable(get_cache)

    def test_cache_fallback_to_memory(self):
        from app.cache import RedisCache
        cache = RedisCache(redis_url="redis://invalid:9999/0")
        assert not cache._available

    def test_cache_memory_set_get(self):
        import asyncio
        from app.cache import RedisCache
        cache = RedisCache(redis_url="redis://invalid:9999/0")
        asyncio.run(cache.set("test", "key1", {"data": "value"}, ttl=60))
        result = asyncio.run(cache.get("test", "key1"))
        assert result == {"data": "value"}

    def test_cache_memory_delete(self):
        import asyncio
        from app.cache import RedisCache
        cache = RedisCache(redis_url="redis://invalid:9999/0")
        asyncio.run(cache.set("test", "key2", "value"))
        deleted = asyncio.run(cache.delete("test", "key2"))
        assert deleted is True
        result = asyncio.run(cache.get("test", "key2"))
        assert result is None

    def test_cache_clear_namespace(self):
        import asyncio
        from app.cache import RedisCache
        cache = RedisCache(redis_url="redis://invalid:9999/0")
        asyncio.run(cache.set("ns1", "a", 1))
        asyncio.run(cache.set("ns1", "b", 2))
        asyncio.run(cache.set("ns2", "c", 3))
        count = asyncio.run(cache.clear_namespace("ns1"))
        assert count == 2

    def test_cache_ttl_expiry(self):
        import asyncio, time
        from app.cache import RedisCache
        cache = RedisCache(redis_url="redis://invalid:9999/0")
        cache._fallback["test:key"] = (time.monotonic() - 1, "expired")
        result = asyncio.run(cache.get("test", "key"))
        assert result is None

    def test_cache_key_format(self):
        from app.cache import RedisCache
        cache = RedisCache(redis_url="redis://invalid:9999/0", prefix="lm")
        key = cache._make_key("search", "abc123")
        assert key == "lm:search:abc123"


class TestCeleryApp:
    """Celery 任务队列测试"""

    def test_celery_import(self):
        pytest.importorskip("celery")
        from app.celery_app import celery_app, async_search, auto_verify_all
        assert celery_app is not None
        assert callable(async_search)
        assert callable(auto_verify_all)

    def test_celery_config(self):
        pytest.importorskip("celery")
        from app.celery_app import celery_app
        assert celery_app.conf.task_serializer == "json"
        assert celery_app.conf.timezone == "Asia/Shanghai"
        assert celery_app.conf.task_time_limit == 600

    def test_celery_beat_schedule(self):
        pytest.importorskip("celery")
        from app.celery_app import celery_app
        schedule = celery_app.conf.beat_schedule
        assert "auto-verify-leads" in schedule
        assert "monitor-company-status" in schedule
        assert "refresh-contacts" in schedule

    def test_celery_task_routes(self):
        pytest.importorskip("celery")
        from app.celery_app import celery_app
        routes = celery_app.conf.task_routes
        assert "app.tasks.search.*" in routes
        assert "app.tasks.verify.*" in routes
        assert "app.tasks.export.*" in routes


class TestWebSocket:
    """WebSocket 实时推送测试"""

    def test_ws_import(self):
        from app.websocket import ws_manager, ConnectionManager, register_websocket_routes
        assert ws_manager is not None
        assert callable(register_websocket_routes)

    def test_connection_manager_init(self):
        from app.websocket import ConnectionManager
        mgr = ConnectionManager()
        assert mgr.active_connections == 0

    def test_disconnect_nonexistent(self):
        from app.websocket import ConnectionManager
        mgr = ConnectionManager()
        mock_ws = MagicMock()
        mgr.disconnect(mock_ws, "test_channel", "user1")
        assert mgr.active_connections == 0


class TestGraphQL:
    """GraphQL API 测试"""

    def test_graphql_import(self):
        pytest.importorskip("strawberry")
        from app.graphql_schema import schema, register_graphql, Query, Mutation
        assert schema is not None
        assert callable(register_graphql)

    def test_graphql_types(self):
        pytest.importorskip("strawberry")
        from app.graphql_schema import CompanyType, ContactType, SearchResult, DashboardStats
        assert CompanyType is not None
        assert ContactType is not None
        assert SearchResult is not None
        assert DashboardStats is not None

    def test_graphql_input(self):
        pytest.importorskip("strawberry")
        from app.graphql_schema import SearchInput
        assert SearchInput is not None


class TestRBAC:
    """RBAC 权限管理测试"""

    def test_rbac_import(self):
        from app.rbac import rbac_service, RBACService, Permission, Role
        assert rbac_service is not None
        assert callable(RBACService)

    def test_role_permissions(self):
        from app.rbac import Permission, Role, ROLE_PERMISSIONS
        viewer_perms = ROLE_PERMISSIONS[Role.VIEWER]
        assert Permission.SEARCH_BASIC in viewer_perms
        assert Permission.LEADS_VIEW in viewer_perms
        assert Permission.ADMIN_USERS not in viewer_perms

    def test_admin_has_all_permissions(self):
        from app.rbac import Permission, Role, ROLE_PERMISSIONS
        admin_perms = ROLE_PERMISSIONS[Role.ADMIN]
        for perm in Permission:
            assert perm in admin_perms

    def test_assign_and_check_role(self):
        from app.rbac import RBACService, Role, Permission
        svc = RBACService()
        svc.assign_role("user1", Role.SALES)
        assert svc.get_role("user1") == Role.SALES
        assert svc.has_permission("user1", Permission.SEARCH_BASIC)
        assert svc.has_permission("user1", Permission.LEADS_EDIT)
        assert not svc.has_permission("user1", Permission.ADMIN_USERS)

    def test_default_role_is_viewer(self):
        from app.rbac import RBACService, Role
        svc = RBACService()
        assert svc.get_role("unknown_user") == Role.VIEWER

    def test_get_user_permissions(self):
        from app.rbac import RBACService, Role, Permission
        svc = RBACService()
        svc.assign_role("mgr1", Role.MANAGER)
        perms = svc.get_user_permissions("mgr1")
        assert Permission.SEARCH_BATCH in perms
        assert Permission.VERIFY_BATCH in perms
        assert Permission.ADMIN_USERS not in perms


class TestTelemetry:
    """OpenTelemetry 测试"""

    def test_telemetry_import(self):
        from app.telemetry import setup_telemetry
        assert callable(setup_telemetry)

    def test_telemetry_graceful_skip(self):
        from app.telemetry import setup_telemetry
        result = setup_telemetry(app=None)
        assert result is None


class TestI18n:
    """国际化 i18n 测试"""

    def test_i18n_import(self):
        from app.i18n import t, set_locale, get_locale, get_translations
        assert callable(t)
        assert callable(set_locale)

    def test_default_locale(self):
        from app.i18n import get_locale
        assert get_locale() == "zh"

    def test_set_locale(self):
        from app.i18n import set_locale, get_locale
        set_locale("en")
        assert get_locale() == "en"
        set_locale("zh")

    def test_translate_zh(self):
        from app.i18n import t
        assert t("search.title", locale="zh") == "搜索企业"
        assert t("leads.title", locale="zh") == "线索管理"

    def test_translate_en(self):
        from app.i18n import t
        assert t("search.title", locale="en") == "Search Companies"
        assert t("leads.title", locale="en") == "Lead Management"

    def test_translate_missing_key(self):
        from app.i18n import t
        assert t("nonexistent.key", locale="zh") == "nonexistent.key"

    def test_translate_invalid_locale(self):
        from app.i18n import t
        result = t("search.title", locale="fr")
        assert result == "search.title"

    def test_get_translations(self):
        from app.i18n import get_translations
        zh = get_translations("zh")
        assert "search.title" in zh
        en = get_translations("en")
        assert "search.title" in en


class TestAlembicConfig:
    """Alembic 迁移配置测试"""

    def test_alembic_ini_exists(self):
        from pathlib import Path
        ini = Path(__file__).parent.parent / "alembic.ini"
        assert ini.exists()

    def test_alembic_env_exists(self):
        from pathlib import Path
        env = Path(__file__).parent.parent / "alembic" / "env.py"
        assert env.exists()

    def test_alembic_script_template(self):
        from pathlib import Path
        tmpl = Path(__file__).parent.parent / "alembic" / "script.py.mako"
        assert tmpl.exists()


class TestDockerConfig:
    """Docker 部署配置测试"""

    def test_dockerfile_exists(self):
        from pathlib import Path
        dockerfile = Path(__file__).parent.parent / "Dockerfile"
        assert dockerfile.exists()

    def test_dockerfile_content(self):
        from pathlib import Path
        content = (Path(__file__).parent.parent / "Dockerfile").read_text(encoding="utf-8")
        assert "FROM python:3.12-slim" in content
        assert "HEALTHCHECK" in content
        assert "uvicorn" in content

    def test_docker_compose_exists(self):
        from pathlib import Path
        compose = Path(__file__).parent.parent / "docker-compose.yml"
        assert compose.exists()

    def test_docker_compose_services(self):
        from pathlib import Path
        content = (Path(__file__).parent.parent / "docker-compose.yml").read_text(encoding="utf-8")
        assert "app:" in content
        assert "postgres:" in content
        assert "redis:" in content
        assert "celery-worker:" in content

    def test_dockerignore_exists(self):
        from pathlib import Path
        ignore = Path(__file__).parent.parent / ".dockerignore"
        assert ignore.exists()


class TestV3Config:
    """v3.0 新配置项测试"""

    def test_redis_url_setting(self):
        from app.config import settings
        assert hasattr(settings, "REDIS_URL")

    def test_celery_settings(self):
        from app.config import settings
        assert hasattr(settings, "CELERY_BROKER_URL")
        assert hasattr(settings, "CELERY_RESULT_BACKEND")

    def test_websocket_setting(self):
        from app.config import settings
        assert hasattr(settings, "WEBSOCKET_ENABLED")

    def test_graphql_setting(self):
        from app.config import settings
        assert hasattr(settings, "GRAPHQL_ENABLED")

    def test_telemetry_setting(self):
        from app.config import settings
        assert hasattr(settings, "TELEMETRY_ENABLED")

    def test_i18n_setting(self):
        from app.config import settings
        assert hasattr(settings, "DEFAULT_LOCALE")

    def test_rbac_setting(self):
        from app.config import settings
        assert hasattr(settings, "RBAC_ENABLED")
