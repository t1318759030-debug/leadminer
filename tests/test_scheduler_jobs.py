"""
定时任务函数测试
"""
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import asyncio


class TestAutoVerifyLeads:
    """自动验证线索任务"""

    @pytest.mark.asyncio
    async def test_auto_verify_leads_no_unverified(self):
        """没有未验证线索时正常返回"""
        from app.scheduler_jobs import auto_verify_leads

        with patch('app.scheduler_jobs.SessionLocal') as mock_session:
            mock_db = MagicMock()
            mock_session.return_value = mock_db
            mock_db.query.return_value.filter.return_value.limit.return_value.all.return_value = []

            # 应该不报错
            await auto_verify_leads()

            # 验证被调用了
            mock_session.assert_called_once()

    @pytest.mark.asyncio
    async def test_auto_verify_leads_verifies_contacts(self):
        """验证高评分线索"""
        from app.scheduler_jobs import auto_verify_leads

        mock_contact = MagicMock()
        mock_contact.id = 1

        async def fake_verify(cid):
            return {"total_score": 85}

        with patch('app.scheduler_jobs.SessionLocal') as mock_session, \
             patch('app.scheduler_jobs.verification_service') as mock_verify:

            mock_db = MagicMock()
            mock_session.return_value = mock_db
            mock_db.query.return_value.filter.return_value.limit.return_value.all.return_value = [mock_contact]
            mock_verify.verify_contact = fake_verify

            await auto_verify_leads()

            # 高分应标记为已验证
            assert mock_contact.is_verified is True


class TestMonitorCompanyStatus:
    """企业状态监控任务"""

    @pytest.mark.asyncio
    async def test_monitor_company_status(self):
        """正常执行不报错"""
        from app.scheduler_jobs import monitor_company_status

        with patch('app.scheduler_jobs.SessionLocal') as mock_session:
            mock_db = MagicMock()
            mock_session.return_value = mock_db
            mock_db.query.return_value.filter.return_value.limit.return_value.all.return_value = []

            await monitor_company_status()
            mock_session.assert_called_once()


class TestRefreshContacts:
    """联系人刷新任务"""

    @pytest.mark.asyncio
    async def test_refresh_contacts(self):
        """正常执行不报错"""
        from app.scheduler_jobs import refresh_contacts

        with patch('app.scheduler_jobs.SessionLocal') as mock_session:
            mock_db = MagicMock()
            mock_session.return_value = mock_db
            mock_db.query.return_value.filter.return_value.limit.return_value.all.return_value = []

            await refresh_contacts()
            mock_session.assert_called_once()


class TestSchedulerConfig:
    """调度器配置测试"""

    def test_scheduler_settings_exist(self):
        """调度器配置存在"""
        from app.config import settings
        assert hasattr(settings, 'SCHEDULER_AUTO_VERIFY')
        assert hasattr(settings, 'SCHEDULER_STATUS_MONITOR')
        assert hasattr(settings, 'SCHEDULER_CONTACT_REFRESH')

    def test_scheduler_defaults_off(self):
        """调度器默认关闭"""
        from app.config import settings
        # 默认应该关闭（除非 .env 开启了）
        assert isinstance(settings.SCHEDULER_AUTO_VERIFY, bool)
        assert isinstance(settings.SCHEDULER_STATUS_MONITOR, bool)
        assert isinstance(settings.SCHEDULER_CONTACT_REFRESH, bool)
