"""
搜索触发规则服务测试
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, patch, MagicMock

from app.database import SessionLocal
from app.models.search_trigger import SearchTrigger


@pytest.fixture(autouse=True)
def setup_db():
    """每个测试后清理数据"""
    yield
    db = SessionLocal()
    try:
        db.query(SearchTrigger).delete()
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


@pytest.fixture
def db():
    """数据库会话"""
    session = SessionLocal()
    yield session
    session.close()


def test_search_trigger_model(db):
    """测试 SearchTrigger 模型创建"""
    trigger = SearchTrigger(
        name="AI企业周监控",
        keywords=["人工智能", "深度学习"],
        location="北京",
        industry="科技",
        conditions={"min_new_companies": 5, "schedule": "weekly"},
    )
    db.add(trigger)
    db.commit()

    saved = db.query(SearchTrigger).first()
    assert saved.name == "AI企业周监控"
    assert saved.keywords == ["人工智能", "深度学习"]
    assert saved.location == "北京"
    assert saved.is_active is True
    assert saved.last_result_count == 0


@pytest.mark.asyncio
async def test_create_trigger():
    """测试创建触发规则"""
    from app.services.search_trigger import search_trigger_service

    result = await search_trigger_service.create_trigger(
        name="AI企业监控",
        keywords=["人工智能"],
        location="上海",
        industry="科技",
        conditions={"min_new_companies": 3},
    )
    assert result["success"] is True
    assert result["name"] == "AI企业监控"
    assert result["keywords"] == ["人工智能"]


@pytest.mark.asyncio
async def test_create_trigger_minimal():
    """测试创建最小化触发规则"""
    from app.services.search_trigger import search_trigger_service

    result = await search_trigger_service.create_trigger(
        name="简单规则",
        keywords=["软件开发"],
    )
    assert result["success"] is True
    assert result["keywords"] == ["软件开发"]


@pytest.mark.asyncio
async def test_delete_trigger():
    """测试删除触发规则"""
    from app.services.search_trigger import search_trigger_service

    created = await search_trigger_service.create_trigger(
        name="待删除规则",
        keywords=["测试"],
    )
    trigger_id = created["id"]

    result = await search_trigger_service.delete_trigger(trigger_id)
    assert result["success"] is True

    db = SessionLocal()
    assert db.query(SearchTrigger).filter(SearchTrigger.id == trigger_id).first() is None
    db.close()


@pytest.mark.asyncio
async def test_delete_nonexistent_trigger():
    """测试删除不存在的触发规则"""
    from app.services.search_trigger import search_trigger_service

    result = await search_trigger_service.delete_trigger(99999)
    assert result["success"] is False


@pytest.mark.asyncio
async def test_get_triggers():
    """测试获取触发规则列表"""
    from app.services.search_trigger import search_trigger_service

    await search_trigger_service.create_trigger(name="规则1", keywords=["AI"])
    await search_trigger_service.create_trigger(name="规则2", keywords=["云计算"])

    all_triggers = await search_trigger_service.get_triggers()
    assert len(all_triggers) >= 2

    active_only = await search_trigger_service.get_triggers(active_only=True)
    assert len(active_only) >= 2


@pytest.mark.asyncio
async def test_get_triggers_active_only(db):
    """测试只获取活跃规则"""
    from app.services.search_trigger import search_trigger_service

    await search_trigger_service.create_trigger(name="活跃规则", keywords=["AI"])
    created = await search_trigger_service.create_trigger(name="停用规则", keywords=["云计算"])

    trigger = db.query(SearchTrigger).filter(SearchTrigger.name == "停用规则").first()
    trigger.is_active = False
    db.commit()

    active = await search_trigger_service.get_triggers(active_only=True)
    names = [t["name"] for t in active]
    assert "活跃规则" in names
    assert "停用规则" not in names


@pytest.mark.asyncio
async def test_run_trigger():
    """测试手动执行触发器"""
    from app.services.search_trigger import search_trigger_service

    created = await search_trigger_service.create_trigger(
        name="手动执行测试",
        keywords=["软件开发"],
        location="北京",
    )
    trigger_id = created["id"]

    with patch("app.services.search_trigger.search_service") as mock_search:
        mock_search.search_and_save = AsyncMock(return_value=[])
        result = await search_trigger_service.run_trigger(trigger_id)

    assert result["success"] is True


@pytest.mark.asyncio
async def test_run_trigger_updates_last_run():
    """测试执行触发器后更新 last_run"""
    from app.services.search_trigger import search_trigger_service

    created = await search_trigger_service.create_trigger(
        name="更新时间测试",
        keywords=["测试"],
    )
    trigger_id = created["id"]

    with patch("app.services.search_trigger.search_service") as mock_search:
        mock_search.search_and_save = AsyncMock(return_value=[])
        await search_trigger_service.run_trigger(trigger_id)

    db = SessionLocal()
    trigger = db.query(SearchTrigger).filter(SearchTrigger.id == trigger_id).first()
    assert trigger.last_run is not None
    db.close()


@pytest.mark.asyncio
async def test_evaluate_triggers():
    """测试评估所有触发器"""
    from app.services.search_trigger import search_trigger_service

    await search_trigger_service.create_trigger(name="评估1", keywords=["AI"])

    with patch("app.services.search_trigger.search_service") as mock_search:
        mock_search.search_and_save = AsyncMock(return_value=[])
        results = await search_trigger_service.evaluate_triggers()

    assert len(results) >= 1
    assert results[0]["success"] is True


@pytest.mark.asyncio
async def test_evaluate_triggers_skips_inactive(db):
    """测试评估跳过停用的触发器"""
    from app.services.search_trigger import search_trigger_service

    await search_trigger_service.create_trigger(name="活跃", keywords=["AI"])
    created = await search_trigger_service.create_trigger(name="停用", keywords=["云计算"])

    trigger = db.query(SearchTrigger).filter(SearchTrigger.name == "停用").first()
    trigger.is_active = False
    db.commit()

    with patch("app.services.search_trigger.search_service") as mock_search:
        mock_search.search_and_save = AsyncMock(return_value=[])
        results = await search_trigger_service.evaluate_triggers()

    names = [r["name"] for r in results]
    assert "活跃" in names
    assert "停用" not in names
