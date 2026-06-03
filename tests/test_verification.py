"""
验证服务 L7/L8 测试
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.verification import VerificationService


class TestL7BusinessScope:
    """L7: 经营范围匹配度测试"""

    @pytest.fixture
    def service(self):
        return VerificationService()

    @pytest.fixture
    def mock_contact_with_scope(self):
        contact = MagicMock()
        contact.id = 1
        contact.company_id = 1
        contact.name = "张三"
        contact.phone = "13800138000"
        contact.email = "test@example.com"
        contact.verification_score = 60
        return contact

    @pytest.fixture
    def mock_company_with_scope(self):
        company = MagicMock()
        company.id = 1
        company.name = "测试科技有限公司"
        company.business_scope = "软件开发；技术咨询；技术服务；技术开发"
        company.website = "https://test.com"
        return company

    def test_l7_with_business_scope(self, service, mock_company_with_scope):
        """有经营范围时能正确分析"""
        result = service._verify_business_scope(mock_company_with_scope)
        assert "detail" in result
        assert "pass" in result

    def test_l7_without_business_scope(self, service):
        """无经营范围时返回未通过"""
        company = MagicMock()
        company.business_scope = None
        result = service._verify_business_scope(company)
        assert result["pass"] is False
        assert "无经营范围" in result["detail"] or "经营范围为空" in result["detail"]

    def test_l7_empty_business_scope(self, service):
        """空经营范围时返回未通过"""
        company = MagicMock()
        company.business_scope = ""
        result = service._verify_business_scope(company)
        assert result["pass"] is False

    def test_l7_no_company(self, service):
        """无关联企业时返回未通过"""
        result = service._verify_business_scope(None)
        assert result["pass"] is False
        assert "无关联企业" in result["detail"]


class TestL8Website:
    """L8: 官网验证测试"""

    @pytest.fixture
    def service(self):
        return VerificationService()

    @pytest.mark.asyncio
    async def test_l8_no_website(self, service):
        """无企业网站时返回未通过"""
        company = MagicMock()
        company.name = "测试公司"
        company.website = None
        result = await service._verify_website_async(company)
        assert result["pass"] is False
        assert "无企业网站" in result["detail"]

    @pytest.mark.asyncio
    async def test_l8_empty_website(self, service):
        """空网站时返回未通过"""
        company = MagicMock()
        company.name = "测试公司"
        company.website = ""
        result = await service._verify_website_async(company)
        assert result["pass"] is False

    @pytest.mark.asyncio
    async def test_l8_no_company(self, service):
        """无关联企业时返回未通过"""
        result = await service._verify_website_async(None)
        assert result["pass"] is False
        assert "无关联企业" in result["detail"]


class TestLevelWeights:
    """验证级别权重测试"""

    def test_l7_l8_weights_exist(self):
        """L7 和 L8 权重已定义"""
        from app.services.verification import VerificationService
        assert 7 in VerificationService.LEVEL_WEIGHTS
        assert 8 in VerificationService.LEVEL_WEIGHTS

    def test_l7_weight(self):
        """L7 权重应为 5"""
        from app.services.verification import VerificationService
        assert VerificationService.LEVEL_WEIGHTS[7] == 5

    def test_l8_weight(self):
        """L8 权重应为 5"""
        from app.services.verification import VerificationService
        assert VerificationService.LEVEL_WEIGHTS[8] == 5
