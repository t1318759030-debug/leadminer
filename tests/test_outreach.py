"""
触达话术生成器测试
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from app.database import SessionLocal
from app.models.company import Company
from app.models.contact import Contact
from app.models.lead_stage import LeadStage
from app.models.outreach import OutreachDraft, OUTREACH_TYPE_LABELS, TONE_LABELS


@pytest.fixture()
def setup_db():
    """每个测试前后清理（conftest 已处理建表）"""
    yield


def _create_company(db, name="测试企业", industry="软件", city="北京"):
    """辅助函数：创建企业"""
    co = Company(name=name, industry=industry, city=city, province="北京",
                 registered_capital="1000万人民币", business_scope="软件开发；技术咨询")
    db.add(co)
    db.flush()
    return co


def _create_contact(db, company_id, name="张总", title="总经理", is_primary=True):
    """辅助函数：创建联系人"""
    ct = Contact(company_id=company_id, name=name, title=title,
                 phone="13800138000", email="zhang@test.com", is_primary=is_primary)
    db.add(ct)
    db.flush()
    return ct


class TestOutreachDraftModel:
    """OutreachDraft 模型测试"""

    def test_create_draft(self):
        """测试创建草稿"""
        db = SessionLocal()
        co = _create_company(db)
        draft = OutreachDraft(
            company_id=co.id, type="email",
            content="尊敬的张总，您好！", product_desc="CRM系统", tone="professional",
        )
        db.add(draft)
        db.commit()
        assert draft.id is not None
        assert draft.type == "email"
        assert draft.tone == "professional"
        db.close()

    def test_draft_types(self):
        """测试所有话术类型标签"""
        assert OUTREACH_TYPE_LABELS["email"] == "邮件"
        assert OUTREACH_TYPE_LABELS["call"] == "电话"
        assert OUTREACH_TYPE_LABELS["wechat"] == "微信"
        assert OUTREACH_TYPE_LABELS["followup"] == "跟进"

    def test_tone_labels(self):
        """测试语气标签"""
        assert TONE_LABELS["professional"] == "专业"
        assert TONE_LABELS["friendly"] == "友好"
        assert TONE_LABELS["formal"] == "正式"

    def test_history_by_company(self):
        """测试按企业查询历史草稿"""
        db = SessionLocal()
        co = _create_company(db)
        for t in ["email", "call", "wechat"]:
            db.add(OutreachDraft(company_id=co.id, type=t, content=f"测试{t}"))
        db.commit()
        drafts = db.query(OutreachDraft).filter(
            OutreachDraft.company_id == co.id
        ).order_by(OutreachDraft.created_at.desc()).all()
        assert len(drafts) == 3
        db.close()


class TestOutreachGeneratorService:
    """OutreachGeneratorService 服务测试"""

    def _mock_llm_response(self, content="生成的邮件内容"):
        """构造模拟 LLM 响应"""
        resp = MagicMock()
        resp.success = True
        resp.content = content
        resp.model = "test-model"
        return resp

    @pytest.mark.asyncio
    async def test_generate_email(self):
        """测试生成邮件话术"""
        db = SessionLocal()
        co = _create_company(db)
        _create_contact(db, co.id)
        co_id = co.id
        db.commit()
        db.close()

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_chat.return_value = self._mock_llm_response("尊敬的张总，您好！")
            from app.services.outreach_generator import OutreachGeneratorService
            svc = OutreachGeneratorService()
            result = await svc.generate_email(co_id, "CRM系统", "professional")
            assert result["success"] is True
            assert "content" in result
            assert result["type"] == "email"

    @pytest.mark.asyncio
    async def test_generate_email_company_not_found(self):
        """测试企业不存在时生成邮件"""
        from app.services.outreach_generator import OutreachGeneratorService
        svc = OutreachGeneratorService()
        result = await svc.generate_email(99999, "CRM系统")
        assert result["success"] is False
        assert "不存在" in result["message"]

    @pytest.mark.asyncio
    async def test_generate_call_script(self):
        """测试生成电话话术"""
        db = SessionLocal()
        co = _create_company(db)
        _create_contact(db, co.id)
        co_id = co.id
        db.commit()
        db.close()

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_chat.return_value = self._mock_llm_response("电话话术内容")
            from app.services.outreach_generator import OutreachGeneratorService
            svc = OutreachGeneratorService()
            result = await svc.generate_call_script(co_id, "CRM系统")
            assert result["success"] is True
            assert result["type"] == "call"

    @pytest.mark.asyncio
    async def test_generate_wechat_message(self):
        """测试生成微信消息"""
        db = SessionLocal()
        co = _create_company(db)
        _create_contact(db, co.id)
        co_id = co.id
        db.commit()
        db.close()

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_chat.return_value = self._mock_llm_response("微信消息内容")
            from app.services.outreach_generator import OutreachGeneratorService
            svc = OutreachGeneratorService()
            result = await svc.generate_wechat_message(co_id, "CRM系统")
            assert result["success"] is True
            assert result["type"] == "wechat"

    @pytest.mark.asyncio
    async def test_refine_draft(self):
        """测试优化草稿"""
        db = SessionLocal()
        co = _create_company(db)
        draft = OutreachDraft(
            company_id=co.id, type="email",
            content="原始草稿", product_desc="CRM系统", tone="professional",
        )
        db.add(draft)
        db.commit()
        draft_id = draft.id
        db.close()

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_chat.return_value = self._mock_llm_response("优化后的话术")
            from app.services.outreach_analytics import OutreachAnalyticsService
            svc = OutreachAnalyticsService()
            result = await svc.refine_draft(draft_id, "更正式一些")
            assert result["success"] is True
            assert "content" in result

    @pytest.mark.asyncio
    async def test_refine_draft_not_found(self):
        """测试优化不存在的草稿"""
        from app.services.outreach_analytics import OutreachAnalyticsService
        svc = OutreachAnalyticsService()
        result = await svc.refine_draft(99999, "更正式一些")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_get_history(self):
        """测试获取历史草稿"""
        db = SessionLocal()
        co = _create_company(db)
        co_id = co.id
        for t in ["email", "call"]:
            db.add(OutreachDraft(company_id=co.id, type=t, content=f"测试{t}"))
        db.commit()
        db.close()

        from app.services.outreach_generator import OutreachGeneratorService
        svc = OutreachGeneratorService()
        result = await svc.get_history(co_id)
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_generate_email_llm_failure(self):
        """测试 LLM 调用失败时的处理"""
        db = SessionLocal()
        co = _create_company(db)
        _create_contact(db, co.id)
        co_id = co.id
        db.commit()
        db.close()

        fail_resp = MagicMock()
        fail_resp.success = False
        fail_resp.error = "API 限流"

        with patch("app.llm.providers.router.chat", new_callable=AsyncMock) as mock_chat:
            mock_chat.return_value = fail_resp
            from app.services.outreach_generator import OutreachGeneratorService
            svc = OutreachGeneratorService()
            result = await svc.generate_email(co_id, "CRM系统")
            assert result["success"] is False
            assert "生成失败" in result["message"]
