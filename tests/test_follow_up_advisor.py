"""
跟进智能提醒测试
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from app.database import SessionLocal
from app.models.company import Company
from app.models.lead_stage import LeadStage, LEAD_STAGES
from app.models.follow_up import FollowUp
from app.models.contact import Contact


@pytest.fixture()
def setup_db():
    """每个测试前后清理（conftest 已处理建表）"""
    yield


def _create_company_with_stage(db, name="测试企业", stage="new", days_since_followup=None):
    """辅助函数：创建带阶段的企业"""
    co = Company(name=name, industry="软件", city="北京", province="北京")
    db.add(co)
    db.flush()

    ls = LeadStage(company_id=co.id, stage=stage, score=50,
                   created_at=datetime.now() - timedelta(days=2))
    db.add(ls)

    if days_since_followup is not None:
        fu_time = datetime.now() - timedelta(days=days_since_followup)
        fu = FollowUp(company_id=co.id, follow_type="call", content="测试跟进",
                      created_at=fu_time)
        db.add(fu)

    db.commit()
    return co


class TestFollowUpAdvisorService:
    """FollowUpAdvisorService 服务测试"""

    @pytest.mark.asyncio
    async def test_get_pending_reminders_new_lead(self):
        """测试新线索 24h 内提醒"""
        from app.services.follow_up_advisor import FollowUpAdvisorService
        svc = FollowUpAdvisorService()
        db = SessionLocal()
        co = _create_company_with_stage(db, "新线索企业", "new", days_since_followup=None)
        db.close()

        result = await svc.get_pending_reminders()
        assert len(result) >= 1
        new_reminders = [r for r in result if r["stage"] == "new"]
        assert len(new_reminders) >= 1

    @pytest.mark.asyncio
    async def test_get_pending_reminders_contacted_overdue(self):
        """测试已联系阶段超过 3 天需跟进"""
        from app.services.follow_up_advisor import FollowUpAdvisorService
        svc = FollowUpAdvisorService()
        db = SessionLocal()
        _create_company_with_stage(db, "已联系企业", "contacted", days_since_followup=5)
        db.close()

        result = await svc.get_pending_reminders()
        contacted = [r for r in result if r["stage"] == "contacted"]
        assert len(contacted) >= 1

    @pytest.mark.asyncio
    async def test_get_pending_reminders_inactive(self):
        """测试超过 30 天无跟进标记需激活"""
        from app.services.follow_up_advisor import FollowUpAdvisorService
        svc = FollowUpAdvisorService()
        db = SessionLocal()
        _create_company_with_stage(db, "沉睡企业", "interested", days_since_followup=35)
        db.close()

        result = await svc.get_pending_reminders()
        inactive = [r for r in result if "需激活" in r.get("reason", "")]
        assert len(inactive) >= 1

    @pytest.mark.asyncio
    async def test_suggest_next_action(self):
        """测试推荐下一步行动"""
        db = SessionLocal()
        co = _create_company_with_stage(db, "行动建议企业", "contacted", days_since_followup=2)
        co_id = co.id
        db.close()

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_resp = MagicMock()
            mock_resp.success = True
            mock_resp.content = "建议发送产品介绍邮件"
            mock_chat.return_value = mock_resp

            from app.services.follow_up_advisor import FollowUpAdvisorService
            svc = FollowUpAdvisorService()
            result = await svc.suggest_next_action(co_id)
            assert result["success"] is True
            assert "action" in result

    @pytest.mark.asyncio
    async def test_suggest_next_action_company_not_found(self):
        """测试企业不存在时推荐行动"""
        from app.services.follow_up_advisor import FollowUpAdvisorService
        svc = FollowUpAdvisorService()
        result = await svc.suggest_next_action(99999)
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_auto_schedule(self):
        """测试自动安排跟进时间"""
        from app.services.follow_up_advisor import FollowUpAdvisorService
        svc = FollowUpAdvisorService()
        db = SessionLocal()
        co = _create_company_with_stage(db, "安排企业", "new")
        co_id = co.id
        db.close()

        result = await svc.auto_schedule(co_id)
        assert result["success"] is True
        assert "scheduled_time" in result
        assert "reason" in result

    @pytest.mark.asyncio
    async def test_auto_schedule_company_not_found(self):
        """测试企业不存在时自动安排"""
        from app.services.follow_up_advisor import FollowUpAdvisorService
        svc = FollowUpAdvisorService()
        result = await svc.auto_schedule(99999)
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_suggest_next_action_llm_failure(self):
        """测试 LLM 失败时仍返回基于规则的建议"""
        db = SessionLocal()
        co = _create_company_with_stage(db, "LLM失败企业", "new")
        co_id = co.id
        db.close()

        fail_resp = MagicMock()
        fail_resp.success = False
        fail_resp.error = "API 限流"

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_chat.return_value = fail_resp

            from app.services.follow_up_advisor import FollowUpAdvisorService
            svc = FollowUpAdvisorService()
            result = await svc.suggest_next_action(co_id)
            assert result["success"] is True
            assert "action" in result
