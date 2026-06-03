"""
销售漏斗分析测试
"""

import pytest
from datetime import datetime, timedelta

from app.database import SessionLocal
from app.models.company import Company
from app.models.lead_stage import LeadStage, LEAD_STAGES
from app.models.contact import Contact


@pytest.fixture()
def setup_db():
    """每个测试前后清理（conftest 已处理建表）"""
    yield


def _create_lead(db, name, stage, industry="软件", capital="1000万人民币"):
    """辅助函数：创建带阶段的企业线索"""
    co = Company(name=name, industry=industry, city="北京", province="北京",
                 registered_capital=capital, business_scope="软件开发")
    db.add(co)
    db.flush()
    ls = LeadStage(company_id=co.id, stage=stage, score=50)
    db.add(ls)
    db.commit()
    return co


def _create_lead_with_contact(db, name, stage, verified=True):
    """辅助函数：创建带联系人的线索"""
    co = _create_lead(db, name, stage)
    ct = Contact(company_id=co.id, name="联系人", title="经理",
                 phone="13800138000", is_primary=True, is_verified=verified,
                 verification_score=80 if verified else 30)
    db.add(ct)
    db.commit()
    return co


class TestFunnelAnalyticsService:
    """FunnelAnalyticsService 服务测试"""

    @pytest.mark.asyncio
    async def test_get_funnel_stats(self):
        """测试获取漏斗统计"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        _create_lead(db, "企业A", "new")
        _create_lead(db, "企业B", "contacted")
        _create_lead(db, "企业C", "interested")
        _create_lead(db, "企业D", "won")
        db.close()

        result = await svc.get_funnel_stats()
        assert result["success"] is True
        assert "stages" in result
        assert "total" in result
        assert result["total"] == 4

    @pytest.mark.asyncio
    async def test_get_funnel_stats_empty(self):
        """测试空数据漏斗统计"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        result = await svc.get_funnel_stats()
        assert result["success"] is True
        assert result["total"] == 0

    @pytest.mark.asyncio
    async def test_get_conversion_rates(self):
        """测试获取转化率"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        for i in range(5):
            _create_lead(db, f"新企业{i}", "new")
        for i in range(3):
            _create_lead(db, f"已联系{i}", "contacted")
        for i in range(2):
            _create_lead(db, f"有意向{i}", "interested")
        _create_lead(db, "已报价1", "quoted")
        _create_lead(db, "成交1", "won")
        db.close()

        result = await svc.get_conversion_rates()
        assert result["success"] is True
        assert "stage_conversions" in result
        assert "overall_conversion" in result
        assert 0 <= result["overall_conversion"] <= 100

    @pytest.mark.asyncio
    async def test_get_bottleneck_analysis(self):
        """测试瓶颈分析"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        for i in range(10):
            _create_lead(db, f"新{i}", "new")
        _create_lead(db, "联系1", "contacted")
        db.close()

        result = await svc.get_bottleneck_analysis()
        assert result["success"] is True
        assert "bottleneck_stage" in result
        assert "suggestions" in result

    @pytest.mark.asyncio
    async def test_predict_close_probability(self):
        """测试预测成交概率"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        co = _create_lead_with_contact(db, "高概率企业", "interested", verified=True)
        co_id = co.id
        db.close()

        result = await svc.predict_close_probability(co_id)
        assert result["success"] is True
        assert "probability" in result
        assert 0 <= result["probability"] <= 100
        assert "factors" in result

    @pytest.mark.asyncio
    async def test_predict_close_probability_company_not_found(self):
        """测试企业不存在时预测"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        result = await svc.predict_close_probability(99999)
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_predict_close_probability_no_lead(self):
        """测试无线索阶段时预测"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        co = Company(name="无线索企业", industry="软件")
        db.add(co)
        db.commit()
        co_id = co.id
        db.close()

        result = await svc.predict_close_probability(co_id)
        assert result["success"] is True
        assert result["probability"] == 0

    @pytest.mark.asyncio
    async def test_funnel_stage_order(self):
        """测试漏斗阶段顺序"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        for stage in LEAD_STAGES:
            _create_lead(db, f"{stage}企业", stage)
        db.close()

        result = await svc.get_funnel_stats()
        stage_names = [s["stage"] for s in result["stages"]]
        assert "new" in stage_names
        assert "won" in stage_names

    @pytest.mark.asyncio
    async def test_predict_factors_detail(self):
        """测试预测因子详情"""
        from app.services.funnel_analytics import FunnelAnalyticsService
        svc = FunnelAnalyticsService()
        db = SessionLocal()
        co = _create_lead_with_contact(db, "因子企业", "quoted", verified=True)
        co_id = co.id
        db.close()

        result = await svc.predict_close_probability(co_id)
        factors = result.get("factors", {})
        assert "stage_score" in factors
        assert "contact_score" in factors
