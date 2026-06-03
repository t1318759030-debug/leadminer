"""
企业变更监控服务测试
"""

import pytest
from datetime import datetime
from unittest.mock import MagicMock, patch

from app.database import SessionLocal
from app.models.company import Company
from app.models.change_monitor import CompanyWatch, ChangeRecord, DEFAULT_WATCH_FIELDS


@pytest.fixture(autouse=True)
def setup_db():
    """每个测试后清理数据"""
    yield
    db = SessionLocal()
    try:
        db.query(ChangeRecord).delete()
        db.query(CompanyWatch).delete()
        db.query(Company).delete()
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


@pytest.fixture
def sample_company(db):
    """创建示例企业"""
    company = Company(
        name="测试科技有限公司",
        status="存续",
        legal_person="张三",
        registered_capital="100万元",
        address="北京市海淀区",
        business_scope="软件开发",
    )
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


def test_company_watch_model(db, sample_company):
    """测试 CompanyWatch 模型创建"""
    watch = CompanyWatch(
        company_id=sample_company.id,
        watch_fields=DEFAULT_WATCH_FIELDS,
        last_snapshot={"status": "存续"},
        is_active=True,
    )
    db.add(watch)
    db.commit()

    saved = db.query(CompanyWatch).first()
    assert saved.company_id == sample_company.id
    assert saved.watch_fields == DEFAULT_WATCH_FIELDS
    assert saved.last_snapshot == {"status": "存续"}
    assert saved.is_active is True


def test_change_record_model(db, sample_company):
    """测试 ChangeRecord 模型创建"""
    record = ChangeRecord(
        company_id=sample_company.id,
        field_name="status",
        old_value="存续",
        new_value="注销",
    )
    db.add(record)
    db.commit()

    saved = db.query(ChangeRecord).first()
    assert saved.company_id == sample_company.id
    assert saved.field_name == "status"
    assert saved.old_value == "存续"
    assert saved.new_value == "注销"


@pytest.mark.asyncio
async def test_watch_company(sample_company):
    """测试开始监控企业"""
    from app.services.change_monitor import change_monitor_service

    result = await change_monitor_service.watch_company(sample_company.id)
    assert result["success"] is True
    assert result["company_id"] == sample_company.id

    db = SessionLocal()
    watch = db.query(CompanyWatch).filter(CompanyWatch.company_id == sample_company.id).first()
    assert watch is not None
    assert watch.is_active is True
    assert "status" in watch.watch_fields
    db.close()


@pytest.mark.asyncio
async def test_watch_company_custom_fields(sample_company):
    """测试自定义监控字段"""
    from app.services.change_monitor import change_monitor_service

    result = await change_monitor_service.watch_company(
        sample_company.id, watch_fields=["status", "legal_person"]
    )
    assert result["success"] is True

    db = SessionLocal()
    watch = db.query(CompanyWatch).first()
    assert watch.watch_fields == ["status", "legal_person"]
    db.close()


@pytest.mark.asyncio
async def test_unwatch_company(sample_company):
    """测试停止监控"""
    from app.services.change_monitor import change_monitor_service

    await change_monitor_service.watch_company(sample_company.id)
    result = await change_monitor_service.unwatch_company(sample_company.id)
    assert result["success"] is True

    db = SessionLocal()
    watch = db.query(CompanyWatch).filter(CompanyWatch.company_id == sample_company.id).first()
    assert watch.is_active is False
    db.close()


@pytest.mark.asyncio
async def test_check_changes_detects_field_change(sample_company, db):
    """测试检测到字段变更"""
    from app.services.change_monitor import change_monitor_service

    await change_monitor_service.watch_company(sample_company.id)

    sample_company.status = "注销"
    db.commit()

    changes = await change_monitor_service.check_changes(company_id=sample_company.id)
    assert len(changes) > 0
    assert changes[0]["field_name"] == "status"
    assert changes[0]["old_value"] == "存续"
    assert changes[0]["new_value"] == "注销"


@pytest.mark.asyncio
async def test_check_changes_no_change(sample_company, db):
    """测试无变更时不产生记录"""
    from app.services.change_monitor import change_monitor_service

    await change_monitor_service.watch_company(sample_company.id)
    changes = await change_monitor_service.check_changes(company_id=sample_company.id)
    assert len(changes) == 0


@pytest.mark.asyncio
async def test_check_changes_updates_snapshot(sample_company, db):
    """测试检测变更后快照更新"""
    from app.services.change_monitor import change_monitor_service

    await change_monitor_service.watch_company(sample_company.id)
    sample_company.status = "注销"
    db.commit()

    await change_monitor_service.check_changes(company_id=sample_company.id)

    watch = db.query(CompanyWatch).first()
    assert watch.last_snapshot["status"] == "注销"


@pytest.mark.asyncio
async def test_get_watched_companies(sample_company):
    """测试获取监控列表"""
    from app.services.change_monitor import change_monitor_service

    await change_monitor_service.watch_company(sample_company.id)
    result = await change_monitor_service.get_watched_companies()
    assert len(result) >= 1
    assert result[0]["company_id"] == sample_company.id


@pytest.mark.asyncio
async def test_get_change_history(sample_company, db):
    """测试获取变更历史"""
    from app.services.change_monitor import change_monitor_service

    await change_monitor_service.watch_company(sample_company.id)
    sample_company.status = "注销"
    db.commit()
    await change_monitor_service.check_changes(company_id=sample_company.id)

    history = await change_monitor_service.get_change_history(sample_company.id)
    assert len(history) >= 1
    assert history[0]["field_name"] == "status"


def test_take_snapshot(sample_company):
    """测试拍摄快照"""
    from app.services.change_monitor import change_monitor_service

    snapshot = change_monitor_service._take_snapshot(sample_company, DEFAULT_WATCH_FIELDS)
    assert snapshot["status"] == "存续"
    assert snapshot["legal_person"] == "张三"
    assert snapshot["registered_capital"] == "100万元"


def test_diff_snapshot():
    """测试快照对比"""
    from app.services.change_monitor import change_monitor_service

    old = {"status": "存续", "legal_person": "张三"}
    new = {"status": "注销", "legal_person": "张三"}
    diffs = change_monitor_service._diff_snapshot(old, new)
    assert len(diffs) == 1
    assert diffs[0]["field_name"] == "status"
    assert diffs[0]["old_value"] == "存续"
    assert diffs[0]["new_value"] == "注销"


@pytest.mark.asyncio
async def test_watch_nonexistent_company():
    """测试监控不存在的企业"""
    from app.services.change_monitor import change_monitor_service

    result = await change_monitor_service.watch_company(99999)
    assert result["success"] is False


@pytest.mark.asyncio
async def test_double_watch_same_company(sample_company):
    """测试重复监控同一企业"""
    from app.services.change_monitor import change_monitor_service

    r1 = await change_monitor_service.watch_company(sample_company.id)
    r2 = await change_monitor_service.watch_company(sample_company.id)
    assert r1["success"] is True
    assert r2["success"] is True

    db = SessionLocal()
    count = db.query(CompanyWatch).filter(CompanyWatch.company_id == sample_company.id).count()
    assert count == 1
    db.close()
